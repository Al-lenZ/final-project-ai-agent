# Gemma 31B SFT throughput comparison

This systems experiment compares batch sizes 8 and 16, each with the pinned
official cookbook's `group_by_length` disabled/enabled. Grouping uses JSONL byte
length as a token-length proxy (`length_group_factor=50`). It is not a quality
experiment or RL. No held-out data is used.

The 522 existing pilot training decisions are re-rendered with the exact Gemma
tokenizer and completion-only loss mask, excluding over-16k examples without
truncation. A seeded random subset of 128 retained decisions is frozen; every
arm processes exactly this subset once. All arms use rank/alpha 32, pipeline
depth 1, one rendering worker, and LR=0 while still executing forward/backward
and optimizer calls. Formal SFT retains LR=1e-5. No benchmark adapter is promoted.

One 4-B200 trainer is reused across all arms, with independent recipe clients.
The parent owns cleanup; per-arm service closure does not delete the trainer.
The same tested supervisor reserves budget before creation, has a 20-minute
hard deadline from before creation, a 300-second backend inactivity timeout,
and verifies deletion on success, exception or termination. No sampler is
created. A separate Babel CPU job owns the controller, so laptop uptime is not
required. Collection scripts, environments, and split assignments are untouched.

Report full-epoch useful tokens divided by measured step time as the primary
comparison; report wall time and warm-up-excluded throughput separately. Dropping
the first step changes which lengths are measured, especially under grouping,
so warm-up-excluded figures alone must not select the winner. This single-pass,
fixed-order experiment is a provisional configuration choice on the pilot
distribution, not proof of the optimum on the enlarged dataset. No remote GPU
memory measurement is available.

## Run and budget

- Babel job: `11159415`; run directory:
  `/data/user_data/yutengz/multitab-distill-rl-20261111/.runtime/fireworks-controller/throughput-v1`.
- Trainer: `mt-gemma-smoke-throughput-20261115-v1`.
- On November 15, the authenticated billing page showed $5.07 month-to-date,
  $195.93 prepaid balance, $200 usage limit, and auto-reload off. Billing can lag.
  The previous SFT reservation was conservatively reduced from $60 to $10
  (still above its $3.21 whole-walltime estimate); the prior RL $110 reservation
  remains unchanged. This run reserves $60: total $180 plus $20 contingency.
- Published B200 rate: $13/GPU-hour, or $52/hour for this trainer. Measured
  walltime estimates are not invoices. No RL retry is authorized in this phase.

## Completed results

All arms processed exactly **1,009,060 shifted input tokens**, with finite loss.
The actual Gemma renderer retained 477/522 pilot decisions; the selected 128
contain 8,299 supervised target tokens. Earlier 482/522 counts used a different
tokenization audit and must not replace this exact-renderer count.

| Batch | Length grouping | Full-epoch step token/s | Excluding first step | Arm wall seconds |
|---:|:---:|---:|---:|---:|
| 8 | Off | 7,466 | 8,582 | 257.34 |
| 8 | On | 9,090 | 9,054 | 117.74 |
| 16 | Off | 9,919 | 9,894 | 108.64 |
| 16 | On | 10,105 | 10,042 | 107.49 |

The first arm's wall time includes trainer readiness and its first step is
slower; do not interpret the roughly 35% difference against that arm as an
unconfounded improvement. With grouping enabled for both, batch 16 is about
11.2% faster than batch 8 over the full pass. At batch 16, grouping improves the
observed rate by only 1.9%; that is too small for a reliable causal claim from
one short run. No repeated trials or GPU memory telemetry were collected.

Selected configuration: **batch 16, grouping on, factor 50, rank/alpha 32,
16k context, pipeline depth 1, LR 1e-5, initially one epoch**. Preserve final
assistant-only weights, existing train/validation/test splits, and checkpoint
every 20 steps. Start formal training from the base model, not benchmark
adapters. `formal_sft_config.json` is deliberately launch-disabled: final token
audit and fresh budget reconciliation must precede a bounded formal run.

For planning, discount the observed rate to 8,000 token/s: about **$1.81 per
million input tokens** at [the published $52/hour bundle rate](https://fireworks.ai/pricing),
plus startup, checkpoint and cleanup time. The final token count determines
whether a full epoch fits the remaining budget; no full-epoch cost is promised
before that count exists.

Total resource lifetime was **612.66 seconds (10m13s)**; whole-walltime cost
estimate **$8.85**, not a settled invoice. Parent cleanup succeeded, and an
independent API query confirmed `JOB_STATE_DELETED`, empty active trainer and
deployment listings, and no next page. No RL was retried. The previous budget
reservations remain conservative after this test.

Machine-readable summaries: `throughput_results.json`; private per-step
evidence: `.runtime/training/throughput-evidence/` locally and the run directory
above on Babel. Existing training tests: **44 passed**. At completion, collection
continued with **1,913 qualified / 2,472 attempts**, phase charged/reserved
**$16.47 / $60**; user_data had **241 GiB available**. Collector and shared LLM
source hashes remained unchanged.
