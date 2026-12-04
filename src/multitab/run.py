"""Command line: build the product pool, generate tasks, and run episodes.

  python -m multitab.run pool
  python -m multitab.run tasks --templates price_lookup add_to_cart --ns 1 2 4 8 --seeds 0 1
  python -m multitab.run run --condition multitab --model deepseek-flash --n 2 --limit 2

Conditions: sequential, multitab, orchestrated (sub-agents share the browser session),
orchestrated_isolated (each sub-agent gets its own browser context), and orchestrated_oracle
(the subtask split is given; the planner only merges).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import secrets
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from playwright.async_api import Browser, BrowserContext, async_playwright

from multitab.agent import (
    MECHANISM_SETTINGS, MECHANISM_SYSTEM,
    MULTITAB_PARALLEL_SYSTEM, SEQUENTIAL_SYSTEM, SEQUENTIAL_BATCH_SYSTEM, SUBAGENT_SUFFIX,
    BrowserAgent, Orchestrator, Outcome, _api_messages,
)
from multitab.browser import TabManager, _settle
from multitab.ledger import Ledger
from multitab import forum as forum_site
from multitab.agent import MULTITAB_SYSTEM, ORCHESTRATOR_SYSTEM
from multitab.tasks import (
    SITE, TEMPLATES, TaskInstance, build_site_data, check_read, check_write, generate, load_site_data, read_cart,
    save_site_data, verify_site_data, build_search_details, build_chains, search_queries, POOL_QUERIES,
    DETAILS_PATH, CHAINS_PATH,
)
from sameweights.llm import BudgetLedger, make_llm
from sameweights.providers import PROVIDERS

POOL_PATH = Path("data/shopping_pool.json")
SEARCH_PATH = Path("data/search_pages.json")
TASKS_PATH = Path("data/tasks.jsonl")
CONDITIONS = [
    "sequential", "multitab", "multitab_parallel", "orchestrated", "orchestrated_isolated", "orchestrated_oracle",
    # Subtask ledger (full), and ablations that remove one mechanism each.
    "multitab_ledger", "multitab_ledger_nobind", "multitab_ledger_nogate", "multitab_ledger_noguard",
    "orchestrated_ledger", "orchestrated_ledger_nogate", "orchestrated_ledger_noguard",
    "sequential_batch", "multitab_parallel_ledger", "multitab_parallel_ledger_nobind",
    "multitab_parallel_ledger_nogate", "multitab_parallel_ledger_noguard",
    *MECHANISM_SETTINGS,
]


def ledger_labels(task: TaskInstance) -> list[str]:
    """Short row labels that name each subtask without revealing its answer."""
    labels = []
    for i, p in enumerate(task.products, 1):
        if task.template == "search_chain":
            labels.append(f'step {i}' + (f': search "{p["term"]}"' if i == 1 else ": term from step " + str(i - 1)))
        elif "label" in p:
            labels.append(str(p["label"]))
        elif "url" in p and "name" in p:  # A product given by name in the task.
            labels.append(str(p["name"])[:70])
        elif "query" in p:  # A search; the product name here is the answer, so it is not shown.
            extra = f', keyword "{p["keyword"]}"' if "keyword" in p else (f", under ${p['limit']}" if "limit" in p else "")
            labels.append(f'search "{p["query"]}"{extra}')
        else:
            labels.append(str(p.get("name", f"item {i}"))[:70])
    return labels
ALLOWED_HOSTS = {"localhost:7770", forum_site.FORUM_HOST}
SHOP_PHRASE = "a local test shopping website"


def site_text(text: str, task: TaskInstance) -> str:
    """Prompts name the site; forum and cross-site tasks get a neutral phrase instead of 'shopping website'."""
    sites = task.extra.get("sites", ["shop"])
    if sites == ["shop"]:
        return text
    phrase = "a local test forum website" if sites == ["forum"] else "local test websites (a shop and a forum)"
    return text.replace(SHOP_PHRASE, phrase)
RETRY_STATUSES = {"infra", "budget", "crashed"}


async def new_test_customer(browser: Browser) -> tuple[BrowserContext, dict[str, str]]:
    """Register a throwaway customer on the local test shop so each write run has its own cart.

    Returns the logged-in context (registration signs the customer in) and the credentials,
    which stay in memory for logging in other contexts and are never written out. The image's
    auto-login header is not used: add-to-cart fails with "session expired" under it.
    """
    context = await browser.new_context()
    page = await context.new_page()
    email = f"run-{uuid.uuid4().hex[:12]}@example.test"
    secret = "Rr-" + secrets.token_hex(8) + "!7"
    await page.goto(f"{SITE}/customer/account/create/", wait_until="domcontentloaded")
    await _settle(page)
    await page.fill("#firstname", "Test")
    await page.fill("#lastname", "Runner")
    await page.fill("#email_address", email)
    await page.fill("#password", secret)
    await page.fill("#password-confirmation", secret)
    await page.locator("form#form-validate button.submit").click()
    await page.wait_for_load_state("domcontentloaded")
    ok = "/customer/account" in page.url and "create" not in page.url
    await page.close()
    if not ok:
        await context.close()
        raise RuntimeError("Test customer registration failed.")
    return context, {"email": email, "secret": secret}


async def logged_in_context(browser: Browser, customer: dict[str, str]) -> BrowserContext:
    """A separate browser context signed in as the same test customer (for isolated sub-agents)."""
    context = await browser.new_context()
    page = await context.new_page()
    await page.goto(f"{SITE}/customer/account/login/", wait_until="domcontentloaded")
    await _settle(page)
    await page.fill("#email", customer["email"])
    await page.fill("#pass", customer["secret"])
    await page.locator("#send2").first.click()
    await page.wait_for_load_state("domcontentloaded")
    await _settle(page)
    if "/customer/account/login" in page.url:
        await context.close()
        raise RuntimeError("Test customer login failed.")
    await page.close()
    return context


def episode_path(out: Path, task: TaskInstance, condition: str, model: str, rep: int) -> Path:
    return out / "episodes" / f"{task.id}__{condition}__{model}__r{rep}.json"


async def run_episode(browser: Browser, llm, task: TaskInstance, condition: str, model: str, rep: int,
                      turns_per_subtask: int, max_obs_chars: int = 12_000,
                      actions_per_subtask: int | None = None) -> dict:
    customer = None
    sites = task.extra.get("sites", ["shop"])
    forum_writes = "forum" in sites and task.kind != "read"
    forum_user, comments_before = None, []
    if forum_writes:  # Forum writes: a pooled forum account; its new comments are what gets checked.
        context = await browser.new_context()
        forum_user = forum_site.next_forum_user()
        await forum_site.forum_login(context, forum_user)
        comments_before = await forum_site.user_comments(context, forum_user)
    elif task.kind != "read":  # Shop write and read_write tasks each get their own cart.
        context, customer = await new_test_customer(browser)
    else:
        context = await browser.new_context()
    tabs = TabManager(context, ALLOWED_HOSTS, max_obs_chars=max_obs_chars)
    tag = f"{condition}:{task.id}:r{rep}"
    started = time.monotonic()
    outcome: Outcome
    sub_tab_managers: list[TabManager] = []  # Isolated sub-agents' own tab managers.

    ledger = Ledger.from_condition(ledger_labels(task), condition) if "_ledger" in condition else None
    if condition in MECHANISM_SETTINGS or condition in ("sequential", "sequential_batch", "multitab", "multitab_parallel") or condition.startswith((
        "multitab_ledger", "multitab_parallel_ledger",
    )):
        agent = BrowserAgent(
            llm, model, tabs, task.start_url, max_turns=turns_per_subtask * task.n + 4,
            multitab=not condition.startswith("sequential"), ledger=ledger,
            max_actions_per_turn=8 if condition == "sequential_batch" else None,
            max_browser_actions=actions_per_subtask * task.n + 4 if actions_per_subtask is not None else None,
            retain_tab_observations=MECHANISM_SETTINGS.get(condition, (True, True))[0],
            parallel_tabs=MECHANISM_SETTINGS.get(condition, (True, True))[1],
            canonical_observation_order=condition in MECHANISM_SETTINGS,
            system=site_text(
                MECHANISM_SYSTEM if condition in MECHANISM_SETTINGS
                else SEQUENTIAL_BATCH_SYSTEM if condition == "sequential_batch"
                else MULTITAB_PARALLEL_SYSTEM if condition.startswith("multitab_parallel")
                else MULTITAB_SYSTEM if condition != "sequential" else SEQUENTIAL_SYSTEM, task,
            ),
            tag=tag,
        )
        outcome = await agent.run(task.instruction)
        tab_count = len(agent.tabs.tabs)
    else:
        isolated = condition == "orchestrated_isolated"
        extra_contexts = []

        async def subagent(text: str, index: int) -> Outcome:
            if isolated:
                sub_context = (
                    await logged_in_context(browser, customer) if customer else await browser.new_context()
                )
                extra_contexts.append(sub_context)
                sub_tabs = TabManager(sub_context, ALLOWED_HOSTS, max_obs_chars=max_obs_chars)
                sub_tab_managers.append(sub_tabs)
            else:
                sub_tabs = tabs
            agent = BrowserAgent(
                llm, model, sub_tabs, task.start_url, max_turns=turns_per_subtask + 2,
                system=site_text(SEQUENTIAL_SYSTEM + SUBAGENT_SUFFIX, task), tag=f"{tag}:sub{index + 1}",
            )
            return await agent.run(text)

        # Dependent tasks need one dispatch per step, so the planner gets a turn per step.
        planner_turns = max(6, task.n + 4) if task.extra.get("dependent") else 6
        orchestrator = Orchestrator(
            llm, model, subagent, tag=tag, max_turns=planner_turns,
            oracle_subtasks=task.subtasks if condition == "orchestrated_oracle" else None,
            ledger=ledger, writes=task.kind != "read",
            system=site_text(ORCHESTRATOR_SYSTEM, task),
        )
        outcome = await orchestrator.run(task.instruction)
        tab_count = len(tabs.tabs) + sum(1 for _ in extra_contexts)
        for extra in extra_contexts:
            await extra.close()

    wall = time.monotonic() - started
    if task.kind == "read":
        check = check_read(task, outcome.answer)
    elif forum_writes:
        after = await forum_site.user_comments(context, forum_user)
        check = forum_site.check_forum_write(task, comments_before, after, outcome.answer)
    else:
        check = check_write(task, await read_cart(context), outcome.answer)
    await context.close()

    finalize_check(check, outcome.status)
    trace = outcome.trace.to_dict()
    return {
        "task": task.to_dict(),
        "condition": condition,
        "model": model,
        "rep": rep,
        "max_obs_chars": max_obs_chars,
        "max_actions_per_turn": agent.max_actions_per_turn if not condition.startswith("orchestrated") else None,
        "max_browser_actions": agent.max_browser_actions if not condition.startswith("orchestrated") else None,
        "retain_tab_observations": agent.retain_tab_observations if not condition.startswith("orchestrated") else None,
        "parallel_tabs": agent.parallel_tabs if not condition.startswith("orchestrated") else None,
        "canonical_observation_order": agent.canonical_observation_order if not condition.startswith("orchestrated") else None,
        "status": outcome.status,
        "error": outcome.error,
        "answer": outcome.answer,
        "check": check,
        "confident_incomplete": outcome.status == "submitted" and not check["success"],
        "wall_s": round(wall, 2),
        "tabs_opened": tab_count,
        "api_attempts": tabs.api_attempts + sum(getattr(t, "api_attempts", 0) for t in sub_tab_managers),
        "trace": trace,
        "messages": _api_messages(outcome.messages),
        "children": outcome.children,
        "ledger": ledger.summary() if ledger is not None else None,
    }


def finalize_check(check: dict, status: str) -> dict:
    """Task success requires the agent to finish. `state_success` keeps the raw state check,
    so a correct cart from an agent that never submitted stays visible in the analysis."""
    check["state_success"] = check["success"]
    check["submitted"] = status == "submitted"
    check["success"] = check["state_success"] and check["submitted"]
    return check


def load_tasks(path: Path) -> list[TaskInstance]:
    return [TaskInstance.from_dict(json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line]


async def cmd_pool(args: argparse.Namespace) -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        data = await build_site_data(browser.new_context, per_query=args.per_query)
        await browser.close()
    save_site_data(data, POOL_PATH, SEARCH_PATH)
    products = data.products
    print(
        f"{len(products)} products: {sum(p.simple for p in products)} simple, "
        f"{sum(p.rating is not None for p in products)} rated, "
        f"{sum(bool(p.option_target) for p in products)} with verified options; "
        f"{len(data.search_pages)} search pages -> {POOL_PATH}, {SEARCH_PATH}"
    )


async def cmd_pool_extra(args: argparse.Namespace) -> None:
    """Ground truth for the v3 templates, written to new files so data/ v2 files stay untouched."""
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        context = await browser.new_context()
        details = await build_search_details(context, search_queries())
        chains = await build_chains(context, sorted(set(search_queries()) | set(POOL_QUERIES)))
        await browser.close()
    DETAILS_PATH.write_text(json.dumps(details, indent=1, ensure_ascii=False), encoding="utf-8")
    CHAINS_PATH.write_text(json.dumps(chains, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(details)} detailed search pages -> {DETAILS_PATH}; {len(chains)} chains, lengths "
          f"{sorted(len(c) for c in chains)} -> {CHAINS_PATH}")


def cmd_forum_setup(args: argparse.Namespace) -> None:
    count = forum_site.setup_container(forum_site.forum_password())
    print(f"Forum test accounts present: {count}")


async def cmd_forum_pool(args: argparse.Namespace) -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        data = await forum_site.build_forum_data(await browser.new_context())
        await browser.close()
    forum_site.FORUM_PATH.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(data['pages'])} forum pages ({len(data['read_forums'])} read, {len(data['write_forums'])} write) "
          f"-> {forum_site.FORUM_PATH}")


def cmd_forum_tasks(args: argparse.Namespace) -> None:
    data = forum_site.load_forum_data()
    shop = load_site_data(POOL_PATH, SEARCH_PATH)
    tasks = forum_site.generate_forum(data, shop, args.ns, args.seeds)
    path = Path(args.tasks_file)
    path.write_text("\n".join(json.dumps(t.to_dict(), ensure_ascii=False) for t in tasks) + "\n", encoding="utf-8")
    print(f"{len(tasks)} forum and cross-site task instances -> {path}")


async def cmd_verify(args: argparse.Namespace) -> None:
    """Check that data/ ground truth matches the running site, without changing the site."""
    data = load_site_data(POOL_PATH, SEARCH_PATH)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        context = await browser.new_context()
        problems = await verify_site_data(context, data)
        forum_data = forum_site.load_forum_data()
        if forum_data:
            problems += await forum_site.verify_forum_data(context, forum_data)
        await browser.close()
    print(f"Checked {len(data.search_pages)} search pages and {len(data.products)} products: "
          f"{len(problems)} mismatches")
    for problem in problems:
        print(" -", problem)
    if problems:
        raise SystemExit(1)


def cmd_tasks(args: argparse.Namespace) -> None:
    tasks = generate(load_site_data(POOL_PATH, SEARCH_PATH), args.templates, args.ns, args.similarities, args.seeds)
    path = Path(args.tasks_file)
    path.write_text("\n".join(json.dumps(t.to_dict(), ensure_ascii=False) for t in tasks) + "\n", encoding="utf-8")
    print(f"{len(tasks)} task instances -> {path}")


def persist_schedule(out: Path, run_config: dict) -> None:
    """Freeze explicitly shuffled experiments; keep legacy multi-batch folders appendable."""
    schedule_path = out / "schedule.json"
    if schedule_path.exists():
        previous = json.loads(schedule_path.read_text(encoding="utf-8"))
        if previous != run_config:
            raise SystemExit("Run configuration differs from schedule.json; use a fresh output folder.")
    elif run_config.get("shuffle_seed") is not None:
        schedule_path.write_text(json.dumps(run_config, indent=2) + "\n", encoding="utf-8")


async def cmd_run(args: argparse.Namespace) -> None:
    if args.actions_per_subtask is not None:
        if args.actions_per_subtask < 1:
            raise SystemExit("--actions-per-subtask must be positive")
        if any(c.startswith("orchestrated") for c in args.condition):
            raise SystemExit("The optional equal action cap is supported only for single-agent conditions.")
    tasks = load_tasks(Path(args.tasks_file))
    if args.template:
        tasks = [t for t in tasks if t.template in args.template]
    if args.n:
        tasks = [t for t in tasks if t.n in args.n]
    if args.similarity:
        tasks = [t for t in tasks if t.similarity in args.similarity]
    if args.seed is not None:
        tasks = [t for t in tasks if t.seed in args.seed]
    if args.exclude_template:
        tasks = [t for t in tasks if t.template not in args.exclude_template]
    if args.limit:
        tasks = tasks[: args.limit]
    out = Path(args.out)
    provider = PROVIDERS["sail"]
    if not provider.api_key:
        raise SystemExit("SAIL_API_KEY is not set; put it in .env.")
    ledger = BudgetLedger(out / "ledger.jsonl", {"sail": args.budget, "fireworks": 0.0})
    llm = make_llm(provider, ledger, concurrency=args.llm_concurrency)
    jobs = [(t, c, r) for t in tasks for c in args.condition for r in range(args.reps)]
    if args.shuffle_seed is not None:
        random.Random(args.shuffle_seed).shuffle(jobs)
    out.mkdir(parents=True, exist_ok=True)
    schedule = [{"task": t.id, "condition": c, "rep": r} for t, c, r in jobs]
    run_config = {
        "tasks_file": str(Path(args.tasks_file)), "model": args.model, "conditions": args.condition,
        "reps": args.reps, "shuffle_seed": args.shuffle_seed, "concurrency": args.concurrency,
        "llm_concurrency": args.llm_concurrency, "turns_per_subtask": args.turns_per_subtask,
        "max_obs_chars": args.max_obs_chars, "schedule": schedule,
        "actions_per_subtask": args.actions_per_subtask,
    }
    persist_schedule(out, run_config)
    print(f"{len(jobs)} episodes; spent so far ${ledger.spent.get('sail', 0):.4f} of ${args.budget:.2f}")
    semaphore = asyncio.Semaphore(args.concurrency)

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=not args.headed)

        async def job(task: TaskInstance, condition: str, rep: int) -> None:
            path = episode_path(out, task, condition, args.model, rep)
            if path.exists() and json.loads(path.read_text(encoding="utf-8"))["status"] not in RETRY_STATUSES:
                return
            async with semaphore:
                try:
                    record = await run_episode(
                        browser, llm, task, condition, args.model, rep, args.turns_per_subtask, args.max_obs_chars,
                        args.actions_per_subtask,
                    )
                except Exception as exc:  # Infra problems must not kill the batch.
                    record = {"task": task.to_dict(), "condition": condition, "model": args.model, "rep": rep,
                              "status": "crashed", "error": f"{type(exc).__name__}: {exc}"[:800]}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
            check = record.get("check") or {}
            trace = record.get("trace") or {}
            print(
                f"{task.id} {condition} r{rep}: {record['status']} success={check.get('success')} "
                f"recall={check.get('recall')} wall={record.get('wall_s')}s llm_calls={trace.get('llm_calls')} "
                f"${trace.get('cost', 0):.4f} | total ${ledger.spent.get('sail', 0):.4f}",
                flush=True,
            )

        await asyncio.gather(*(job(*j) for j in jobs))
        await browser.close()


def main() -> None:
    load_dotenv(".env")
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    pool = sub.add_parser("pool")
    pool.add_argument("--per-query", type=int, default=12)
    sub.add_parser("pool-extra", help="scrape ground truth for the v3 templates (read-only)")
    sub.add_parser("forum-setup", help="create forum test accounts in the local forum container")
    sub.add_parser("forum-pool", help="scrape forum ground truth (read-only)")
    forum_tasks = sub.add_parser("forum-tasks")
    forum_tasks.add_argument("--tasks-file", default="data/tasks_forum.jsonl")
    forum_tasks.add_argument("--ns", nargs="+", type=int, default=[1, 2, 4, 8])
    forum_tasks.add_argument("--seeds", nargs="+", type=int, default=[0, 1])
    sub.add_parser("verify", help="read-only check that data/ matches the running site")
    tasks = sub.add_parser("tasks")
    tasks.add_argument("--templates", nargs="+", default=list(TEMPLATES), choices=list(TEMPLATES))
    tasks.add_argument("--tasks-file", default=str(TASKS_PATH))
    tasks.add_argument("--ns", nargs="+", type=int, default=[1, 2, 4, 8])
    tasks.add_argument("--similarities", nargs="+", default=["similar", "diverse"])
    tasks.add_argument("--seeds", nargs="+", type=int, default=[0, 1])
    run = sub.add_parser("run")
    run.add_argument("--condition", nargs="+", choices=CONDITIONS, default=["sequential"])
    run.add_argument("--model", default="deepseek-flash")
    run.add_argument("--tasks-file", default=str(TASKS_PATH))
    run.add_argument("--template", nargs="+")
    run.add_argument("--n", nargs="+", type=int)
    run.add_argument("--similarity", nargs="+")
    run.add_argument("--seed", nargs="+", type=int, help="Only task instances with these seeds")
    run.add_argument("--exclude-template", nargs="+", help="Leave out these templates")
    run.add_argument("--limit", type=int)
    run.add_argument("--reps", type=int, default=1)
    run.add_argument("--shuffle-seed", type=int, help="Randomize all episode conditions and repetitions; persist schedule")
    run.add_argument("--turns-per-subtask", type=int, default=8)
    run.add_argument("--actions-per-subtask", type=int, help="Optional equal navigation/click/type action cap: value * N + 4")
    run.add_argument("--concurrency", type=int, default=1, help="Episodes at once")
    run.add_argument("--llm-concurrency", type=int, default=16)
    run.add_argument("--budget", type=float, default=2.0, help="Sail spending ceiling for this output folder")
    run.add_argument("--out", default="results/pilot")
    run.add_argument("--headed", action="store_true")
    run.add_argument(
        "--max-obs-chars", type=int, default=12_000,
        help="Observation cap per tab. Pilots used 12000, which cuts off the last products of a search page; "
             "v3 runs use 30000.",
    )
    args = parser.parse_args()
    if args.command == "pool":
        asyncio.run(cmd_pool(args))
    elif args.command == "pool-extra":
        asyncio.run(cmd_pool_extra(args))
    elif args.command == "forum-setup":
        cmd_forum_setup(args)
    elif args.command == "forum-pool":
        asyncio.run(cmd_forum_pool(args))
    elif args.command == "forum-tasks":
        cmd_forum_tasks(args)
    elif args.command == "verify":
        asyncio.run(cmd_verify(args))
    elif args.command == "tasks":
        cmd_tasks(args)
    else:
        asyncio.run(cmd_run(args))


if __name__ == "__main__":
    main()
