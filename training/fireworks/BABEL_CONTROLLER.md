# Fireworks control from Babel

Canonical project: `/data/user_data/yutengz/multitab-distill-rl-20261111`.
All controller code, dataset inputs, CPU environment, caches, logs and recovery
metadata stay in this project. Fireworks model/optimizer checkpoints stay on
Fireworks. The cookbook's local `dataloader.json` records the matching recipe
step and dataset cursor; retain it with the remote checkpoint reference.

## Current operation

`training/babel/fireworks_controller.sbatch` runs independently through Slurm:
account `cx`, partition `brisket`, QoS `brisket_qos`, 2 CPUs, 12 GiB, no GPU,
48-hour limit, no automatic requeue. These permissions were checked live before
submitting job **11155933**. The submission runs from a Slurm-spooled script, so
closing the laptop or SSH connection does not stop it. Node failure and Slurm
walltime still apply; a new CPU job can reuse the persistent environment/data.

The controller uses the official Fireworks cookbook pinned at
`74e103ab4249d508912ccf264793e655980eead0`, SDK `1.2.33`, CPU PyTorch `2.15.0`,
and Gemma tokenizer revision `842da3794eaa0b77d5f08bae87a17459d91ff475`.
Its environment is `.runtime/environments/fireworks-controller`, separate from
the active trajectory collector. No model weights or CUDA dependencies are
required on Babel for this remote GPU controller.

Default mode is **prepare**, which makes no paid Fireworks calls:

1. Verify official recipe imports and explicit configuration.
2. Wait up to 40 hours for `teacher/complete.json` and the Fireworks export
   manifest under `results/training_v1/scaleup_v2`.
3. Verify the export hash; never train from the in-progress collector files.
4. Render every decision using Gemma's actual renderer, verify final-decision-only
   supervision, and write a separate 16k-compatible copy. Overlength decisions
   are explicitly listed and excluded without truncation. Source data is intact.
5. Save the audit and stop with `data_ready_paid_launch_disabled`.

Status, Slurm logs, prepared data and recipe recovery files are under
`.runtime/fireworks-controller`. This path is gitignored. A dedicated mode-600
`credentials.env` contains only the Fireworks key; it is independent of the
collector's temporary Sail credential. It is retained for subsequent authorized
training and should be removed when this Fireworks experiment is finished.

## Paid training gate

`babel-plan.json` deliberately keeps the generic launcher disabled. The user
now permits B200 under strict runtime/cost limits; paid work uses the separate
parent-supervised `bounded_b200.py` entry point below. The custom H200 attempt
was denied. A small B200 SFT smoke has passed; full-data SFT and RL have not run.

After an accessible economical Gemma LoRA shape and its current cost are
verified, materialize the exact shape in the plan and enable the existing
authorized run. `--mode train` re-reads its live configuration, rejects hardware
changes, calls `resource_policy.py`, and reserves estimated run cost plus a
15-minute inactivity allowance in a durable ledger before calling the recipe.
Reservations are conservative and are not automatically refunded after failures.
Do not enable launch with an unverified shape or stale price assumptions.

The configured SFT uses 1 epoch, batch size 8, LoRA rank/alpha 32, LR 1e-5,
16k context, seed 42, and a resumable checkpoint every **20 optimizer steps**.
Only the final assistant decision in each example receives loss. It does not
randomly split individual decisions for evaluation; use the existing disjoint
held-out task entities for subsequent browser evaluation. No inference
deployment, promotion, or RL run is created by this script.

The recipe cleans up its trainer on successful completion. On errors its
recovery metadata is retained, and the configured backend inactivity timeout is
15 minutes. A controller alarm bounds paid run duration; the ledger reserves
this inactivity tail. Check remote resource state after every paid attempt and
reconcile the actual bill before reusing reservations. The paid execution branch
has not been exercised against a live trainer while the hardware gate is closed.
This paragraph describes the disabled generic launcher; the separate B200 smoke
uses a 5-minute inactivity fallback and confirmed deletion, as described below.

For continuation, retain the existing run directory and `dataloader.json` with
the checkpoint reference. The current cross-job `resume_checkpoint` option
loads remote training state; verify data-cursor restoration before calling it an
exact continuation of the same data order. Checkpoint persistence alone does
not establish cursor-correct recovery.

## Latest authorization: B200 with a strict timer

The user has now allowed B200; this supersedes the earlier hardware prohibition.
The generic controller still only prepares data. The separate `bounded_b200.py`
entry point owns a single 20-minute SFT smoke with a stable trainer ID, a parent
watchdog, confirmed deletion and a 300-second backend inactivity fallback. It
uses the same private Fireworks credential, dedicated CPU environment and
$200 cumulative budget. No sampler is created. A conservative $60 reservation
is retained until billing reconciliation. The small pilot smoke must not be
reported as expanded-data training or as a model-quality improvement.

First smoke completed successfully in 222.26 seconds including resource startup
and confirmed deletion: 31 accepted pilot decisions, 4 optimizer steps, final
resumable and sampler-weight checkpoints saved, and no active trainer or
deployment afterward. See `../BABEL_STATUS.md` for measured results and cost caveats.
