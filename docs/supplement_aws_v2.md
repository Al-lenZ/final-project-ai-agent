> Superseded for primary results by [v3](supplement_aws_v3.md). The partial v2 grid is retained as a systems pilot, not pooled into v3.

# AWS supplemental experiment plan v2

Amended before any new website experiment, on 2026-11-10, after the user authorized
AWS infrastructure up to $50 and Sail inference up to $100. The original v1 task subset
and manifest remain as a record; v1 produced no website experiment results.

## What changed from v1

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
| Sail connectivity probe | 0.05 |
| Smoke | 0.95 |
| Main grid | 69.00 |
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
`data/supplement_v2.manifest.json`. Raw records are in `results/supplement_v2/`, and each
phase also saves code hashes and the exact randomized schedule. The summary and episode
metrics are generated in `reports/supplement_v2/`. Partial reports are marked incomplete.

## Environment validation finding

The full original verifier finished with exactly one mismatch: on `/f/books/new`, the post
`/f/books/124260/adults-reading-to-each-other-out-loud` has 0 comments in the fresh Docker
image, while committed `forum_pages.json` records 3. All other fields, posts, ordering,
and checked shopping/forum pages matched. No task in the source task suites or supplemental
suites refers to `/f/books`, so this does not change an expected task answer.

`scripts/verify_environment_exception.py` requires that completed full-verifier result,
checks every task for a books reference, and independently re-reads the page to confirm that
this exact field is the only difference. It fails on any additional difference. The exception
is recorded under `results/supplement_v2/environment_validation.json`. Neither the website
nor the committed ground truth is edited to force a match. This exception must be disclosed
with the experimental setup; the fresh image is not claimed to match every committed datum.

## Smoke-test review (before the main grid)

Six of seven smoke conditions succeeded. `sequential_batch` exhausted 36 turns after 36
successful browser actions, with zero action errors or ignored calls. This is a genuine model
failure, not a software fault. Its original episode is retained, with no selective rerun.
The initial controller incorrectly required every model to answer correctly before allowing
the study. That startup guard was changed to require complete non-infrastructure episodes,
exercised browser tools, and at least one correct answer demonstrating the checker works.
Models are allowed to fail. Conditions, prompts, task selection and budgets were not changed.
The original controller source and smoke provenance are preserved with the raw data.
