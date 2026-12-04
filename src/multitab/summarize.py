"""Summarize episode records by template, N, and condition.

  python -m multitab.summarize results/pilot0 [--conditions multitab multitab_parallel]

Success is recomputed with the current rule (state correct and submitted), so records written
before that rule existed are scored the same way.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def load(root: Path) -> list[dict]:
    records = []
    for path in sorted((root / "episodes").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if "check" not in record:
            continue  # Crashed episodes have no check.
        check = record["check"]
        state = check.get("state_success", check["success"])
        record["_success"] = bool(state and record["status"] == "submitted")
        record["_state"] = bool(state)
        records.append(record)
    return records


def summarize(records: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        groups[(r["task"]["template"], r["task"]["n"], r["condition"])].append(r)
    rows = []
    for (template, n, condition), items in sorted(groups.items()):
        calls = sum(r["trace"]["llm_calls"] for r in items)
        actions = sum(r["trace"]["browser_actions"] for r in items)
        rows.append({
            "template": template, "n": n, "condition": condition, "episodes": len(items),
            "success": sum(r["_success"] for r in items) / len(items),
            "state_ok": sum(r["_state"] for r in items) / len(items),
            "recall": sum(r["check"]["recall"] for r in items) / len(items),
            "submitted": sum(r["status"] == "submitted" for r in items) / len(items),
            "wall_s": sum(r["wall_s"] for r in items) / len(items),
            "llm_calls": calls / len(items),
            "actions_per_call": actions / calls if calls else 0.0,
            "max_parallel": max(r["trace"]["max_parallel_actions"] for r in items),
            "cost": sum(r["trace"]["cost"] for r in items) / len(items),
            "duplicates": sum(r["check"].get("duplicate_units") or 0 for r in items),
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("--conditions", nargs="+")
    args = parser.parse_args()
    records = load(Path(args.root))
    if args.conditions:
        records = [r for r in records if r["condition"] in args.conditions]
    header = "| Template | N | Condition | Eps | Success | State OK | Recall | Submitted | Wall s | LLM calls | Actions/call | Max parallel | $/ep | Dup units |"
    print(header)
    print("|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in summarize(records):
        print(
            f"| {row['template']} | {row['n']} | {row['condition']} | {row['episodes']} | {row['success']:.0%} | "
            f"{row['state_ok']:.0%} | {row['recall']:.2f} | {row['submitted']:.0%} | {row['wall_s']:.0f} | "
            f"{row['llm_calls']:.1f} | {row['actions_per_call']:.2f} | {row['max_parallel']} | ${row['cost']:.4f} | "
            f"{row['duplicates']} |"
        )


if __name__ == "__main__":
    main()
