# Research poster

**Concurrent Multi-Tab Browsing Agents** — Alan Zhou, Yi Dai, Yuteng Zhang.
CMU 11-768 AI Agents, Fall 2026.

A **48 × 36 inch landscape** print poster in a "browser window" style: the tab strip
doubles as the section guide (01–06), a key-findings band sits under the title, and the
main result and the 2 × 2 mechanism study form the center column.

![Poster](poster_preview.png)

## Files

| File | Content |
|---|---|
| `poster.pdf` | Vector print PDF, 48 × 36 in, fonts embedded. Use this for printing. |
| `poster_preview.png` | Screen preview (2600 px wide). |
| `poster.html` | Source of the poster (HTML/CSS). |
| `qr.svg` | QR code to this repository, used by `poster.html`. |
| [`talk_3min.md`](talk_3min.md) | About three minutes of spoken poster talk with pointing cues. |

## Editing and re-exporting

Edit `poster.html`, open it in Chrome, and print to PDF with paper size
**48 × 36 in**, margins **None**, and **Background graphics** on. Fonts (Inter,
Inter Tight, JetBrains Mono, Source Serif 4) load from Google Fonts, so stay online
while exporting. The page is a fixed 4608 × 3456 px layout (96 px per inch).

Print at actual size (100%) or scale proportionally; do not stretch the aspect ratio.

## Evidence

Every number comes from completed runs summarized in [the report](../paper/report.pdf)
and [reports/results.md](../reports/results.md); the poster adds no new experiments.

- Main result: original DeepSeek-V4.1-Flash grid, 167 tasks × 4 designs × 3 repeats.
- Wall time: controlled timing run, 18 tasks, medians at N = 2 and N = 8
  ([results.md §5.8](../reports/results.md)). Main-grid wall times are confounded and not shown.
- Mechanism: 2 × 2 study, 28 tasks × 4 conditions × 3 repeats
  ([reports/followup_v4](../reports/followup_v4/)).
- Cross-model and ledger results: matched 28-task subset and the 95-task ledger studies.
- Official tasks: 126 WebArena-Verified shopping tasks, official evaluator
  ([anchor_webarena.md](../reports/anchor_webarena.md)).
- The 48% figure is label agreement between two AI failure reviewers on 100 sampled
  failures ([Sail review](../reports/failure_ai_review_sail/summary.md)); human
  adjudication is pending.

These studies are separate runs; their rates are never pooled. The browser and failure
illustrations are schematic, not screenshots, and show no invented prices or results.

The QR code links to this **private repository**. Make sure course staff have access
before presenting.
