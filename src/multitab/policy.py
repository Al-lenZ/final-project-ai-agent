"""Adaptive fork policy, evaluated offline on finished episodes (item 11).

  python -m multitab.policy results/main_v3_deepseek results/main_forum_deepseek

A policy picks one condition per task instance from what is known before running it: the template, its kind
(read / write / read-then-write), N, whether its steps depend on each other, and which sites it uses. Its score
is the mean over instances of the chosen condition's results (mean over repetitions), so evaluating a policy
costs nothing: every instance already ran under every condition.

Policies:
- fixed: always the same condition.
- rule: written down before looking at results. Parallelize (multitab_parallel) unless the steps depend on each
  other; then use one multi-tab agent (multitab) so each step can read the previous answer in context.
- learned: per template, the condition with the best success on the *other* instances of that template
  (leave-one-instance-out), ties broken by lower cost. With --cost-weight w, it maximises success - w * USD.
- oracle: the best condition for each instance in hindsight. An upper bound, not a policy.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from statistics import median

from multitab.analyze import load

DEFAULT_CONDITIONS = ["sequential", "multitab", "multitab_parallel", "orchestrated"]


def instance_table(records: list[dict], conditions: list[str]) -> dict[str, dict]:
    """instance id -> {"task": task, condition: {"success", "cost", "wall"}} for instances run under every condition."""
    raw: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    tasks = {}
    for r in records:
        if r["condition"] in conditions:
            raw[r["task"]["id"]][r["condition"]].append(r)
            tasks[r["task"]["id"]] = r["task"]
    table = {}
    for instance, by_condition in raw.items():
        if not all(by_condition.get(c) for c in conditions):
            continue
        row = {"task": tasks[instance]}
        for c in conditions:
            xs = by_condition[c]
            row[c] = {
                "success": sum(r["_success"] for r in xs) / len(xs),
                "cost": sum(r["trace"]["cost"] for r in xs) / len(xs),
                "wall": sum(r["wall_s"] for r in xs) / len(xs),
            }
        table[instance] = row
    return table


def rule_policy(task: dict, conditions: list[str]) -> str:
    dependent = bool(task.get("extra", {}).get("dependent"))
    choice = "multitab" if dependent else "multitab_parallel"
    return choice if choice in conditions else conditions[0]


def learned_policy(table: dict, conditions: list[str], cost_weight: float) -> dict[str, str]:
    by_template: dict[str, list[str]] = defaultdict(list)
    for instance, row in table.items():
        by_template[row["task"]["template"]].append(instance)
    choice = {}
    for instance, row in table.items():
        others = [i for i in by_template[row["task"]["template"]] if i != instance]
        if not others:  # Only instance of its template: fall back to the rule.
            choice[instance] = rule_policy(row["task"], conditions)
            continue

        def score(c: str) -> tuple[float, float]:
            success = sum(table[i][c]["success"] for i in others) / len(others)
            cost = sum(table[i][c]["cost"] for i in others) / len(others)
            return (success - cost_weight * cost, -cost)

        choice[instance] = max(conditions, key=score)
    return choice


def evaluate(table: dict, choice: dict[str, str]) -> dict:
    rows = [table[i][c] for i, c in choice.items()]
    return {
        "success": 100 * sum(r["success"] for r in rows) / len(rows),
        "cost": sum(r["cost"] for r in rows) / len(rows),
        "wall": median(r["wall"] for r in rows),
        "mix": {c: sum(1 for x in choice.values() if x == c) for c in sorted(set(choice.values()))},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("roots", nargs="+")
    parser.add_argument("--conditions", nargs="+", default=DEFAULT_CONDITIONS)
    parser.add_argument("--cost-weight", type=float, default=0.0, help="Success points traded per USD (learned policy)")
    args = parser.parse_args()
    records, _ = load(args.roots)
    table = instance_table(records, args.conditions)
    print(f"Instances run under all of {args.conditions}: {len(table)}\n")

    policies: dict[str, dict[str, str]] = {}
    for c in args.conditions:
        policies[f"fixed: {c}"] = {i: c for i in table}
    policies["rule: parallel unless dependent"] = {i: rule_policy(row["task"], args.conditions) for i, row in table.items()}
    policies[f"learned per template (w={args.cost_weight:g})"] = learned_policy(table, args.conditions, args.cost_weight)
    policies["oracle per instance (upper bound)"] = {
        i: max(args.conditions, key=lambda c: (row[c]["success"], -row[c]["cost"])) for i, row in table.items()
    }

    groups = {"all": list(table)}
    for i, row in table.items():
        t = row["task"]
        groups.setdefault(f"kind={t['kind']}", []).append(i)
        groups.setdefault(f"N={t['n']}", []).append(i)
        if t.get("extra", {}).get("dependent"):
            groups.setdefault("dependent", []).append(i)
        if len(t.get("extra", {}).get("sites", ["shop"])) > 1:
            groups.setdefault("cross-site", []).append(i)

    for group, ids in groups.items():
        print(f"### {group} ({len(ids)} instances)\n")
        print("| Policy | Success | $/ep | Wall s (median) | Conditions chosen |")
        print("|---|---:|---:|---:|---|")
        for name, choice in policies.items():
            result = evaluate(table, {i: choice[i] for i in ids})
            mix = ", ".join(f"{c} {k}" for c, k in result["mix"].items())
            print(f"| {name} | {result['success']:.1f}% | {result['cost']:.4f} | {result['wall']:.0f} | {mix} |")
        print()


if __name__ == "__main__":
    main()
