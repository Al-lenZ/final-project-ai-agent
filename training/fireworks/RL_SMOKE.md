# Bounded Gemma RL mechanics diagnostic

This is a single terminal-answer contextual-bandit experiment on frozen real
shopping-page observations. It does **not** evaluate live multi-step browser
navigation, tab management, tool execution or agent improvement. Muse is not used.

Four completed, checker-successful teacher episodes are selected deterministically
from the existing **training** partition: two price lookup and two unit-cost
tasks, each with two target products. The model sees the task instruction and
the final saved browser observation, never the teacher's submission or privileged
checker facts. Its response is a numeric JSON object. No prompt is truncated;
the longest selected prompt is 7,561 tokens, with up to 512 output tokens.
Every source request, outcome, split manifest, dataset and checker is hashed.

Reward is binary exact task success from the existing `multitab.tasks.check_read`,
preceded by a stricter JSON/keys/finite-number gate. Incorrect, incomplete,
boolean, negative-price exploit, extra-key and malformed responses are rejected.
The original checker is unchanged. Infrastructure failures abort rather than
being relabelled as task failure. Zero-variance reward groups are skipped without
inventing positive rewards or running extra paid attempts.

The pinned official **synchronous** `training.recipes.rl_loop` performs GRPO:
4 completions per task, 4 groups per step, one epoch over exactly 4 tasks,
temperature 1, LR 1e-6, LoRA rank/alpha 32 and gradient clip norm 1. There can be
at most **16 training completions, one optimizer update and one diagnostic
post-update completion**. The latter uses a training task and is not held-out
evaluation. Logged rollouts retain sampled token IDs, behavior log probabilities,
loss masks and rewards. Only generated tokens contribute to loss.

Initialization restores the prior mechanics-only SFT checkpoint
`mt-gemma-smoke-20261115-v1:step-4`; it is not a fully trained policy. The sampler
receives the trainer's restored weights before initial sampling and updated
weights after optimization; synchronous hotload and full prompt-cache reset
prevent sampling across policy versions. The final resumable checkpoint is saved.
No model is promoted or published.

## Cost and resource control

The verified immutable Gemma shape uses 4 B200 for training plus a linked
4-B200 sampler (one replica each), at $104/hour using the current published
$13/B200-hour rate. The parent starts a **600-second deadline before creating
either resource**. At deadline/failure it stops the recipe, scales inference to
zero, deletes its own stable trainer and deployment IDs, and verifies both are
deleted. The trainer has a 300-second inactivity timeout; the deployment is
tagged `for_training` and linked to it for backend cleanup. No automatic retry.

The 10-minute full-bundle wall-time estimate is $17.33, not an invoice guarantee.
Conservatively reserve $110 for this attempt pending actual billing, covering a
full hour if required by billing granularity. Combined with the prior SFT's $60
reservation, this is $170, leaving $30 of the unchanged **$200 total**. The gate
requires at least $20 for teardown/storage uncertainty. Reservations are not
refunded from telemetry alone and must be reconciled before more paid runs.

Everything runs from the existing Babel user_data project, in a separate CPU
Slurm job and Fireworks environment. The active teacher collector, its site and
the original evaluation are not modified. Code: `prepare_rl_snapshot.py`,
`bounded_rl.py`, and `../babel/fireworks_rl_smoke.sbatch`. Private artifacts are
under `.runtime/fireworks-controller/{rl-input-v1,rl-smoke-v1}`.

Before paid launch, 43 local training tests passed; a CPU-only synthetic
contract check also built four official GRPO datums with positive/negative
advantages. Synthetic fixture rewards are solely a unit check and are never
sent as real training rollouts. The Babel CPU preflight validated all four real
prompts against the pinned Gemma renderer and original checker.

A successful API flow alone is insufficient: report the number of mixed-reward
groups, actual optimizer steps, gradient norm, synchronization and checkpoint
outcome separately. If all groups have equal reward, report zero updates. No
browser success-rate improvement can be inferred from this diagnostic.

## First live attempt: startup timeout, no RL updates

Babel CPU job **11156601** created the owned trainer and sampler at approximately
23:22:49 ET on November 14. The trainer reached healthy RUNNING after about
113 seconds. The sampler remained CREATING with `initializing model server
(1 replicas)` and did not reach READY during the SDK's 300-second startup wait.
The worker failed before restoring the checkpoint, sampling or optimization.
There were **zero rollout files and zero optimizer updates**; RL has not passed.

The parent immediately scaled inference to zero and deleted both resources.
Create-to-confirmed-cleanup took **329.87 seconds (5m30s)**, below the overall
10-minute limit. Independent control-plane checks confirmed the trainer DELETED
and no remaining active trainer or inference deployment. No paid retry was made.

Full-bundle wall-time at $104/hour is approximately **$9.53**, an estimate rather
than a reconciled bill; initialization billing and actual invoices are not
established by this calculation. Keep the $110 reservation. The deeper reason
for slow server readiness was not exposed; this is an infrastructure-startup
failure, not a measured reward or GRPO failure. Increasing the wait or repeatedly
recreating resources would require a fresh remaining-budget assessment.

The teacher collector continued unchanged, reaching 1,391 accepted trajectories
of 1,784 completed attempts with $11.64075256 charged/reserved in its $60 phase
budget. Source hashes match the protected pre-repair snapshot. All 44 local
training tests pass, including sampler deletion verification. Private logs and
cleanup evidence remain on Babel under `rl-smoke-v1`; local copies are in
`.runtime/training/rl-smoke-evidence` and `rl-final-resource-check.json`.
