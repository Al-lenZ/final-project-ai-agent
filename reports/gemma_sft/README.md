# Gemma 31B behavior-distillation extension

**Status: formal SFT completed; paired evaluation completed.** Training
completion alone does not demonstrate a task-success improvement. The original
concurrency/ledger experiments are preserved and remain the project's primary
controlled evidence. This extension asks whether Gemma 31B can learn
the existing parallel-browser behavior from successful teacher decisions.

## Training evidence

The Sail DeepSeek-V4.1-Flash teacher produced **1,984 qualified trajectories from 2,641 attempts** on six
shopping-task families. Five reached 350 qualified trajectories; cheapest-k cart
reached 234 before exhausting its candidate pool. Teacher cost was
**$18.2858 charged/reserved**. These are live browser interactions with the
self-hosted Magento benchmark site, scored against its actual page/cart state.
These are custom generated tasks, not official WebArena-Verified task IDs.

The export contained 10,332 decision examples. The pinned Gemma renderer retained
**4,097 decisions** at <=16,384 tokens, with **37,963,702 input tokens** and
**514,750 supervised target tokens**; 6,235 overlength examples were excluded,
without truncation. Earlier assistant turns have loss weight 0 and the final
assistant decision has weight 1. Every qualified trajectory contributes at least
one decision, but only **193 retain every decision**. Consequently this is
step-level SFT with incomplete coverage of later/long-trajectory decisions.

Formal training completed **257/257 steps**, one epoch, LoRA rank/alpha 32,
LR 1e-5, batch 16, length grouping, seed 42, BF16 on Fireworks 4×B200. All losses and
gradients were finite and all gradients nonzero. Final inference weights are
`step-257-481c7ab0`; the promoted private model is
`accounts/yutengz-f2m8mqx4vbwm/models/mt-gemma-sft-20261115-step257`.
The training GPU was deleted and release independently verified. The account
billing increase during formal SFT was $61.33; the conservative whole-resource
walltime estimate was $62.83. These are accrued/estimated costs, not a final
per-job invoice. [Training audit and configuration](../../training/fireworks/FORMAL_SFT.md).

## Prespecified paired evaluation

At the user's request, the **base model runs on Sail** as
`google/gemma-4-31B-it`, without a baseline GPU allocation on Babel or Fireworks.
Babel runs the website, browser and controller. Sail does not currently support
Gemma adapters; SFT's bounded Fireworks deployment is the fallback while the
Fireworks model export requires console/OIDC authentication unavailable to the
existing API-key-only controller. No RL was retried.

The fixed sample contains **24 test tasks, four per family**, selected by hash
before either arm's outcomes in this comparison were observed. Selection did not
read the earlier partial baseline's per-task outcomes. Families are price lookup, quantity subtotal,
price threshold, add-all-to-cart, cheapest-k cart and budget-filtered cart.
Fan-outs are 1, 2, 4, 8 where all exist; the other families use 2, 4, 4, 8. There are
**42 distinct target products**, none overlapping the 226 training target products,
and 24 distinct target groups. Incidental search results may expose products
across splits, so this is target-entity separation rather than a wholly unseen
catalog. Six separate validation tasks check inference/environment mechanics.

Both arms use the existing `multitab_parallel` prompt, tools and exact checkers,
temperature 0, top_p 1, max 8,192 output tokens, requested non-thinking mode,
30,000-character observations, 8N+4 turns and browser actions, concurrency 4,
90-second API timeout, and 600-second episode timeout. Sail rejected request-level
seed; both arms therefore omit it. Seed 42 controls task selection only. One
explicit retry is allowed for unresolved transient API errors, with all charges
reserved. Completed policy outcomes are never retried or replaced.

The primary metric requires both submission and the exact final answer/cart
check. It permits recovery from action errors; the stricter zero-error filter
used to select teacher trajectories is not used as evaluation success. Report valid paired results and infrastructure counts separately, together
with the conservative success fraction over all assigned tasks. Comparisons use
a family-stratified paired bootstrap and exact McNemar test. The small sample and
reused products limit precision; the task-level interval may understate dependence.

**Provider/engine differences remain a confound.** Matching request parameters
does not prove identical chat rendering, numerical precision, scheduling or
served weight revision. Any measured change is an operational base-versus-SFT
comparison under these endpoints, not a clean estimate of the SFT-only causal
effect. Cross-provider wall times are not treated as a training speedup claim.

## Evaluation results

| Model | Completed | Valid terminal outcomes | Success |
|---|---:|---:|---:|
| Base (Sail) | 24/24 | 24 | 2/24 (8.3%) |
| SFT (Fireworks) | 24/24 | 24 | 22/24 (91.7%) |

Valid task pairs: **24**. SFT-only successes: 20; base-only successes: 0.
Paired difference: **+83.33 percentage points**, stratified paired-bootstrap 95% CI [+70.83, +95.83], exact McNemar p=1.90735e-06.

| Task family | Base successes / assigned | SFT successes / assigned |
|---|---:|---:|
| add_to_cart | 0/4 | 4/4 |
| budget_subset_cart | 0/4 | 4/4 |
| cheapest_k_cart | 0/4 | 2/4 |
| price_lookup | 1/4 | 4/4 |
| price_threshold | 1/4 | 4/4 |
| unit_cost | 0/4 | 4/4 |

Sail comparison calls, including validation, probes and unknown-response reservations: **$1.266970**.
Independent post-job GPU-release check: **True**. Temporary Sail credential removed: **True**.
SFT inference whole-resource-walltime estimate: **$10.6227**; final billing can differ, particularly because on-demand startup is uncharged.

These are exploratory operational results under different providers. Reused test products weaken independence assumptions for both intervals and p-values. They do not isolate the causal effect of SFT or establish unseen-site generalization.

### Behavioral diagnostics and residual failures

All 24 SFT episodes submitted, versus 10/24 for the base. Across the same tests,
LLM calls were **799 base / 91 SFT**, and browser actions **794 / 96**.
Episodes with genuinely concurrent browser actions were **1/24 / 16/24**;
malformed calls were zero for both, and action errors were **0 / 1**.
These recorded behaviors are consistent with better use of the scaffold under
the SFT endpoint, but do not isolate a learned concurrency mechanism from the
provider differences. We make no cross-provider speedup claim.

The two SFT failures ([saved checker evidence](sft-failure-checks.json)) are both `cheapest_k_cart`: one misses a required product;
the other includes the correct product plus an extra product. The other five
families each succeed 4/4. Thus this result supports the usefulness of this
behavior-distillation extension under the tested endpoints while leaving
selection/completion reliability and broader transfer unresolved.

Latest post-run account billing API reports **$73.84 accrued**, unchanged from
the pre-evaluation snapshot and therefore not yet reflecting this run. The
**$10.6227** inference estimate above includes the aborted startup and all cleanup
time. These two quantities must not be treated as the same measure or as a final
invoice. [Billing snapshot](billing-api.json).

## Cost and provenance

The overall limits remain Fireworks $200 and Sail $300. The Fireworks billing page
showed $73.84 before this evaluation. Conservatively keep all prior $140 reservations,
reserve at most $40 for SFT inference and $20 for cleanup/accounting. The base uses
Sail, with at most $10 for this comparison from the existing contingency. The
SFT resource deadline is 44 minutes including startup; requests stop two minutes
before it, followed by explicit deletion and verification. The live API omitted requested provider-side expiry, so the first deployment was
immediately deleted. Recovery uses an independent CPU watchdog and a shorter
42-minute deadline; its cost plus the first attempt remains within the same $40 cap.

Original Sail baseline job 11146293 independently stopped after HTTP 500 errors,
preserving 123 outcomes and $6.6253 charged/reserved. Its credential cleanup caused
new job 11161753 to fail before any evaluation call or GPU creation. The credential
lease and one-request retry were repaired; diagnostic CPU job 11161854 was released
and CPU job 11161885 completed the baseline. Its SFT startup stopped on the missing expiry field; replacement CPU job 11162308 completed SFT evaluation. Existing outcomes were not overwritten.

Canonical remote evidence is under
`/data/user_data/yutengz/multitab-distill-rl-20261111/results/training_v1/scaleup_v2/paired_eval_v1/`.
It contains the immutable plan, explicit pre-evaluation amendments, task/split
hashes, source hashes, API preflight evidence, raw decisions/outcomes, resource
records and summary. [Runnable protocol](../../training/evaluation/README.md).

Recovery note (2026-11-15): all 24 Sail tests completed once; CPU-only job 11162308
reuses those results and evaluates only SFT. CPU-only watchdog 11162307 independently
deletes the SFT deployment at its deadline; final verifier 11162318 checks release.
No Babel GPU, baseline GPU, new training or RL operation is submitted.

Cleanup required the documented `ignoreChecks=true` deletion parameter because
the service had recently handled inference requests. The model and checkpoint
remain retained; deployment state is DELETED with zero running replicas.
[Deletion API](https://docs.fireworks.ai/api-reference/delete-deployment).
