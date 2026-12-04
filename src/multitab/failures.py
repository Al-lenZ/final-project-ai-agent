"""Failure taxonomy for failed episodes (proposal item 7): automatic labels, a hand-labelling sheet,
an LLM labeller, and agreement (Cohen's kappa).

  R="results/main_v3_deepseek results/main_forum_deepseek"
  python -m multitab.failures auto $R                          # automatic labels for every failure, by condition
  python -m multitab.failures sample $R --out reports/failure_labels --n 100
  python -m multitab.failures llm reports/failure_labels --budget 3   # LLM labeller (DeepSeek via Sail)
  python -m multitab.failures agree reports/failure_labels     # kappa between annotators, LLM, and auto labels

Labels are defined in docs/failure_codebook.md. Each failed episode gets one primary label and any number of
secondary labels. The automatic labeller works item by item from the checker's per-item results and from the
pages each tab visited (URLs and titles in the tab lists the agent saw). It cannot see which element a click hit,
so it never assigns `wrong_tab_action`; hand and LLM labels can.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import html
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote_plus

from multitab.analyze import load
from multitab.oracle import merge_breakdown

TAB_LABELS = ("cross_item_confusion", "wrong_tab_action", "item_dropped", "merge_error", "duplicate_write")
GENERAL_LABELS = ("misread_value", "constraint_violation", "dependency_error", "navigation_failure",
                  "budget_exhausted", "other")
LABELS = TAB_LABELS + GENERAL_LABELS
# When several labels apply, the primary one is the first in this order: the earliest failure that explains the rest.
PRIORITY = ("budget_exhausted", "merge_error", "cross_item_confusion", "wrong_tab_action", "item_dropped",
            "dependency_error", "duplicate_write", "constraint_violation", "navigation_failure", "misread_value",
            "other")
CONDITIONS = ("sequential", "multitab", "multitab_parallel", "orchestrated")
TAB_LINE = re.compile(r"^(tab-\d+): (.*) \| (\S+)$", re.M)
SEARCH_TERM = re.compile(r'search (?:the site )?for (?:the search term )?"([^"]+)"', re.I)
DEPENDENT = ("search_chain", "price_to_forum")
SHEET_FIELDS = ["sample_id", "condition", "template", "n", "episode", "trajectory", "label_annotator_1",
                "secondary_annotator_1", "label_annotator_2", "secondary_annotator_2", "notes"]


# ---------------------------------------------------------------- what the agent saw

def all_messages(r: dict) -> list[dict]:
    msgs = list(r.get("messages") or [])
    for child in r.get("children") or []:
        msgs += child.get("messages") or []
    return msgs


def all_events(r: dict) -> list[dict]:
    events = list((r.get("trace") or {}).get("events") or [])
    for child in r.get("children") or []:
        events += ((child.get("trace") or {}).get("events")) or []
    return events


def visited_pages(r: dict) -> list[str]:
    """Lower-cased evidence that the agent worked on something: pages its tabs showed (tab lists, goto and go_back
    targets), text it typed, and what it wrote in its own messages. Sequential and sub-agent prompts carry no tab
    list and clicks do not report where they land, so the agent's own words fill that gap. In orchestrated
    episodes the planner's messages are left out, since its dispatches name every item whether or not a
    sub-agent then reached it."""
    pages = set()
    msgs = all_messages(r)
    if r.get("children"):
        msgs = [m for child in r["children"] for m in child.get("messages") or []]
    for m in msgs:
        if m.get("role") == "user":
            for _, title, url in TAB_LINE.findall(m.get("content") or ""):
                pages.add(f"{title} | {unquote_plus(url)}".lower())
        elif m.get("role") == "assistant":
            text = " ".join([m.get("content") or "", m.get("reasoning") or m.get("reasoning_content") or ""] +
                            [(c.get("function") or {}).get("arguments") or "" for c in m.get("tool_calls") or []])
            if text.strip():
                pages.add(text.lower())
    for e in all_events(r):
        if e.get("ok") is False or e.get("tool") in ("dispatch", "submit_answer"):
            continue
        args = e.get("args") or {}
        for value in (args.get("url"), args.get("text")):
            if value:
                pages.add(unquote_plus(value).lower())
        if e.get("tool") == "go_back" and "now at " in str(e.get("result")):
            pages.add(unquote_plus(str(e["result"]).split("now at ", 1)[1]).lower())
    return sorted(pages)


def item_probes(task: dict, i: int) -> list[str]:
    """Strings that show up in a URL or tab title once the agent has reached item i (0-based)."""
    products = task.get("products") or []
    p = products[i] if i < len(products) else {}
    probes = []
    for key in ("path", "query", "term"):
        if p.get(key):
            probes.append(str(p[key]))
    if p.get("forum"):
        probes.append(f"/f/{p['forum']}")
    if p.get("url"):
        probes.append(str(p["url"]).split("7770", 1)[-1])
    if p.get("name") and task["template"] not in ANSWER_IS_NAME:
        probes.append(" ".join(normalize(p["name"]).split()[:5]))  # Product and post pages carry the name as title.
    subtasks = task.get("subtasks") or []
    if i < len(subtasks):
        probes += SEARCH_TERM.findall(subtasks[i])
    return [normalize(x) for x in probes if normalize(x)]


# In these templates `name` is the answer the agent had to find, not the page it was sent to.
ANSWER_IS_NAME = ("cheapest_in_search", "cheapest_search_to_cart", "most_commented_in_forum", "highest_rated_in_search",
                  "search_chain")
NON_WORD = re.compile(r"[^0-9a-z/]+")


def normalize(text) -> str:
    """Lower case, HTML entities decoded, punctuation and emoji collapsed to single spaces."""
    return NON_WORD.sub(" ", html.unescape(str(text)).lower()).strip()


def reached(task: dict, i: int, pages: list[str]) -> bool | None:
    """True if some page matches item i; None if the item has nothing to match on."""
    probes = item_probes(task, i)
    if not probes:
        return None
    pages = [normalize(page) for page in pages]
    return any(probe in page for probe in probes for page in pages)


# ---------------------------------------------------------------- automatic labels

def _close(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) < 0.005
    except (TypeError, ValueError):
        return False


def _distinctive(x) -> bool:
    """Prices with cents or large numbers rarely match another item by chance; small counts often do."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return False
    return not x.is_integer() or x >= 100


def auto_labels(r: dict) -> dict:
    """Primary label, secondary labels, and per-item reasons for one failed episode."""
    c, task = r["check"], r["task"]
    labels: set[str] = set()
    items: list[dict] = []
    if r["status"] != "submitted":
        labels.add("budget_exhausted")
    merge = merge_breakdown(r)
    if merge and merge["stage"] == "merge":
        labels.add("merge_error")
    if c.get("duplicate_units"):
        labels.add("duplicate_write")
    if c.get("ignored_keyword") or c.get("took_trap") or c.get("wrong_options") or c.get("wrong_text"):
        labels.add("constraint_violation")
    pages = visited_pages(r)
    per_item = c.get("per_item") or []
    expected = [row.get("expected") for row in per_item]
    first_wrong = None
    for idx, row in enumerate(per_item):
        if row.get("correct"):
            continue
        first_wrong = idx if first_wrong is None else first_wrong
        got = row.get("got", "n/a")
        was_reached = reached(task, idx, pages)
        others = [e for j, e in enumerate(expected) if j != idx and e is not None]
        if task["kind"] == "read" and _distinctive(got) and any(_close(got, e) for e in others) \
                and not _close(got, row.get("expected")):
            reason = "cross_item_confusion"  # Reported another item's value for this one.
        elif task["template"] in DEPENDENT and idx > 0 and first_wrong < idx:
            reason = "dependency_error"  # A later step of a chain fails after an earlier one did.
        elif task["kind"] == "read" and got is None:
            reason = "item_dropped"  # Left out of the answer.
        elif task["kind"] != "read" and was_reached is False:
            reason = "item_dropped" if task["n"] > 1 else "navigation_failure"  # Never worked on this item.
        elif task["template"] == "price_to_forum" and was_reached:
            reason = "dependency_error"  # Found the product and the post, but the comment did not carry the price.
        elif row.get("ignored_keyword") or row.get("options_ok") is False:
            reason = "constraint_violation"  # The checker flagged a rule the agent broke (keyword, option).
        elif task["kind"] == "read" or c.get("extra_items"):
            reason = "misread_value"  # Read the wrong value, or put the wrong product in the cart.
        else:
            reason = "navigation_failure"  # Reached the item but the write did not land.
        items.append({"item": row.get("item", idx + 1), "reason": reason, "reached": was_reached})
        labels.add(reason)
    if c.get("extra_items") and not c.get("took_trap") and not c.get("duplicate_units"):
        labels.add("constraint_violation")
    if not labels:
        labels.add("other")
    # Episode-level failures come first; otherwise the reason shared by most failed items, ties broken by PRIORITY.
    episode_level = [x for x in ("budget_exhausted", "merge_error", "duplicate_write") if x in labels]
    if episode_level:
        primary = episode_level[0]
    elif items:
        votes = Counter(it["reason"] for it in items)
        primary = max(votes, key=lambda x: (votes[x], -PRIORITY.index(x)))
    else:
        primary = next(label for label in PRIORITY if label in labels)
    return {"primary": primary, "secondary": sorted(labels - {primary}), "items": items,
            "ui_errors": sum(1 for e in all_events(r) if e.get("ok") is False)}


def failed(records: list[dict]) -> list[dict]:
    return [r for r in records if not r["_success"]]


def episode_key(r: dict) -> str:
    return f'{r["task"]["id"]}__{r["condition"]}__{r["model"]}__r{r["rep"]}'


# ---------------------------------------------------------------- trajectory rendering for annotators

def _short(text: str | None, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + f" ...[{len(text) - limit} more chars]"


def _render_messages(msgs: list[dict], lines: list[str]) -> None:
    turn = 0
    for m in msgs:
        role = m.get("role")
        if role == "assistant":
            turn += 1
            lines.append(f"\n**Turn {turn}**")
            reasoning = m.get("reasoning") or m.get("reasoning_content")
            if reasoning:
                lines.append(f"- thinking: {_short(reasoning, 600)}")
            if m.get("content"):
                lines.append(f"- says: {_short(m['content'], 600)}")
            for call in m.get("tool_calls") or []:
                fn = call.get("function") or {}
                lines.append(f"- call `{fn.get('name')}` {_short(fn.get('arguments'), 400)}")
        elif role == "tool":
            lines.append(f"  - result: {_short(m.get('content'), 300)}")
        elif role == "user" and turn > 0:
            tabs = TAB_LINE.findall(m.get("content") or "")
            if tabs:
                lines.append("  - tabs: " + "; ".join(f"{t} = {_short(title, 60)} <{url}>" for t, title, url in tabs))


def render_trajectory(r: dict) -> str:
    c, task = r["check"], r["task"]
    lines = [f"# {episode_key(r)}", "",
             f"Condition `{r['condition']}`, template `{task['template']}` ({task['kind']}), N = {task['n']}, "
             f"status `{r['status']}`, {len(all_events(r))} browser events.", "",
             "## Task", "", task.get("instruction", "").strip(), "",
             "## Outcome (from the checker)", "",
             f"Final answer: `{_short(str(r.get('answer')), 800)}`", ""]
    for row in c.get("per_item") or []:
        fields = ", ".join(f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in row.items() if k != "item")
        lines.append(f"- item {row.get('item')}: {fields}")
    flags = {k: v for k, v in c.items() if k in ("extra_items", "duplicate_units", "wrong_options", "took_trap",
                                                 "wrong_text", "ignored_keyword", "answered_all") and v}
    if flags:
        lines.append(f"- other checks: {json.dumps(flags, ensure_ascii=False)}")
    lines += ["", "## Trajectory", ""]
    planner = r.get("messages") or []
    _render_messages(planner, lines)
    for child in r.get("children") or []:
        lines += ["", f"### Sub-agent {child.get('agent')} (status `{child.get('status')}`)", "",
                  f"Subtask: {_short(child.get('subtask'), 800)}", "",
                  f"Report: {_short(str(child.get('answer')), 800)}"]
        _render_messages(child.get("messages") or [], lines)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- commands

def cmd_auto(args: argparse.Namespace) -> None:
    records, _ = load(args.roots)
    fails = failed(records)
    table: dict[str, Counter] = defaultdict(Counter)
    totals = Counter(r["condition"] for r in records)
    for r in fails:
        lab = auto_labels(r)
        table[r["condition"]][lab["primary"]] += 1
    conds = [c for c in CONDITIONS if c in totals] + sorted(set(totals) - set(CONDITIONS))
    print(f"Failed episodes: {len(fails)} of {len(records)}\n")
    print("| Primary label | " + " | ".join(conds) + " |")
    print("|---|" + "---:|" * len(conds))
    for label in LABELS:
        if any(table[c][label] for c in conds):
            kind = "tab" if label in TAB_LABELS else "general"
            print(f"| {label} ({kind}) | " + " | ".join(str(table[c][label]) for c in conds) + " |")
    print("| **failures / episodes** | " + " | ".join(f"{sum(table[c].values())} / {totals[c]}" for c in conds) + " |")
    print("| tab-specific share | " + " | ".join(
        f"{100 * sum(table[c][x] for x in TAB_LABELS) / max(1, sum(table[c].values())):.0f}%" for c in conds) + " |")


def cmd_sample(args: argparse.Namespace) -> None:
    records, _ = load(args.roots)
    fails = [r for r in failed(records) if r["condition"] in CONDITIONS]
    by_cond: dict[str, list[dict]] = defaultdict(list)
    for r in sorted(fails, key=episode_key):
        by_cond[r["condition"]].append(r)
    rng = random.Random(args.seed)
    # Equal shares per condition; a condition with fewer failures gives its leftover to the others.
    quota = {c: 0 for c in by_cond}
    left = args.n
    while left > 0 and any(quota[c] < len(by_cond[c]) for c in by_cond):
        for c in sorted(by_cond, key=lambda c: len(by_cond[c])):
            if left and quota[c] < len(by_cond[c]):
                quota[c] += 1
                left -= 1
    chosen = []
    for c, rs in by_cond.items():
        chosen += rng.sample(rs, quota[c])
    rng.shuffle(chosen)  # Annotators should not see the episodes grouped by condition.
    out = Path(args.out)
    (out / "trajectories").mkdir(parents=True, exist_ok=True)
    sheet, auto = [], []
    for i, r in enumerate(chosen, 1):
        sid = f"F{i:03d}"
        (out / "trajectories" / f"{sid}.md").write_text(render_trajectory(r), encoding="utf-8", newline="\n")
        sheet.append({"sample_id": sid, "condition": r["condition"], "template": r["task"]["template"],
                      "n": r["task"]["n"], "episode": episode_key(r), "trajectory": f"trajectories/{sid}.md"})
        lab = auto_labels(r)
        auto.append({"sample_id": sid, "episode": episode_key(r), "primary": lab["primary"],
                     "secondary": ";".join(lab["secondary"]), "items": json.dumps(lab["items"])})
    for name, rows, fields in (("sheet.csv", sheet, SHEET_FIELDS),
                               ("auto_labels.csv", auto, list(auto[0]))):
        path = out / name
        if name == "sheet.csv" and path.exists() and not args.force:
            raise SystemExit(f"{path} exists (it may hold hand labels); pass --force to overwrite.")
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(f"Wrote {len(chosen)} episodes to {out} ({dict(Counter(r['condition'] for r in chosen))})")


LLM_PROMPT = """\
You label why a web agent failed a task. Read the codebook, then the episode, and pick the ONE primary label that
names the earliest failure that explains the outcome, plus any secondary labels that also clearly apply.

{codebook}

Answer with only a JSON object: {{"primary": "<label>", "secondary": ["<label>", ...], "evidence": "<one sentence
citing the turn or item>"}}. Labels must be from: {labels}.

Episode:

{trajectory}
"""


def cmd_llm(args: argparse.Namespace) -> None:
    from dotenv import load_dotenv

    from sameweights.llm import BudgetLedger, make_llm
    from sameweights.providers import PROVIDERS

    load_dotenv()
    out = Path(args.root)
    codebook = Path(args.codebook).read_text(encoding="utf-8")
    sheet = list(csv.DictReader((out / "sheet.csv").open(encoding="utf-8")))
    result_path = out / "llm_labels.csv"
    # Rows without evidence had no parsable reply (e.g. reasoning used up the output budget); label them again.
    done = {row["sample_id"]: row for row in csv.DictReader(result_path.open(encoding="utf-8"))
            if row["evidence"].strip()} if result_path.exists() else {}
    provider = PROVIDERS["sail"]
    if not provider.api_key:
        raise SystemExit("SAIL_API_KEY is not set; put it in .env.")
    llm = make_llm(provider, BudgetLedger(out / "ledger.jsonl", {"sail": args.budget, "fireworks": 0.0}),
                   concurrency=args.concurrency)

    async def one(row: dict) -> dict:
        trajectory = (out / row["trajectory"]).read_text(encoding="utf-8")
        if len(trajectory) > args.max_chars:  # Keep the outcome and the end of the trajectory, where failures show.
            head = trajectory[: args.max_chars // 3]
            trajectory = head + "\n\n...[middle of trajectory omitted]...\n\n" + trajectory[-2 * args.max_chars // 3:]
        prompt = LLM_PROMPT.format(codebook=codebook, labels=", ".join(LABELS), trajectory=trajectory)
        reply = await llm.chat(args.model, [{"role": "user", "content": prompt}], max_tokens=args.max_tokens,
                               tag="failure-label")
        parsed = parse_label(reply.content)
        return {"sample_id": row["sample_id"], "primary": parsed["primary"],
                "secondary": ";".join(parsed["secondary"]), "evidence": parsed["evidence"]}

    async def run() -> list[dict]:
        todo = [row for row in sheet if row["sample_id"] not in done]
        return await asyncio.gather(*(one(row) for row in todo))

    rows = list(done.values()) + asyncio.run(run())
    rows.sort(key=lambda row: row["sample_id"])
    with result_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, ["sample_id", "primary", "secondary", "evidence"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"LLM-labelled {len(rows)} episodes -> {result_path}; spent ${llm.ledger.spent.get('sail', 0):.4f}")


def parse_label(text: str | None) -> dict:
    """Pull the label JSON out of a reply; unknown labels become 'other'."""
    match = re.search(r"\{.*\}", text or "", re.S)
    try:
        obj = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        obj = {}
    primary = obj.get("primary") if obj.get("primary") in LABELS else "other"
    secondary = [x for x in obj.get("secondary") or [] if x in LABELS and x != primary]
    return {"primary": primary, "secondary": secondary, "evidence": str(obj.get("evidence", ""))[:300]}


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    if not a or len(a) != len(b):
        return None
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def coarse(label: str) -> str:
    return "tab" if label in TAB_LABELS else "general"


def cmd_agree(args: argparse.Namespace) -> None:
    out = Path(args.root)
    sources: dict[str, dict[str, str]] = {}
    sheet = list(csv.DictReader((out / "sheet.csv").open(encoding="utf-8")))
    for col in ("annotator_1", "annotator_2"):
        labels = {r["sample_id"]: r[f"label_{col}"].strip() for r in sheet if r[f"label_{col}"].strip()}
        bad = {sid: x for sid, x in labels.items() if x not in LABELS}
        if bad:
            raise SystemExit(f"{col}: labels not in the codebook: {bad}")
        if labels:
            sources[col] = labels
    for name, file in (("llm", "llm_labels.csv"), ("auto", "auto_labels.csv")):
        if (out / file).exists():
            sources[name] = {r["sample_id"]: r["primary"] for r in csv.DictReader((out / file).open(encoding="utf-8"))}
    names = list(sources)
    print("| Pair | Episodes | Agreement | kappa (11 labels) | kappa (tab vs general) |")
    print("|---|---:|---:|---:|---:|")
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            ids = sorted(set(sources[x]) & set(sources[y]))
            a, b = [sources[x][s] for s in ids], [sources[y][s] for s in ids]
            if not ids:
                continue
            fine, crude = cohen_kappa(a, b), cohen_kappa([coarse(v) for v in a], [coarse(v) for v in b])
            agree = sum(p == q for p, q in zip(a, b)) / len(ids)
            print(f"| {x} vs {y} | {len(ids)} | {100 * agree:.0f}% | {fine:.2f} | {crude:.2f} |")
    print()
    cond = {r["sample_id"]: r["condition"] for r in sheet}
    for name in names:
        table: dict[str, Counter] = defaultdict(Counter)
        for sid, label in sources[name].items():
            table[cond[sid]][label] += 1
        conds = [c for c in CONDITIONS if c in table]
        print(f"**{name}** primary labels by condition\n")
        print("| Label | " + " | ".join(conds) + " |")
        print("|---|" + "---:|" * len(conds))
        for label in LABELS:
            if any(table[c][label] for c in conds):
                print(f"| {label} | " + " | ".join(str(table[c][label]) for c in conds) + " |")
        print()


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("auto")
    p.add_argument("roots", nargs="+")
    p = sub.add_parser("sample")
    p.add_argument("roots", nargs="+")
    p.add_argument("--out", default="reports/failure_labels")
    p.add_argument("--n", type=int, default=100)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("llm")
    p.add_argument("root")
    p.add_argument("--codebook", default="docs/failure_codebook.md")
    p.add_argument("--model", default="deepseek-flash")
    p.add_argument("--budget", type=float, default=3.0)
    p.add_argument("--concurrency", type=int, default=6)
    p.add_argument("--max-chars", type=int, default=120_000)
    p.add_argument("--max-tokens", type=int, default=16_384, help="output budget; reasoning counts against it")
    p = sub.add_parser("agree")
    p.add_argument("root")
    args = parser.parse_args()
    {"auto": cmd_auto, "sample": cmd_sample, "llm": cmd_llm, "agree": cmd_agree}[args.cmd](args)


if __name__ == "__main__":
    main()
