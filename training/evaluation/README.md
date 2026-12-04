# Gemma 31B base versus SFT evaluation

The baseline is **Sail `google/gemma-4-31B-it`** at the user's request. It never
provisions a Babel GPU or a Fireworks baseline deployment. Babel hosts the CPU
website, Playwright, control scripts and evidence. SFT is the final step-257
adapter from the completed formal run, promoted as the private Fireworks model
`accounts/yutengz-f2m8mqx4vbwm/models/mt-gemma-sft-20261115-step257`.

The initial same-provider plan was replaced **before evaluation calls** following
the user's resource preference. Sail currently does not serve Gemma adapters.
The Fireworks model-download API rejects API-key authentication and requests
console/OIDC sign-in. Until export is available, a single bounded Fireworks SFT
inference deployment is the fallback. It creates no trainer and performs no RL.

## Frozen comparison

`paired.py prepare` checks the existing entity/group-disjoint train/validation/test
manifest and writes an immutable `plan.json`. It selects 24 test tasks by a
fixed hash: four per family, spanning N=1,2,4,8 where available, otherwise
N=2,4,4,8. Six separate validation tasks check infrastructure before testing.
Selection does not read previous baseline outcomes. Failed model tasks are not
rerun or replaced. Infrastructure failures are reported separately.

Both arms use `multitab_parallel`, the existing prompt/tools/checkers, temperature0,
top_p1, max8192 output tokens, reasoning_effort=none, 30,000 observation
characters, 8N+4 turns and browser actions, concurrency4, 90-second API timeout,
no automatic SDK retries, one explicit transient-request retry (2-second delay),
and a 600-second episode deadline. Each episode has a
fresh browser context; write tasks get an isolated account/cart. API backend,
chat rendering, numerical implementation and scheduling remain confounds.
Sail rejects the request-level seed parameter, so both arms omit it; seed42
controls task selection only. Requested parameters alone do not prove identical
provider behavior.

Primary metrics: exact submitted task success and paired success difference,
with family-stratified paired bootstrap intervals and exact McNemar test. Show
valid paired denominator plus all assigned and infrastructure counts. This is a
small exploratory fixed-shop experiment, not a claim about new sites or the
effect of the ledger. Repeated test products can make task-level CIs optimistic.

## Budgets and cleanup

Fireworks retains the previous $140 conservative reservations, adds at most $40
for SFT inference, and keeps $20 cleanup/accounting margin within $200. The last
verified billing snapshot before this evaluation was $73.84. SFT inference uses
one 4xB200 BF16 deployment only if its API configuration is accepted. Its 44-minute
resource deadline includes startup; workers stop two minutes before it, and
an independently allocated CPU watchdog and explicit verified deletion bound the allocation. No baseline
GPU and no RL run are allowed.

Sail reserves at most $10 from the prior $20 contingency: previous work $200 +
collection $60 + original baseline $20 + this comparison $10 + remaining
contingency $10 = $300. The comparison uses a durable per-request reservation
ledger; charges for unknown responses remain reserved. Token prices are the
verified Gemma balanced route ($0.12/$0.08/$0.60 per million input/cached/output).

## Evidence

Remote root: `/data/user_data/yutengz/multitab-distill-rl-20261111`.
Run artifacts: `results/training_v1/scaleup_v2/paired_eval_v1/`.
The `plan.json`, per-decision requests/replies, outcomes, `summary.json`, resource
records and `complete.json` distinguish submitted work from completed evaluation
and confirmed resource release. Secrets and environment caches stay ignored.

CPU job 11161753 was submitted to cx/brisket, then moved while pending to the
live-authorized `preempt/preempt_cpu_qos` queue, excluding the original website
node. It started on babel-l5-28 without GPUs. The old baseline on babel-t9-20
and its source files remain unchanged.

## Startup recovery

The original independent Sail baseline (11146293) stopped after three HTTP500
infrastructure failures and cleaned its temporary credential as designed. It
preserved123 outcomes and $6.6253 charged/reserved. This happened just before
11161753 initialized its model client. The new job therefore failed on missing
credentials **before any evaluation call or GPU creation**. Its complete site
validation remains preserved.

A Sail-only credential was restored to the previously authorized project `.env`
(600); its deletion lease now belongs to11161885. Credentials are inherited in
process memory after controller start. One explicit transient-request retry was
added identically to both arms before the first call; `protocol-amendment.json`
records the change. No completed model failures are retried. Diagnostic CPU job
11161854 was released; replacement11161885 uses cx/brisket/brisket_qos CPU only.

`budget-amendment.json` supersedes the original plan's proposed $90 reconciled
prior reserve: retain the full existing $140, add $40 and keep $20 margin. Task
IDs and scientific settings were not changed by this bookkeeping amendment.

Recovery note (2026-11-15): all 24 Sail tests completed once; CPU-only job 11162308
reuses those results and evaluates only SFT. CPU-only watchdog 11162307 independently
deletes the SFT deployment at its deadline; final verifier 11162318 checks release.
No Babel GPU, baseline GPU, new training or RL operation is submitted.

Cleanup compatibility: the Fireworks API rejects deletion after recent inference
unless `ignoreChecks=true` is supplied. The completed evaluation deployment was
deleted with that documented parameter; the model and checkpoint are retained.
[Provider deletion API](https://docs.fireworks.ai/api-reference/delete-deployment).
