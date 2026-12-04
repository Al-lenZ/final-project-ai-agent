# Supplemental experiments v3

Full fixed N=4/8 suite: 95 paired instances, 14 templates, 3 repetitions. GLM validation uses 28 outcome-blind sampled instances.

Equal browser action ceiling: 8*N+4; navigation/click/type/select/back attempts count, tab controls do not.

Main phase uses concurrent episodes; only the timing phase provides controlled local wall times.

## smoke

Finished 7/7; excluded: {}.

| Condition | Finished | Success | LLM calls (mean) | Actions (mean) | Wall s (median) | USD (mean) |
|---|---:|---:|---:|---:|---:|---:|
| sequential | 1 | 0.0% | 36.0 | 36.0 | 335.0 | 0.01984 |
| sequential_batch | 1 | 100.0% | 36.0 | 36.0 | 257.8 | 0.01727 |
| multitab_parallel | 1 | 100.0% | 6.0 | 8.0 | 59.0 | 0.00571 |
| multitab_parallel_ledger | 1 | 100.0% | 4.0 | 4.0 | 36.1 | 0.00312 |
| multitab_parallel_ledger_nobind | 1 | 100.0% | 5.0 | 8.0 | 44.0 | 0.00514 |
| multitab_parallel_ledger_nogate | 1 | 100.0% | 4.0 | 5.0 | 47.6 | 0.00337 |
| multitab_parallel_ledger_noguard | 1 | 100.0% | 4.0 | 4.0 | 33.0 | 0.00323 |

Software smoke only; no inferential comparisons are made from its one task instance.


Recorded Sail spend (including excluded episodes): $0.057674.

## run

Finished 1995/1995; excluded: {}.

| Condition | Finished | Success | LLM calls (mean) | Actions (mean) | Wall s (median) | USD (mean) |
|---|---:|---:|---:|---:|---:|---:|
| sequential | 285 | 83.2% | 35.1 | 34.1 | 198.7 | 0.01579 |
| sequential_batch | 285 | 72.6% | 38.7 | 38.4 | 244.5 | 0.01787 |
| multitab_parallel | 285 | 94.4% | 8.2 | 12.7 | 61.5 | 0.00856 |
| multitab_parallel_ledger | 285 | 94.0% | 7.8 | 12.8 | 80.1 | 0.00939 |
| multitab_parallel_ledger_nobind | 285 | 94.7% | 7.7 | 12.5 | 73.0 | 0.00930 |
| multitab_parallel_ledger_nogate | 285 | 94.7% | 7.7 | 12.2 | 75.4 | 0.00927 |
| multitab_parallel_ledger_noguard | 285 | 94.4% | 8.4 | 13.7 | 76.2 | 0.00983 |

Complete paired instances: 95. 95% CIs below resample instances, not episodes.

- sequential_batch minus sequential: -10.5 pp [-15.4, -5.6], n=95.
- multitab_parallel minus sequential_batch: +21.8 pp [+16.1, +27.4], n=95.
- multitab_parallel_ledger minus multitab_parallel: -0.4 pp [-3.2, +2.1], n=95.
- multitab_parallel_ledger_nobind minus multitab_parallel_ledger: +0.7 pp [-2.1, +3.9], n=95.
- multitab_parallel_ledger_nogate minus multitab_parallel_ledger: +0.7 pp [-1.4, +3.2], n=95.
- multitab_parallel_ledger_noguard minus multitab_parallel_ledger: +0.4 pp [-2.1, +2.8], n=95.

Recorded Sail spend (including excluded episodes): $22.804328.

## timing

Finished 54/54; excluded: {}.

| Condition | Finished | Success | LLM calls (mean) | Actions (mean) | Wall s (median) | USD (mean) |
|---|---:|---:|---:|---:|---:|---:|
| sequential | 18 | 94.4% | 37.7 | 36.7 | 211.0 | 0.01899 |
| sequential_batch | 18 | 88.9% | 35.7 | 34.9 | 199.1 | 0.01763 |
| multitab_parallel | 18 | 94.4% | 3.5 | 4.5 | 38.6 | 0.00463 |

Complete paired instances: 6. 95% CIs below resample instances, not episodes.

- sequential_batch minus sequential: -5.6 pp [-16.7, +0.0], n=6.
- multitab_parallel minus sequential_batch: +5.6 pp [+0.0, +16.7], n=6.

### Time relative to sequential (wall), paired by instance; < 1 is faster

| Model | Condition | Instances | Ratio (geometric mean) | 95% CI |
|---|---|---:|---:|---|
| deepseek-flash | multitab_parallel | 6 | 0.17x | [0.10x, 0.26x] |
| deepseek-flash | sequential_batch | 6 | 0.86x | [0.62x, 1.10x] |

### Time relative to sequential_batch (wall), paired by instance; < 1 is faster

| Model | Condition | Instances | Ratio (geometric mean) | 95% CI |
|---|---|---:|---:|---|
| deepseek-flash | sequential | 6 | 1.17x | [0.90x, 1.63x] |
| deepseek-flash | multitab_parallel | 6 | 0.19x | [0.13x, 0.30x] |

Recorded Sail spend (including excluded episodes): $0.742626.

## validation

Finished 252/252; excluded: {}.

| Condition | Finished | Success | LLM calls (mean) | Actions (mean) | Wall s (median) | USD (mean) |
|---|---:|---:|---:|---:|---:|---:|
| sequential | 84 | 89.3% | 16.7 | 15.7 | 124.6 | 0.00991 |
| multitab_parallel | 84 | 89.3% | 6.5 | 11.8 | 114.7 | 0.01069 |
| multitab_parallel_ledger | 84 | 91.7% | 6.3 | 11.2 | 144.6 | 0.01209 |

Complete paired instances: 28. 95% CIs below resample instances, not episodes.

- multitab_parallel_ledger minus multitab_parallel: +2.4 pp [-2.4, +7.1], n=28.

Recorded Sail spend (including excluded episodes): $2.746262.
