"""Result figures for reports/results.md (static PNGs, light background).

  uv run --with matplotlib python -m multitab.figures --out reports/figures

Needs the raw episodes in results/ (see docs/reproduce.md) and, for the failure figure,
reports/failure_labels/llm_labels.csv. Colors: the first four slots of a validated categorical palette, in
fixed order per condition; every series also has its own marker shape and a direct label, so identity never
rests on color alone.
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import matplotlib
import matplotlib.patches

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from multitab.analyze import load  # noqa: E402

CONDITIONS = ["sequential", "multitab", "multitab_parallel", "orchestrated"]
COLORS = {"sequential": "#2a78d6", "multitab": "#eb6834", "multitab_parallel": "#1baf7a", "orchestrated": "#eda100"}
MARKERS = {"sequential": "o", "multitab": "s", "multitab_parallel": "D", "orchestrated": "^"}
TEXT, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
MAIN = ["results/main_v3_deepseek", "results/main_forum_deepseek"]


def style(ax, title: str, ylabel: str, xlabel: str) -> None:
    ax.set_title(title, loc="left", fontsize=12, color=TEXT, pad=12)
    ax.set_ylabel(ylabel, color=MUTED)
    ax.set_xlabel(xlabel, color=MUTED)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED)
    ax.set_facecolor(SURFACE)


def lines_by_n(ax, data: dict[str, dict[int, float]], fmt: str, min_gap: float) -> None:
    ends = []
    for c in CONDITIONS:
        xs = sorted(data[c])
        ys = [data[c][x] for x in xs]
        ax.plot(xs, ys, color=COLORS[c], linewidth=2, marker=MARKERS[c], markersize=8,
                markeredgecolor=SURFACE, markeredgewidth=2, label=c)
        ends.append([ys[-1], ys[-1], xs[-1], c])
    # Direct labels at the line ends, nudged apart vertically so close values do not overlap.
    ends.sort()
    for i in range(1, len(ends)):
        ends[i][1] = max(ends[i][1], ends[i - 1][1] + min_gap)
    for value, y, x, c in ends:
        ax.annotate(f"{c}  {fmt.format(value)}", (x, value), xytext=(x * 1.08, y), textcoords="data",
                    va="center", fontsize=9, color=TEXT)
    ax.set_xscale("log", base=2)
    ax.set_xticks([1, 2, 4, 8], ["1", "2", "4", "8"])
    ax.legend(frameon=False, ncol=4, fontsize=9, labelcolor=TEXT, loc="upper left", bbox_to_anchor=(0, -0.14))


def fig_success_by_n(out: Path) -> None:
    records, _ = load(MAIN)
    cells = defaultdict(list)
    for r in records:
        cells[(r["condition"], r["task"]["n"])].append(r["_success"])
    data = {c: {n: 100 * sum(v) / len(v) for (cc, n), v in cells.items() if cc == c} for c in CONDITIONS}
    fig, ax = plt.subplots(figsize=(8, 4.5), facecolor=SURFACE)
    lines_by_n(ax, data, "{:.0f}%", min_gap=2.2)
    style(ax, "Success by number of subtasks N (main grid, 2,004 episodes)", "success (%)", "N (subtasks per task)")
    ax.set_ylim(60, 102)
    ax.set_xlim(0.85, 16)
    fig.tight_layout()
    fig.savefig(out / "success_by_n.png", dpi=160, facecolor=SURFACE)
    plt.close(fig)


def fig_timing(out: Path) -> None:
    records, _ = load(["results/timing_deepseek"])
    cells = defaultdict(list)
    for r in records:
        cells[(r["condition"], r["task"]["n"])].append(r["wall_s"])
    data = {c: {n: median(v) for (cc, n), v in cells.items() if cc == c} for c in CONDITIONS}
    fig, ax = plt.subplots(figsize=(8, 4.5), facecolor=SURFACE)
    lines_by_n(ax, data, "{:.0f} s", min_gap=16)
    style(ax, "Wall time, one episode at a time (controlled timing run)", "median wall time (s)",
          "N (subtasks per task)")
    ax.set_xticks([2, 8], ["2", "8"])
    ax.set_xlim(1.7, 20)
    ax.set_ylim(0, None)
    fig.tight_layout()
    fig.savefig(out / "timing_by_n.png", dpi=160, facecolor=SURFACE)
    plt.close(fig)


GROUPS = [  # (group, labels), in stacking order; the fill steps are one blue ramp, darkest = tab-related.
    ("tab / multi-item", {"cross_item_confusion", "wrong_tab_action", "item_dropped", "merge_error",
                          "duplicate_write"}, "#184f95"),
    ("misread or rule broken", {"misread_value", "constraint_violation", "dependency_error"}, "#3987e5"),
    ("stuck or out of turns", {"navigation_failure", "budget_exhausted"}, "#86b6ef"),
    ("other", {"other"}, "#cde2fb"),
]


def fig_failures(out: Path) -> None:
    root = Path("reports/failure_labels")
    cond = {r["sample_id"]: r["condition"] for r in csv.DictReader((root / "sheet.csv").open(encoding="utf-8"))}
    counts: dict[str, Counter] = defaultdict(Counter)
    for r in csv.DictReader((root / "llm_labels.csv").open(encoding="utf-8")):
        group = next(g for g, labels, _ in GROUPS if r["primary"] in labels)
        counts[cond[r["sample_id"]]][group] += 1
    fig, ax = plt.subplots(figsize=(8, 3.6), facecolor=SURFACE)
    rows = list(reversed(CONDITIONS))
    for y, c in enumerate(rows):
        total, left = sum(counts[c].values()), 0.0
        for group, _, color in GROUPS:
            share = 100 * counts[c][group] / total
            if share:
                ax.barh(y, share - 0.4, left=left, color=color, height=0.6)
                if share >= 8:
                    ax.text(left + share / 2, y, f"{share:.0f}%", ha="center", va="center", fontsize=9,
                            color="#ffffff" if color in ("#184f95", "#3987e5") else TEXT)
            left += share
        ax.text(101, y, f"n = {total}", va="center", fontsize=9, color=MUTED)
    ax.set_yticks(range(len(rows)), rows)
    ax.set_xlim(0, 110)
    style(ax, "What failed episodes failed at (LLM labels, 100 failures)", "", "share of failed episodes (%)")
    ax.grid(False)
    handles = [matplotlib.patches.Patch(color=color, label=group) for group, _, color in GROUPS]
    ax.legend(handles=handles, frameon=False, ncol=4, fontsize=9, loc="upper left", bbox_to_anchor=(0, -0.22),
              labelcolor=TEXT)
    fig.tight_layout()
    fig.savefig(out / "failure_types.png", dpi=160, facecolor=SURFACE)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="reports/figures")
    out = Path(parser.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    fig_success_by_n(out)
    fig_timing(out)
    fig_failures(out)
    print(f"Wrote figures to {out}")


if __name__ == "__main__":
    main()
