"""Cross-model pilot analysis: success, efficiency, and failure types by condition.

  python -m multitab.analyze results/pilot2 results/pilot2_kimi results/pilot2_glm

Only finished episodes are counted (infra, budget, and crashed are excluded and reported).
Success requires the state check to pass and the agent to have submitted.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

CONDITIONS = [
    "sequential", "multitab", "multitab_parallel", "orchestrated", "orchestrated_oracle", "orchestrated_isolated",
    "multitab_ledger", "multitab_ledger_nobind", "multitab_ledger_nogate", "multitab_ledger_noguard",
    "orchestrated_ledger", "orchestrated_ledger_nogate", "orchestrated_ledger_noguard",
    "sequential_batch", "multitab_parallel_ledger", "multitab_parallel_ledger_nobind",
    "multitab_parallel_ledger_nogate", "multitab_parallel_ledger_noguard",
    "mechanism_retain_serial", "mechanism_retain_parallel",
    "mechanism_current_serial", "mechanism_current_parallel",
]
EXCLUDED = {"infra", "budget", "crashed"}


def load(roots: list[str], drop: set[tuple[str, str]] = frozenset()) -> tuple[list[dict], Counter]:
    """`drop` holds (root, template) pairs to leave out, e.g. results superseded by a rerun."""
    records, excluded = [], Counter()
    for root in roots:
        for path in sorted(Path(root, "episodes").glob("*.json")):
            r = json.loads(path.read_text(encoding="utf-8"))
            if (root, r["task"]["template"]) in drop:
                continue
            if r["status"] in EXCLUDED or "check" not in r:
                excluded[(r["model"], r["status"])] += 1
                continue
            c = r["check"]
            state = c.get("state_success", c["success"])
            r["_success"] = bool(state and r["status"] == "submitted")
            r["_tags"] = failure_tags(r)
            records.append(r)
    return records, excluded


def failure_tags(r: dict) -> list[str]:
    """Coarse automatic failure labels; hand labelling refines these later."""
    if r["_success"] if "_success" in r else False:
        return []
    c, tags = r["check"], []
    if r["status"] != "submitted":
        tags.append("not_submitted")
    elif r["task"]["kind"] == "read" and not c.get("parse_ok", True):
        tags.append("bad_answer_format")
    if c.get("ignored_keyword"):
        tags.append("ignored_keyword")
    if c.get("took_trap"):
        tags.append("took_trap")
    if c.get("wrong_options"):
        tags.append("wrong_options")
    if c.get("duplicate_units"):
        tags.append("duplicate_write")
    if c.get("extra_items") and not c.get("took_trap"):
        tags.append("extra_items")
    if r["task"]["kind"] != "read" and c["recall"] < 1 and not c.get("wrong_options"):
        tags.append("missing_write")
    if r["task"]["kind"] == "read" and c.get("parse_ok", True) and c["recall"] < 1:
        tags.append("wrong_value")
    return tags or ["other"]


def pct(xs: list[bool]) -> str:
    return f"{100 * sum(xs) / len(xs):.0f}% ({sum(xs)}/{len(xs)})" if xs else "-"


def table(records: list[dict], key, title: str) -> None:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        groups[key(r)].append(r)
    print(f"\n### {title}\n")
    print("| Group | Condition | Success | Recall | Wall s | LLM calls | $/ep | Peak prompt tok |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for group in sorted({k[0] for k in groups}, key=str):
        for condition in CONDITIONS:
            items = groups.get((group, condition))
            if not items:
                continue
            n = len(items)
            print(
                f"| {group} | {condition} | {pct([r['_success'] for r in items])} | "
                f"{sum(r['check']['recall'] for r in items) / n:.2f} | {sum(r['wall_s'] for r in items) / n:.0f} | "
                f"{sum(r['trace']['llm_calls'] for r in items) / n:.1f} | {sum(r['trace']['cost'] for r in items) / n:.3f} | "
                f"{max(r.get('_peak', 0) for r in items)} |"
            )


def peak_prompts(roots: list[str], records: list[dict]) -> None:
    """Largest single prompt per episode (from the call ledger), for context-pressure analysis."""
    peak: dict[tuple, int] = defaultdict(int)
    for root in roots:
        ledger = Path(root, "ledger.jsonl")
        if not ledger.exists():
            continue
        for line in ledger.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            parts = row["tag"].split(":")
            if len(parts) >= 2:
                peak[(row["model"], parts[0], parts[1])] = max(peak[(row["model"], parts[0], parts[1])], row["input"])
    for r in records:
        r["_peak"] = peak.get((r["model"], r["condition"], r["task"]["id"]), 0)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("roots", nargs="+")
    parser.add_argument("--drop", nargs="*", default=[], help="root=template pairs to leave out")
    args = parser.parse_args()
    drop = {tuple(item.split("=", 1)) for item in args.drop}
    records, excluded = load(args.roots, drop)
    peak_prompts(args.roots, records)
    print(f"Finished episodes: {len(records)}; excluded: {dict(excluded)}")

    table(records, lambda r: (r["model"], r["condition"]), "By model and condition")
    table(records, lambda r: (f"{r['model']} | {r['task']['template']}", r["condition"]), "By model, template, condition")
    table(records, lambda r: (f"{r['model']} | N={r['task']['n']}", r["condition"]), "By model, N, condition")
    table(records, lambda r: (f"{r['model']} | {r['task']['similarity']}", r["condition"]), "By model, similarity, condition")

    print("\n### Failure tags by model and condition (an episode can carry several)\n")
    tags: dict[tuple, Counter] = defaultdict(Counter)
    for r in records:
        tags[(r["model"], r["condition"])].update(r["_tags"])
    for (model, condition), counter in sorted(tags.items()):
        if counter:
            print(f"- {model} / {condition}: " + ", ".join(f"{k} {v}" for k, v in counter.most_common()))

    print("\n### Confident-incomplete (submitted but wrong) by model and condition\n")
    for model in sorted({r["model"] for r in records}):
        cells = []
        for condition in CONDITIONS:
            items = [r for r in records if r["model"] == model and r["condition"] == condition]
            if items:
                cells.append(f"{condition} {pct([r['status'] == 'submitted' and not r['_success'] for r in items])}")
        print(f"- {model}: " + "; ".join(cells))


if __name__ == "__main__":
    main()
