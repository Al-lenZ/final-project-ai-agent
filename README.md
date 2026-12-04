# Concurrent Multi-Tab Browsing Agents

CMU 11-768 (AI Agents) final project · Allen Zhou, Yi Dai, Yuteng Zhang

When an LLM web agent can work across several browser tabs at once, in one shared logged-in session, does it succeed more often, get faster, or cost less? And what new failures does it introduce? This repository holds the harness, the task suite, and all results.

**Course report:** [ACL-format PDF](paper/report.pdf) · [LaTeX source and build instructions](paper/README.md).
The paper synthesizes the original and supplemental experiments, keeping their results
and scope separate, with related work, limitations, and team contributions.

<!-- GEMMA_SFT_README_BEGIN -->
## Separate Gemma 31B training extension

Gemma 31B LoRA completed 257 steps on 4,097 token-audited teacher decisions. On a fixed 24-task shopping test subset, Sail base succeeded **2/24 (8.3%)** and the final Fireworks SFT endpoint succeeded **22/24 (91.7%)**; 24 valid pairs. The SFT endpoint has a higher observed success rate on this small sample. Different providers and incomplete long-trajectory coverage limit attribution; these rates are separate from the original grids. Babel used CPU only, and the SFT inference GPU was released. No RL retry.

[Study and per-family results](reports/gemma_sft/README.md) · [Total report extension](reports/results.md#8-gemma-31b-behavior-distillation-extension-november-15).
<!-- GEMMA_SFT_README_END -->

## Which benchmark?

**Tasks.** We built a **task suite on top of the WebArena-Verified environments** to vary item count and dependency structure while testing tab concurrency. It uses the same self-hosted Docker sites as that benchmark: a Magento shop and a Postmill forum (Reddit clone). These are working web applications with real browser interactions, hosted as fixed benchmark instances. The custom suite and the separate official WebArena-Verified anchor are reported separately.

- **14 templates, 167 instances.** Each task has N = 1, 2, 4, or 8 independent subtasks, for example "report the price of each of these N products". Kinds are read, write, and read-then-write, on the shop, the forum, or both. One control template, `search_chain`, has steps that depend on each other.
- **Ground truth.** It is scraped from the sites and committed in `data/`. `python -m multitab.run verify` checks that a fresh container still matches it.
- **Scoring.** The checkers are deterministic: read answers against the ground truth, and write tasks by the final cart or the new forum comments. No LLM judge is used.
- **Fair comparison.** Every instance runs under every condition, so conditions are compared on the same tasks (paired bootstrap CIs).

**External anchor.** To place our absolute numbers, the same agent also ran on **126 official WebArena-Verified shopping tasks** (retrieve and navigate), scored by the **official evaluator** (`webarena-verified==1.2.3`). It scored 57.1% (`sequential`) and 60.3% (`multitab_parallel`). That is in the range of published WebArena-Verified overall scores (27–69%), which cover all sites and different scaffolds, so they are not directly comparable. Details: [reports/anchor_webarena.md](reports/anchor_webarena.md).

## Conditions

| Condition | What the agent can do |
|---|---|
| `sequential` | One tab, one action per turn. Baseline. |
| `multitab` | Opens tabs and issues up to 8 actions per turn; actions on different tabs run concurrently. One context window. |
| `multitab_parallel` | `multitab` plus one prompt paragraph: one tab per item, act on all waiting tabs each turn. |
| `orchestrated` | A planner dispatches subtasks to sub-agents, each with its own tab and context, in the same browser session. |

Model, observation format, actions, and step budget are the same in every condition. The method also adds a **subtask ledger** (tab binding, completion gate, write guard) on top of `multitab` and `orchestrated`. More: [docs/method.md](docs/method.md).

Supplemental controls add `sequential_batch` (one tab, up to eight calls per turn) and
`multitab_parallel_ledger` with binding/gate/guard ablations. The frozen AWS experiment plan,
equal action caps, environment validation exception, and budget controls are documented in
[docs/supplement_aws_v3.md](docs/supplement_aws_v3.md). Results are kept separate from the original grid.

## Main result

Original full-suite run: DeepSeek-V4.1-Flash, 167 instances × 4 conditions × 3 repetitions = 2,004 episodes. The table and figure below retain those results; the supplemental runs are reported separately.

| Condition | Success | vs `sequential` (95% CI) | Wall time | LLM calls | USD / episode |
|---|---:|---|---:|---:|---:|
| `sequential` | 84% | — | 166 s | 24.8 | 0.011 |
| `multitab` | 93% | +8.8 [+5.0, +12.8] | 126 s | 16.5 | 0.009 |
| **`multitab_parallel`** | **97%** | **+12.6** [+8.6, +16.8] | **73 s** | **7.2** | **0.006** |
| `orchestrated` | 92% | +7.4 [+3.4, +11.2] | 124 s | 32.2 | 0.011 |

![Success by N](reports/figures/success_by_n.png)

## Supplemental controls and scope

The follow-up DeepSeek grid uses the **95 existing N = 4/8 instances**, seven conditions,
and three repetitions (1,995 episodes). It adds single-tab batching and tests the ledger
on the strongest parallel-prompt baseline. All conditions have the same `8*N+4` model-turn
and browser-action ceilings and 30,000-character observations. This is a new run with a
restricted task set and explicit action caps; its rates are not pooled with the original
167-instance grid or interpreted as a change from the original 97% result.

| Supplemental DeepSeek condition | Success |
|---|---:|
| `sequential` | 83.2% (237/285) |
| `sequential_batch` | 72.6% (207/285) |
| `multitab_parallel` | 94.4% (269/285) |
| `multitab_parallel_ledger` | 94.0% (268/285) |

Parallel tabs improve over sequential by **+11.23 points [95% CI +6.67, +16.14]**.
Adding the full ledger to that strong baseline gives **−0.35 points [−3.16, +2.11]**;
none of its component ablations establishes a benefit. Single-tab batching is allowed,
but used in only 45/285 episodes, so this control does not fully isolate persistent tab
state from batching behavior.

On a matched 28-instance subset, GLM-5.3-Flash scores 89.3% sequential, 89.3% parallel,
and 91.7% parallel plus ledger; neither contrast establishes an improvement. DeepSeek on
those same instances scores 79.8%, 96.4%, and 90.5%, respectively. Thus, a model-independent
success benefit is not established. These are custom tasks on two self-hosted sites;
the official WebArena-Verified anchor above is a separate evaluation.

Full seven-condition results, paired intervals, controlled timing, and limitations:
**[reports/results.md, section 5.13](reports/results.md#513-supplemental-controls-and-cross-model-validation)**.

<!-- FOLLOWUP_V4_START -->
## Mechanism controls and Qwen follow-up

The next study adds a **336-episode 2 × 2 control** of model-visible page-observation retention and serial/concurrent cross-tab actions, plus **252 Qwen episodes** on the same 28 N=4/8 instances. These results remain separate from the earlier grids.

| Matched model / study | Sequential | Parallel | Parallel + ledger |
|---|---:|---:|---:|
| DeepSeek (v3) | 79.8% (67/84) | 96.4% (81/84) | 90.5% (76/84) |
| GLM (v3) | 89.3% (75/84) | 89.3% (75/84) | 91.7% (77/84) |
| Qwen (v4) | 3.6% (3/84) | 67.9% (57/84) | 79.8% (67/84) |

- Qwen `multitab_parallel minus sequential`: **+64.29 [+48.81, +79.76] pp**, 95% task-instance bootstrap CI.
- Qwen `multitab_parallel_ledger minus multitab_parallel`: **+11.90 [+2.35, +22.62] pp**, 95% task-instance bootstrap CI.

Mechanism estimates, actual-overlap/snapshot checks and the prespecified 27-instance task-spec sensitivity analysis are in [the total report, sections 5.16–5.17](reports/results.md#516-mechanism-observation-retention--cross-tab-execution). Retention changes visible old page snapshots; physical browser state remains. Tab controls always execute serially. Qwen uses Flex Responses, so cross-model wall-time comparisons are not controlled speed evidence. Generalization remains conditional on model/API stack, task subset and these two fixed sites. Browser distribution changed on recovery while the version stayed fixed; [same-distribution paired timing checks](reports/followup_v4/runtime_sensitivity.md) are reported separately as a post-hoc sensitivity.

The same 100 failure cases now also have a separate authorized [Sail GLM AI review](reports/failure_ai_review_sail/summary.md), alongside the [local Codex review](reports/failure_ai_review/summary.md). These are AI judgments; the human sheet remains blank.

This v4 round adds recorded-token Sail **$16.1592** and estimated AWS **$18.4318**. Cumulative supplemental estimates including v3 are Sail **$43.8959 / $200** and AWS **$26.1467 / $75**. The original approximately $205 project allocation is separate. These are not invoice totals. Complete-grid/source checks and a hash-verified local backup preceded deletion of this round's temporary EC2, root disk, security group and SSH key pair. Sail/AWS keys stayed local. [Cost record](reports/followup_v4/costs.md).
<!-- FOLLOWUP_V4_END -->

## Findings

1. **Parallel tabs help DeepSeek on this suite.** In the original grid, all three parallel conditions beat `sequential`; the parallel-prompt agent is the most accurate, uses the fewest calls, and costs least. Gains are largest on read-then-write and cross-site tasks. The supplemental DeepSeek grid supports the success benefit, but GLM does not establish the same gain.
2. **DeepSeek is also faster in controlled runs.** The original 18-instance timing study gives a parallel/sequential time ratio of 0.37 (95% CI [0.24, 0.56]); at N = 8 that is 57 s against 368 s ([figure](reports/figures/timing_by_n.png)). The supplemental six-instance study gives 0.17 [0.10, 0.26] versus sequential and 0.19 [0.13, 0.30] versus single-tab batching. These are separate task subsets, not evidence that speedup increased between runs.
3. **Ledger evidence depends on the baseline.** The original plain `multitab` gains +4.6 points, with about 5-point drops when binding or the write guard is removed; the orchestrator does not improve. The supplemental DeepSeek strong `multitab_parallel` baseline gains no detectable benefit from the ledger or its components. The matched Qwen subset does improve with the ledger (+11.90 [+2.35, +22.62] pp), with a wide interval. Ledger benefits therefore remain conditional on model, baseline and task subset.
4. **The orchestrator is not limited by how it splits tasks.** Giving it the correct split adds only +1.5 points (not significant). Its failures come from sub-agents and from coordination: duplicate writes and lost reports.
5. **Failure explanations remain provisional.** The original AI-label proportions and [figure](reports/figures/failure_types.png) are retained in the total report. A separate evidence-linked AI review of all 100 cases finds 47 navigation/retrieval failures and flags 39 for human adjudication; agreement with the first AI is only 39% (κ=0.260). It also identifies two possible task-spec inconsistencies. This is AI review, not human validation: [review and evidence](reports/failure_ai_review/summary.md).
6. **The offline adaptive policy adds little on the original DeepSeek grid.** "Parallelize unless the steps depend on each other" reaches 97.4%, against 97.0% for always parallelizing. This is not an online evaluation or a cross-model policy result.

All tables, ablations, pilots, and progress against the proposal: **[reports/results.md](reports/results.md)**.
Original inference runs cost about $205; the supplemental work adds a recorded-token Sail
estimate of $27.74 and an AWS estimate of $7.71, not invoice totals
([cost and cleanup record](reports/supplement_v3/costs.md)).

## Quick start

For a repo-contained Python environment and caches, prefix commands with `./scripts/repo-run`,
for example `./scripts/repo-run uv sync --locked`. The wrapper uses `.venv/` and `.runtime/`.
The AWS workflow downloads the large website images on EC2 instead of the local machine.

```bash
uv sync && cp .env.example .env      # set SAIL_API_KEY and FORUM_TEST_PASSWORD; never commit .env
docker run -d --name webarena-verified-shopping -p 7770:80 -p 7771:8877 am1n3e/webarena-verified-shopping
docker run -d --name webarena-verified-reddit -p 9999:80 -p 9998:8877 am1n3e/webarena-verified-reddit
uv run python -m multitab.run forum-setup   # once per forum container
uv run python -m multitab.run verify        # read-only: your sites match our ground truth
uv run pytest -q                            # offline tests, no sites or API key needed
```

Run scripts, analysis commands, and raw traces: [docs/reproduce.md](docs/reproduce.md).

## Where things are

| Path | Content |
|---|---|
| `src/multitab/` | Harness: browser and tabs, agents, ledger, tasks and checkers, analysis, WebArena-Verified anchor, failure taxonomy, figures |
| `data/` | Ground truth and task instances; official WebArena-Verified task file |
| `reports/` | Result summaries: [results.md](reports/results.md), [supplement_v3/](reports/supplement_v3/analysis.md), [figures/](reports/figures), [anchor_webarena.md](reports/anchor_webarena.md), [failure_labels/](reports/failure_labels) (human sheet), [failure_ai_review/](reports/failure_ai_review/summary.md) (separate 100-case AI review) |
| `docs/` | [method.md](docs/method.md), [reproduce.md](docs/reproduce.md), [failure_codebook.md](docs/failure_codebook.md), [next_steps.md](docs/next_steps.md) |
| `results/` | Raw episode traces, git-ignored (several hundred MB) |
