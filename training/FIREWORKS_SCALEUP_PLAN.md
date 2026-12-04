# Gemma 31B: expanded data, SFT and conditional RL

Updated November 14, 2026. User-authorized ceilings: **Sail $300 cumulative**, **Fireworks $200**. The user subsequently authorized B200 when necessary, with strict runtime and cost controls. The earlier B200 exclusion is superseded. This experiment is separate from the frozen course evaluation and its report.

## What the earlier pilot established

The prior 60 successful trajectories and 20 optimizer steps deliberately tested collection, eight-GPU LoRA and checkpoint resume. Short elapsed time alone does not show that training is useless, but this pilot supplies no evidence of improved browser performance. Formal training needs diverse verified examples and a held-out comparison, not an arbitrary GPU-runtime target.

## Running data expansion

Babel CPU job **11146293**, account cx, brisket/brisket_qos, 8 CPUs, 32 GiB RAM, no GPUs, maximum 48 hours. Canonical root: `/data/user_data/yutengz/multitab-distill-rl-20261111`. Outputs: `results/training_v1/scaleup_v2/`. Source is allowlisted, tests run before collection, and a project lock excludes concurrent collectors. Original evaluation code, results and website infrastructure are unchanged.

1. Crawl actual product pages across 40 search terms. Retain uniquely named, simple products with positive finite prices; do not invent product facts or screenshots. This new catalog is stored separately from the original benchmark data.
2. Build 3,600 train candidates, 120 validation tasks and 240 sealed test tasks, with entity-disjoint target pools. Preserve old pilot entity assignments. Six curriculum families: price lookup, quantity subtotal, per-product price threshold, exact cart, cheapest-k cart and budget-filtered cart. N=2/4/8 dominates, with a small N=1 calibration slice. Ties and threshold boundaries are explicit and checker-tested.
3. Independently recheck live training product facts, searches, homepage interaction and exact fresh carts for N=1/2/4/8 before any paid collection.
4. Use Sail DeepSeek V4.1 Flash, native browser tools and the multitab-parallel harness. Target **350 accepted trajectories per family = 2,100 total**; this is a target, not a promised yield. Stop if candidates or the cost ceiling run out. Two concurrent episodes use distinct browser contexts and fresh customer carts.
5. Keep every attempt and immutable per-decision input/output snapshots. Only submitted, checker-successful episodes with no protocol/tool errors enter SFT. Failures remain separate evidence and potential future RL training prompts, not fabricated successes.
6. Export Fireworks chat JSONL: prior assistant messages have weight=0 and only the current decision has weight=1. Preserve tool schemas and call/result pairing. No teacher reasoning fields, hidden checker answers or evaluation results are injected into prompts.
7. Run the exact requested `google/gemma-4-31B-it` baseline through Sail on the fixed test set. Test success and strict SFT-quality success are separately counted. Do not select training data or hyperparameters using test outcomes.

A recorded successful trajectory is not an independent website or task family. The catalog has appeared in development, and search pages may incidentally expose held-out products. Claims are limited to this shop curriculum, not WebArena-wide or unseen-website generalization. Expanded synthetic task *specifications* are deterministic; demonstration *trajectories* require real browser execution and verified outcomes.

## Budget enforcement

To avoid double-counting assumptions about old billing, the collector conservatively reserves the entire **previous $200 Sail ceiling** for past work, even though recorded actual spend was lower. New limits: $60 teacher collection, $20 baseline and $20 contingency/compatibility probes, totaling $300 including prior reserve. A tiny Gemma tool-compatibility probe has its own $1 ceiling within contingency; its first call cost $0.00001776. Unused budget is not a target to spend.

Every new model call durably reserves a conservative input-byte/output-token charge before sending. Recorded usage settles it; timeouts and killed processes retain the reservation. Automatic HTTP retries are disabled. One process owns each phase ledger, with concurrent coroutines sharing it. Restarts preserve completed attempts and costs. Stop on infrastructure/budget failures; at most three bounded stage launches are allowed, not unlimited retries.

Teacher balanced rates were verified using Sail `/v1/models`: input $0.07/M, cached $0.005/M, output $0.22/M. Gemma 31B balanced: input $0.12/M, cached $0.08/M, output $0.60/M. Prices are metadata snapshots, not proof of final invoice reconciliation. Collection costs are measured from actual usage rather than extrapolating the easy 60-case pilot.

## Fireworks: verified support and the cheaper-GPU constraint

Authenticated model metadata confirms `accounts/fireworks/models/gemma-4-31b-it` supports tools, LoRA SFT and LoRA RL. The account has sufficient nominal H200/B200 GPU quotas; quota is not guaranteed capacity or authorization for a particular shape.

The complete public training-shape response currently exposes **only B200 Gemma shapes**. Gemma 31B LoRA uses 4 B200; its linked RL sampler uses another 4 B200. There is no Gemma entry in the published Serverless Training pool, and the model catalog does not advertise Managed SFT for this model. Consequently the generic managed "$3/M tokens" rate must not be applied to this Gemma Training API job.

| Option | Current published rate / resource | Decision |
|---|---:|---|
| Public Gemma31B LoRA SFT shape | 4 B200 × $13/hour = $52/hour | Authorized for a single bounded 20-minute SFT smoke; no automatic retry |
| Same trainer + linked RL sampler | 8 B200 × $13/hour = $104/hour | Not launched; requires measured rollout economics within the same total budget |
| Proposed Gemma31B 16k / 1 H200 LoRA | Hypothetical $8/hour if supported | Account returned PermissionDenied on shape creation; **not available/validated** |
| Public Llama 3.1 8B or Mistral 24B LoRA | Public 1 H200 shapes, $8/hour | Cheaper Fireworks alternative, but changes the requested student; not silently substituted |
| Gemma31B QLoRA on authorized Babel A6000/L40S | Uses existing university allocation | Preferred same-model fallback to validate; no paid Fireworks trainer launched |

The official CLI clone initially failed because its attached deployment clone lacked a required image tag. Direct creation of an unattached single-H200 shape was then explicitly denied by Fireworks. This is a platform permission limitation, not a local approval rejection. No trainer, sampler or billed GPU was created. Do not retry by quietly falling back to B200 or by pretending a new GPU name makes an existing validated shape compatible.

## SFT experiment once data are ready

Keep the student's model fixed. Use the official Fireworks Gemma renderer to audit tool-call serialization, completion-only masks, real token counts and 16k/32k length coverage. The official cookbook is pinned locally at `74e103ab4249d508912ccf264793e655980eead0`; tokenizer revision is `842da3794eaa0b77d5f08bae87a17459d91ff475`. The exported format also supports an independently validated HF/TRL + PEFT QLoRA path on Babel. The old Transformers 4.57 pilot environment must not be reused or modified for Gemma 4.

Retain all successful raw trajectories, but avoid paying repeatedly for redundant long prompts. Build a fixed, family/action-stage-balanced decision subset with an initial **20–30M rendered input-token target**, including all six families and early navigation, state-changing actions, checking and final submission. This target must be revised using actual coverage, label-token counts and measured throughput; do not silently truncate observations or hide excluded long/hard examples. Preserve full data for later runs.

Proposed first formal recipe: 4-bit NF4 base, BF16 compute, rank-16/32 LoRA, completion-only loss, one pass initially, gradient checkpointing. Test on a small batch before submitting a full ≤48h Babel run. Measure actual memory/throughput with this 31B model; the 4B pilot's numbers do not establish 31B feasibility. Select checkpoint using validation tasks, then evaluate once on the fixed test tasks. Compare base and SFT under the same model-serving precision, prompt, tool schema, action/turn caps and decoding. A Sail-vs-Fireworks result alone confounds provider/kernel/precision with training; retain the Sail baseline but add a same-stack base-model control before claiming a learning gain.

A useful result is a measured increase in held-out success, fewer wrong/duplicate cart actions, improved submission completion and controlled latency/token cost. Report paired uncertainty and family/N breakdowns, not training loss alone. A small-vs-expanded SFT ablation is optional only after the main held-out evaluation is funded and complete.

## RL: feasible method, not yet an achieved or budget-guaranteed stage

Start RL from a useful SFT checkpoint. Use training-pool prompts, 4 rollouts per task and outcome-based GRPO. Every rollout must come from the **current student checkpoint**; Sail's unchanged base model cannot supply on-policy rollouts for an adapter hosted elsewhere. Reset each cart/context and cap actions and wall time. Initial reward: submitted exact task success, with tool/protocol failures tracked; infrastructure failures are excluded, not labelled policy failures. Add shaping only after reward tests demonstrate that doing nothing, wrong-item shortcuts and non-submission cannot score well.

First measure a 16–32-prompt rollout batch, useful mixed-reward group fraction, environment throughput, memory and projected dollars per update. Only then expand to a small learning run. The training and rollout endpoints both count against Fireworks $200 if used there, including idle GPU time during slow web interactions. B200 is now allowed, but the $200 total is unchanged. The current executable stage is a bounded SFT mechanics smoke; full SFT and especially RL require measured throughput and remaining-budget checks. On Babel a separate serving/training resource split or sequential phases would need validation within the eight-GPU/48h constraints. Offline preference training is a possible cheaper follow-up but must be labelled DPO, not RL.

## Storage and credentials

All canonical raw trajectories, datasets, progress and eventual checkpoints remain under the named `user_data` project. The running job measured about **246 GiB free** at start. Keep 30 GiB minimum free before acquisition; estimate raw JSONL and recorder storage from observed bytes/episode. A 2,100-trajectory collection may occupy a few GiB; measure rather than treat this as a quota guarantee. No page video/screenshot archive is required for the current text-observation agent.

The existing site image is reused; its mutable runtime copy lives in job scratch and is removed on exit. A future local BF16 Gemma base would require roughly 62 GB of weights plus environment/checkpoint headroom; download it only when the fallback training path is selected. LoRA adapters and a small number of optimizer checkpoints should be retained instead of multiple full-model copies.

Fireworks Training API streams batches from the controller, so no S3/GCS bucket or rented persistent VM is required merely to upload this dataset. Fireworks stores training/checkpoint artifacts; documented serverless free retention must not be generalized into an unverified dedicated-storage price. Save manifests, model IDs and resumable state pointers, promote/export selected adapters, and release paid compute explicitly. Any storage or serving cost belongs inside the $200 ceiling.

The Fireworks key is configured only in the local ignored `.env` with mode 600. Only the already-authorized Sail credential is transferred through SSH to the specified Babel `.env`, mode 600, tied to this job and removed on exit. Keys, dependency caches, large data and unrelated poster changes are excluded from commits.

## Sources and current evidence

- [Fireworks compatible models](https://docs.fireworks.ai/fine-tuning/models), plus authenticated `GET /v1/accounts/fireworks/models/gemma-4-31b-it`, training shapes and linked deployment version, November 14.
- [Training shapes](https://docs.fireworks.ai/fine-tuning/training-api/training-shapes), [Serverless Training](https://docs.fireworks.ai/fine-tuning/training-api/serverless), [pricing](https://fireworks.ai/pricing).
- [Official SFT recipe](https://docs.fireworks.ai/fine-tuning/training-api/cookbook/sft), [Training API overview](https://docs.fireworks.ai/fine-tuning/training-api/introduction), [QLoRA/PEFT](https://huggingface.co/docs/peft/developer_guides/quantization).
- Local private evidence: `.runtime/training/fireworks-research/`, `gemma31b-sail-probe.json`, and the Babel job log. Public documentation and account permissions can change; recheck before any launch.

## B200 authorization update: bounded first paid attempt

The user explicitly allowed B200 after asking which GPU was used for the previous
precheck. That 12-case precheck used Sail inference and Babel CPU browser workers;
it was not Fireworks training, and Sail backend GPU hardware was not disclosed.

Live public catalog recheck: 51 shapes, only four-B200 Gemma31B LoRA/full-parameter
options; account trainer/deployment lists were empty. Official current pricing
is $13/B200-hour, hence $52/hour for this SFT trainer. The first smoke uses 32
existing decision rows (actual 16k filtering before creation), one epoch, batch 8,
rank/alpha 32, LR 1e-5, a final resumable checkpoint, and no sampler or promotion.
Its parent controller enforces 1,200 seconds from before trainer creation, kills
the recipe on timeout, deletes the stable own resource ID and verifies deletion.
Backend inactivity is 300 seconds. A $60 conservative ledger reservation covers
uncertain hourly billing granularity and shutdown tail; it is retained until the
actual bill is reconciled. Total authorization remains $200, with $20 reserved
for cleanup/storage uncertainty. No new automatic paid attempt is permitted.

Babel job source: `training/babel/fireworks_b200_smoke.sbatch`; runner:
`training/fireworks/bounded_b200.py`. The standalone preparation job and teacher
collector remain independent. A successful smoke is not evidence of agent
performance improvement. Expand training only after full-data auditing and
observed throughput demonstrate a useful run inside the remaining budget.
