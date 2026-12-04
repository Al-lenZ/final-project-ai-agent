"""Time per episode, with and without waiting on other episodes (item 9, H1).

  python -m multitab.timing results/timing_deepseek
  python -m multitab.timing results/main_v3_deepseek results/main_forum_deepseek

Three measures per episode:
- wall: measured end to end. Confounded when several episodes share the LLM semaphore and Sail.
- critical: LLM latency plus browser time along the critical path (episodes from 2026-11-09 on).
  Single agent: every turn is serial. Orchestrator: planner calls plus the slowest sub-agent per dispatch.
- critical_llm: the same path counting LLM latency only.

Older episodes have no critical-path fields. For them, single-agent conditions fall back to `llm_seconds` for
critical_llm (their calls are serial); orchestrated conditions have no value.
"""

from __future__ import annotations

import argparse
import math
import random
from collections import defaultdict
from statistics import median

from multitab.analyze import CONDITIONS, load
from multitab.stats import paired_diff


def critical_llm(r: dict) -> float | None:
    t = r["trace"]
    if "critical_llm_s" in t:
        return t["critical_llm_s"]
    return None if r["condition"].startswith("orchestrated") else t["llm_seconds"]


def critical(r: dict) -> float | None:
    return r["trace"].get("critical_s")


METRICS = {"wall": lambda r: r["wall_s"], "critical": critical, "critical_llm": critical_llm}


def summary(records: list[dict], key) -> None:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        groups[key(r)].append(r)
    print("| Group | Condition | Episodes | Success | Wall s (median) | Critical s (median) | LLM-only critical s (median) |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for group in sorted({k[0] for k in groups}, key=str):
        for condition in CONDITIONS:
            items = groups.get((group, condition))
            if not items:
                continue
            cells = []
            for name in ("wall", "critical", "critical_llm"):
                values = [v for v in map(METRICS[name], items) if v is not None]
                cells.append(f"{median(values):.0f}" if values else "-")
            success = sum(r["_success"] for r in items)
            print(f"| {group} | {condition} | {len(items)} | {100 * success / len(items):.0f}% | " + " | ".join(cells) + " |")


def speedup(records: list[dict], metric: str, baseline: str = "sequential", boot: int = 2000, seed: int = 0) -> None:
    """Time ratio vs the baseline, paired by instance: mean of per-instance log time, shown as a factor."""
    values: dict[tuple, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in records:
        v = METRICS[metric](r)
        if v is not None and v > 0:
            values[(r["model"], r["task"]["id"])][r["condition"]].append(math.log(v))
    rng = random.Random(seed)
    print(f"\n### Time relative to {baseline} ({metric}), paired by instance; < 1 is faster\n")
    print("| Model | Condition | Instances | Ratio (geometric mean) | 95% CI |")
    print("|---|---|---:|---:|---|")
    for model in sorted({k[0] for k in values}):
        scores = {instance: {c: sum(v) / len(v) for c, v in by_condition.items()}
                  for (m, instance), by_condition in values.items() if m == model}
        for condition in CONDITIONS:
            if condition == baseline:
                continue
            result = paired_diff(scores, condition, baseline, boot, rng)
            if result is None:
                continue
            mean, low, high, count = result
            print(f"| {model} | {condition} | {count} | {math.exp(mean):.2f}x | "
                  f"[{math.exp(low):.2f}x, {math.exp(high):.2f}x] |")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("roots", nargs="+")
    parser.add_argument("--baseline", default="sequential")
    args = parser.parse_args()
    records, excluded = load(args.roots)
    print(f"Finished episodes: {len(records)}; excluded: {dict(excluded)}\n")
    print("### By model and condition\n")
    summary(records, lambda r: (r["model"], r["condition"]))
    print("\n### By model, N, condition\n")
    summary(records, lambda r: (f"{r['model']} | N={r['task']['n']}", r["condition"]))
    for metric in ("wall", "critical", "critical_llm"):
        speedup(records, metric, args.baseline)


if __name__ == "__main__":
    main()
