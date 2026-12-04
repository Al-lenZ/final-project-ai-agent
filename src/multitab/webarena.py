"""Anchor run: our agent on official WebArena-Verified shopping tasks, scored by the official evaluator.

  python -m multitab.webarena run --condition sequential multitab_parallel --out results/anchor_wav_deepseek
  uv run --with webarena-verified==1.2.3 python -m multitab.webarena evaluate results/anchor_wav_deepseek
  python -m multitab.webarena summary results/anchor_wav_deepseek

Why: our own task suite measures differences between conditions on the same instances, but its absolute numbers
cannot be put next to other papers. These tasks can: they are the WebArena-Verified tasks (ServiceNow,
data/webarena/webarena-verified.json) whose only site is the shopping storefront, scored by the package's own
evaluator (exact match on the structured answer, plus HAR network checks for navigation tasks).

Scope: `retrieve` and `navigate` tasks only (81 + 45 = 126). `mutate` tasks (61) are left out: they change the
shared demo customer's account (reviews, wishlist, orders), so later tasks would see a different site, and the
container would need a reset between them.

The demo customer is signed in through the image's `X-M2-Customer-Auto-Login` header, as the WebArena-Verified
environment README documents; its credentials are the image's published test account, not a real one.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from playwright.async_api import Browser, async_playwright

from multitab.agent import MULTITAB_PARALLEL_SYSTEM, MULTITAB_SYSTEM, SEQUENTIAL_SYSTEM, BrowserAgent, _api_messages
from multitab.browser import TabManager
from sameweights.llm import BudgetLedger, make_llm
from sameweights.providers import PROVIDERS

DATASET = Path("data/webarena/webarena-verified.json")
SHOP = "http://localhost:7770"
ALLOWED_HOSTS = {"localhost:7770"}
# Published test account of the WebArena-Verified shopping image (its environment README).
AUTO_LOGIN = {"X-M2-Customer-Auto-Login": "emma.lopez@gmail.com:Password.123"}
TASK_TYPES = ("retrieve", "navigate")
CONDITIONS = ("sequential", "multitab", "multitab_parallel")
WAV_VERSION = "1.2.3"

RESPONSE_FORMAT = """\
When you are done, call submit_answer with a JSON object and nothing else:
{"task_type": "RETRIEVE" | "NAVIGATE" | "MUTATE",
 "status": "SUCCESS" | "NOT_FOUND_ERROR" | "ACTION_NOT_ALLOWED_ERROR" | "PERMISSION_DENIED_ERROR" | "DATA_VALIDATION_ERROR" | "UNKNOWN_ERROR",
 "retrieved_data": [...] or null,
 "error_details": null or a short reason}
- task_type: RETRIEVE if the main goal is to find information, NAVIGATE if it is to end on a specific page,
  MUTATE if it is to change data.
- retrieved_data: for RETRIEVE with status SUCCESS, a list of the answer values (one item per value; numbers
  as numbers, not strings). For NAVIGATE and MUTATE, and for every status other than SUCCESS, null.
- If the task asks you to "return an object with keys ...", that object is one item of retrieved_data, for
  example {"task_type": "RETRIEVE", "status": "SUCCESS", "retrieved_data": [{"min": 1.5, "max": 20}],
  "error_details": null}. Always submit the full object above, never the task's object on its own.
- For NAVIGATE, finish with the requested page open in the current tab before you submit.
- status: SUCCESS if the goal was achieved. NOT_FOUND_ERROR if what the task asks about does not exist or
  nothing on the site matches it, after you have looked carefully (do not answer SUCCESS with an empty list).
  Use the other statuses only when they fit.
"""


def site_prompt(system: str) -> str:
    return system.replace("a local test shopping website", "an online shopping website, signed in as a customer")


def load_tasks(path: Path = DATASET, task_types: tuple[str, ...] = TASK_TYPES) -> list[dict]:
    tasks = json.loads(path.read_text(encoding="utf-8"))
    return [
        t for t in tasks
        if t["sites"] == ["shopping"] and t["eval"][0]["expected"]["task_type"].lower() in task_types
    ]


def task_type(task: dict) -> str:
    return task["eval"][0]["expected"]["task_type"].lower()


def render(url: str) -> str:
    return url.replace("__SHOPPING__", SHOP)


def instruction(task: dict) -> str:
    return f"Task: {task['intent']}\n\n{RESPONSE_FORMAT}"


def parse_response(answer: str | None) -> dict | None:
    """The agent's submitted JSON object, or None. Tolerates code fences and text around the object."""
    if not answer:
        return None
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", answer.strip())
    for candidate in (text, text[text.find("{"): text.rfind("}") + 1]):
        try:
            value = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(value, dict):
            return value
    return None


def paths(out: Path, task: dict, condition: str, model: str, rep: int) -> tuple[Path, Path]:
    stem = f"wav{task['task_id']}__{condition}__{model}__r{rep}"
    return out / "episodes" / f"{stem}.json", out / "har" / f"{stem}.har"


async def run_episode(browser: Browser, llm, task: dict, condition: str, model: str, rep: int, out: Path,
                      max_turns: int, max_obs_chars: int) -> dict:
    _, har = paths(out, task, condition, model, rep)
    har.parent.mkdir(parents=True, exist_ok=True)
    context = await browser.new_context(
        extra_http_headers=AUTO_LOGIN, record_har_path=str(har), record_har_content="omit",
    )
    tabs = TabManager(context, ALLOWED_HOSTS, max_obs_chars=max_obs_chars)
    system = {"sequential": SEQUENTIAL_SYSTEM, "multitab": MULTITAB_SYSTEM,
              "multitab_parallel": MULTITAB_PARALLEL_SYSTEM}[condition]
    agent = BrowserAgent(
        llm, model, tabs, render(task["start_urls"][0]), max_turns=max_turns,
        multitab=condition != "sequential", system=site_prompt(system), tag=f"{condition}:wav{task['task_id']}",
    )
    started = time.monotonic()
    try:
        outcome = await agent.run(instruction(task))
    finally:
        await context.close()  # Writes the HAR file.
    return {
        "task": {"id": f"wav{task['task_id']}", "task_id": task["task_id"], "template": f"wav_t{task['intent_template_id']}",
                 "kind": task_type(task), "n": 1, "intent": task["intent"],
                 "expected_status": task["eval"][0]["expected"]["status"]},
        "condition": condition, "model": model, "rep": rep, "max_obs_chars": max_obs_chars,
        "status": outcome.status, "error": outcome.error, "answer": outcome.answer,
        "response": parse_response(outcome.answer), "har": har.name,
        "wall_s": round(time.monotonic() - started, 2), "tabs_opened": len(tabs.tabs),
        "trace": outcome.trace.to_dict(), "messages": _api_messages(outcome.messages),
        "check": None,  # Filled in by `evaluate`.
    }


async def cmd_run(args: argparse.Namespace) -> None:
    tasks = load_tasks(Path(args.dataset), tuple(args.task_type))
    if args.task_id:
        tasks = [t for t in tasks if t["task_id"] in args.task_id]
    if args.limit:
        tasks = tasks[: args.limit]
    out = Path(args.out)
    provider = PROVIDERS["sail"]
    if not provider.api_key:
        raise SystemExit("SAIL_API_KEY is not set; put it in .env.")
    ledger = BudgetLedger(out / "ledger.jsonl", {"sail": args.budget, "fireworks": 0.0})
    llm = make_llm(provider, ledger, concurrency=args.llm_concurrency)
    jobs = [(t, c, r) for t in tasks for c in args.condition for r in range(args.reps)]
    print(f"{len(jobs)} episodes ({len(tasks)} tasks); spent so far ${ledger.spent.get('sail', 0):.4f} of ${args.budget:.2f}")
    semaphore = asyncio.Semaphore(args.concurrency)

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)

        async def job(task: dict, condition: str, rep: int) -> None:
            path, _ = paths(out, task, condition, args.model, rep)
            if path.exists() and json.loads(path.read_text(encoding="utf-8"))["status"] not in ("infra", "budget", "crashed"):
                return
            async with semaphore:
                try:
                    record = await run_episode(browser, llm, task, condition, args.model, rep, out,
                                               args.max_turns, args.max_obs_chars)
                except Exception as exc:  # Infra problems must not kill the batch.
                    record = {"task": {"id": f"wav{task['task_id']}", "task_id": task["task_id"]},
                              "condition": condition, "model": args.model, "rep": rep,
                              "status": "crashed", "error": f"{type(exc).__name__}: {exc}"[:800]}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
            trace = record.get("trace") or {}
            print(f"wav{task['task_id']} {condition} r{rep}: {record['status']} wall={record.get('wall_s')}s "
                  f"llm_calls={trace.get('llm_calls')} ${trace.get('cost', 0):.4f} | total ${ledger.spent.get('sail', 0):.4f}",
                  flush=True)

        await asyncio.gather(*(job(*j) for j in jobs))
        await browser.close()


def cmd_evaluate(args: argparse.Namespace) -> None:
    """Score every finished episode with the official evaluator (needs the webarena-verified package)."""
    from webarena_verified.api.webarena_verified import WebArenaVerified
    from webarena_verified.types.config import WebArenaVerifiedConfig

    wa = WebArenaVerified(config=WebArenaVerifiedConfig(
        test_data_file=Path(args.dataset).resolve(),
        environments={"__SHOPPING__": {"urls": [SHOP]}},
    ))
    out = Path(args.root)
    done = 0
    for path in sorted((out / "episodes").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["status"] == "crashed":
            continue
        response = record.get("response") or record.get("answer")
        result = wa.evaluate_task(
            task_id=record["task"]["task_id"],
            agent_response=json.dumps(response) if isinstance(response, dict) else response,
            network_trace=out / "har" / record["har"],
        )
        dumped = result.model_dump(mode="json")
        record["check"] = {
            "success": result.score == 1.0, "score": result.score, "eval_status": str(dumped["status"]),
            "error_msg": dumped.get("error_msg"), "submitted": record["status"] == "submitted",
            "evaluator": f"webarena-verified {WAV_VERSION}", "evaluators_results": dumped.get("evaluators_results"),
        }
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        done += 1
    print(f"Scored {done} episodes in {out}")


def cmd_summary(args: argparse.Namespace) -> None:
    rows: dict[tuple, list[dict]] = defaultdict(list)
    for root in args.roots:
        for path in Path(root).glob("episodes/*.json"):
            r = json.loads(path.read_text(encoding="utf-8"))
            if r["status"] == "crashed" or not r.get("check"):
                continue
            rows[(r["model"], r["condition"], "all")].append(r)
            rows[(r["model"], r["condition"], r["task"]["kind"])].append(r)
            if r["task"].get("expected_status") != "SUCCESS":
                rows[(r["model"], r["condition"], "unachievable")].append(r)
    print("| Model | Condition | Tasks | Episodes | Success | Wall s (median) | LLM calls | $/ep |")
    print("|---|---|---|---:|---:|---:|---:|---:|")
    for (model, condition, group), rs in sorted(rows.items()):
        ok = sum(r["check"]["success"] for r in rs)
        walls = sorted(r["wall_s"] for r in rs)
        print(f"| {model} | {condition} | {group} | {len(rs)} | {100 * ok / len(rs):.1f}% ({ok}/{len(rs)}) | "
              f"{walls[len(walls) // 2]:.0f} | {sum(r['trace']['llm_calls'] for r in rs) / len(rs):.1f} | "
              f"{sum(r['trace']['cost'] for r in rs) / len(rs):.4f} |")


def main() -> None:
    load_dotenv(".env")
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--dataset", default=str(DATASET))
    run.add_argument("--task-type", nargs="+", default=list(TASK_TYPES), choices=["retrieve", "navigate", "mutate"])
    run.add_argument("--task-id", nargs="+", type=int)
    run.add_argument("--condition", nargs="+", default=["sequential"], choices=CONDITIONS)
    run.add_argument("--model", default="deepseek-flash")
    run.add_argument("--reps", type=int, default=1)
    run.add_argument("--limit", type=int)
    run.add_argument("--max-turns", type=int, default=30, help="WebArena's usual step limit")
    run.add_argument("--max-obs-chars", type=int, default=30_000)
    run.add_argument("--concurrency", type=int, default=6)
    run.add_argument("--llm-concurrency", type=int, default=16)
    run.add_argument("--budget", type=float, default=5.0)
    run.add_argument("--out", default="results/anchor_wav_deepseek")
    evaluate = sub.add_parser("evaluate")
    evaluate.add_argument("root")
    evaluate.add_argument("--dataset", default=str(DATASET))
    summary = sub.add_parser("summary")
    summary.add_argument("roots", nargs="+")
    args = parser.parse_args()
    if args.command == "run":
        asyncio.run(cmd_run(args))
    elif args.command == "evaluate":
        cmd_evaluate(args)
    else:
        cmd_summary(args)


if __name__ == "__main__":
    main()
