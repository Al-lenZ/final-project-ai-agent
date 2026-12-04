# External anchor: official WebArena-Verified shopping tasks

Run 2026-11-09/10. Data: `results/anchor_wav_deepseek` (rerun after a prompt fix). The first run is kept in `results/anchor_wav_deepseek_v1`. Code: `src/multitab/webarena.py`; script: `spikes/run_anchor.ps1`. Section 5.9 of [results.md](results.md) has the same results in shorter form.

## Why

Our own task suite compares conditions on identical instances, but its absolute numbers cannot be compared with anything published. The anchor runs the same agent and harness on WebArena-Verified's own tasks and scores them with the official evaluator.

## Setup

- Tasks: the 126 WebArena-Verified tasks that use only the shopping site and are of type `retrieve` (81) or `navigate` (45). Of these, 15 expect `NOT_FOUND` (unachievable). The 61 `mutate` tasks are left out because they change the shared demo customer's account.
- Agent: DeepSeek flash via Sail, the same `BrowserAgent` as the main grid, 30 turns.
- Conditions: `sequential` and `multitab_parallel`, 1 repetition each: 252 episodes.
- Login: the demo customer is signed in with the image's `X-M2-Customer-Auto-Login` header, as the environment README documents.
- Scoring: official `webarena-verified==1.2.3` evaluator. It does an exact match on the structured answer (`task_type`, `status`, `retrieved_data`) and checks network events in the HAR file recorded for every episode.
- Cost: about $1.95.

## Results

| Condition | All | retrieve (81) | navigate (45) | unachievable (15) | Median s | LLM calls | $/ep |
|---|---:|---:|---:|---:|---:|---:|---:|
| sequential | 57.1% (72/126) | 59.3% | 53.3% | 46.7% | 104 | 16.2 | 0.0069 |
| multitab_parallel | 60.3% (76/126) | 66.7% | 48.9% | 60.0% | 63 | 13.7 | 0.0086 |

The paired difference (`multitab_parallel` − `sequential`) is +3.2 points, 95% CI [−4.8, +11.1], from a bootstrap over tasks. Parallel won 14 tasks and lost 10, so the difference is not significant. Most of these tasks involve one item, so parallel tabs have little to work with. The times here were not measured in a controlled run; section 5.8 of [results.md](results.md) has controlled times.

On the 35 tasks that are also in the official Hard subset (`data/webarena/subset-hard.json`), the scores are 48.6% (sequential) and 57.1% (multitab_parallel).

### Failures

| Failure | sequential | multitab_parallel |
|---|---:|---:|
| Wrong value or status | 28 | 20 |
| Navigation ends on the wrong URL | 18 | 21 |
| Turn limit, no answer | 5 | 8 |
| Answer missing the required wrapper | 1 | 0 |

- **Wrong URL:** most of these are pages with the same content reached another way. An example is the filter URL `electronics.html?cat=60` instead of the category page `electronics/headphones.html`. The official network check counts these as wrong.
- **Evaluator tracebacks:** three episodes (tasks 24 and 235) answer `SUCCESS` where the expected status is `NOT_FOUND`. The evaluator raises `Schema type must be 'array', got: 'null'` and scores them 0. These answers really are wrong; the tracebacks are not harness errors.

### First run (v1)

The first run scored 52.4% (sequential) and 49.2% (multitab_parallel). Its prompt let 16 episodes, across 14 tasks, submit the object a task describes (for example `{"min": ..., "max": ...}`) without the `task_type` / `status` / `retrieved_data` wrapper, so correct answers were scored wrong. The prompt was fixed and all 252 episodes were rerun with it. Between the runs, 13 sequential and 20 parallel episodes went from wrong to right, and 7 and 6 went the other way, which is run-to-run noise.

## Next to published results

As of 2026-11-10 we found no published per-site (shopping) WebArena-Verified scores:

- The [repository](https://github.com/ServiceNow/webarena-verified) and [documentation](https://servicenow.github.io/webarena-verified/v1.2.3/) report no agent scores.
- The [paper](https://openreview.net/forum?id=94tlGxmqkN) (El hattami et al., NeurIPS 2025 SEA workshop) could not be read without an OpenReview login. Its abstract reports no per-site scores.

The only public numbers are overall scores from model cards, collected by [BenchLM](https://benchlm.ai/benchmarks/webArenaVerified). None of them states the subset or the scaffold.

| Agent | Tasks | Score |
|---|---|---:|
| Muse Spark 1.1 | WebArena-Verified, all sites (subset not stated) | 69.0% |
| Qwen3.8 Max | same | 66.8% |
| Qwen3.8-27B | same | 64.8% |
| LFM3-1.7B | same | 38.4% |
| LFM2.5-24B-A2B | same | 26.8% |
| **ours, DeepSeek flash, sequential** | shopping, retrieve + navigate (126) | **57.1%** |
| **ours, DeepSeek flash, multitab_parallel** | same | **60.3%** |

These rows cannot be compared directly:

- The published scores cover all six sites and include `mutate` tasks.
- Their prompts, observations, and step budgets are not stated.
- We ran one repetition.

The anchor supports a narrower claim. A cheap model in our harness, scored by the official evaluator, lands in the range of recent published agents. So the harness does not handicap the agent, and the main-grid numbers come from a working agent.

To make the comparison tighter, one could get per-site numbers from the paper, or run a published scaffold (for example AgentLab) with the same model on the same 126 tasks.
