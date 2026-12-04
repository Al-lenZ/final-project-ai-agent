# Matched models and task-spec sensitivity

Legacy values use the committed v3 episode CSV; Qwen appears only after its complete 252-episode audit passes. All original tables remain unchanged. Cross-model differences are descriptive: API tiers/protocols, hardware placement, run time and visible prior forum comments differ. Within-model contrasts pair the same task instances.

The 27-instance exclusion was specified before v4 website outcomes. For legacy v3 data, this and the 93-instance main-grid exclusion are post-hoc sensitivity analyses triggered by the task-spec audit, not a revised primary score.

## all28

| Model | Sequential | Parallel | Parallel + ledger |
|---|---:|---:|---:|
| DeepSeek (v3) | 79.8% (67/84) | 96.4% (81/84) | 90.5% (76/84) |
| GLM (v3) | 89.3% (75/84) | 89.3% (75/84) | 91.7% (77/84) |
| Qwen (v4) | 3.6% (3/84) | 67.9% (57/84) | 79.8% (67/84) |

| Model / paired contrast | Difference pp [95% CI] |
|---|---:|
| DeepSeek (v3): multitab_parallel minus sequential | +16.67 [+5.95, +28.57] |
| DeepSeek (v3): multitab_parallel_ledger minus multitab_parallel | -5.95 [-13.10, +0.00] |
| GLM (v3): multitab_parallel minus sequential | -0.00 [-5.95, +5.95] |
| GLM (v3): multitab_parallel_ledger minus multitab_parallel | +2.38 [-2.38, +7.14] |
| Qwen (v4): multitab_parallel minus sequential | +64.29 [+48.81, +79.76] |
| Qwen (v4): multitab_parallel_ledger minus multitab_parallel | +11.90 [+2.35, +22.62] |

## sensitivity27

| Model | Sequential | Parallel | Parallel + ledger |
|---|---:|---:|---:|
| DeepSeek (v3) | 82.7% (67/81) | 100.0% (81/81) | 93.8% (76/81) |
| GLM (v3) | 92.6% (75/81) | 92.6% (75/81) | 95.1% (77/81) |
| Qwen (v4) | 3.7% (3/81) | 70.4% (57/81) | 82.7% (67/81) |

| Model / paired contrast | Difference pp [95% CI] |
|---|---:|
| DeepSeek (v3): multitab_parallel minus sequential | +17.28 [+6.17, +29.63] |
| DeepSeek (v3): multitab_parallel_ledger minus multitab_parallel | -6.17 [-13.58, +0.00] |
| GLM (v3): multitab_parallel minus sequential | -0.00 [-6.17, +6.17] |
| GLM (v3): multitab_parallel_ledger minus multitab_parallel | +2.47 [-2.47, +7.41] |
| Qwen (v4): multitab_parallel minus sequential | +66.67 [+50.62, +81.48] |
| Qwen (v4): multitab_parallel_ledger minus multitab_parallel | +12.35 [+2.44, +23.46] |

## Post-hoc v3 main sensitivity (93 instances)

Excludes both task-spec cases from the existing 95-instance main grid, with no rescoring or new API calls.

- multitab_parallel minus sequential: +11.47 pp [+7.16, +16.49], n=93.
- multitab_parallel_ledger minus multitab_parallel: -0.36 pp [-3.23, +2.15], n=93.
