# Follow-up v4 protocol (2026-11-11)

This study follows the original grid and [v3 supplemental controls](supplement_aws_v3.md).
It does not replace either study. Frozen choices are in
[the manifest](../data/followup_v4.manifest.json) and
[the controls](../data/followup_v4_controls.json).

## 1. Separate AI review

The current Codex assistant reviewed the existing 100-case stratified failure sample,
using structured local excerpts and targeted source inspection. Each judgment has a
primary cause, optional secondary causes, subjective confidence, human-adjudication flag,
and exact source quotes/line numbers. The source transcripts already omit page snapshots
and truncate some messages; the excerpts introduce further selection. Quotes are validated
against source hashes, but this does not validate the causal interpretation.

The review is saved separately in [reports/failure_ai_review/](../reports/failure_ai_review/summary.md).
Neither human annotation column was filled. Prior per-case labels were hidden during
judgment and compared only after all 100 judgments were saved. This is AI review, not
human validation, and agreement with older AI labels is not accuracy. No failure transcripts
were sent to Sail for this review, and it incurs no Sail API charge.

After this local review was complete, the user explicitly authorized an additional Sail
GLM-5.3 review of the same 100 compact transcripts, task/checker text and annotation rules.
That review is saved separately in
[reports/failure_ai_review_sail/](../reports/failure_ai_review_sail/summary.md). It receives
the full saved compact transcripts, without the local excerpt selection, generator-code
references, task-spec audit, or previous per-case labels. It runs after all website phases,
with concurrency 4, a 16,384-token reply limit and an $8 phase cap. Exact quotes and source
hashes are checked; no human labels are created. Differences between these reviews are
not a controlled annotation-model comparison because their evidence views differ.

The offline [task-spec audit](../reports/failure_ai_review/task_spec_audit.json) found two
possible instruction/reference inconsistencies. The eight-step chain strips digits from
`14-Position` despite instructions specifying punctuation removal. The four-item cart
task's `perspirant` keyword is interpreted as a whole alphabetic token by the generator,
while the instruction's “contains” also permits `Antiperspirant`. Original tasks, answers,
and scores remain unchanged. Only the chain occurs in the frozen follow-up subset; before
any website outcomes, we declared both the full 28-instance analysis and a 27-instance
sensitivity analysis excluding that chain.

## 2. Mechanism experiment: a 2 × 2 factorial

| Factor | Level 1 | Level 2 |
|---|---|---|
| Observation retention | Keep latest visible snapshot for every tab | Keep only snapshots returned in the current round |
| Cross-tab execution | Run tab groups serially | Run tab groups concurrently |

All four conditions use the same neutral batching prompt, tools, multi-tab browser,
30,000-character page limit, canonical observation order, and `8*N+4` model-turn/browser-action
ceilings. All tool results and page snapshots are delivered only after the batch ends.
Within each tab, actions retain model order. Each cell uses DeepSeek-V4.1-Flash on the same
28 existing instances (one per template × N at N=4/8), with three repetitions:
**336 episodes**. Episodes run one at a time with no other Sail jobs from this experiment.

Retention changes model-visible old page observations, not physical browser state,
cookies, open tabs, tab lists, tool history, or the model's own written notes. Concurrent
execution is enabled, not forced: actual overlap and dropped/retained snapshot exposures
are reported as manipulation checks. Thus this estimates the effect of these harness
settings and their induced behavior; it is not a pure hardware speedup or a test of
whether persistent physical tabs are necessary.
Retaining snapshots also changes context length and replacement-marker text; its effect
can include token/latency and representation differences, not only access to past facts.

The concurrent setting applies to the browser actions `goto`, `click`, `type`, `select`
and `back`, grouped by tab. Tab controls (`open_tab`, `switch_tab`, `close_tab`, `list_tabs`)
always run serially; an initial URL supplied to `open_tab` therefore also loads serially.
Wall time starts after authentication and baseline capture and ends before final checking.
It includes model-service latency and the browser loop; provider queues remain a possible
source of timing variation despite excluding our other Sail generation jobs.

Paired main effects and interaction use task-instance averages over three repetitions.
Wall times use mean log times and exponentiated differences. Intervals use 2,000 task-instance
bootstrap draws, 95% pointwise coverage, without multiplicity correction. All submitted
failures and turn-limit outcomes remain in the analysis, including their time/cost.

## 3. Qwen validation

`Qwen/Qwen3.6-35B-A3B` runs the same 28 instances, three repetitions, under `sequential`,
`multitab_parallel`, and `multitab_parallel_ledger`: **252 episodes**, at episode concurrency 8.
This tests whether parallel-prompt and incremental-ledger findings also occur in another
model family. It does not establish generalization to new websites, tasks or all models.

Sail's live catalog on 2026-11-11 exposes this Qwen model through Flex only. The adapter
uses background Responses with full native function-call history, persisted accepted IDs,
idempotent creation, and polling of the same ID after transient network failures. A synthetic
two-turn function-call probe succeeded. Route prices per million tokens are input $0.05,
cached input $0.02, output $0.40. See [Sail models](https://docs.sailresearch.com/models) and
[service tiers](https://docs.sailresearch.com/service-tiers).

DeepSeek/GLM use Balanced Chat Completions, while Qwen uses Flex background Responses.
Qwen's within-model success contrasts are informative; cross-model wall-time differences
are not controlled speed evidence. Existing v3 DeepSeek/GLM results on the same instances
are retained as contextual comparisons, not a randomized causal model swap.

## Environment, budgets, and execution

The websites run on one temporary `m7i.2xlarge` EC2 in us-east-1 with a 120 GiB encrypted
gp3 root disk and a fixed 64-hour stop timer. The Docker image digests match the prior
supplemental run. Only owner-IP SSH is exposed; website ports bind to cloud loopback.
Agents and Chrome run locally through SSH forwards, with all local environment/caches and
results inside the repo. Sail and AWS keys stay local. A synthetic forum test password is
generated on EC2 and downloaded over SSH without printing it. Ground truth is checked
before model calls; the known task-irrelevant books-page exception is recorded explicitly.

The prior supplemental $27.7367 Sail and estimated $7.7149 AWS count toward the cumulative
$200 Sail / $75 AWS ceilings, increased by the user after execution began. The
[budget amendment](../data/followup_v4_budget_amendment.json) records this authorization;
the original frozen manifest preserves the earlier $100/$50 ceilings as history. The
scientific grid, individual phase caps and 64-hour cloud watchdog were not changed.
Sail reserves $30 for legacy charges; new phase caps are $1 probe, $1 per smoke phase,
$14 mechanism, $15 Qwen and $8 for the subsequently authorized GLM review. No phase
automatically enlarges a cap. Token costs are estimates,
not invoices; prior canceled requests and minor AWS network/tax adjustments may be unrecorded.

The controller preserves infrastructure-attempt records and retries only infrastructure,
crashed or interrupted episodes, at most three phase attempts. It never reruns valid
model failures for a better score. Forum scoring compares each user's new comments against
their pre-episode baseline; previous comments remain visible. Read and write forums are
disjoint, and randomized within-phase order limits systematic condition/exposure alignment.
The experiment still has site/history and task-subset limitations.

Commands, from the repo root:

```bash
./scripts/repo-run uv run --offline python scripts/review_failures.py export
./scripts/repo-run uv run --offline python scripts/audit_task_specs.py
./scripts/repo-run uv run --offline python scripts/followup_local.py
./scripts/repo-run uv run --offline python scripts/review_failures_sail.py run
./scripts/repo-run uv run --offline python -m multitab.followup report
```

The local controller requires the task's recorded EC2 state, verified environment and
local credentials. Secrets, cloud state, caches and raw trajectories remain ignored.
Summary artifacts are under [reports/followup_v4/](../reports/followup_v4/results.md).

### Execution recovery

On 2026-11-12, the local controller/tunnel was found absent after the last saved response
at 05:05 UTC. The interruption and uniform infrastructure-error screen are documented in
[the recovery audit](../reports/followup_v4/recovery.json). Original attempt files are
hash-verified and preserved; model failures are not retried to improve scores. The resumed
runner uses `python scripts/followup_detached.py start`, which returns after launching an
independent supervisor with an exclusive lock, a heartbeat and graceful child/tunnel cleanup.
`python scripts/followup_status.py` now reports heartbeat freshness instead of treating an
old controller status as proof of activity. Measured `src/`, task/prompt/checker settings,
phase caps and the maximum of three infrastructure attempts remain unchanged.
The installed Chrome had auto-updated. `python scripts/pin_followup_chrome.py` installs
Google's Chrome for Testing at the original exact version inside `.runtime/` and records
the download and executable hashes in [browser_pin.json](../reports/followup_v4/browser_pin.json).
Only the local Playwright executable lookup receives an environment override; experiment
`src/` and launch flags stay unchanged. Initial and resumed episodes nevertheless use
different Chrome distributions. This is disclosed as a possible timing confound, with
an additional **post-hoc** paired sensitivity retaining only comparisons whose two cells
use the same distribution. Primary estimands and the pre-outcome task-spec exclusion are
unchanged; the sensitivity does not make timing variation from external queues disappear.
