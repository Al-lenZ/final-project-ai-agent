"""Where does the orchestrator lose? Decomposition vs execution vs merge (item 10).

  python -m multitab.oracle results/main_v3_deepseek results/main_forum_deepseek results/oracle_deepseek

Two comparisons:

1. Oracle split. `orchestrated_oracle` dispatches the task's own subtasks (the correct split) and the planner only
   merges. Success of `orchestrated` vs `orchestrated_oracle` on the same instances measures what the planner's own
   split costs.

2. Oracle merge (offline, read tasks only). For each orchestrated episode, check whether each item's correct value
   appears in some sub-agent's report. If every value is there, a perfect merge would have succeeded, so a failure
   is a merge error; otherwise the sub-agents never found the value (an execution or split error). "Oracle merge
   success" is the share of episodes where every value appears in the reports.

A value "appears" when a number in a report equals it within 0.005. Reports with many numbers can match by chance,
so oracle-merge success is an upper bound.
"""

from __future__ import annotations

import argparse
import re
from collections import defaultdict

from multitab.analyze import load, pct

NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
ORCHESTRATED = ("orchestrated", "orchestrated_oracle", "orchestrated_ledger")


def numbers(text: str | None) -> list[float]:
    out = []
    for match in NUMBER.findall(text or ""):
        try:
            out.append(float(match.replace(",", "")))
        except ValueError:
            continue
    return out


def merge_breakdown(r: dict) -> dict | None:
    """Per-episode: which expected values the sub-agents reported, and the failure stage. Read tasks only."""
    if r["task"]["kind"] != "read" or not r["condition"].startswith("orchestrated"):
        return None
    reported = [x for child in r.get("children") or [] for x in numbers(child.get("answer"))]
    expected = [row["expected"] for row in r["check"].get("per_item", [])]
    found = [any(abs(x - e) < 0.005 for x in reported) for e in expected]
    all_found = bool(expected) and all(found)
    if r["_success"]:
        stage = "success"
    elif all_found:
        stage = "merge"  # Sub-agents had every value; the planner's final answer did not.
    elif r["status"] != "submitted":
        stage = "not_submitted"
    else:
        stage = "execution"  # At least one value never appeared in any report.
    return {"all_found": all_found, "found": sum(found), "items": len(expected), "stage": stage}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("roots", nargs="+")
    args = parser.parse_args()
    records, excluded = load(args.roots)
    records = [r for r in records if r["condition"] in ORCHESTRATED]
    print(f"Orchestrated episodes: {len(records)}; excluded: {dict(excluded)}")

    # 1. Oracle split vs the planner's own split, on instances that have both.
    oracle_ids = {(r["model"], r["task"]["id"]) for r in records if r["condition"] == "orchestrated_oracle"}
    if oracle_ids:
        print("\n### Planner split vs oracle split (same instances)\n")
        print("| Group | orchestrated | orchestrated_oracle | LLM calls (own / oracle) | $/ep (own / oracle) |")
        print("|---|---:|---:|---:|---:|")
        groups: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
        for r in records:
            if (r["model"], r["task"]["id"]) in oracle_ids:
                for g in (f"{r['model']} | all", f"{r['model']} | {r['task']['kind']}",
                          f"{r['model']} | {r['task']['template']}", f"{r['model']} | N={r['task']['n']}"):
                    groups[g][r["condition"]].append(r)
        for g in sorted(groups):
            own, oracle = groups[g].get("orchestrated", []), groups[g].get("orchestrated_oracle", [])
            if not own or not oracle:
                continue
            calls = [sum(r["trace"]["llm_calls"] for r in xs) / len(xs) for xs in (own, oracle)]
            cost = [sum(r["trace"]["cost"] for r in xs) / len(xs) for xs in (own, oracle)]
            print(f"| {g} | {pct([r['_success'] for r in own])} | {pct([r['_success'] for r in oracle])} | "
                  f"{calls[0]:.1f} / {calls[1]:.1f} | {cost[0]:.3f} / {cost[1]:.3f} |")

    # 2. Oracle merge on read tasks.
    print("\n### Read tasks: actual success, oracle-merge success, and failure stage\n")
    print("| Group | Condition | Episodes | Success | Oracle-merge success | Merge errors | Execution errors | Not submitted |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    rows: dict[tuple, list[tuple[dict, dict]]] = defaultdict(list)
    for r in records:
        b = merge_breakdown(r)
        if b is None:
            continue
        for g in (r["model"], f"{r['model']} | {r['task']['template']}"):
            rows[(g, r["condition"])].append((r, b))
    for (g, condition) in sorted(rows, key=lambda k: (k[0], ORCHESTRATED.index(k[1]))):
        items = rows[(g, condition)]
        stages = [b["stage"] for _, b in items]
        print(f"| {g} | {condition} | {len(items)} | {pct([r['_success'] for r, _ in items])} | "
              f"{pct([b['all_found'] for _, b in items])} | {stages.count('merge')} | "
              f"{stages.count('execution')} | {stages.count('not_submitted')} |")


if __name__ == "__main__":
    main()
