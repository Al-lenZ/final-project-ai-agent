# Follow-up v4: mechanism controls and Qwen validation

These runs are separate from the original and v3 studies. All four mechanism cells share one prompt, multi-tab browser, action/turn limits and post-batch observation delivery. The retention factor changes old page observations, not the physical browser state, tab lists, action history or model-written notes. The parallel factor changes execution of the same per-tab groups; it does not force the model to batch.

Browser and agent run locally; sites run on EC2 via encrypted SSH forwards. Only the single-episode mechanism phase supports controlled timing. Qwen uses Sail Flex background Responses; other models use Balanced Chat Completions. Qwen wall times are not cross-model speed evidence.

## smoke_mechanism

Finished 4/4; excluded: {}.

| Condition | Correct / episodes | Success | Median wall s | Calls mean | Browser batch s mean | Observing s mean | Actual overlap episodes | Prior snapshot exposures dropped | Prior snapshot exposures retained |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mechanism_retain_serial | 1/1 | 100.0% | 73.1 | 4.0 | 10.98 | 0.47 | 0/1 | 0 | 1 |
| mechanism_retain_parallel | 1/1 | 100.0% | 75.8 | 6.0 | 35.45 | 0.43 | 1/1 | 0 | 8 |
| mechanism_current_serial | 1/1 | 100.0% | 28.9 | 3.0 | 8.12 | 0.34 | 0/1 | 1 | 0 |
| mechanism_current_parallel | 1/1 | 100.0% | 39.9 | 4.0 | 5.63 | 0.46 | 1/1 | 1 | 0 |

Recorded token-cost estimate for smoke_mechanism: $0.014069.

## smoke_qwen

Finished 3/3; excluded: {}.

| Condition | Correct / episodes | Success | Median wall s | Calls mean | Browser batch s mean | Observing s mean | Actual overlap episodes | Prior snapshot exposures dropped | Prior snapshot exposures retained |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sequential | 0/1 | 0.0% | 246.6 | 36.0 | 29.82 | 2.18 | 0/1 | 0 | 0 |
| multitab_parallel | 1/1 | 100.0% | 36.5 | 8.0 | 4.46 | 1.46 | 1/1 | 0 | 9 |
| multitab_parallel_ledger | 1/1 | 100.0% | 67.0 | 11.0 | 2.87 | 2.00 | 1/1 | 0 | 17 |

Recorded token-cost estimate for smoke_qwen: $0.035859.

## mechanism

Finished 336/336; excluded: {}.

| Condition | Correct / episodes | Success | Median wall s | Calls mean | Browser batch s mean | Observing s mean | Actual overlap episodes | Prior snapshot exposures dropped | Prior snapshot exposures retained |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mechanism_retain_serial | 78/84 | 92.9% | 65.6 | 10.5 | 17.00 | 1.43 | 0/84 | 0 | 1429 |
| mechanism_retain_parallel | 76/84 | 90.5% | 61.6 | 10.6 | 13.48 | 1.78 | 50/84 | 0 | 1395 |
| mechanism_current_serial | 66/84 | 78.6% | 150.7 | 23.9 | 22.87 | 2.11 | 0/84 | 1863 | 0 |
| mechanism_current_parallel | 69/84 | 82.1% | 95.5 | 20.7 | 14.52 | 2.02 | 63/84 | 1653 | 0 |

### all28: paired inference

28 task instances. The sensitivity set omits the pre-identified `search_chain-n8-chain-s0` instruction/normalizer ambiguity; all original scores remain in the primary set.

Success by condition: mechanism_current_parallel=82.1%, mechanism_current_serial=78.6%, mechanism_retain_parallel=90.5%, mechanism_retain_serial=92.9%.


#### Paired factorial effects: success

Averages three repetitions per instance (log wall times for ratios). 2,000 task-instance bootstrap draws; 95% pointwise intervals, no multiplicity adjustment. Positive success difference favors retention/parallel execution. Wall ratios below1 favor retention/parallel execution; interaction is the ratio of execution ratios.

- retention_main: +11.310 [+5.357, +17.857] pp; n=28.
- parallel_execution_main: +0.595 [-5.372, +7.143] pp; n=28.
- interaction: -5.952 [-16.667, +4.762] pp; n=28.
- parallel_with_retention: -2.381 [-8.333, +3.571] pp; n=28.
- parallel_without_retention: +3.571 [-5.952, +14.286] pp; n=28.
- retention_with_serial: +14.286 [+5.952, +23.810] pp; n=28.
- retention_with_parallel: +8.333 [+1.190, +16.667] pp; n=28.

#### Paired factorial effects: wall_s

Averages three repetitions per instance (log wall times for ratios). 2,000 task-instance bootstrap draws; 95% pointwise intervals, no multiplicity adjustment. Positive success difference favors retention/parallel execution. Wall ratios below1 favor retention/parallel execution; interaction is the ratio of execution ratios.

- retention_main: +0.587 [+0.472, +0.718] ratio; n=28.
- parallel_execution_main: +0.894 [+0.768, +1.045] ratio; n=28.
- interaction: +1.185 [+0.927, +1.515] ratio; n=28.
- parallel_with_retention: +0.973 [+0.838, +1.130] ratio; n=28.
- parallel_without_retention: +0.821 [+0.654, +1.034] ratio; n=28.
- retention_with_serial: +0.540 [+0.420, +0.683] ratio; n=28.
- retention_with_parallel: +0.639 [+0.493, +0.799] ratio; n=28.

#### Paired factorial effects: browser_batch_s

Averages three repetitions per instance (log wall times for ratios). 2,000 task-instance bootstrap draws; 95% pointwise intervals, no multiplicity adjustment. Positive success difference favors retention/parallel execution. Wall ratios below1 favor retention/parallel execution; interaction is the ratio of execution ratios.

- retention_main: -3.455 [-6.613, -0.568] s; n=28.
- parallel_execution_main: -5.937 [-9.064, -3.426] s; n=28.
- interaction: +4.837 [+0.521, +9.547] s; n=28.
- parallel_with_retention: -3.519 [-7.951, -0.009] s; n=28.
- parallel_without_retention: -8.355 [-11.872, -5.180] s; n=28.
- retention_with_serial: -5.873 [-11.010, -1.197] s; n=28.
- retention_with_parallel: -1.037 [-3.268, +0.995] s; n=28.

### sensitivity27: paired inference

27 task instances. The sensitivity set omits the pre-identified `search_chain-n8-chain-s0` instruction/normalizer ambiguity; all original scores remain in the primary set.

Success by condition: mechanism_current_parallel=85.2%, mechanism_current_serial=81.5%, mechanism_retain_parallel=93.8%, mechanism_retain_serial=96.3%.


#### Paired factorial effects: success

Averages three repetitions per instance (log wall times for ratios). 2,000 task-instance bootstrap draws; 95% pointwise intervals, no multiplicity adjustment. Positive success difference favors retention/parallel execution. Wall ratios below1 favor retention/parallel execution; interaction is the ratio of execution ratios.

- retention_main: +11.728 [+5.556, +18.534] pp; n=27.
- parallel_execution_main: +0.617 [-6.173, +7.407] pp; n=27.
- interaction: -6.173 [-17.284, +3.704] pp; n=27.
- parallel_with_retention: -2.469 [-8.642, +3.704] pp; n=27.
- parallel_without_retention: +3.704 [-6.173, +14.815] pp; n=27.
- retention_with_serial: +14.815 [+6.173, +24.691] pp; n=27.
- retention_with_parallel: +8.642 [+1.235, +17.284] pp; n=27.

#### Paired factorial effects: wall_s

Averages three repetitions per instance (log wall times for ratios). 2,000 task-instance bootstrap draws; 95% pointwise intervals, no multiplicity adjustment. Positive success difference favors retention/parallel execution. Wall ratios below1 favor retention/parallel execution; interaction is the ratio of execution ratios.

- retention_main: +0.575 [+0.456, +0.709] ratio; n=27.
- parallel_execution_main: +0.895 [+0.766, +1.048] ratio; n=27.
- interaction: +1.198 [+0.928, +1.538] ratio; n=27.
- parallel_with_retention: +0.980 [+0.839, +1.153] ratio; n=27.
- parallel_without_retention: +0.817 [+0.644, +1.033] ratio; n=27.
- retention_with_serial: +0.525 [+0.397, +0.671] ratio; n=27.
- retention_with_parallel: +0.630 [+0.485, +0.784] ratio; n=27.

#### Paired factorial effects: browser_batch_s

Averages three repetitions per instance (log wall times for ratios). 2,000 task-instance bootstrap draws; 95% pointwise intervals, no multiplicity adjustment. Positive success difference favors retention/parallel execution. Wall ratios below1 favor retention/parallel execution; interaction is the ratio of execution ratios.

- retention_main: -3.774 [-7.061, -0.842] s; n=27.
- parallel_execution_main: -5.814 [-8.946, -3.122] s; n=27.
- interaction: +5.394 [+0.575, +10.211] s; n=27.
- parallel_with_retention: -3.117 [-7.495, +0.467] s; n=27.
- parallel_without_retention: -8.511 [-12.209, -5.078] s; n=27.
- retention_with_serial: -6.471 [-11.673, -1.361] s; n=27.
- retention_with_parallel: -1.077 [-3.404, +0.954] s; n=27.

Recorded token-cost estimate for mechanism: $4.166957.

## qwen

Finished 252/252; excluded: {}.

| Condition | Correct / episodes | Success | Median wall s | Calls mean | Browser batch s mean | Observing s mean | Actual overlap episodes | Prior snapshot exposures dropped | Prior snapshot exposures retained |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sequential | 3/84 | 3.6% | 439.4 | 49.7 | 50.69 | 13.28 | 0/84 | 0 | 0 |
| multitab_parallel | 57/84 | 67.9% | 152.3 | 20.4 | 24.39 | 6.50 | 43/84 | 0 | 4967 |
| multitab_parallel_ledger | 67/84 | 79.8% | 145.0 | 15.7 | 36.48 | 7.71 | 59/84 | 0 | 6060 |

### all28: paired inference

28 task instances. The sensitivity set omits the pre-identified `search_chain-n8-chain-s0` instruction/normalizer ambiguity; all original scores remain in the primary set.

Success by condition: multitab_parallel=67.9%, multitab_parallel_ledger=79.8%, sequential=3.6%.

- multitab_parallel minus sequential: +64.29 pp [+48.81, +79.76], n=28.
- multitab_parallel_ledger minus multitab_parallel: +11.90 pp [+2.35, +22.62], n=28.

### sensitivity27: paired inference

27 task instances. The sensitivity set omits the pre-identified `search_chain-n8-chain-s0` instruction/normalizer ambiguity; all original scores remain in the primary set.

Success by condition: multitab_parallel=70.4%, multitab_parallel_ledger=82.7%, sequential=3.7%.

- multitab_parallel minus sequential: +66.67 pp [+50.62, +81.48], n=27.
- multitab_parallel_ledger minus multitab_parallel: +12.35 pp [+2.44, +23.46], n=27.

Recorded token-cost estimate for qwen: $5.598445.

## Browser distribution on recovery

The Chrome version remained fixed, but installed Google Chrome was replaced on recovery by repo-contained Chrome for Testing at that same version. This is a possible timing confound. See the [post-hoc same-distribution paired sensitivity](runtime_sensitivity.md), [browser pin](browser_pin.json), and [recovery audit](recovery.json).
