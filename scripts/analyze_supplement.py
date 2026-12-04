"""Audit the complete frozen v3 grid and produce matched, descriptive analyses.

Run only after downloading the cloud results. This script never calls a model or
changes an episode. Confidence intervals resample task instances (3 reps averaged).
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from multitab.analyze import load
from multitab.agent import BROWSER_ACTIONS
from multitab.stats import instance_scores, paired_diff
from multitab.supplement import BASE, CONDITIONS, PHASES, SEED

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "reports/supplement_v3"


def audit(phase: str) -> list[dict]:
    task_file, conditions, reps, _, _ = PHASES[phase]
    tasks = [json.loads(line) for line in task_file.read_text().splitlines() if line]
    expected = {(t["id"], c, r) for t in tasks for c in conditions for r in range(reps)}
    records, excluded = load([str(BASE / phase)])
    actual = Counter((r["task"]["id"], r["condition"], r["rep"]) for r in records)
    if excluded or set(actual) != expected or any(v != 1 for v in actual.values()):
        raise SystemExit(f"{phase}: incomplete/duplicate grid: {len(records)}/{len(expected)}, "
                         f"missing={len(expected-set(actual))}, extra={len(set(actual)-expected)}, "
                         f"excluded={dict(excluded)}")
    frozen = {t["id"]: t for t in tasks}
    for r in records:
        if r["task"] != frozen[r["task"]["id"]]:
            raise SystemExit(f"{phase}: changed task {r['task']['id']}")
        cap = 8 * r["task"]["n"] + 4
        if r["max_browser_actions"] != cap or r["trace"]["browser_actions"] > cap:
            raise SystemExit(f"{phase}: action budget mismatch")
        if r["max_obs_chars"] != 30000:
            raise SystemExit(f"{phase}: observation cap mismatch")
    return records


def contrast(records: list[dict], a: str, b: str) -> dict:
    d, lo, hi, n = paired_diff(instance_scores(records), a, b, 2000, random.Random(SEED))
    return {"a": a, "b": b, "difference_pp": 100*d,
            "ci95_pp": [100*lo, 100*hi], "instances": n}


def table(records: list[dict], conditions: list[str]) -> list[str]:
    lines = ["| Condition | Correct / episodes | Success | Calls / ep | USD / ep |",
             "|---|---:|---:|---:|---:|"]
    for c in conditions:
        items = [r for r in records if r["condition"] == c]
        if items:
            lines.append(f"| {c} | {sum(r['_success'] for r in items)}/{len(items)} | "
                         f"{mean(r['_success'] for r in items):.1%} | "
                         f"{mean(r['trace']['llm_calls'] for r in items):.1f} | "
                         f"{mean(r['trace']['cost'] for r in items):.5f} |")
    return lines


def main() -> None:
    if Path.cwd().resolve() != ROOT:
        raise SystemExit("Run from the repository root")
    all_records = {p: audit(p) for p in PHASES}
    lines = ["# Supplemental experiment audit and matched analyses", "",
             "Complete v3 grids only. Valid incorrect submissions and turn-limit failures are retained. "
             "All partial v2 data are a separate systems pilot. No outcome-based reruns or exclusions.", "",
             "95% bootstrap intervals resample task instances after averaging the three repetitions; "
             "2,000 draws, seed 20261110. Intervals are pointwise, without multiplicity correction. "
             "Template and N breakdowns are descriptive.", ""]
    summary = {"coverage": {p: len(v) for p, v in all_records.items()}, "contrasts": {}}
    contrasts = [(CONDITIONS[1], CONDITIONS[0]), (CONDITIONS[2], CONDITIONS[1]),
                 (CONDITIONS[2], CONDITIONS[0]), (CONDITIONS[3], CONDITIONS[2])]
    contrasts += [(c, CONDITIONS[3]) for c in CONDITIONS[4:]]
    for phase in ("run", "validation"):
        records = all_records[phase]
        lines += [f"## {phase}", "", *table(records, PHASES[phase][1]), ""]
        valid = set(PHASES[phase][1])
        summary["contrasts"][phase] = [contrast(records, a, b) for a, b in contrasts if a in valid and b in valid]
        for d in summary["contrasts"][phase]:
            lo, hi = d["ci95_pp"]
            lines.append(f"- {d['a']} minus {d['b']}: {d['difference_pp']:+.2f} pp "
                         f"[{lo:+.2f}, {hi:+.2f}], n={d['instances']}.")
        lines.append("")
    matched_ids = {r["task"]["id"] for r in all_records["validation"]}
    matched = [r for r in all_records["run"] if r["task"]["id"] in matched_ids
               and r["condition"] in PHASES["validation"][1]]
    assert len(matched) == len(all_records["validation"]) == 252
    lines += ["## DeepSeek on the same 28 GLM instances", "",
              "Use this table, rather than the full 95-instance DeepSeek rate, for the second-model comparison.",
              "", *table(matched, PHASES["validation"][1]), ""]
    summary["contrasts"]["deepseek_matched_28"] = [
        contrast(matched, CONDITIONS[2], CONDITIONS[0]), contrast(matched, CONDITIONS[3], CONDITIONS[2])]
    for d in summary["contrasts"]["deepseek_matched_28"]:
        lo, hi = d["ci95_pp"]
        lines.append(f"- {d['a']} minus {d['b']}: {d['difference_pp']:+.2f} pp [{lo:+.2f}, {hi:+.2f}].")
    records = all_records["run"]
    for dimension in ("n", "kind", "template"):
        lines += ["", f"## Main by {dimension} (descriptive)", ""]
        for value in sorted({r["task"][dimension] for r in records}, key=str):
            lines += [f"### {value}", "", *table([r for r in records if r["task"][dimension] == value], CONDITIONS), ""]
    lines += ["## Recorded mechanisms and failures", "",
              "Counts below are automatic diagnostics, not human failure annotations. "
              "Binding blocks include missing row identifiers and occupied-tab refusals; "
              "write guards use a control-name heuristic. A block is not proof of an error prevented. "
              "The completion gate checks agent-marked rows rather than ground-truth completion.", "",
              "| Condition | Wrong submitted | Turn limit | Duplicate-write episodes | Bind blocks | Gate blocks | Guard blocks |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    diagnostics = {}
    for c in CONDITIONS:
        items = [r for r in records if r["condition"] == c]
        stats = Counter()
        for r in items:
            stats.update((r.get("ledger") or {}).get("stats", {}))
        d = {"wrong_submitted": sum(r["status"] == "submitted" and not r["_success"] for r in items),
             "turn_limit": sum(r["status"] == "turn_limit" for r in items),
             "duplicate_write_episodes": sum(bool(r["check"].get("duplicate_units")) for r in items),
             "failure_tags": dict(Counter(tag for r in items for tag in r["_tags"])),
             "ledger_stats": dict(stats)}
        diagnostics[c] = d
        lines.append(f"| {c} | {d['wrong_submitted']} | {d['turn_limit']} | {d['duplicate_write_episodes']} | "
                     f"{stats['bind_blocks']} | {stats['gate_blocks']} | {stats['guard_blocks']} |")
    summary["diagnostics"] = diagnostics
    lines += ["", "## Actual use of batching (descriptive)", "",
              "Batching is permitted rather than forced. Count executed browser-action events grouped by model turn. "
              "The single-tab batch condition rarely uses the capability, so it is a control for enabling batching "
              "under this prompt, not a comparison with matched batching behavior.", "",
              "| Condition | Episodes using >1 action in a turn | Browser-action turns | Turns with >1 action |",
              "|---|---:|---:|---:|"]
    batching = {}
    for c in CONDITIONS:
        items = [r for r in records if r["condition"] == c]
        histogram = Counter()
        episode_count = 0
        for r in items:
            turns = Counter(e["turn"] for e in r["trace"]["events"] if e["tool"] in BROWSER_ACTIONS)
            histogram.update(turns.values())
            episode_count += any(v > 1 for v in turns.values())
        d = {"episodes_with_batch": episode_count, "episodes": len(items),
             "browser_action_turns": sum(histogram.values()),
             "batched_turns": sum(v for k, v in histogram.items() if k > 1),
             "batch_size_histogram": dict(sorted(histogram.items()))}
        batching[c] = d
        lines.append(f"| {c} | {episode_count}/{len(items)} | {d['browser_action_turns']} | {d['batched_turns']} |")
    summary["batching"] = batching
    lines += ["", "## Interpretation limits", "",
              "Main wall times share an eight-episode queue and are not latency evidence. "
              "The separate 54-episode timing phase runs one episode at a time; see results.md. "
              "Its six instances give limited generality, and timing includes failed episodes.", "",
              "These are real, locally hosted Magento/Postmill sites with custom task templates; "
              "this is not a new official WebArena-Verified evaluation. "
              "Only N=4 and N=8 are tested, so no extrapolated crossover threshold is established. "
              "Second-model evidence is limited to 28 instances. "
              "One isolated factory-image books-page count mismatch was documented; none of the tasks visits that forum. "
              "See environment_validation.json and the execution log.", ""]
    # Preserve an integrity manifest without copying any credentials.
    integrity = {}
    for path in sorted(BASE.rglob("*.json")):
        if "episodes" in path.parts or path.name in ("provenance.json", "schedule.json", "environment_validation.json"):
            integrity[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    summary["integrity_sha256"] = integrity
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "audit.json").write_text(json.dumps(summary, indent=2) + "\n")
    (DEST / "analysis.md").write_text("\n".join(lines).rstrip() + "\n")
    print(json.dumps(summary["coverage"]))
    print(f"Wrote {DEST / 'analysis.md'} and audit.json")


if __name__ == "__main__":
    main()
