# Revised plan: behavior-distillation SFT → online RL on Babel

Planning date: 2026-11-11, America/New_York. Status: proposed; no training allocation,
model download, remote deployment, or paid teacher collection was started for this plan.
The independent recorder already has eight passing offline tests.

## Confirmed constraints

- Follow `/Users/yutengz/Desktop/蹬/Babel使用说明.txt`. Use the existing `ssh babel`
  configuration and account `cx`; do not copy SSH private keys or GitHub credentials.
- Canonical project directory will be
  `/data/user_data/yutengz/multitab-distill-rl-20261111/`. Code, datasets, environments,
  weights, checkpoints and results belong under this directory. The local `training/`
  directory is currently a small preparation copy, not a deployed Babel environment.
- Training, GPU inference and evaluation: one node, eight `gpu:L40S` devices,
  partition `preempt`, QoS `preempt_qos`, 32 CPU cores and 256 GB host RAM as the
  starting request. Use at most one such GPU job at a time for this project.
- Each GPU job must stay below the user's 48-hour limit. Use a maximum request of
  `1-23:00:00` (47 hours), and shorter requests for profiling. Longer work resumes
  from persistent checkpoints in another bounded job; this is not a promise that the
  entire study finishes within 48 hours.
- Downloads, environment installation, data processing and tests also run through
  Slurm, using CPU allocations when no GPU computation is needed. Login nodes only
  handle small transfers, job submission, status and small logs.
- The live read-only check confirmed login2, available `preempt`/`preempt_qos`
  configuration and no current jobs for yutengz at that check. No allocation was
  requested. The partition advertises a longer limit, but the user's 48-hour ceiling
  takes precedence. Live partition settings include `PreemptMode=REQUEUE` and
  `GraceTime=0`; a warning before preemption is not guaranteed.

## Dataset scale and diversity

Behavior distillation is the method used to create the SFT supervision: a teacher
produces browser actions, and the student learns those actions conditioned on its
observations. The earlier 50–100 successful-trajectory suggestion was an engineering
pilot, not a proposed final training corpus.

Proposed targets, to be revised from pilot acceptance rate and the actual task pool:

| Dataset | Proposed scale | Purpose |
|---|---:|---|
| Collection/format pilot | 50–100 successful trajectories | Validate observations, action references, checker semantics, student tokenization and cost |
| Formal SFT training | 2,000–3,000 qualified trajectories | Target roughly 1,000–1,500 distinct audited task configurations with two teacher-policy demonstrations where feasible |
| Validation | About 100 distinct held-out tasks | Select checkpoints and curriculum/settings |
| Final test | About 200 distinct held-out tasks | Compare original student, SFT and SFT+RL; three repetitions yield 1,800 evaluation episodes |

At 15–25 useful decisions per successful trajectory, the formal corpus would contain
roughly 30,000–75,000 decision examples. That is an illustrative conversion, not a
measured dataset size. Report unique tasks, entity exposure, templates, sequence-length
distribution, prompt tokens and supervised action tokens as well as trajectory count.
Do not inflate the corpus with repeated runs of the existing 167 instances.

Start with 6–8 well-audited templates and expand coverage only when task generation
and reference checking are reliable. Correct or exclude the known instruction/checker
ambiguities in a separately versioned training suite. Retain both successes and failures
in the acquisition ledger; only qualified success demonstrations enter initial SFT.
For serial-versus-parallel demonstration comparisons, pair the same training tasks and
match training settings and supervised-token budgets. This is an optional secondary
comparison if the primary SFT → RL study needs to stay compact.

Split complete task groups before collecting data. Keep final test instances out of
SFT, RL curriculum construction, reward tuning and checkpoint selection. Training
can emphasize N=1/2/4, with N=8 as a held-out scale test. Distinguish new combinations
of familiar entities from genuinely unseen entities; search pages may incidentally
expose held-out products. The existing entity pool may constrain strict entity splits.
If it cannot support the target diversity, reduce the count or provision independently
versioned catalog/site variants rather than claiming renamed duplicates are new tasks.

Use nested, task-group-balanced data sizes (e.g. 100, 500 and 2,000 trajectories) to
measure a learning curve. The smallest size is a useful baseline, not evidence that
it is sufficient. Additional training seeds follow a successful pilot, within the same
eight-GPU concurrency limit.

## SFT configuration and job structure

- Primary model: the previously proposed 4B text instruction model, pinned to an exact
  revision before download. Consider a 7–8B secondary model only after the 4B path works.
- Start with **BF16 LoRA**, rank 32 (rank 16/64 only as planned validation ablations),
  targeting the attention/MLP linear layers. No full-parameter training is planned.
- Use eight actual training processes via `torchrun --nproc_per_node=8`/DDP or a
  verified equivalent. A GPU allocation alone does not distribute training. Each L40S
  has 48 GB; eight GPUs do not give one DDP process a 384 GB memory pool. L40S uses PCIe
  and has no NVLink, so avoid unnecessary eight-way tensor parallelism for a 4B model.
- Initial microbatch is one decision example per GPU, with gradient accumulation and
  gradient checkpointing. Profile representative long examples before selecting the
  accumulation factor and context length. Use efficient attention/loss implementations
  only after compatibility testing. Fall back to QLoRA or sharding if measured memory
  requires it; LoRA optimizer-state sharding alone does not solve large activation memory.
- Start context profiling around 8k/16k tokens, also measure the fraction exceeding
  these lengths. Never silently truncate required page content or target calls. Any
  compact observation/history policy must be task-agnostic and identical across the
  original student, SFT and RL evaluation arms. Longer context may require a different
  rollout adapter, more memory and more GPU time.
- Train one to two initial epochs with completion-only loss. Check that tool-call
  tokens actually receive loss, observation tokens are masked, and parameters change.
  Choose the checkpoint using validation task success, not training loss alone.

Suggested bounded jobs (these are allocations/planning windows, not measured runtimes):

1. CPU preflight/data audit job, without a GPU request.
2. Eight-L40S GPU integration/profile job, 1–2 hours: verify all eight ranks, memory,
   true optimizer updates, throughput, adapter save/reload and interrupted-job resume.
3. SFT jobs, initially 8–24-hour windows; increase only from measured token throughput,
   always below 48 hours. Approximate training duration from actual processed tokens,
   padding/sequence-length distribution, throughput, epochs, validation and checkpoint I/O.
4. Separate GPU browser-evaluation jobs with dependencies after verified checkpoints.

## RL configuration and scope

Start only after the SFT student succeeds often enough on an easier **training** subset
to produce informative rewards. Use GRPO-style G=4 groups, identical initial task/state
within each group, fixed action/turn limits, a frozen SFT reference/KL control and
deterministic terminal success reward. Infrastructure failures remain unscored.

The first integration test uses 2–3 read-only templates at N=1/2. An initial round over
20 task groups costs 80 complete browser episodes. A 5–10-round pilot therefore needs
400–800 rollouts, in addition to validation. Expand to N=4 and write tasks only after
reward and state-isolation checks pass. Frequent all-zero groups trigger curriculum or
SFT diagnosis; they do not justify altering evaluation labels or inventing success.

A candidate eight-GPU layout is **four training GPUs plus four rollout GPUs**, with
independent small-model replicas for rollout throughput. Test policy/LoRA synchronization
and log-probability consistency before choosing it over a supported colocated setup.
This layout is a proposal, not an implemented or benchmarked training backend. Browser
CPU/service throughput may limit utilization even with eight GPUs available.

The existing harness rewrites old observations; the ordinary TRL tool loop expects
prefix-preserving histories. The RL implementation must either use an explicitly
defined compatible student harness for every comparison arm or implement correct
per-decision likelihood/reward accounting with saved actual contexts. The recorder's
SFT output is not directly an on-policy RL rollout dataset: sampled token IDs, behavior
log probabilities, observation masks, reference-policy evaluation and weight updates
still need implementation.

For the final comparison, prioritize original 4B, SFT, and SFT+RL. Add an equal-budget
continued-SFT/rejection-sampling control if resources allow, so additional training or
successful data alone is not mistaken for an RL-specific effect. Test actual browser
task completion; compare cost and latency using the same student hardware/runtime.

## Sail and infrastructure budget

Treat the new **$50–100 Sail allowance as a training-data sub-budget inside the existing
$200 cumulative Sail ceiling**. Do not silently raise the cumulative cap. Existing
evaluation/review reservations remain funded. No training-data API spend has started.

| Training-data allocation | Maximum USD |
|---|---:|
| Pilot and cost/yield measurement | 5 |
| Main teacher demonstration collection | 65 |
| Difficult/underrepresented cases and audited replacements | 15 |
| Contingency and teacher reference evaluation | 15 |
| Total hard maximum | 100 |

Use $50 as the first expansion checkpoint. Measure cost per qualified trajectory,
not only cost per API call: `all acquisition spend / accepted diverse trajectories`.
For illustration, an observed $0.03 per qualified trajectory would make 2,000–3,000
trajectories cost $60–90. This is a planning example, not a provider price or guarantee;
the pilot determines the achievable count under the cap. Stop expanding when quality,
diversity, validation gains or the cumulative budget do not support more data.

Teacher collection uses Sail and CPU/browser resources; it does not need to occupy
eight L40S cards while waiting for API responses. Student SFT/RL and GPU evaluation
run on Babel. Do not buy additional cloud GPUs for this plan.

Website deployment is a real preflight dependency: verify permitted containers/runtime,
compute-node networking, fresh task-state reset and storage through Slurm. Prefer an
isolated site deployment in the user's own allocation if supported. If AWS-hosted sites
are needed, account for them within the existing $75 AWS ceiling and an explicit runtime
plan. Do not extend or modify the active evaluation's temporary instance implicitly.
The current evaluation's cleanup remains scheduled.

## Storage and recovery

The proposed persistent project layout is a repo checkout rooted at:

```text
/data/user_data/yutengz/multitab-distill-rl-20261111/
  src/  training/  scripts/       # code
  data/                          # versioned task/split definitions
  results/training_v1/
    teacher_raw/  sft/  rl/       # data, rollouts, usage ledgers
    checkpoints/  evaluations/   # persistent training state and metrics
  .runtime/
    models/  cache/  environments/
  reports/
```

Set model/environment/cache paths explicitly under this project; use a job-specific
`/scratch` directory only as an optional runtime mirror. Persist checkpoints and all
required results to user_data before removing only that job's exact scratch directory.
Home contains at most small Slurm bootstrap scripts/logs. The guide's 190/200 GB
threshold belongs to the older GUI project, not this project's quota. Measure this
project's own footprint in a CPU allocation before setting its storage cap.

Checkpoint by both optimizer steps and elapsed time (initial target every 20–30 minutes),
and reserve time for a final consistent save before the job limit. Save adapter parameters,
optimizer/scheduler state, per-rank RNG, sampler/curriculum state, global update counters,
dataset/config hashes and the current policy revision. Use completed-checkpoint markers
and restore only validated saves. Slurm `--requeue` restarts a script; it does not implement
training recovery. Preemption may have no warning, so periodic persistence is essential.

Use the user's existing SSH setup for code transfer. Exclude `.env`, GitHub tokens and
SSH private keys from bundles. Resolve the teacher API credential channel before paid
collection without embedding credentials in code or job arguments. Push through the
existing local authenticated checkout if Babel lacks GitHub push credentials.

Sources: the user-supplied Babel guide and live read-only Slurm checks;
[NVIDIA L40S specifications](https://www.nvidia.com/en-us/data-center/l40s/),
[PEFT distributed training](https://huggingface.co/docs/peft/accelerate/deepspeed),
and [TRL GRPO](https://huggingface.co/docs/trl/grpo_trainer).
