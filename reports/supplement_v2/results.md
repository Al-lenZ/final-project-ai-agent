# Supplemental experiments v2

Archived systems pilot: all 104 partial main episodes and seven smoke episodes are retained
and excluded together from v3 inference. The single-instance smoke comparisons below are
historical controller output, not inferential evidence. Completed primary results are in
[supplement_v3](../supplement_v3/analysis.md).

Full fixed N=4/8 suite: 95 paired instances, 14 templates, 3 repetitions. GLM validation uses 28 outcome-blind sampled instances.

Equal browser action ceiling: 8*N+4; navigation/click/type/select/back attempts count, tab controls do not.

Main phase uses concurrent episodes; only the timing phase provides controlled local wall times.

## smoke

Finished 7/7; excluded: {}.

| Condition | Finished | Success | LLM calls (mean) | Actions (mean) | Wall s (median) | USD (mean) |
|---|---:|---:|---:|---:|---:|---:|
| sequential | 1 | 100.0% | 16.0 | 15.0 | 99.3 | 0.00696 |
| sequential_batch | 1 | 0.0% | 36.0 | 36.0 | 246.7 | 0.01838 |
| multitab_parallel | 1 | 100.0% | 3.0 | 4.0 | 22.8 | 0.00295 |
| multitab_parallel_ledger | 1 | 100.0% | 5.0 | 8.0 | 40.8 | 0.00484 |
| multitab_parallel_ledger_nobind | 1 | 100.0% | 4.0 | 4.0 | 33.9 | 0.00388 |
| multitab_parallel_ledger_nogate | 1 | 100.0% | 4.0 | 4.0 | 30.2 | 0.00312 |
| multitab_parallel_ledger_noguard | 1 | 100.0% | 4.0 | 4.0 | 30.6 | 0.00317 |

Complete paired instances: 1. 95% CIs below resample instances, not episodes.

- sequential_batch minus sequential: -100.0 pp [-100.0, -100.0], n=1.
- multitab_parallel minus sequential_batch: +100.0 pp [+100.0, +100.0], n=1.
- multitab_parallel_ledger minus multitab_parallel: +0.0 pp [+0.0, +0.0], n=1.
- multitab_parallel_ledger_nobind minus multitab_parallel_ledger: +0.0 pp [+0.0, +0.0], n=1.
- multitab_parallel_ledger_nogate minus multitab_parallel_ledger: +0.0 pp [+0.0, +0.0], n=1.
- multitab_parallel_ledger_noguard minus multitab_parallel_ledger: +0.0 pp [+0.0, +0.0], n=1.

Recorded Sail spend (including excluded episodes): $0.043300.

## run

Finished 104/1995; excluded: {}.

| Condition | Finished | Success | LLM calls (mean) | Actions (mean) | Wall s (median) | USD (mean) |
|---|---:|---:|---:|---:|---:|---:|
| sequential | 13 | 61.5% | 49.8 | 48.9 | 385.9 | 0.02350 |
| sequential_batch | 15 | 66.7% | 38.3 | 37.9 | 315.4 | 0.01864 |
| multitab_parallel | 14 | 85.7% | 10.9 | 15.6 | 125.0 | 0.00905 |
| multitab_parallel_ledger | 16 | 93.8% | 10.4 | 17.3 | 90.4 | 0.01181 |
| multitab_parallel_ledger_nobind | 17 | 94.1% | 7.2 | 14.5 | 95.9 | 0.00990 |
| multitab_parallel_ledger_nogate | 15 | 93.3% | 8.0 | 13.0 | 71.4 | 0.00976 |
| multitab_parallel_ledger_noguard | 14 | 92.9% | 6.9 | 11.4 | 88.4 | 0.00727 |

Complete paired instances: 0. 95% CIs below resample instances, not episodes.


Recorded Sail spend (including excluded episodes): $1.342500.

## timing

Finished 0/54; excluded: {}.

| Condition | Finished | Success | LLM calls (mean) | Actions (mean) | Wall s (median) | USD (mean) |
|---|---:|---:|---:|---:|---:|---:|

Complete paired instances: 0. 95% CIs below resample instances, not episodes.

## validation

Finished 0/252; excluded: {}.

| Condition | Finished | Success | LLM calls (mean) | Actions (mean) | Wall s (median) | USD (mean) |
|---|---:|---:|---:|---:|---:|---:|

Complete paired instances: 0. 95% CIs below resample instances, not episodes.
