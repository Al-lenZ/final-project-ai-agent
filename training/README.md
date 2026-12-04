# Behavior distillation: data collection, training and evaluation

**Current result (November 15):** Gemma 31B formal SFT completed 257 steps on
4,097 token-audited decisions from 1,984 qualified trajectories. The locked
24-task comparison completed with **Sail base 2/24 versus Fireworks SFT 22/24**.
Babel used CPU only for this evaluation; all evaluation resources were released.
Different providers, the small fixed-site sample and incomplete long-trajectory
coverage limit attribution. No RL retry was performed. See the
[study and compact evidence](../reports/gemma_sft/README.md),
[formal SFT configuration and audit](fireworks/FORMAL_SFT.md), and
[evaluation protocol](evaluation/README.md).

Only source, configurations, tests and compact audit/results are versioned here.
Raw trajectories, training exports, weights/checkpoints, credentials and runtime
caches remain in ignored project storage. Paid launch configurations stay disabled
or require the recorded run-specific release and budget files; cloning this repo
does not authorize or automatically start a paid run.

## Earlier pilot and planning history

The dated notes below describe earlier stages; the completed study above supersedes
their pending collection, training and evaluation status. The RL diagnostic code and
notes document the earlier bounded attempt, not a completed RL improvement study.

**Expanded Gemma experiment (November 14):** [data, budgets and SFT/RL plan](FIREWORKS_SCALEUP_PLAN.md). Babel CPU job 11146293 is collecting a target of 2,100 verified trajectories, with a separate Gemma 31B Sail baseline. Fireworks and Sail ceilings remain $200 and $300. The user subsequently authorized strictly bounded B200 runs. A four-step Gemma SFT mechanics smoke passed and its GPU resources were deleted; expanded-data SFT has not run. See [Babel status](BABEL_STATUS.md) for current evidence, [independent controller](fireworks/BABEL_CONTROLLER.md), and the [single-decision RL diagnostic](fireworks/RL_SMOKE.md). None of these mechanics checks establishes improved browser-task performance.

**Resource-plan update:** the user has now specified eight L40S GPUs on Babel, at most
48 hours per job, persistent storage under `/data/user_data/yutengz/`, and a $50–100
Sail training-data allowance. The [revised Babel plan](BABEL_PLAN.md) supersedes the
small-scale resource/data targets below: 50–100 demonstrations remain the pilot;
the proposed formal SFT corpus is now 2,000–3,000 qualified, diverse trajectories,
subject to measured cost/yield and task-pool coverage. BF16 LoRA is the first candidate.

Status (November 14): the authorized Babel pilot is complete; see
[execution status](BABEL_STATUS.md). Website checks passed and collection produced
60 qualified trajectories for $0.335492 in recorded Sail spend. The 16k context
audit retained 482 complete decision examples. Job 11142893 passed eight-A6000
device/NCCL checks, Qwen3-4B LoRA training from step 0 to 10, and checkpoint resume
from step 10 to 20; saved artifacts were independently verified. This establishes
training mechanics, not improved browser-task success or a resolution of the prior
L40S-node communication failure. Held-out effectiveness evaluation and RL have not
run. This directory remains independent of the frozen v4 evaluation code and its
publication plan. Collected data lives under ignored `results/training_v1/`.

## What is implemented

- `trajectories.RecordingLLM` wraps the current chat client. Before each model call it
  deep-copies and saves the actual messages and tool schemas. This preserves the input
  even when `BrowserAgent` later replaces old observations with superseded markers.
- Each decision has an exclusive, immutable request/reply pair linked by a SHA-256
  hash. Partial requests and infrastructure failures remain distinguishable. Provider
  headers, clients and full raw responses are not serialized; configured secrets and
  credential patterns are checked before saving or forwarding the prompt.
- `collect.py` reuses the existing browser agent, action limits and deterministic
  checkers for sequential or parallel-prompt teacher demonstrations. It refuses paid
  collection while the current evaluation/review/publication pipeline is incomplete.
  Babel collection additionally requires a verified release file, a live-site task
  hash match, and one persistent Sail ledger shared across output directories. The
  initial acquisition cap is $5 within the $100 training allowance; the default target
  is 60 qualified demonstrations. Completed valid failures are retained, not rerun.
- `export_sft` exports only completed, checker-verified successful episodes with zero
  recorded malformed, ignored, failed or truncated tool interactions. It verifies
  request hashes, complete decision coverage, tool-call/result pairing and split metadata.
- The output is conversational `prompt`, `completion`, `tools` JSONL. Each completion
  contains only the current assistant decision. Previous decisions are context, not
  additional targets. Provider reasoning fields are removed; structured function
  arguments are normalized to objects. No final checker result or hidden reference
  answer is inserted into the prompt by the exporter.
- Split checks reject a declared task group or target entity crossing train/validation/
  test boundaries. They depend on complete, correct entity metadata; the code cannot
  infer every semantic overlap from a task ID.
  Search pages may incidentally show held-out products; an unseen-entity claim also
  requires auditing entities exposed in observations, beyond these declared target IDs.
- `terminal_reward` is a proposed binary verifier reward: submitted and verified success
  is 1, valid model failure is 0, and infrastructure failure is unscored. This helper
  is not an implemented RL training loop.

The current recorder captures the model-visible accessibility tree, not the entire DOM,
screenshots, or a reproducible server snapshot. Successful trajectories can still contain
inefficient or unhelpful actions. A quality sample audit remains necessary before SFT.

## CLI and data contract

Run from the repository root. The first command is offline; the collection command is
for a future, separately budgeted pilot with ready, validated websites on the harness's
local ports. The current temporary websites are scheduled for cleanup after evaluation;
this prototype does not provision or prolong cloud resources.

```bash
./scripts/repo-run uv run --offline python -m training.collect plan \
  --tasks data/TRAINING_TASKS.jsonl --splits data/TRAINING_SPLITS.json \
  --max-tasks 10

# Future collection only: replace placeholders and choose an explicit pilot spend cap.
./scripts/repo-run uv run --offline python -m training.collect collect \
  --tasks data/TRAINING_TASKS.jsonl --splits data/TRAINING_SPLITS.json \
  --max-tasks 10 --budget YOUR_PILOT_CAP --out results/training_v1/pilot

./scripts/repo-run uv run --offline python -m training.collect export \
  --raw results/training_v1/pilot --splits data/TRAINING_SPLITS.json \
  --out results/training_v1/sft_export

./scripts/repo-run uv run --offline python -m pytest -q training/tests
```

The uppercase task/split paths are placeholders, not existing or audited datasets.
Task JSONL uses the existing `TaskInstance` schema. The split manifest has this form:

```json
{
  "schema_version": 1,
  "task_specs_audited": true,
  "tasks": [
    {
      "task_id": "a-new-training-instance",
      "split": "train",
      "group_id": "independent-task-family-instance-group",
      "entity_ids": ["shop:product:held-in-target-id"]
    }
  ]
}
```

Set `task_specs_audited` only after checking instructions and reference/checker semantics.
Known ambiguous historical task IDs are refused. Declaring a new task ID does not resolve
an inherited generator ambiguity. Entire repeated instances, related variants and target
entities must be assigned together before collecting data. Existing evaluation trajectories
are development material, not a fresh unseen test set for the trained student.

Each invocation writes a new collection directory; existing outputs are never overwritten.
The model default is DeepSeek Flash, and both teacher conditions are collected for each
selected task. Default maximum 10 tasks therefore means 20 attempted episodes, not 10.
Failed episodes remain on disk and count toward collection cost but are not SFT targets.
For a serial-versus-parallel distillation comparison, later pair demonstrations by training
task and balance supervised-token/update budgets; this exporter does not do that balancing.

## Proposed sequence

1. **Validate collection and data quality.** Start with 10–20 fresh tasks and both teacher
   policies. Inspect action references, successful submissions, snapshot completeness and
   failure rates. Build train/dev/test splits before any training; exclude or correct and
   re-audit the known task-spec ambiguities in a new training task version.
2. **Behavior-distillation SFT.** Start with a 4B text instruction model and LoRA. Aim for
   50–100 successful demonstrations for a feasibility test; the revised formal target is
   2,000–3,000 diverse qualified trajectories under the Babel plan. Supervise the next
   tool-call batch and final submission. No teacher logits or
   long reasoning targets are required. Measure actual student-tokenized context lengths,
   loss masks and GPU memory before choosing context length or estimating runtime.
3. **Online RL pilot after the student can sometimes succeed.** Start with two or three
   read-only templates at N=1/2, a small fixed training task pool, and G=4 fresh attempts
   per task from the current student. Start with a few update rounds, not a large job.
   Preserve an SFT reference/KL control, fixed action/turn limits, and binary terminal
   verifier reward. Log all-zero/all-one reward groups; frequent all-zero groups call for
   easier training tasks or better SFT, not fabricated positive rewards.
4. **Compare base, SFT, and SFT+RL on locked held-out tasks.** If resources permit, add an
   equal-budget continued-SFT/rejection-sampling baseline to test whether RL adds more
   than additional successful demonstrations. Use new target entities and N=8 as separate
   generalization tests. Select checkpoints on validation only. Report all attempted
   evaluation episodes, actual browser task success, action errors, duplication, calls,
   and total GPU/API/environment cost; action imitation accuracy alone is insufficient.

One RL round over 20 tasks with G=4 already requires 80 complete browser episodes; five
rounds require 400, before validation. GPU inference/training and environment execution
must be profiled, so the existing AWS/Sail ceiling is not evidence that a full RL study
will fit. CPU preparation allocates no GPU and makes no additional paid API calls.

## RL work still required

- **Policy backend and optimization:** load the student/adapters on a GPU, record sampled
  token IDs and behavior-policy log probabilities, mask environment/tool observations out
  of the policy loss, update weights, and synchronize the rollout policy after updates.
  These fields are not in the current behavior-distillation recorder.
- **History semantics:** the current agent rewrites earlier observations. TRL's usual
  multi-turn tool loop requires prefix-preserving histories. Choose an explicitly specified
  append-only student harness for all training/evaluation arms, or implement a custom
  per-decision rollout/training path that recomputes likelihoods using each actual saved
  context. Naively concatenating final mutated histories would score the wrong inputs.
- **Independent initial states:** give the G attempts the same task and initial state but
  separate browser contexts. Read-only tasks simplify this. Write tasks additionally need
  isolated server-side carts/accounts or database snapshots; browser isolation alone does
  not reset shared forum content. Apply the same reset contract during evaluation.
- **Reward validation:** fix and independently recheck training-task semantics. Keep gold
  answers, checker internals and reward state out of model observations. A buggy evaluator
  can become a training target. Preserve infrastructure errors separately from agent failure.
- **Framework/version verification:** install and pin a GPU training stack separately after
  hardware is chosen; the existing repo environment does not contain a tested SFT/GRPO stack.
  Tokenizer/tool-template compatibility and small end-to-end runs must pass before scaling.

References checked 2026-11-11: [TRL tool-call SFT](https://huggingface.co/docs/trl/sft_trainer),
[PEFT quantized adapter training](https://huggingface.co/docs/peft/developer_guides/quantization),
[TRL GRPO agent/environment APIs](https://huggingface.co/docs/trl/grpo_trainer),
and [WebRL](https://arxiv.org/abs/2411.02337). These support the proposed route; no result
from those papers is a promised outcome for this project.
