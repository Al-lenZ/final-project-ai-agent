"""Export compact, committable result files from the (git-ignored) raw episode folders.

  python -m multitab.export --out reports \
      --clean results/pilot2 results/pilot3_search ... \
      --drop results/pilot2=cheapest_in_search ...

Writes:
  episodes_clean.csv   one row per finished clean episode (no messages or traces)
  usage_by_run.csv     calls, tokens, and USD per results folder and model (all folders)
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from multitab.analyze import load, peak_prompts

EPISODE_FIELDS = [
    "run", "model", "condition", "template", "kind", "n", "similarity", "task_id", "status",
    "success", "recall", "confident_incomplete", "wall_s", "llm_calls", "browser_actions",
    "input_tokens", "cached_tokens", "output_tokens", "cost_usd", "peak_prompt_tokens",
    "tabs_opened", "api_attempts", "failure_tags",
]


def export_episodes(roots: list[str], drop: set[tuple[str, str]], out: Path) -> int:
    rows = []
    for root in roots:
        records, _ = load([root], drop)
        peak_prompts([root], records)
        for r in records:
            t = r["trace"]
            rows.append({
                "run": Path(root).name, "model": r["model"], "condition": r["condition"],
                "template": r["task"]["template"], "kind": r["task"]["kind"], "n": r["task"]["n"],
                "similarity": r["task"]["similarity"], "task_id": r["task"]["id"], "status": r["status"],
                "success": int(r["_success"]), "recall": round(r["check"]["recall"], 4),
                "confident_incomplete": int(r["status"] == "submitted" and not r["_success"]),
                "wall_s": round(r["wall_s"], 1), "llm_calls": t["llm_calls"],
                "browser_actions": t.get("browser_actions", 0), "input_tokens": t.get("input_tokens", 0),
                "cached_tokens": t.get("cached_tokens", 0), "output_tokens": t.get("output_tokens", 0),
                "cost_usd": round(t["cost"], 5), "peak_prompt_tokens": r.get("_peak", 0),
                "tabs_opened": r.get("tabs_opened", 0), "api_attempts": r.get("api_attempts", 0),
                "failure_tags": ";".join(r["_tags"]),
            })
    with (out / "episodes_clean.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, EPISODE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def export_usage(results: Path, out: Path) -> None:
    rows = []
    for ledger in sorted(results.glob("*/ledger.jsonl")):
        agg: dict[str, list] = defaultdict(lambda: [0, 0, 0, 0, 0.0])
        for line in ledger.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            a = agg[row["model"]]
            a[0] += 1
            a[1] += row["input"]
            a[2] += row.get("cached", 0)
            a[3] += row["output"]
            a[4] += row["cost"]
        episodes = len(list((ledger.parent / "episodes").glob("*.json")))
        for model, (calls, inp, cached, output, cost) in agg.items():
            rows.append({"run": ledger.parent.name, "model": model, "episodes": episodes, "llm_calls": calls,
                         "input_tokens": inp, "cached_tokens": cached, "output_tokens": output,
                         "cost_usd": round(cost, 4)})
    with (out / "usage_by_run.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="reports")
    parser.add_argument("--results", default="results")
    parser.add_argument("--clean", nargs="+", required=True, help="result folders with clean episodes")
    parser.add_argument("--drop", nargs="*", default=[], help="root=template pairs to leave out")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    drop = {tuple(item.split("=", 1)) for item in args.drop}
    n = export_episodes(args.clean, drop, out)
    export_usage(Path(args.results), out)
    print(f"Wrote {n} clean episodes and usage_by_run.csv to {out}")


if __name__ == "__main__":
    main()
