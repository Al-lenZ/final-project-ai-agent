"""Paired bootstrap confidence intervals and the H2 crossover fit.

  python -m multitab.stats results/main_deepseek [--baseline sequential] [--boot 2000]

Units are task instances. An instance's score in a condition is its mean success over
repetitions, so conditions are compared on the same instances (paired). Resampling draws
instances with replacement.

Crossover (H2): for each condition, fit logistic regression success ~ a + b * log2(N) on
episode-level data. The crossing point of two conditions is where their fitted lines meet,
x* = (a2 - a1) / (b1 - b2), reported as N* = 2 ** x*. Its interval comes from refitting on
bootstrap resamples of instances.
"""

from __future__ import annotations

import argparse
import math
import random
from collections import defaultdict

from multitab.analyze import CONDITIONS, load


def instance_scores(records: list[dict]) -> dict[str, dict[str, float]]:
    """instance id -> condition -> mean success over reps."""
    cells: dict[tuple[str, str], list[bool]] = defaultdict(list)
    for r in records:
        cells[(r["task"]["id"], r["condition"])].append(r["_success"])
    scores: dict[str, dict[str, float]] = defaultdict(dict)
    for (task_id, condition), xs in cells.items():
        scores[task_id][condition] = sum(xs) / len(xs)
    return scores


def percentile(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def paired_diff(scores: dict[str, dict[str, float]], a: str, b: str, boot: int, rng: random.Random):
    """Mean of (a - b) over instances that have both, with a 95% bootstrap CI."""
    diffs = [s[a] - s[b] for s in scores.values() if a in s and b in s]
    if not diffs:
        return None
    mean = sum(diffs) / len(diffs)
    samples = []
    for _ in range(boot):
        draw = [diffs[rng.randrange(len(diffs))] for _ in diffs]
        samples.append(sum(draw) / len(draw))
    return mean, percentile(samples, 0.025), percentile(samples, 0.975), len(diffs)


def fit_logistic(xs: list[float], ys: list[float], iters: int = 50, ridge: float = 0.1) -> tuple[float, float] | None:
    """Two-parameter logistic regression by Newton's method; a small ridge keeps separable data finite."""
    a = b = 0.0
    for _ in range(iters):
        ga = gb = haa = hab = hbb = 0.0
        for x, y in zip(xs, ys):
            p = 1 / (1 + math.exp(-(a + b * x)))
            w = p * (1 - p)
            ga += y - p
            gb += (y - p) * x
            haa += w
            hab += w * x
            hbb += w * x * x
        ga -= ridge * a
        gb -= ridge * b
        haa += ridge
        hbb += ridge
        det = haa * hbb - hab * hab
        if abs(det) < 1e-15:
            return None
        da = (hbb * ga - hab * gb) / det
        db = (haa * gb - hab * ga) / det
        a += da
        b += db
        if abs(da) + abs(db) < 1e-8:
            break
    return a, b


def crossover(by_instance: dict[str, list[dict]], c1: str, c2: str) -> float | None:
    fits = []
    for condition in (c1, c2):
        xs, ys = [], []
        for items in by_instance.values():
            for r in items:
                if r["condition"] == condition:
                    xs.append(math.log2(r["task"]["n"]))
                    ys.append(float(r["_success"]))
        if len(set(xs)) < 2:
            return None
        fit = fit_logistic(xs, ys)
        if fit is None:
            return None
        fits.append(fit)
    (a1, b1), (a2, b2) = fits
    if abs(b1 - b2) < 1e-9:
        return None
    return (a2 - a1) / (b1 - b2)


def crossover_with_ci(records: list[dict], c1: str, c2: str, boot: int, rng: random.Random):
    by_instance: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_instance[r["task"]["id"]].append(r)
    point = crossover(by_instance, c1, c2)
    if point is None:
        return None
    ids = list(by_instance)
    samples = []
    for _ in range(boot):
        draw = {f"{i}#{k}": by_instance[ids[rng.randrange(len(ids))]] for k, i in enumerate(ids)}
        x = crossover(draw, c1, c2)
        if x is not None:
            samples.append(x)
    if len(samples) < boot // 2:
        return point, None, None
    return point, percentile(samples, 0.025), percentile(samples, 0.975)


def fmt_n(x: float | None) -> str:
    if x is None:
        return "-"
    return f"{2 ** x:.1f}" if -10 < x < 20 else ("<0.001" if x < 0 else ">1e6")


def report(records: list[dict], baseline: str, boot: int, seed: int) -> None:
    rng = random.Random(seed)
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        groups[r["model"]].append(r)
        groups[f"{r['model']} | {r['task']['kind']}"].append(r)
        groups[f"{r['model']} | {r['task']['template']}"].append(r)
    print(f"\n### Success difference vs {baseline} (paired by instance, 95% bootstrap CI, {boot} draws)\n")
    print("| Group | Condition | Instances | Diff (pp) | 95% CI |")
    print("|---|---|---:|---:|---|")
    for group in sorted(groups):
        scores = instance_scores(groups[group])
        for condition in CONDITIONS:
            if condition == baseline:
                continue
            result = paired_diff(scores, condition, baseline, boot, rng)
            if result:
                mean, lo, hi, n = result
                mark = " *" if lo > 0 or hi < 0 else ""
                print(f"| {group} | {condition} | {n} | {100 * mean:+.1f}{mark} | [{100 * lo:+.1f}, {100 * hi:+.1f}] |")

    print("\n### H2 crossover: N where fitted success curves meet (logistic on log2 N)\n")
    print("| Group | Conditions | N* | 95% CI |")
    print("|---|---|---:|---|")
    pairs = [("multitab", "orchestrated"), ("multitab", "sequential"), ("orchestrated", "sequential")]
    for group in sorted(groups):
        for c1, c2 in pairs:
            result = crossover_with_ci(groups[group], c1, c2, boot // 4, rng)
            if result:
                point, lo, hi = result
                ci = f"[{fmt_n(lo)}, {fmt_n(hi)}]" if lo is not None else "unstable"
                print(f"| {group} | {c1} vs {c2} | {fmt_n(point)} | {ci} |")
    print("\n`*` marks differences whose CI excludes 0. N* outside the tested range means the curves do not cross there.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("roots", nargs="+")
    parser.add_argument("--drop", nargs="*", default=[], help="root=template pairs to leave out")
    parser.add_argument("--baseline", default="sequential")
    parser.add_argument("--boot", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    records, _ = load(args.roots, {tuple(item.split("=", 1)) for item in args.drop})
    print(f"Finished episodes: {len(records)}")
    report(records, args.baseline, args.boot, args.seed)


if __name__ == "__main__":
    main()
