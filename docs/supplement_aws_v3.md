# AWS supplemental experiment plan v3

Operational amendment after a systems pilot, on 2026-11-11 UTC, within the user-authorized
AWS infrastructure ceiling of $50 and Sail inference ceiling of $100. The original v1 task subset
and manifest remain as a record; v1 produced no website experiment results.

## Completed run (2026-11-11 UTC)

All grids completed and passed the local task/condition/repetition audit: 1,995 main,
54 controlled timing, 252 GLM validation, and 7 software smoke episodes. There were no
infrastructure/budget/crashed exclusions in v3. All valid model failures are retained.
The 30 MB result archive was downloaded and its SHA256 matched before resource cleanup.
The EC2, root EBS volume, security group and AWS key pair have been deleted; the cloud
`.env` was removed before termination. The local environment and data remain in this repo.

DeepSeek success was 83.2% for sequential, 72.6% for sequential batching, 94.4% for
parallel tabs, and 94.0% for parallel tabs plus full ledger. Parallel minus sequential
was +11.23 percentage points, paired 95% CI [+6.67, +16.14]; full ledger minus parallel
was -0.35 points [-3.16, +2.11]. The component ablations did not establish a benefit.
On the same 28-instance validation subset, GLM sequential/parallel/full-ledger rates
were 89.3%/89.3%/91.7%, while matched DeepSeek rates were 79.8%/96.4%/90.5%.
The GLM contrasts were inconclusive, so the main benefit is model-dependent.

The six controlled timing instances gave a parallel/sequential geometric-mean time
ratio of 0.17 [0.10, 0.26] and parallel/batched-single-tab ratio of 0.19 [0.13, 0.30].
These are small-subset results, including failures. Single-tab batching was permitted,
but used in only 45/285 main episodes and 140/10,782 browser-action turns; it does not
isolate persistence from batching with matched behavior. Full-ledger completion gate
never fired, and duplicate writes were already absent in the ordinary parallel baseline.
These diagnostics do not support a claim that ledger mechanisms prevented common errors.

[Detailed analysis](../reports/supplement_v3/analysis.md),
[phase and timing tables](../reports/supplement_v3/results.md), and
[cost/cleanup record](../reports/supplement_v3/costs.md) are available locally.
Recorded-token Sail estimate including all pilots/probe: $27.7367; AWS compute/disk/IP
estimate: $7.71, before tax/credits and minor network charges. These are not invoices.
The local post-download report omits inferential intervals for the one-instance smoke
check; no measured agent code or raw result was changed by that reporting correction.

## Systems pilot and concurrency amendment

The v2 partial main grid completed 104 episodes (88 successes), with smoke + partial main
Sail spend $1.385799565. All of those episodes, including failures, are retained under
`results/supplement_v2/` and excluded together from the new primary analysis. In-flight
work was stopped at the service boundary. This was a resource decision, not outcome-based
selection: CPU samples showed 86-95% idle and about 4.3/30 GiB memory used.

The full fixed grid restarts in a fresh v3 output folder with episode concurrency **8**,
and GLM validation also uses 8; timing remains 1. All model prompts, models, action/turn
caps, task IDs, repetitions, and randomized job order are unchanged. No failed pilot
sample is selectively rerun or removed. A $3 inference reserve covers the legacy probe,
smoke and systems pilot; new phase ceilings sum to $97.

The same Docker images remain in use. Pilot write tasks used throwaway carts and the
separate forum write set, so the committed read-task answers remain unchanged. The exact
known unrelated books-page difference is rechecked before restarting.

## Scope inherited from v2

- Main grid now uses **all 95 existing N=4/8 instances**, rather than 28 sampled instances.
- Seven conditions, three repetitions: **1,995 main episodes**.
- Same seven-condition smoke check: 7 episodes.
- Same controlled timing subset: 6 instances x 3 conditions x 3 reps = 54 episodes.
- Added **GLM-5.3-Flash validation**: the original outcome-blind 28-instance sample x
  `sequential`, `multitab_parallel`, and `multitab_parallel_ledger` x 3 reps = 252 episodes.
- All comparisons have equal 8*N+4 browser-action caps and equal model-turn caps,
  30,000-character observations, and a fixed shuffled schedule. The action cap counts
  navigation, click, typing, selection, and back attempts, not tab controls or ledger updates.

This yields stronger evidence about the strongest prompt baseline, batching vs tabs,
and the ledger's component mechanisms, with a modest second-model check.
It still uses self-authored task templates and only two sites; it cannot establish broad
generalization to arbitrary websites. Timing comparisons are within the dedicated EC2 run,
not against older Windows pilot times. The GLM subset has only 28 independent task instances.

## Resource and cost controls

- One Ubuntu x86 EC2 `m7i.2xlarge`, us-east-1: 8 vCPUs, 32 GiB RAM, 120 GiB encrypted gp3.
- Official pricing API queried on 2026-11-10: Linux compute $0.4032/hour.
- An absolute systemd timer stops the machine 72 hours after launch, including after reboots.
  This bounds compute near $29.03, leaving infrastructure budget for disk, IPv4 and margin.
- Stopping does not delete or stop billing the disk. Results must be retrieved and verified
  before terminating the instance and deleting this task's security group and SSH key pair.
- No GPU, load balancer, NAT gateway, reserved instance purchase, or extra IAM role.
- SSH ingress only from the owner's current public IP. Website and admin ports bind only
  to the EC2 loopback interface, with no public inbound access.
- AWS credentials stay on the local machine. The user separately authorized transferring
  `.env` to the named EC2 over SSH; it is stored mode 600, outside Git and cloud-init.
- Local files, SSH keys, caches and transfer archives stay inside this repo.

| Inference phase | Persistent USD ceiling |
|---|---:|
| Legacy probe, smoke and systems pilot reserve | 3.00 |
| New smoke | 0.95 |
| New main grid | 66.05 |
| Controlled timing | 5.00 |
| GLM validation | 25.00 |
| **Total** | **100.00** |

These are cumulative harness ceilings, not account-wide AWS or Sail billing controls.
There is no requirement to spend the allotted budget. Infrastructure failures are recorded
and retried at most twice automatically; finished incorrect episodes are never selectively rerun.

## Execution and records

`scripts/aws_launch.py` records resources under ignored `.runtime/aws/instance.json`.
`scripts/aws_remote.py` confines local transfers and SSH known-host state to the repo.
`scripts/aws-bootstrap.sh` installs remote Docker, Chrome and a pinned repo-local uv.
`scripts/aws-setup-sites.sh` installs the repo and downloads the original WebArena-Verified
shopping and Reddit images on EC2. `scripts/aws-experiment.sh` runs under systemd:

1. Check both sites; initialize throwaway forum accounts.
2. Verify the committed ground truth, without rebuilding it.
3. Smoke, main grid, controlled timing, GLM validation, then export.
4. Download results to the local repo, check completeness and hashes, then clean up AWS.

Frozen task IDs, source hashes, phase budgets and conditions are in
`data/supplement_v3.manifest.json`. Raw records are in `results/supplement_v3/`, and each
phase also saves code hashes and the exact randomized schedule. The summary and episode
metrics are generated in `reports/supplement_v3/`. Partial reports are marked incomplete.

The exact deployed source bundle is retained as `results/supplement_v3/deployed-source.tgz`.
A later local CLI compatibility fix scopes schedule freezing to explicit `--shuffle-seed`
runs, allowing the original unshuffled multi-batch scripts to share an output folder.
The EC2 source snapshot was not updated by that fix; all supplemental phases already
pass an explicit shuffle seed, for which behavior is identical. Local tests include this
compatibility regression; the cloud preflight test count was 72.

## Environment validation finding

The full original verifier finished with exactly one mismatch: on `/f/books/new`, the post
`/f/books/124260/adults-reading-to-each-other-out-loud` has 0 comments in the fresh Docker
image, while committed `forum_pages.json` records 3. All other fields, posts, ordering,
and checked shopping/forum pages matched. No task in the source task suites or supplemental
suites refers to `/f/books`, so this does not change an expected task answer.

`scripts/verify_environment_exception.py` requires that completed full-verifier result,
checks every task for a books reference, and independently re-reads the page to confirm that
this exact field is the only difference. It fails on any additional difference. The exception
is recorded under `results/supplement_v3/environment_validation.json`. Neither the website
nor the committed ground truth is edited to force a match. This exception must be disclosed
with the experimental setup; the fresh image is not claimed to match every committed datum.

## Legacy smoke-test review (before the v2 partial grid)

Six of seven smoke conditions succeeded. `sequential_batch` exhausted 36 turns after 36
successful browser actions, with zero action errors or ignored calls. This is a genuine model
failure, not a software fault. Its original episode is retained, with no selective rerun.
The initial controller incorrectly required every model to answer correctly before allowing
the study. That startup guard was changed to require complete non-infrastructure episodes,
exercised browser tools, and at least one correct answer demonstrating the checker works.
Models are allowed to fail. Conditions, prompts, task selection and budgets were not changed.
The original controller source and smoke provenance are preserved in the v2 raw-data folder. The new v3 smoke is a separate complete software check, with no tuning of model prompts.
