# Formal Gemma 31B SFT, November 15

The user authorized a formal SFT run after collection completion, exact token
audit and budget reconciliation. No RL retry is authorized. Control and data
remain under `/data/user_data/yutengz/multitab-distill-rl-20261111` on Babel.

## Completed collection and audit

Collection produced **1,984 qualified trajectories from 2,641 attempts**;
teacher phase charged/reserved **$18.2858 / $60**. Five families reached 350;
`cheapest_k_cart` reached 234 before the candidate pool was exhausted. The
collection is complete, but the original 2,100 target was not met.

The immutable export contains 10,332 decision examples, all from the training
split. The pinned actual Gemma renderer retained **4,097** examples at <=16,384
tokens and excluded **6,235** without truncation. The retained examples have
**37,963,702 unshifted input tokens**, **37,959,605 shifted training tokens**,
and **514,750 supervised target tokens**. Previous assistant turns have weight0;
only the final assistant decision has weight1. No validation/test data is trained.

| Family | Original decisions | Retained decisions |
|---|---:|---:|
| budget_subset_cart | 2,036 | 866 |
| add_to_cart | 2,663 | 1,219 |
| cheapest_k_cart | 1,788 | 367 |
| unit_cost | 1,357 | 568 |
| price_lookup | 1,196 | 562 |
| price_threshold | 1,292 | 515 |

All 1,984 trajectories contribute at least one retained decision, but only
**193 trajectories retain every decision**. This is therefore step-level SFT
with incomplete coverage of long trajectories, not full-trajectory training
on 1,984 complete examples. In particular, later planning/cart decisions can
be underrepresented. Effectiveness requires a later held-out evaluation.

Audited dataset SHA256:
`fb91dc3e07b78d3ed98ba1375c09e01cf6500b7ce10ee4e52c21861580aff54c`.
Full source export SHA256:
`4539d99639c0f1ff2fe6783eb059f50e2b4bc01061c2c8678a01b13fabc70edd`.

## Run configuration and cost control

- Babel job **11160604**, account cx, partition brisket, QoS brisket_qos;
  permissions and partition were queried before submission. Only2CPUs/12GiB
  on Babel, with remote Fireworks GPU compute.
- Fireworks trainer **mt-gemma-sft-20261115-v1**; one4xB200 LoRA trainer,
  no sampler or inference deployment.
- Gemma4 31B, batch16, length grouping enabled (factor50), rank/alpha32,
  LR1e-5, oneepoch, pipeline1, seed42, max16k. Expected **257 optimizer steps**.
  Start from the base model, not the LR0 throughput-test adapters.
- Resumable checkpoint every20steps; final resumable and inference-weight
  artifact. Saving inference weights does not provision a serving deployment.
- Parent hard deadline **7,200seconds from before create**, backend inactivity
  timeout300seconds, no automatic retry. The parent stops its worker, deletes
  its exact trainer ID, and verifies deletion in `finally`, even on failure.
- Refreshed authenticated billing UI: **$12.51** November usage ($12.39 training,
  $0.12 dedicated), prepaid$188.49, usage limit$200, auto-reload off.
  Preserve **$30** for earlier runs (above their combined whole-walltime
  estimate$21.59), reserve **$110** for this run including inactivity tail,
  and retain at least **$20** for cleanup/accounting/storage. Total planned
  reservation$160, within the unchanged$200 ceiling. Sail remains$300 cumulative.
- At [published $52/hour for the bundle](https://fireworks.ai/pricing), 8,000tok/s
  implies about79minutes/$68.55 of compute; 6,000tok/s implies105minutes/$91.39.
  Startup/checkpoints add time. These are estimates, not invoices or guarantees.

The script rechecks dataset checksums and rejects changed counts before paid
creation. Successful completion requires257steps, the exact shifted token
total, finite losses, and a final checkpoint. The complete epoch may be cut
short by the budget deadline; report partial completion honestly if that occurs.

## Evidence and status

At **10:21 ET November15**, the trainer had completed **4/257 optimizer steps**
and624,250input tokens. LR1e-5, finite losses0.716–1.254, finite nonzero gradient
norms; cumulative training throughput about8,700token/s. This confirms actual
training has started, not that the epoch or quality evaluation has completed.
Resource creation started10:17:56ET; the parent deadline is approximately
12:17:56ET, followed by deletion verification. No inference deployment exists.

Remote run directory:
`.runtime/fireworks-controller/formal-sft-v1/`.
Read `metrics.jsonl`, `recipe-status.json`, `result.json`, `finished.json`, and
`cleanup.json`. A submitted/running Slurm job alone does not establish that
training succeeded or that GPU deletion finished. The controller operates
independently of the user's laptop. No commit/push was requested in this phase.

Audit/coverage and billing evidence were saved separately before launch.
Local tests: **46passed**, including budget-overrun/duplicate-run rejection,
audited-data mutation rejection, process termination and deletion verification.


## November 15: formal SFT completed and GPU release verified

Babel job **11160604 COMPLETED, exit0:0**, elapsed1h13m04s. Completed the
whole epoch: **257/257steps**, **37,959,605shifted input tokens**. All257losses
and gradient norms finite; every gradient norm nonzero. Final cumulative
throughput about9,121token/s. Training metrics do not establish held-out gains.

Cloud API verified all12periodic checkpoints (20,40,...,240), final resumable
`step-257` and promotable inference weights `step-257-481c7ab0` (14records).
Restore reference: `cross_job://mt-gemma-sft-20261115-v1/step-257`.
These artifacts exist after trainer deletion; restoring this final checkpoint
has not been separately tested. Provider status says retained until2026-12-15.

Parent resource lifetime **4,349.57seconds (72m30s)**, cleanup confirmed.
Independent API: `JOB_STATE_DELETED`; archived/resources released/no further
billing; empty active trainer/deployment listings. No RL retry occurred.

Refreshed billing UI: cumulativeNovember **$73.84**, training$73.72 plus
other dedicated$0.12; prepaidbalance$127.16. Increase from the pre-SFT$12.51
snapshot is **$61.33**; this is accrued account usage, not a per-job final invoice.
Whole-resource-walltime estimate is **$62.83**. Remaining against the original
$200spending cap is **$126.16** before any delayed charges and future reserves.
Do not confuse prepaidbalance with budget remainder. No new paid run started.

Evidence: `formal_sft_results.json` and private
`.runtime/training/formal-sft-evidence/`. Formal launch configuration disabled
again after completion to avoid accidental repeat. Model quality evaluation
remains outstanding.
