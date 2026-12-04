# Supplemental experiment audit and matched analyses

Complete v3 grids only. Valid incorrect submissions and turn-limit failures are retained. All partial v2 data are a separate systems pilot. No outcome-based reruns or exclusions.

95% bootstrap intervals resample task instances after averaging the three repetitions; 2,000 draws, seed 20261110. Intervals are pointwise, without multiplicity correction. Template and N breakdowns are descriptive.

## run

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 237/285 | 83.2% | 35.1 | 0.01579 |
| sequential_batch | 207/285 | 72.6% | 38.7 | 0.01787 |
| multitab_parallel | 269/285 | 94.4% | 8.2 | 0.00856 |
| multitab_parallel_ledger | 268/285 | 94.0% | 7.8 | 0.00939 |
| multitab_parallel_ledger_nobind | 270/285 | 94.7% | 7.7 | 0.00930 |
| multitab_parallel_ledger_nogate | 270/285 | 94.7% | 7.7 | 0.00927 |
| multitab_parallel_ledger_noguard | 269/285 | 94.4% | 8.4 | 0.00983 |

- sequential_batch minus sequential: -10.53 pp [-15.44, -5.61], n=95.
- multitab_parallel minus sequential_batch: +21.75 pp [+16.14, +27.37], n=95.
- multitab_parallel minus sequential: +11.23 pp [+6.67, +16.14], n=95.
- multitab_parallel_ledger minus multitab_parallel: -0.35 pp [-3.16, +2.11], n=95.
- multitab_parallel_ledger_nobind minus multitab_parallel_ledger: +0.70 pp [-2.11, +3.86], n=95.
- multitab_parallel_ledger_nogate minus multitab_parallel_ledger: +0.70 pp [-1.40, +3.16], n=95.
- multitab_parallel_ledger_noguard minus multitab_parallel_ledger: +0.35 pp [-2.11, +2.81], n=95.

## validation

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 75/84 | 89.3% | 16.7 | 0.00991 |
| multitab_parallel | 75/84 | 89.3% | 6.5 | 0.01069 |
| multitab_parallel_ledger | 77/84 | 91.7% | 6.3 | 0.01209 |

- multitab_parallel minus sequential: -0.00 pp [-5.95, +5.95], n=28.
- multitab_parallel_ledger minus multitab_parallel: +2.38 pp [-2.38, +7.14], n=28.

## DeepSeek on the same 28 GLM instances

Use this table, rather than the full 95-instance DeepSeek rate, for the second-model comparison.

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 67/84 | 79.8% | 38.2 | 0.01778 |
| multitab_parallel | 81/84 | 96.4% | 10.4 | 0.01015 |
| multitab_parallel_ledger | 76/84 | 90.5% | 7.7 | 0.00940 |

- multitab_parallel minus sequential: +16.67 pp [+7.14, +28.57].
- multitab_parallel_ledger minus multitab_parallel: -5.95 pp [-13.10, +0.00].

## Main by n (descriptive)

### 4

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 120/150 | 80.0% | 24.8 | 0.01069 |
| sequential_batch | 107/150 | 71.3% | 26.1 | 0.01149 |
| multitab_parallel | 141/150 | 94.0% | 7.1 | 0.00603 |
| multitab_parallel_ledger | 141/150 | 94.0% | 7.7 | 0.00735 |
| multitab_parallel_ledger_nobind | 142/150 | 94.7% | 7.0 | 0.00648 |
| multitab_parallel_ledger_nogate | 142/150 | 94.7% | 7.3 | 0.00663 |
| multitab_parallel_ledger_noguard | 145/150 | 96.7% | 7.7 | 0.00692 |

### 8

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 117/135 | 86.7% | 46.6 | 0.02146 |
| sequential_batch | 100/135 | 74.1% | 52.7 | 0.02497 |
| multitab_parallel | 128/135 | 94.8% | 9.5 | 0.01137 |
| multitab_parallel_ledger | 127/135 | 94.1% | 7.8 | 0.01167 |
| multitab_parallel_ledger_nobind | 128/135 | 94.8% | 8.6 | 0.01243 |
| multitab_parallel_ledger_nogate | 128/135 | 94.8% | 8.0 | 0.01220 |
| multitab_parallel_ledger_noguard | 124/135 | 91.9% | 9.2 | 0.01307 |


## Main by kind (descriptive)

### read

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 123/153 | 80.4% | 40.7 | 0.01895 |
| sequential_batch | 97/153 | 63.4% | 45.3 | 0.02126 |
| multitab_parallel | 145/153 | 94.8% | 7.9 | 0.00674 |
| multitab_parallel_ledger | 148/153 | 96.7% | 7.0 | 0.00686 |
| multitab_parallel_ledger_nobind | 149/153 | 97.4% | 6.8 | 0.00654 |
| multitab_parallel_ledger_nogate | 146/153 | 95.4% | 6.5 | 0.00653 |
| multitab_parallel_ledger_noguard | 150/153 | 98.0% | 7.2 | 0.00666 |

### read_write

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 47/60 | 78.3% | 29.8 | 0.01332 |
| sequential_batch | 44/60 | 73.3% | 36.0 | 0.01713 |
| multitab_parallel | 55/60 | 91.7% | 8.1 | 0.01057 |
| multitab_parallel_ledger | 51/60 | 85.0% | 8.8 | 0.01230 |
| multitab_parallel_ledger_nobind | 53/60 | 88.3% | 9.1 | 0.01269 |
| multitab_parallel_ledger_nogate | 53/60 | 88.3% | 8.8 | 0.01250 |
| multitab_parallel_ledger_noguard | 52/60 | 86.7% | 9.7 | 0.01384 |

### write

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 67/72 | 93.1% | 27.8 | 0.01113 |
| sequential_batch | 66/72 | 91.7% | 27.0 | 0.01129 |
| multitab_parallel | 69/72 | 95.8% | 9.0 | 0.01075 |
| multitab_parallel_ledger | 69/72 | 95.8% | 8.5 | 0.01236 |
| multitab_parallel_ledger_nobind | 68/72 | 94.4% | 8.6 | 0.01234 |
| multitab_parallel_ledger_nogate | 71/72 | 98.6% | 9.1 | 0.01239 |
| multitab_parallel_ledger_noguard | 67/72 | 93.1% | 10.0 | 0.01323 |


## Main by template (descriptive)

### add_to_cart

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 24/24 | 100.0% | 17.6 | 0.00854 |
| sequential_batch | 24/24 | 100.0% | 17.1 | 0.00802 |
| multitab_parallel | 24/24 | 100.0% | 4.9 | 0.00852 |
| multitab_parallel_ledger | 24/24 | 100.0% | 6.6 | 0.01059 |
| multitab_parallel_ledger_nobind | 24/24 | 100.0% | 6.1 | 0.01070 |
| multitab_parallel_ledger_nogate | 24/24 | 100.0% | 6.3 | 0.01020 |
| multitab_parallel_ledger_noguard | 24/24 | 100.0% | 6.5 | 0.01132 |

### add_with_options

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 24/24 | 100.0% | 28.5 | 0.01015 |
| sequential_batch | 24/24 | 100.0% | 26.6 | 0.00964 |
| multitab_parallel | 24/24 | 100.0% | 8.7 | 0.01207 |
| multitab_parallel_ledger | 24/24 | 100.0% | 9.1 | 0.01381 |
| multitab_parallel_ledger_nobind | 23/24 | 95.8% | 9.8 | 0.01457 |
| multitab_parallel_ledger_nogate | 24/24 | 100.0% | 8.9 | 0.01329 |
| multitab_parallel_ledger_noguard | 24/24 | 100.0% | 8.9 | 0.01371 |

### cheapest_in_search

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 20/24 | 83.3% | 47.1 | 0.02351 |
| sequential_batch | 16/24 | 66.7% | 47.1 | 0.02343 |
| multitab_parallel | 23/24 | 95.8% | 2.2 | 0.00304 |
| multitab_parallel_ledger | 24/24 | 100.0% | 3.7 | 0.00427 |
| multitab_parallel_ledger_nobind | 24/24 | 100.0% | 3.6 | 0.00425 |
| multitab_parallel_ledger_nogate | 23/24 | 95.8% | 3.6 | 0.00434 |
| multitab_parallel_ledger_noguard | 24/24 | 100.0% | 3.3 | 0.00359 |

### cheapest_rated_to_cart

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 24/24 | 100.0% | 20.8 | 0.00945 |
| sequential_batch | 22/24 | 91.7% | 37.0 | 0.01787 |
| multitab_parallel | 24/24 | 100.0% | 6.6 | 0.00718 |
| multitab_parallel_ledger | 24/24 | 100.0% | 7.8 | 0.00865 |
| multitab_parallel_ledger_nobind | 24/24 | 100.0% | 7.5 | 0.00839 |
| multitab_parallel_ledger_nogate | 24/24 | 100.0% | 7.8 | 0.00894 |
| multitab_parallel_ledger_noguard | 24/24 | 100.0% | 8.3 | 0.00939 |

### cheapest_search_to_cart

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 21/24 | 87.5% | 28.2 | 0.01254 |
| sequential_batch | 21/24 | 87.5% | 27.7 | 0.01245 |
| multitab_parallel | 21/24 | 87.5% | 4.9 | 0.00816 |
| multitab_parallel_ledger | 21/24 | 87.5% | 6.5 | 0.01029 |
| multitab_parallel_ledger_nobind | 21/24 | 87.5% | 6.3 | 0.01014 |
| multitab_parallel_ledger_nogate | 20/24 | 83.3% | 5.8 | 0.00975 |
| multitab_parallel_ledger_noguard | 21/24 | 87.5% | 6.8 | 0.01067 |

### count_under_price

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 18/24 | 75.0% | 42.4 | 0.02085 |
| sequential_batch | 16/24 | 66.7% | 44.9 | 0.02210 |
| multitab_parallel | 22/24 | 91.7% | 2.3 | 0.00285 |
| multitab_parallel_ledger | 24/24 | 100.0% | 3.6 | 0.00450 |
| multitab_parallel_ledger_nobind | 23/24 | 95.8% | 3.5 | 0.00404 |
| multitab_parallel_ledger_nogate | 23/24 | 95.8% | 3.5 | 0.00404 |
| multitab_parallel_ledger_noguard | 24/24 | 100.0% | 3.5 | 0.00371 |

### forum_comment

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 19/24 | 79.2% | 37.2 | 0.01470 |
| sequential_batch | 18/24 | 75.0% | 37.4 | 0.01619 |
| multitab_parallel | 21/24 | 87.5% | 13.4 | 0.01167 |
| multitab_parallel_ledger | 21/24 | 87.5% | 9.7 | 0.01268 |
| multitab_parallel_ledger_nobind | 21/24 | 87.5% | 9.9 | 0.01174 |
| multitab_parallel_ledger_nogate | 23/24 | 95.8% | 12.1 | 0.01368 |
| multitab_parallel_ledger_noguard | 19/24 | 79.2% | 14.8 | 0.01465 |

### forum_score_lookup

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 17/24 | 70.8% | 45.4 | 0.01433 |
| sequential_batch | 12/24 | 50.0% | 46.5 | 0.01507 |
| multitab_parallel | 23/24 | 95.8% | 11.4 | 0.00833 |
| multitab_parallel_ledger | 24/24 | 100.0% | 9.2 | 0.00897 |
| multitab_parallel_ledger_nobind | 24/24 | 100.0% | 8.0 | 0.00686 |
| multitab_parallel_ledger_nogate | 24/24 | 100.0% | 9.2 | 0.00853 |
| multitab_parallel_ledger_noguard | 24/24 | 100.0% | 11.4 | 0.01100 |

### highest_rated_in_search

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 17/18 | 94.4% | 35.4 | 0.01601 |
| sequential_batch | 12/18 | 66.7% | 45.3 | 0.02085 |
| multitab_parallel | 18/18 | 100.0% | 4.5 | 0.00667 |
| multitab_parallel_ledger | 18/18 | 100.0% | 5.4 | 0.00691 |
| multitab_parallel_ledger_nobind | 18/18 | 100.0% | 6.2 | 0.00876 |
| multitab_parallel_ledger_nogate | 18/18 | 100.0% | 6.0 | 0.00852 |
| multitab_parallel_ledger_noguard | 18/18 | 100.0% | 5.5 | 0.00723 |

### mixed_lookup

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 10/12 | 83.3% | 31.4 | 0.01225 |
| sequential_batch | 6/12 | 50.0% | 43.8 | 0.01851 |
| multitab_parallel | 12/12 | 100.0% | 13.5 | 0.01017 |
| multitab_parallel_ledger | 12/12 | 100.0% | 13.0 | 0.01314 |
| multitab_parallel_ledger_nobind | 12/12 | 100.0% | 8.9 | 0.00937 |
| multitab_parallel_ledger_nogate | 12/12 | 100.0% | 6.6 | 0.00760 |
| multitab_parallel_ledger_noguard | 12/12 | 100.0% | 7.5 | 0.00746 |

### most_commented_in_forum

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 8/12 | 66.7% | 51.4 | 0.03199 |
| sequential_batch | 6/12 | 50.0% | 49.2 | 0.03044 |
| multitab_parallel | 12/12 | 100.0% | 2.2 | 0.00323 |
| multitab_parallel_ledger | 12/12 | 100.0% | 3.1 | 0.00394 |
| multitab_parallel_ledger_nobind | 12/12 | 100.0% | 3.1 | 0.00372 |
| multitab_parallel_ledger_nogate | 12/12 | 100.0% | 3.2 | 0.00408 |
| multitab_parallel_ledger_noguard | 12/12 | 100.0% | 3.2 | 0.00407 |

### price_lookup

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 23/24 | 95.8% | 32.1 | 0.01634 |
| sequential_batch | 20/24 | 83.3% | 47.2 | 0.02404 |
| multitab_parallel | 24/24 | 100.0% | 3.8 | 0.00455 |
| multitab_parallel_ledger | 24/24 | 100.0% | 4.2 | 0.00544 |
| multitab_parallel_ledger_nobind | 24/24 | 100.0% | 4.9 | 0.00603 |
| multitab_parallel_ledger_nogate | 24/24 | 100.0% | 4.7 | 0.00617 |
| multitab_parallel_ledger_noguard | 24/24 | 100.0% | 4.5 | 0.00556 |

### price_to_forum

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 2/12 | 16.7% | 50.7 | 0.02263 |
| sequential_batch | 1/12 | 8.3% | 50.7 | 0.02502 |
| multitab_parallel | 10/12 | 83.3% | 17.7 | 0.02214 |
| multitab_parallel_ledger | 6/12 | 50.0% | 15.3 | 0.02361 |
| multitab_parallel_ledger_nobind | 8/12 | 66.7% | 17.7 | 0.02640 |
| multitab_parallel_ledger_nogate | 9/12 | 75.0% | 16.7 | 0.02514 |
| multitab_parallel_ledger_noguard | 7/12 | 58.3% | 17.9 | 0.02912 |

### search_chain

| Condition | Correct / episodes | Success | Calls / ep | USD / ep |
|---|---:|---:|---:|---:|
| sequential | 10/15 | 66.7% | 39.0 | 0.01866 |
| sequential_batch | 9/15 | 60.0% | 36.3 | 0.01732 |
| multitab_parallel | 11/15 | 73.3% | 30.7 | 0.01999 |
| multitab_parallel_ledger | 10/15 | 66.7% | 18.9 | 0.01091 |
| multitab_parallel_ledger_nobind | 12/15 | 80.0% | 20.1 | 0.01181 |
| multitab_parallel_ledger_nogate | 10/15 | 66.7% | 18.1 | 0.01015 |
| multitab_parallel_ledger_noguard | 12/15 | 80.0% | 21.7 | 0.01187 |

## Recorded mechanisms and failures

Counts below are automatic diagnostics, not human failure annotations. Binding blocks include missing row identifiers and occupied-tab refusals; write guards use a control-name heuristic. A block is not proof of an error prevented. The completion gate checks agent-marked rows rather than ground-truth completion.

| Condition | Wrong submitted | Turn limit | Duplicate-write episodes | Bind blocks | Gate blocks | Guard blocks |
|---|---:|---:|---:|---:|---:|---:|
| sequential | 38 | 10 | 1 | 0 | 0 | 0 |
| sequential_batch | 47 | 31 | 1 | 0 | 0 | 0 |
| multitab_parallel | 13 | 3 | 0 | 0 | 0 | 0 |
| multitab_parallel_ledger | 15 | 2 | 0 | 22 | 0 | 2 |
| multitab_parallel_ledger_nobind | 14 | 1 | 0 | 0 | 0 | 3 |
| multitab_parallel_ledger_nogate | 13 | 2 | 0 | 23 | 0 | 12 |
| multitab_parallel_ledger_noguard | 16 | 0 | 0 | 22 | 1 | 0 |

## Actual use of batching (descriptive)

Batching is permitted rather than forced. Count executed browser-action events grouped by model turn. The single-tab batch condition rarely uses the capability, so it is a control for enabling batching under this prompt, not a comparison with matched batching behavior.

| Condition | Episodes using >1 action in a turn | Browser-action turns | Turns with >1 action |
|---|---:|---:|---:|
| sequential | 0/285 | 9731 | 0 |
| sequential_batch | 45/285 | 10782 | 140 |
| multitab_parallel | 199/285 | 1796 | 676 |
| multitab_parallel_ledger | 216/285 | 1387 | 689 |
| multitab_parallel_ledger_nobind | 209/285 | 1375 | 679 |
| multitab_parallel_ledger_nogate | 209/285 | 1361 | 632 |
| multitab_parallel_ledger_noguard | 214/285 | 1569 | 721 |

## Interpretation limits

Main wall times share an eight-episode queue and are not latency evidence. The separate 54-episode timing phase runs one episode at a time; see results.md. Its six instances give limited generality, and timing includes failed episodes.

These are real, locally hosted Magento/Postmill sites with custom task templates; this is not a new official WebArena-Verified evaluation. Only N=4 and N=8 are tested, so no extrapolated crossover threshold is established. Second-model evidence is limited to 28 instances. One isolated factory-image books-page count mismatch was documented; none of the tasks visits that forum. See environment_validation.json and the execution log.
