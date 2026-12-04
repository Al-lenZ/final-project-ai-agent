# Results

All results of the project. The [README](../README.md) has the summary. Method: [docs/method.md](../docs/method.md). Commands to regenerate every number: [docs/reproduce.md](../docs/reproduce.md). Figures are regenerated with `uv run --with matplotlib python -m multitab.figures` (needs the raw traces).

**Reading the two experiment sets.** Sections 5.1–5.12 and the figures retain the original
experiments. [Section 5.13](#513-supplemental-controls-and-cross-model-validation) adds the
separate N = 4/8 control study, strong-baseline ledger ablations, and matched GLM validation;
section 5.8 also reports its independent timing run. Different task subsets and explicit
action caps mean that old and new success rates must not be pooled or treated as a
before/after change. The original WebArena-Verified anchor remains separate from both
custom-suite studies. Detailed supplemental artifacts: [analysis](supplement_v3/analysis.md),
[phase tables](supplement_v3/results.md), and [cost/cleanup record](supplement_v3/costs.md).

![Success by N](figures/success_by_n.png)

![Wall time by N, controlled run](figures/timing_by_n.png)

![Failure types](figures/failure_types.png)


All numbers in 5.1–5.5 are DeepSeek-V4.1-Flash with 30,000-character observations. Wall time is **confounded**: several runs shared Sail at the same time, so treat it as rough.

### 5.1 Main grid: success, cost, and time by condition

2,004 episodes: 167 instances × 4 conditions × 3 repetitions.

| Condition | Success | Recall | Wall time | LLM calls | USD / episode | Peak prompt | Submitted but wrong |
|---|---:|---:|---:|---:|---:|---:|---:|
| sequential | 84% (423/501) | 0.90 | 166 s | 24.8 | $0.011 | 22k | 10% |
| multitab | 93% (467/501) | 0.97 | 126 s | 16.5 | $0.009 | 72k | 4% |
| multitab_parallel | **97%** (486/501) | **0.99** | **73 s** | **7.2** | **$0.006** | 84k | 2% |
| orchestrated | 92% (460/501) | 0.97 | 124 s | 32.2 | $0.011 | 19k | 4% |

Difference from `sequential`, paired by instance (95% bootstrap CI, 2,000 draws):

| Condition | All | Read | Read-then-write | Write |
|---|---|---|---|---|
| multitab | **+8.8** [+5.0, +12.8] | **+8.4** [+3.7, +13.2] | **+17.6** [+6.9, +28.4] | +2.4 [−3.2, +9.5] |
| multitab_parallel | **+12.6** [+8.6, +16.8] | **+12.1** [+7.7, +16.8] | **+22.5** [+10.8, +36.3] | **+5.6** [+0.8, +11.9] |
| orchestrated | **+7.4** [+3.4, +11.2] | **+11.7** [+6.6, +16.8] | **+7.8** [+1.0, +15.7] | −2.4 [−9.5, +4.8] |

Bold: the CI excludes 0.

### 5.2 Success by fan-out N

| N | sequential | multitab | multitab_parallel | orchestrated |
|---:|---:|---:|---:|---:|
| 1 | 91% | 97% | 97% | 92% |
| 2 | 91% | 95% | 99% | 94% |
| 4 | 77% | 93% | 97% | 91% |
| 8 | 83% | 90% | 96% | 90% |

At N = 8, `multitab_parallel` averages 115 s and 9 calls per episode, against 320 s and 47 calls for `sequential`.

**H2 (the orchestrator overtakes one agent at large N): not observed.** The fitted crossover points have CIs that span several orders of magnitude, i.e. the curves do not cross within N ≤ 8. Single-agent contexts peak at 84k tokens at N = 8 and the model still copes.

### 5.3 Where conditions differ: templates and site mix

| Group | sequential | multitab | multitab_parallel | orchestrated |
|---|---:|---:|---:|---:|
| `price_to_forum` (cross-site, read-then-write) | 8% | 75% | **96%** | 33% |
| `mixed_lookup` (cross-site read) | 67% | 72% | **100%** | **100%** |
| `most_commented_in_forum` | 71% | 96% | 100% | 100% |
| `cheapest_in_search` | 86% | 93% | 100% | 100% |
| `forum_comment` | 81% | 88% | **98%** | 83% |
| `search_chain` (dependency control) | 78% | 89% | 81% | 89% |
| all cross-site | 33% | 74% | **98%** | 62% |
| all `similar` | 92% | 97% | 98% | 96% |
| all `diverse` | 88% | 94% | 98% | 93% |

- **Cross-site tasks separate the conditions most.** Sequential nearly always fails `price_to_forum`. The orchestrator also does badly there (33%, $0.040 and 110 calls per episode): the prices one sub-agent reads must reach the sub-agent that posts them.
- **The dependency control behaves as expected.** On `search_chain` the parallel prompt no longer helps (81% vs 78% sequential), because each step needs the previous answer.
- **H3 (look-alike pages cause confusion): not observed.** `similar` is not harder than `diverse`.
- The remaining templates are at 86–100% in every condition.

### 5.4 Subtask ledger

Same instances at N = 4 and 8 (95 instances × 3 reps); baselines are the matching main-grid episodes.

This original experiment adds the ledger to plain `multitab` and `orchestrated`, not to
the strongest `multitab_parallel` prompt. Its tables below are unchanged. The follow-up
in section 5.13 tests that stronger baseline in a fresh, separately analyzed grid and
does not find an additional ledger benefit.

| | without ledger | with ledger | Paired difference (95% CI) |
|---|---:|---:|---|
| multitab | 91.6% (261/285) | **96.1%** (274/285) | **+4.6** [+1.8, +7.7] |
| orchestrated | 90.5% (258/285) | 87.7% (250/285) | −2.8 [−6.3, +0.7] |

With the ledger, `multitab` goes from 67% to 92% on cross-site tasks and from 89% to 97% on read tasks. Submitted-but-wrong drops from 17 to 7 episodes. On the orchestrator, read-then-write success drops (80% → 68%).

How often each mechanism refused an action:

| Mechanism | multitab_ledger | orchestrated_ledger |
|---|---:|---:|
| tab binding | 118 | 3 |
| completion gate | **0** | **0** |
| write guard | 6 | 63 |

- Binding refusals include missing row identifiers as well as attempts to use a tab owned by another unfinished row. The refusal count alone does not measure how many wrong-tab errors were prevented.
- In the orchestrator, the write guard mostly refuses legitimate re-dispatches, which hurts read-then-write tasks. Duplicate writes go from 2 to 0.
- The completion gate never fired: agents always marked every row done before submitting.

**Ablations.** Each removes one mechanism; difference from the full ledger, paired by instance (95 instances). `nobind` and `noguard` have 3 repetitions (285 episodes each); `nogate` has 1, because the gate never fired, so it serves as a placebo control.

| Ablation | Reps | Success | Difference (95% CI) |
|---|---:|---:|---|
| multitab_ledger (full) | 3 | 96.1% | — |
| multitab_ledger_nobind | 3 | 90.9% | **−5.3 [−8.8, −1.8]** |
| multitab_ledger_noguard | 3 | 91.2% | **−4.9 [−8.1, −2.1]** |
| multitab_ledger_nogate (placebo) | 1 | 89.5% | −6.7 [−12.3, −1.8] |
| orchestrated_ledger (full) | 3 | 87.7% | — |
| orchestrated_ledger_noguard | 3 | 87.0% | −0.7 [−4.6, +3.2] |
| orchestrated_ledger_nogate (placebo) | 1 | 84.2% | −3.5 [−9.5, +2.1] |

- For the original plain `multitab` agent, removing tab binding or the write guard is associated with about a 5-point loss, with CIs that exclude 0. Each gap is roughly as large as the full +4.6-point ledger gain; these results are not additive effects or evidence that both mechanisms are needed for every agent. The strong-baseline follow-up in section 5.13 does not reproduce a component benefit.
- For the orchestrator, removing the guard changes nothing, which fits the ledger not helping it at all.
- Caveat: the 1-repetition placebo (`nogate`, identical behaviour to the full ledger) also differs by −6.7. A single repetition is noisy, and part of the 3-repetition gaps may come from run-to-run drift; the 3-repetition CIs are narrower and should be preferred.

### 5.5 Cost and spend

The following table retains the original runs and their original approximate total.
Supplemental spending is recorded separately below.

| Run | Model | Episodes | USD |
|---|---|---:|---:|
| Main grid, shop (`main_v3_deepseek`) | DeepSeek | 1,404 | $12.02 |
| Main grid, forum + cross-site (`main_forum_deepseek`) | DeepSeek | 600 | $6.75 |
| Ledger + ablations (`ledger_deepseek`) | DeepSeek | 1,615 | $21.75 |
| Oracle split (`oracle_deepseek`) | DeepSeek | 270 | $4.11 |
| Controlled timing (`timing_deepseek`) | DeepSeek | 144 | $1.76 |
| Anchor, WebArena-Verified (`anchor_wav_deepseek`, plus `_v1`) | DeepSeek | 504 | $3.82 |
| Pilots and smoke tests | DeepSeek | | $8.37 |
| Pilots | Kimi-K3 | 176 | $136.67 |
| Pilots | GLM-5.3-Flash | 159 | $8.90 |
| Full-observation search (`search_glm_fullobs`) | GLM-5.3-Flash | 40 | $0.38 |
| Pilot (dropped) | Gemma 12B | 6 | $0.22 |
| **Total** | | | **≈ $205** |

Original costs come from each run's `ledger.jsonl` (`multitab.export`). The original allocation was Sail $500 and Fireworks $200; the original runs used about $205 on Sail and no Fireworks credit. Kimi is not used after the pilots because of its cost (13–25× DeepSeek per episode in the pilot).

The supplemental work adds **$27.7367 in recorded-token Sail estimates**, including its
probe, systems pilot, smoke, main grid, timing, and GLM validation, plus **$7.71 in estimated
AWS compute/disk/IP costs**. Its separately authorized ceilings were $100 Sail and $50 AWS.
These are not invoice totals: Sail uses reported token usage and frozen route prices,
some canceled in-flight pilot calls may be unrecorded, and the AWS estimate excludes
taxes/credits and minor network charges. See [the cost record](supplement_v3/costs.md).
The completed results were backed up and verified before the temporary EC2, root disk,
security group, and key pair were deleted; the cloud `.env` was removed before termination.

### 5.6 Pilot (3 models, truncated observations)

The pilot ran 5 shop templates at N ∈ {4, 8, 16}, 1 repetition, 12,000-character observations: 369 clean episodes. Full tables: [reports/clean_analysis.md](clean_analysis.md).

| Model | sequential | multitab | multitab_parallel | orchestrated |
|---|---:|---:|---:|---:|
| DeepSeek-V4.1-Flash, all templates | 74% | **85%** | 79% | 68% |
| Kimi-K3, all templates | 71% | **85%** | 76% | 76% |
| GLM-5.3-Flash, all templates | 81% | **92%** | 88% | 86% |
| DeepSeek, keyword search | 20% | 50% | 30% | 30% |
| Kimi, keyword search | 20% | 50% | 20% | 40% |
| GLM, keyword search (30 of 40 episodes) | 22% | 29% | 43% | 0% |

Keyword search looked hard in the pilot mainly because of truncation. With full observations, DeepSeek reaches 86% / 93% / 100% / 100% on the same template (section 5.3). GLM with full observations (`results/search_glm_fullobs`, 40 episodes, $0.38) reaches 100% / 90% / 90% / 90% (sequential / multitab / multitab_parallel / orchestrated), so its low pilot scores also came from truncation.

### 5.7 Summary of findings

The original results below remain part of the evidence; items 6, 13, and 14 state how
the supplemental controls limit their interpretation. Benefits are measured on these
custom shop/forum tasks, not established for arbitrary websites or models.

1. **Parallel tabs help on the original DeepSeek grid.** All three parallel conditions beat `sequential` with CIs that exclude 0; the largest gains are on read-then-write and cross-site tasks. The separate supplemental DeepSeek grid also supports a success benefit (section 5.13).
2. **One agent told to parallelize is the best original-grid condition.** `multitab_parallel` is the most accurate (97%), uses the fewest calls (7.2), and is cheapest ($0.006) per episode; its original main-grid wall time is 73 s but confounded. Controlled speed evidence is in section 5.8. In the pilot it was not the best condition, because truncated pages forced it to scroll.
3. **Orchestration keeps prompts short (19k vs 84k peak) but costs the most calls**, and it struggles when one subtask's result feeds another (cross-site `price_to_forum`).
4. **H4 (parallelism causes confident but incomplete answers) is reversed.** Submitted-but-wrong is highest in `sequential` (10%) and lowest in `multitab_parallel` (2%).
5. **No evidence for H2 (crossover) or H3 (similar pages) at N ≤ 8.**
6. **Ledger evidence depends on the baseline.** The original plain `multitab` gains +4.6 points and loses about 5 points when binding or the write guard is removed; the orchestrator does not improve (section 5.4). Adding the ledger to the stronger `multitab_parallel` baseline in the new grid gives −0.35 points [−3.16, +2.11], with no established component benefit (section 5.13). This supports a baseline-specific finding, not a general claim that the ledger is necessary.
7. **Agents look for shortcuts.** In the pilot every GLM keyword-search episode tried the shop's API and was blocked.
8. **DeepSeek is faster in controlled runs.** The original study gives a parallel/sequential time ratio of 0.37 and orchestrated/sequential ratio of 0.53. A separate six-instance supplemental study gives 0.17 for parallel/sequential and 0.19 for parallel/single-tab-batch (section 5.8). The subsets differ, so these ratios do not show that speedup increased between runs.
9. **On the official WebArena-Verified shopping tasks the agent scores 57% (sequential) and 60% (multitab_parallel)**; the difference is not significant. That is in the range of published WebArena-Verified overall scores (27–69%), which are not directly comparable (section 5.9).
10. **The orchestrator is not limited by its decomposition.** Giving it the correct split adds +1.5 points (not significant), and most of its read-task failures are workers' execution errors rather than merge errors (section 5.10).
11. **AI-labelled failure proportions remain provisional.** The original AI labels assign tab and multi-item causes to about a fifth of sampled failures in each single-agent condition and 36% in the orchestrator. These numerical results are retained in section 5.11, but a separate evidence-linked AI review agrees on only 39% of cases (section 5.14). They do not establish the true prevalence of tab-specific errors or that parallel tabs introduce none; human adjudication remains necessary.
12. **An offline adaptive fork policy adds little on the original DeepSeek grid.** "Parallel unless the steps depend on each other" reaches 97.4%, against 97.0% for always-parallel and an upper bound of 98.8%. A per-template learned policy does worse (96.8%) (section 5.12). This does not establish an online or cross-model policy result.
13. **Enabling single-tab batching does not match parallel tabs under the tested prompt.** The supplemental parallel-minus-batch success difference is +21.75 points [+16.14, +27.37]. However, single-tab batching is rarely used, so the control does not fully isolate retained tab state from batching behavior (section 5.13).
14. **A model-independent success benefit is not established.** On 28 matched instances, GLM parallel minus sequential is 0.00 points [−5.95, +5.95], and ledger minus parallel is +2.38 [−2.38, +7.14]. Both intervals include zero. This is limited second-model evidence, not proof of equivalence or of zero effect (section 5.13).

### 5.8 Controlled timing (H1)

`results/timing_deepseek`: 18 instances (`price_lookup`, `cheapest_in_search`, `add_to_cart`, `forum_score_lookup`, `price_to_forum`; N = 2 and 8; seed 0) × 4 conditions × 2 reps = 144 episodes, run one at a time with nothing else on Sail. Wall time therefore equals the critical path (LLM latency plus browser time, no queueing); the LLM-only column leaves out browser time.

| Condition | Success | Median s (all) | N = 2 | N = 8 | LLM-only (all) | Time vs sequential, paired (95% CI) |
|---|---:|---:|---:|---:|---:|---|
| sequential | 83% | 125 | 62 | 368 | 97 | 1× |
| multitab | 100% | 90 | 60 | 149 | 67 | 0.69× [0.46, 1.01] |
| multitab_parallel | 100% | **54** | 38 | **57** | 34 | **0.37× [0.24, 0.56]** |
| orchestrated | 94% | 63 | 54 | 63 | 47 | 0.53× [0.30, 0.96] |

Ratios are geometric means over instances of each condition's mean time divided by `sequential`'s (`multitab.timing`). At N = 8, `sequential` takes about 6 minutes and `multitab_parallel` under 1 minute. Parallel conditions stay nearly flat from N = 2 to N = 8, while `sequential` grows about 6×. The plain `multitab` speedup is not significant (CI reaches 1).

**Supplemental timing with a batching control.** A separate EC2 run uses six fixed
instances (`price_lookup`, `cheapest_in_search`, and `add_to_cart`, each at N = 4 and 8),
three conditions, and three repetitions: 54 episodes. Episode concurrency is one, with
no other Sail jobs from this experiment. All valid failures are included.

| Supplemental DeepSeek condition | Success | Median wall s | Time vs sequential (95% CI) |
|---|---:|---:|---|
| sequential | 94.4% (17/18) | 211.0 | 1× |
| sequential_batch | 88.9% (16/18) | 199.1 | 0.86× [0.62, 1.10] |
| multitab_parallel | 94.4% (17/18) | 38.6 | 0.17× [0.10, 0.26] |

Parallel/single-tab-batch time is **0.19× [0.13, 0.30]**. Supplemental ratios use mean
log wall time across repetitions per instance, exponentiate the paired difference,
and bootstrap the six instances. They are not ratios of the displayed medians.
With only six task instances from three templates, generality is limited; these are
DeepSeek timings, not GLM timings. The original 18-instance study and this six-instance
study have different task sets and execution environments. Their ratios must not be
read as a before/after improvement. The eight-episode-concurrent supplemental main
and GLM runs do not provide controlled latency comparisons. See
[phase tables](supplement_v3/results.md#timing) and section 5.13 for setup and scope.

### 5.9 External anchor: official WebArena-Verified shopping tasks

Full write-up: [reports/anchor_webarena.md](anchor_webarena.md). `results/anchor_wav_deepseek`: 126 official shopping tasks (81 `retrieve`, 45 `navigate`; 15 of them have `NOT_FOUND` as the expected answer) × 2 conditions × 1 rep = 252 episodes, DeepSeek, scored by the official `webarena-verified==1.2.3` evaluator. About $1.95.

| Condition | All | retrieve | navigate | unachievable | Median s | LLM calls | $/ep |
|---|---:|---:|---:|---:|---:|---:|---:|
| sequential | 57.1% (72/126) | 59.3% | 53.3% | 46.7% | 104 | 16.2 | 0.0069 |
| multitab_parallel | 60.3% (76/126) | 66.7% | 48.9% | 60.0% | 63 | 13.7 | 0.0086 |

Paired difference (`multitab_parallel` − `sequential`): +3.2 points [−4.8, +11.1] (bootstrap over tasks; 14 tasks won, 10 lost). These tasks are mostly single-item, so parallel tabs are not expected to help much; the anchor mainly shows the agent and harness are in a normal range on an external benchmark, not that multi-tab wins there.

Failures (sequential / parallel): wrong value or status 28 / 20; navigation tasks that end on a page with the same content but a different URL (for example a filter URL `electronics.html?cat=60` instead of `electronics/headphones.html`), which the official network check counts as wrong, 18 / 21; turn limit without an answer 5 / 8. Three episodes (tasks 24 and 235) answer `SUCCESS` where the expected status is `NOT_FOUND`; the evaluator then raises `Schema type must be 'array', got: 'null'` and scores 0, which is the right outcome. The log prints these tracebacks; they are not harness errors.

A first run (`results/anchor_wav_deepseek_v1`, 52.4% / 49.2%) used a prompt that let 16 episodes submit the task's own object (`{"min": ..., "max": ...}`) without the required `task_type` / `status` / `retrieved_data` wrapper. The prompt was fixed and all 252 episodes rerun; the table above is the rerun.

**Next to published results.** As of 2026-11-10 we found no published per-site (shopping) WebArena-Verified scores: the [repository](https://github.com/ServiceNow/webarena-verified) and [documentation](https://servicenow.github.io/webarena-verified/v1.2.3/) report none, and the [paper](https://openreview.net/forum?id=94tlGxmqkN) (NeurIPS 2025 SEA workshop) was not readable without an OpenReview login. The only public numbers are overall scores from model cards, collected by [BenchLM](https://benchlm.ai/benchmarks/webArenaVerified) without the subset or scaffold:

| Agent | Tasks | Score |
|---|---|---:|
| Muse Spark 1.1 | WebArena-Verified, all sites (subset not stated) | 69.0% |
| Qwen3.8 Max | same | 66.8% |
| Qwen3.8-27B | same | 64.8% |
| LFM3-1.7B | same | 38.4% |
| LFM2.5-24B-A2B | same | 26.8% |
| **ours, DeepSeek flash, `sequential`** | shopping, retrieve + navigate (126) | **57.1%** |
| **ours, DeepSeek flash, `multitab_parallel`** | same | **60.3%** |
| ours, `sequential` / `multitab_parallel` | the 35 of these tasks in the official Hard subset | 48.6% / 57.1% |

These rows are not directly comparable: the published ones cover all six sites and include `mutate` tasks, and their prompts, observations, and step budgets are not stated. What the comparison supports is narrower: a cheap model in our harness, scored by the official evaluator, lands in the same range as recent published agents, so our harness does not handicap the agent and our in-suite numbers come from a working agent. The Hard subset slice (35 tasks) shows the same order of conditions.

### 5.10 Oracle split: does the planner's decomposition limit the orchestrator?

`results/oracle_deepseek`: `orchestrated_oracle` receives the task's correct subtask split before its first turn (N = 4, 8, no `search_chain`, 3 reps, 270 episodes, $4.11), compared with `orchestrated` on the same instances (`multitab.oracle`).

| | orchestrated (own split) | orchestrated_oracle | Paired difference (95% CI) |
|---|---:|---:|---|
| All | 91% (246/270) | 93% (250/270) | +1.5 [−1.9, +4.8] |
| N = 4 | 90% | 92% | |
| N = 8 | 92% | 93% | |
| read | 96% | 99% | |
| read-then-write | 80% | 82% | |
| `price_to_forum` (cross-site) | 33% (4/12) | 33% (4/12) | |

The correct split helps little and not significantly; LLM calls and cost are about the same (43 calls, $0.015 per episode). The orchestrator's planner already splits these tasks well. Its weak spot, the cross-site `price_to_forum` task, stays at 33% even with the correct split, so the problem there is carrying one subtask's result into the next, not decomposition.

On read tasks the analysis also re-merges the workers' own reports with the correct rule (oracle merge) to separate merge errors from execution errors. `orchestrated`: 9 failures of 273, 2 from merging and 7 from execution. `orchestrated_oracle`: 1 and 1. Most orchestrator failures come from workers, not from the planner's merge. An oracle-merge condition was not run online; this offline re-merge stands in for it.

### 5.11 Failure taxonomy

Codebook: [docs/failure_codebook.md](../docs/failure_codebook.md). It has 11 labels: 5 tab and multi-item labels (`cross_item_confusion`, `wrong_tab_action`, `item_dropped`, `merge_error`, `duplicate_write`) and 6 general ones. Code: `src/multitab/failures.py`. Each failed episode gets one primary label: the earliest failure that explains the outcome.

**Automatic labels, all 168 main-grid failures.** They come from the checker's per-item results and from the pages, typed text, and messages in the trajectory.

| Primary label | sequential | multitab | multitab_parallel | orchestrated |
|---|---:|---:|---:|---:|
| cross_item_confusion (tab) | 4 | 3 | 3 | 3 |
| item_dropped (tab) | 5 | 0 | 0 | 0 |
| merge_error (tab) | 0 | 0 | 0 | 2 |
| duplicate_write (tab) | 0 | 1 | 0 | 3 |
| misread_value | 30 | 11 | 8 | 7 |
| dependency_error | 12 | 4 | 0 | 1 |
| navigation_failure | 0 | 1 | 0 | 2 |
| budget_exhausted (turn limit) | 27 | 14 | 4 | 23 |
| **failures / episodes** | 78 / 501 | 34 / 501 | 15 / 501 | 41 / 501 |

**LLM labels, 100 sampled failures.** The sample has 28 sequential, 29 multitab, 15 multitab_parallel (all of its failures), and 28 orchestrated episodes, drawn with seed 0. The labeller is DeepSeek reading the codebook and a compact trajectory; it cost $0.20.

| Primary label | sequential | multitab | multitab_parallel | orchestrated |
|---|---:|---:|---:|---:|
| cross_item_confusion (tab) | 3 | 2 | 1 | 1 |
| item_dropped (tab) | 3 | 2 | 0 | 1 |
| merge_error (tab) | 0 | 0 | 1 | 3 |
| duplicate_write (tab) | 0 | 1 | 1 | 5 |
| misread_value | 7 | 6 | 6 | 7 |
| constraint_violation | 1 | 3 | 1 | 1 |
| dependency_error | 0 | 0 | 1 | 1 |
| navigation_failure | 11 | 11 | 3 | 6 |
| budget_exhausted | 3 | 3 | 0 | 3 |
| other | 0 | 1 | 1 | 0 |
| tab-label share | 21% | 17% | 20% | 36% |

- **Tab failures are a minority, and parallel tabs do not add them.** Tab labels make up about a fifth of the failures in the three single-agent conditions, sequential included, where items get mixed up within one context. In the absolute numbers they are rare in every condition: at most about 13 of 501 episodes.
- **The orchestrator's tab failures come from coordination.** It has the most tab labels (36%), mostly `duplicate_write` (5) and `merge_error` (3): sub-agents redo each other's writes, or the planner loses a correct report. This matches the ledger results (section 5.4), where the write guard mostly fires in the orchestrator.
- **The main failure modes are general.** The most common are getting stuck (navigation, or running out of turns) and misreading a value. They account for about two thirds of failures in every condition.

**Agreement between the LLM and the automatic labels:** 34%, κ = 0.23 on the 11 labels. Most disagreements are turn-limit episodes: the automatic labeller can only say `budget_exhausted`, while the LLM, as the codebook asks, separates being stuck (`navigation_failure`) from running out while still making progress. With those two labels merged, agreement is 54% and κ = 0.37.

The first LLM pass returned no answer for 48 episodes, because reasoning used up the 4,096-token output budget. Those 48 were relabelled with a 16,384-token budget.

**Not done yet:** hand labels from two annotators (columns in `reports/failure_labels/sheet.csv`, one trajectory file per episode). `python -m multitab.failures agree reports/failure_labels` then reports annotator-annotator, annotator-LLM, and annotator-auto κ. Until then, the LLM labels are unvalidated.

**Later evidence qualification.** The original tables and proportions above are preserved.
The separate 100-case AI review in section 5.14 has only 39% agreement with these AI labels
and identifies task-spec ambiguities. The sampled label shares therefore remain provisional;
they do not establish population error rates or prove that wrong-tab failures are absent.

### 5.12 Adaptive fork policy (offline)

A fork policy picks one condition per task instance, using only what is known before the run: template, kind, N, whether steps depend on each other, and sites. Every main-grid instance ran under all four conditions, so `multitab.policy` scores a policy at no cost. Its score is the mean over instances of the chosen condition's success (averaged over the 3 repetitions), together with that condition's cost and time.

- **fixed:** always the same condition.
- **rule:** written down before looking at results. Use `multitab_parallel` unless the steps depend on each other; then use `multitab`, so each step can read the previous result in context.
- **learned:** per template, the condition with the best success on the other instances of that template (leave-one-instance-out).
- **oracle:** the best condition per instance in hindsight. This is an upper bound and is biased upward, because it picks the luckiest of four noisy 3-repetition means.

All 167 instances:

| Policy | Success | $/ep | Median s | Conditions chosen |
|---|---:|---:|---:|---|
| fixed: sequential | 84.4% | 0.0106 | 135 | sequential 167 |
| fixed: multitab | 93.2% | 0.0093 | 89 | multitab 167 |
| fixed: multitab_parallel | 97.0% | 0.0064 | 58 | multitab_parallel 167 |
| fixed: orchestrated | 91.8% | 0.0112 | 82 | orchestrated 167 |
| rule: parallel unless dependent | **97.4%** | 0.0065 | 58 | multitab_parallel 158, multitab 9 |
| learned per template | 96.8% | 0.0072 | 67 | mixed (93 / 27 / 24 / 23) |
| oracle per instance (upper bound) | 98.8% | 0.0053 | 57 | mixed |

Subsets where the choice could matter:

| Subset | sequential | multitab | multitab_parallel | orchestrated | rule | learned |
|---|---:|---:|---:|---:|---:|---:|
| dependent steps (`search_chain`, 9) | 77.8% | **88.9%** | 81.5% | **88.9%** | 88.9% (multitab) | 88.9% (orchestrated) |
| cross-site (14) | 33.3% | 73.8% | **97.6%** | 61.9% | 97.6% | 97.6% |
| N = 8 (45) | 83.0% | 89.6% | **95.6%** | 90.4% | 95.6% | 94.1% |

- **There is little left to adapt.** `multitab_parallel` is the best fixed condition on every subset except dependent tasks, and it is within 1.8 points of the per-instance upper bound.
- **The rule beats always-parallel by +0.4 points**, paired 95% CI [0.0, +1.0]. It differs on only 2 instances, so this is not evidence of a gain.
- **On dependent tasks, the rule's switch to one multi-tab agent is the right call:** 88.9% vs 81.5% for always-parallel. With 9 instances this is suggestive only.
- **The learned policy is worse than the simple rule** (96.8%) and costs more. Per-template choices fit noise in templates where all conditions are near 100%.
- **Practical takeaway:** parallelize by default, and use one multi-tab agent when a step needs the previous step's result. No learned policy is needed at this task difficulty. The policy was not run online; at these differences, an online run would not separate it from always-parallel.

### 5.13 Supplemental controls and cross-model validation

This follow-up tests whether enabling batching is sufficient, whether the ledger adds
value to the strongest parallel-prompt baseline, and whether success benefits extend
to a second model. It uses the same Magento shop, Postmill forum, and custom task
templates as the original study; it does not add a new official benchmark evaluation.

#### Setup and separation from the original runs

- **DeepSeek main grid:** all 95 existing N = 4/8 instances, 14 templates, seven conditions,
  three repetitions per cell: **1,995 episodes**. Conditions are the three non-ledger
  rows below, full `multitab_parallel_ledger`, and three one-component removals.
- **GLM validation:** one instance per template × N, selected before observing outcomes
  (seed 20261110): 28 instances × three conditions × three repetitions = **252 episodes**.
  The corresponding 28 DeepSeek instances are used for the model comparison.
- **Independent DeepSeek timing:** six instances × three conditions × three repetitions
  = **54 episodes**, reported in section 5.8. There are **2,301 substantive episodes** in
  total, plus seven software smoke episodes that are not used for inference.
- All conditions receive **`8*N+4` model turns and `8*N+4` browser-action attempts**, with
  30,000-character observations. Navigation, click, typing, selection, and back attempts
  count; tab management and ledger updates do not count as browser actions. Single-tab
  batching permits up to eight calls per turn, executes them sequentially in one tab,
  and observes the page after the batch. Equal ceilings do not imply equal realized
  model calls, tokens, or spending.
- The job schedule is shuffled with seed 20261110. Main and GLM episode concurrency is
  eight; timing concurrency is one. Three repetitions are stochastic runs, not three
  explicitly set model decoding seeds. Success requires a correct check and submission.
  Incorrect submissions and turn-limit failures are retained; the complete v3 grids
  have no infrastructure/budget/crashed exclusions.
- Paired 95% bootstrap intervals average the repetitions within each task instance,
  then resample instances (2,000 draws, seed 20261110). The independent units are 95 main
  or 28 validation instances, not 285 or 84 episodes per condition. Intervals are
  pointwise and are not adjusted for multiple comparisons.

The new grid uses explicit browser-action caps and a restricted task set in a fresh
execution environment. It is analyzed separately from the original 167-instance grid
and the original plain-`multitab` ledger experiment, even where task IDs overlap. The
old 97.0% and new 94.4% parallel rates are not a direct performance-change comparison.
All 104 partial v2 main episodes plus its seven smoke episodes are retained together
as a systems pilot and excluded in full from v3 inference; the concurrency amendment
and frozen schedules are recorded in [the execution plan](../docs/supplement_aws_v3.md).

Environment validation found one factory-image discrepancy: a `/f/books` post has
0 comments rather than the committed count of 3. No source or supplemental task
references that forum. The exact exception was independently rechecked, with no
ground-truth or site edit to force a match; see
[the validation finding](../docs/supplement_aws_v3.md#environment-validation-finding).

#### DeepSeek: batching and the strong baseline

| Condition | Correct / episodes | Success | Mean LLM calls | Mean USD / episode |
|---|---:|---:|---:|---:|
| sequential | 237/285 | 83.2% | 35.1 | 0.01579 |
| sequential_batch | 207/285 | 72.6% | 38.7 | 0.01787 |
| multitab_parallel | 269/285 | 94.4% | 8.2 | 0.00856 |
| multitab_parallel_ledger | 268/285 | 94.0% | 7.8 | 0.00939 |
| multitab_parallel_ledger_nobind | 270/285 | 94.7% | 7.7 | 0.00930 |
| multitab_parallel_ledger_nogate | 270/285 | 94.7% | 7.7 | 0.00927 |
| multitab_parallel_ledger_noguard | 269/285 | 94.4% | 8.4 | 0.00983 |

| Paired contrast | Success difference, points (95% CI) |
|---|---|
| sequential_batch − sequential | −10.53 [−15.44, −5.61] |
| multitab_parallel − sequential | +11.23 [+6.67, +16.14] |
| multitab_parallel − sequential_batch | +21.75 [+16.14, +27.37] |
| full parallel ledger − multitab_parallel | −0.35 [−3.16, +2.11] |

Parallel tabs retain a DeepSeek success advantage under these shared ceilings. However,
single-tab batching is **permitted, not forced**: only 45/285 batch-condition episodes
execute more than one browser action in a turn, and only 140/10,782 browser-action turns
do so. Ordinary parallel tabs batch in 199/285 episodes and 676/1,796 action turns.
Thus the result shows that enabling batching under this prompt does not match the
parallel scaffold; it does not isolate the causal contribution of retained tab state,
actual concurrency, or the model's choice to batch. Main-grid wall times are omitted
as latency evidence because episodes share a queue; use section 5.8 instead.

#### Ledger: scope of the original positive result

The original ledger adds +4.6 points to plain `multitab` (section 5.4). In this new grid,
adding it to the stronger `multitab_parallel` baseline gives −0.35 points with an
interval spanning zero. The component removals also have intervals spanning zero:

| Removal from full parallel ledger | Success difference, points (95% CI), 95 paired instances |
|---|---|
| no binding | +0.70 [−2.11, +3.86] |
| no completion gate | +0.70 [−1.40, +3.16] |
| no write guard | +0.35 [−2.11, +2.81] |

The original positive result remains evidence for its tested baseline. The follow-up
does not establish an incremental ledger or component benefit on the strong parallel
baseline, and does not prove that the ledger has zero effect in every setting.

In the full-ledger condition, binding blocks 22 actions, the completion gate blocks
zero submissions, and the write guard blocks two actions. Binding counts include
missing row identifiers and occupied-tab refusals; write detection is a control-name
heuristic. Both ordinary parallel and full-ledger conditions have zero checker-detected
duplicate-write episodes. A refusal is not evidence that an otherwise incorrect write
was prevented, and a gate that never fired provides no observed rescue mechanism.
The gate checks agent-marked row status rather than ground-truth completion. These are
automatic diagnostics, not new human failure annotations.

#### Second model: compare the same 28 instances

Each cell below contains the same 28 task instances × three repetitions. The DeepSeek
column is restricted to that subset of the new main grid, not its 95-instance average.

| Condition | Matched DeepSeek success | GLM-5.3-Flash success |
|---|---:|---:|
| sequential | 79.8% (67/84) | 89.3% (75/84) |
| multitab_parallel | 96.4% (81/84) | 89.3% (75/84) |
| multitab_parallel_ledger | 90.5% (76/84) | 91.7% (77/84) |

| Paired contrast | Matched DeepSeek difference, points (95% CI) | GLM difference, points (95% CI) |
|---|---|---|
| parallel − sequential | +16.67 [+7.14, +28.57] | 0.00 [−5.95, +5.95] |
| full ledger − parallel | −5.95 [−13.10, +0.00] | +2.38 [−2.38, +7.14] |

GLM does not establish a parallel success improvement or an additional ledger benefit
on this sample. This limits a claim of model-independent benefits; it is not evidence
of equivalence, zero effect, or a formal model-by-condition interaction test. GLM has
only 28 independent task instances and three conditions, not the original full main
grid or the seven-condition DeepSeek ablation grid. GLM's shared-queue wall times do
not establish a controlled second-model speed benefit.

**Scope and records.** The positive DeepSeek success and timing results apply to the
tested custom task suite on two self-hosted sites, with supplemental fan-out restricted
to N = 4 and 8. There is no new official WebArena-Verified score, no evaluation on
unseen websites, no new human annotation validation, and no established crossover
beyond the tested N values. Raw episodes, schedules, provenance, environment versions,
and the exact deployed source bundle are retained under `results/supplement_v3/`;
the pilot remains under `results/supplement_v2/`. Coverage and per-file hashes are in
[audit.json](supplement_v3/audit.json). Recompute the supplemental summaries from the
repo root with:

```bash
./scripts/repo-run uv run --offline python -m multitab.supplement report
./scripts/repo-run uv run --offline python scripts/analyze_supplement.py
```

Detailed [analysis](supplement_v3/analysis.md), [phase/timing tables](supplement_v3/results.md),
and [cost/cleanup record](supplement_v3/costs.md) retain the full follow-up evidence.

### 5.14 Separate AI review of 100 failure cases

All 100 originally sampled failures were reviewed by the current Codex assistant, using
the same codebook, locally generated evidence excerpts and targeted source inspection.
Prior per-case labels were hidden until the judgments were saved. Each case is saved
separately with exact source quotes and line numbers, confidence and a human-review flag:
[summary](failure_ai_review/summary.md), [CSV](failure_ai_review/reviews.csv),
[case JSON files](failure_ai_review/cases/), and [source hashes](failure_ai_review/manifest.json).
Neither original human annotation column was filled or modified. No failure transcript
was sent to Sail for this review; recorded Sail review cost is zero.

| Current AI primary label | Cases |
|---|---:|
| navigation_failure | 47 |
| other / insufficient evidence or taxonomy fit | 30 |
| constraint_violation | 7 |
| misread_value | 5 |
| item_dropped | 4 |
| duplicate_write | 4 |
| cross_item_confusion | 1 |
| dependency_error | 1 |
| budget_exhausted | 1 |

Confidence is subjective: 61 high, 29 medium and 10 low; **39 cases require human
adjudication**. The compact source transcripts omit original page observations and
truncate some model messages; selected excerpts further limit evidence. No specific
wrong-tab cause was established, which is not evidence that none occurred. These are
stratified failure-sample counts, not overall episode failure rates.

The review documents repeated verification/search loops, completed website writes followed
by a missing final submission, retries of already successful writes, and interference
between workers sharing a cart. For example, F079 retries an already-added candy item
and produces quantity two; F081's worker removes the other worker's correctly added
OREO as an unrelated item. F082 retains correct prices in reasoning but submits different
numbers; this is not called `merge_error`, whose codebook scope is orchestrators only.
Cases without observable causal evidence retain `other` instead of a guessed explanation.

Agreement with the prior DeepSeek AI labels is **39.0%, κ=0.260**; agreement with automatic
heuristics is **7.0%, κ=0.032**. These measure AI/heuristic agreement, not human accuracy.
The original AI-label table remains in section 5.11; the new review does not replace it
with ground truth. Two independent human annotations and adjudication remain unfinished.

**Task-spec finding.** A read-only audit identifies two frozen task instances with
possible instruction/reference inconsistencies. `search_chain-n8-chain-s0` maps the
second word `14-Position` to `Position` by stripping digits, although the instruction
specifies punctuation removal. `cheapest_search_to_cart-n4-diverse-s1` uses token matching
for `perspirant`, although literal “contains” also admits `Antiperspirant`. These affect
19 reviewed cases (11 chain, eight cart). The [audit](failure_ai_review/task_spec_audit.json)
records the evidence. Original task files, checker answers, scores and historical tables
are unchanged. Only the chain occurs in the new 28-instance subset; before new website
outcomes, both all-28 primary results and a 27-instance sensitivity analysis excluding
that chain were declared in [the protocol](../docs/followup_v4.md). Broader claims about
dependency controls and absolute success should account for these unresolved task issues.
This audit checks the identified chain-normalization and keyword-matching rule families;
it is not a comprehensive semantic validation of all 14 task templates.

<!-- FOLLOWUP_V4_START -->
### 5.15 Additional Sail review of the same 100 failures

After explicit authorization, Sail GLM-5.3 (Balanced) independently reviewed the full saved compact transcripts, task/checker text and codebook. All 100 reviews passed exact-quote, line-range, taxonomy and source-hash checks. The earlier local Codex review remains separate; these are the same 100 cases, not 200 distinct failures. Neither human annotation column was modified.

| Sail GLM primary label | Cases |
|---|---:|
| navigation_failure | 40 |
| misread_value | 31 |
| budget_exhausted | 7 |
| duplicate_write | 6 |
| constraint_violation | 5 |
| other | 4 |
| dependency_error | 3 |
| cross_item_confusion | 2 |
| item_dropped | 2 |

GLM flags **39/100** for human adjudication. Agreement with the original DeepSeek AI is **67%, κ=0.576**, and with the separate local Codex AI is **48%, κ=0.330**. These are AI-agreement measures, not accuracy. GLM received no previous case labels, generator code or local task-spec audit; the Codex review used selected excerpts and targeted source references. Their disagreement therefore cannot rank annotation-model quality. Compact sources omit page observations and truncate messages, and confidence is uncalibrated. Two independent human annotations and adjudication remain open.

Evidence, source hashes and full distributions: [Sail review](failure_ai_review_sail/summary.md). The original labels and local review in sections 5.11 and 5.14 are preserved.

11 cases exhausted the original 16,384-token reply allowance before producing final JSON and were retried with a 65,536-token allowance. Previously validated reviews, input sources, prompts and strict citation checks were unchanged; the persistent review phase cap remained $8. See [the per-case length-recovery records](failure_ai_review_sail/length_recovery/).

### 5.16 Mechanism: observation retention × cross-tab execution

DeepSeek-V4.1-Flash ran **28 instances × 4 cells × 3 repetitions = 336 episodes**, one episode at a time. The four cells share one neutral batching prompt, multi-tab tools, 30,000-character page limit, canonical observation order and `8*N+4` turn/action ceilings. The source and protocol were frozen before paid website runs. Valid failures and turn limits are retained; smokes are excluded from inference.

| Cell | Correct / episodes | Success | Median wall s | Episodes with actual browser-action overlap |
|---|---:|---:|---:|---:|
| mechanism_retain_serial | 78/84 | 92.9% | 65.6 | 0/84 |
| mechanism_retain_parallel | 76/84 | 90.5% | 61.6 | 50/84 |
| mechanism_current_serial | 66/84 | 78.6% | 150.7 | 0/84 |
| mechanism_current_parallel | 69/84 | 82.1% | 95.5 | 63/84 |

Retention keeps the latest visible page snapshot per tab, versus snapshots returned only in the current round. Physical tabs, cookies, tab lists, action history and model-written notes remain in all cells. Cross-tab execution applies to `goto`, `click`, `type`, `select` and `back`; tab controls always run serially, including navigation inside `open_tab(URL)`. Enabling parallel execution does not force model batching. Snapshot exposures and overlap checks are reported in [the detailed results](followup_v4/results.md). Retention also changes token volume and replacement-marker text, so its effect includes context-size and representation differences as well as access to old observations.

| Analysis / effect | Success difference pp [95% CI] | Wall ratio [95% CI] |
|---|---:|---:|
| all28: retention_main | +11.31 [+5.36, +17.86] | 0.587 [0.472, 0.718] |
| all28: parallel_execution_main | +0.60 [-5.37, +7.14] | 0.894 [0.768, 1.045] |
| all28: interaction | -5.95 [-16.67, +4.76] | 1.185 [0.927, 1.515] |
| sensitivity27: retention_main | +11.73 [+5.56, +18.53] | 0.575 [0.456, 0.709] |
| sensitivity27: parallel_execution_main | +0.62 [-6.17, +7.41] | 0.895 [0.766, 1.048] |
| sensitivity27: interaction | -6.17 [-17.28, +3.70] | 1.198 [0.928, 1.538] |

On these 28 instances, retaining prior per-tab observations improves success by +11.31 pp [+5.36, +17.86]. The direct parallel-execution main effect is +0.60 pp [-5.37, +7.14] and does not establish a directional success improvement. This supports the tested model-visible observation-retention setting; it does not isolate physical tab persistence, and the earlier parallel-prompt gains cannot be attributed solely to concurrent browser execution.

Effects average the three repetitions per task instance. Retention is retained minus current-round observations; execution is parallel minus serial; interaction is the execution effect with retention minus that without retention. Wall effects average log times and exponentiate; interaction is a ratio of execution ratios. Intervals use 2,000 task-instance bootstrap draws, 95% pointwise coverage, without multiplicity adjustment. An interval containing zero (or one for ratios) does not establish a directional effect. Simple effects and browser-batch seconds are also available in the detailed results.

Wall time excludes authentication, baseline capture and final checking, and includes model-service latency and the browser loop. No other Sail generation jobs from this project overlapped this phase, but provider queue variation remains possible. These are effects of operational harness settings and induced behavior on this subset, rather than an isolated physical-tab persistence or hardware-only effect. The 27-instance sensitivity exclusion was specified before v4 website outcomes because of the chain-task ambiguity (section 5.14); the primary all-28 results keep all frozen scores. Forum comments persist across episodes; scoring uses each episode's pre-run baseline and phase order is randomized, but this does not provide a pristine site reset or eliminate all history effects. During recovery, installed Google Chrome was replaced by repo-contained Chrome for Testing at the exact same version. Distribution/launcher differences remain a possible timing confound. See [the post-hoc paired sensitivity restricted to the same browser distribution](followup_v4/runtime_sensitivity.md); it supplements the primary estimates and does not eliminate service-queue or time-of-run effects.

### 5.17 Qwen validation and contribution scope

`Qwen/Qwen3.6-35B-A3B` completed **252 episodes** on the same 28 instances, three conditions and three repetitions. The following matched table preserves v3 DeepSeek/GLM results and adds Qwen; the studies are not pooled.

| Model / study | Sequential | Parallel | Parallel + ledger |
|---|---:|---:|---:|
| DeepSeek (v3) | 79.8% (67/84) | 96.4% (81/84) | 90.5% (76/84) |
| GLM (v3) | 89.3% (75/84) | 89.3% (75/84) | 91.7% (77/84) |
| Qwen (v4) | 3.6% (3/84) | 67.9% (57/84) | 79.8% (67/84) |

| Qwen paired contrast | Difference pp [95% CI] |
|---|---:|
| all28: multitab_parallel minus sequential | +64.29 [+48.81, +79.76] |
| all28: multitab_parallel_ledger minus multitab_parallel | +11.90 [+2.35, +22.62] |
| sensitivity27: multitab_parallel minus sequential | +66.67 [+50.62, +81.48] |
| sensitivity27: multitab_parallel_ledger minus multitab_parallel | +12.35 [+2.44, +23.46] |

The very weak Qwen sequential baseline is a limitation of this model/harness comparison: 66/84 episodes reach the turn limit, with 49.7 model calls on average. Across all three conditions, 0 malformed tool calls were recorded; sequential records 0 ignored calls. One saved N=4 price-lookup example repeatedly submits the same search text without reaching final submission. These checks do not rule out every API/scaffold interaction or establish causes for all failures. The large parallel gain is conditional on this weak sequential implementation and model/API stack, not a general model-capability ranking. See [diagnostics and the illustrative native calls](followup_v4/qwen_diagnostics.json).

Qwen uses Sail Flex background Responses with full native tool-call history; DeepSeek and GLM use Balanced Chat Completions. Within-model success contrasts pair the same instances. Cross-model differences also reflect API protocol/tier, run time, browser placement and forum history, so they are descriptive. Qwen wall times do not support cross-model speed claims. A valid Qwen smoke turn-limit failure is retained and is not part of the 252 main episodes. Model-independent benefit remains unestablished: GLM does not establish the DeepSeek success gain, and ledger results depend on model and baseline.

The contribution is a reproducible controlled web-agent harness, a fan-out/dependency task suite on two fixed working websites, and empirical evidence delimiting when concurrency and a ledger help. Claims remain limited to these model/API stacks, N=4/8 follow-up instances and fixed sites. Broader websites and tasks, a full second-model grid, a frontier model, and human failure adjudication remain open.

The task-spec audit also motivates a **post-hoc** sensitivity analysis of the existing v3 main grid excluding both ambiguous tasks. These do not revise the original tables. The 27-instance analysis is pre-outcome for v4, post-hoc for v3. See [matched model and sensitivity tables](followup_v4/matched_models.md) and [the frozen protocol](../docs/followup_v4.md).

Post-hoc v3 sensitivity, 93 task instances:

- multitab_parallel minus sequential: +11.47 [+7.16, +16.49] pp.
- multitab_parallel_ledger minus multitab_parallel: -0.36 [-3.23, +2.15] pp.

### 5.18 Follow-up costs and completion

This v4 round adds recorded-token Sail **$16.1592** and estimated AWS **$18.4318**. Cumulative supplemental estimates including v3 are Sail **$43.8959 / $200** and AWS **$26.1467 / $75**. The original approximately $205 project allocation is separate. These are not invoice totals. Complete-grid/source checks and a hash-verified local backup preceded deletion of this round's temporary EC2, root disk, security group and SSH key pair. Sail/AWS keys stayed local. [Cost and cleanup record](followup_v4/costs.md).

An execution interruption stopped the local controller/tunnel after the first 199 apparent completed outcomes. A uniform tool-error screen identified 1 connection/process-contaminated outcome(s); originals were hash-verified and archived, and 198 valid outcomes were retained without rerunning. Resume used an independent detached supervisor with a heartbeat. Scientific sources, tasks, prompts, checkers, phase caps and the three-attempt maximum were unchanged. All infrastructure-attempt token charges and AWS idle time remain included in costs. The browser version is pinned locally; the change from installed Chrome to Chrome for Testing is disclosed with a same-distribution paired sensitivity. See [the recovery audit](followup_v4/recovery.json).
<!-- FOLLOWUP_V4_END -->

---

## 6. Progress against the proposal

| Proposal item | Status |
|---|---|
| Self-hosted WebArena-Verified sites | ✅ shop and forum (Reddit clone); admin, GitLab, and wiki are not set up |
| Conditions (a), (b), (c) | ✅ plus `multitab_parallel` |
| Oracle decomposition and oracle merge | ✅ oracle split run (section 5.10); ⚠️ oracle merge offline only (re-merging workers' reports on read tasks) |
| Read, write, and read-then-write templates | ✅ 14 templates, 167 instances (plan: ~50 templates, ~200 instances) |
| Fan-out N ∈ {1, 2, 4, 8} | ✅ |
| Same-site vs cross-site | ✅ 2 cross-site templates |
| Order-dependent control templates | ✅ `search_chain` |
| Frontier model plus an open model on Fireworks | ⚠️ original full grid on DeepSeek; Kimi/GLM pilots and matched 28-instance GLM/Qwen validation (sections 5.13, 5.17); no full second-model grid or frontier-model run; no Fireworks run |
| Metrics: success, recall, confident-incomplete, tokens, USD | ✅ |
| Wall-clock time (H1) | ✅ original controlled run, six-instance batching-control timing (section 5.8), and single-episode 2×2 mechanism timing (section 5.16); concurrent main/GLM/Qwen times stay confounded |
| 3 seeds, bootstrap CIs, paired tests, log N crossover fit | ✅ repetitions and task-instance bootstrap; original `nogate` placebo at 1 rep, all new ablations at 3; supplemental repetitions are not explicitly seeded model decodes |
| Failure taxonomy (~100 hand labels, Cohen's κ, LLM labeller) | ✅ codebook, automatic labels, LLM labeller, κ script (section 5.11); ⚠️ the 100 hand labels are not done yet; separate local Codex and Sail GLM AI reviews are complete (sections 5.14–5.15) |
| Subtask ledger and ablations (main method) | ✅ original plain-`multitab` gain/ablations (section 5.4); no established extra benefit on the DeepSeek strong parallel baseline (section 5.13); positive Qwen matched-subset evidence with a wide interval (section 5.17) |
| Adaptive fork policy (stretch goal) | ✅ offline evaluation (section 5.12); not run online, since it differs from always-parallel on only 2 instances |
| External anchor (not in the proposal) | ✅ official WebArena-Verified shopping tasks, `webarena.py` (section 5.9) |

## 7. Next steps

1. ✅ Ablation repetitions, GLM full-observation run, and oracle-split run finished and reported (sections 5.4, 5.6, 5.10).
2. ✅ Controlled timing run finished (section 5.8).
3. ✅ Anchor run finished and set next to published WebArena-Verified scores (section 5.9). If per-site numbers from the paper become available, add them to that table.
4. ✅ Offline fork policies reported (section 5.12).
5. Two annotators label the 100 sampled failures in `reports/failure_labels/sheet.csv` (codebook: `docs/failure_codebook.md`), then run `python -m multitab.failures agree reports/failure_labels` for κ.
6. A full second-model main grid remains future work; matched 28-instance GLM and Qwen validations are complete (sections 5.13, 5.17). Their conclusions remain conditional on model/API stack and subset.
7. ✅ Supplemental single-tab batching control, strong-baseline ledger ablations (three repetitions each), matched GLM validation, and independent timing completed (sections 5.8 and 5.13).

8. ✅ The 336-episode 2×2 mechanism experiment, 252 Qwen episodes, and two separate AI reviews of the same 100 failures are complete (sections 5.14–5.17). These do not replace human adjudication or establish generalization to new sites.
<!-- GEMMA_SFT_EXTENSION_BEGIN -->

## 8. Gemma 31B behavior-distillation extension (November 15)

Sections 1–7 above are preserved as their historical experimental snapshot. This later training and Fireworks evaluation uses a separate generated task pool and does not replace or pool the original concurrency/ledger results.

The Sail DeepSeek-V4.1-Flash teacher generated **1,984 qualified trajectories from 2,641 attempts**. Token audit retained **4,097 of 10,332 decision examples**, with 37,963,702 input tokens and 514,750 supervised target tokens. Every trajectory contributes, but only **193 retain all decisions** under the 16,384-token limit. The final Gemma 4 31B LoRA checkpoint completed **257/257 steps**, one epoch, rank/alpha32, LR1e-5, batch16 with length grouping. Training completion alone does not establish useful behavior.

We selected 24 fixed test tasks, four in each of six shopping families, with 42 target products disjoint from the 226 training targets. Six separate validation cases do not enter the test rate. Both arms use the same prompted multi-tab scaffold, tools, deterministic success check, temperature0/top_p1, requested non-thinking mode, max8192 output tokens, 8N+4 turns/actions, and 600-second episode limit. Success requires final submission and the exact answer/cart check.

| Model endpoint | Completed | Valid terminal outcomes | Task success / assigned |
|---|---:|---:|---:|
| Base: Sail `google/gemma-4-31B-it` | 24/24 | 24 | **2/24 (8.3%)** |
| Final step-257 SFT: Fireworks | 24/24 | 24 | **22/24 (91.7%)** |

SFT minus base is **+83.33 percentage points** (family-stratified paired-bootstrap 95% CI [+70.83, +95.83]; exact McNemar p=1.907e-06). SFT-only/base-only successes: 20/0.

**Interpretation.** The SFT endpoint has a higher observed success rate on this small sample. This is a cross-provider operational comparison: served weights, precision, chat rendering and inference engines remain confounds, so it cannot identify an SFT-only causal effect. This small fixed-shop subset and repeated test products limit precision and generalization. The 16k filter disproportionately omits long/later decisions; this extension does not evaluate RL or a ledger intervention.

**Cost and release.** The formal SFT account-bill increase was $61.33 (whole-walltime estimate $62.83). This comparison adds Sail **$1.2670** charged/reserved, including validation/probes, and a conservative Fireworks inference whole-walltime estimate of **$10.62**, including the aborted startup attempt. Provider invoices may differ. Budgets remain Fireworks $200 / Sail $300. Babel used CPU only; no base-model GPU was allocated. SFT GPU deletion was independently verified. No RL was retried.

[Detailed study, per-family results and limitations](gemma_sft/README.md) · [Paired outcomes](gemma_sft/summary.json) · [Training audit](gemma_sft/training_summary.json) · [Resource verification](gemma_sft/verification.json).
