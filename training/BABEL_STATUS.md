# Babel pilot execution status

Updated 2026-11-11 America/New_York. This file is a verified status snapshot, not a live queue.

The user authorized isolated website validation, 50–100 qualified teacher trajectories,
and an eight-L40S LoRA trial. Sail training-data ceiling: $100, within the earlier $200
cumulative ceiling. First paid acquisition gate: $5, shared across retries/directories.
No training API expenditure, model training, or RL has occurred at this snapshot.

## Submitted jobs

| Job | Purpose | Last observed state |
|---|---|---|
| 11122406 | Read-only CPU runtime/network/storage preflight | COMPLETED, 1 second |
| 11122469 | Deploy code/data under user_data; install pinned environment; offline tests; pilot task generation | FAILED after 5m37s: omitted test helper |
| 11122656 | Restore missing helper, rerun tests, generate splits, browser/runtime smoke | COMPLETED; 12 tests passed, 90 task configs, browser/Podman info passed |
| 11122853 | Isolated pinned shopping image startup and live validation | FAILED before download: missing subordinate UID/GID mappings |
| 11122956 | Prepare pinned shop image with Apptainer on persistent filesystem | Preempted; canceled and replaced by scratch-based build |
| 11122965 | Download pinned Qwen4B; verify files and real tool-call tokenization | COMPLETED; model and template checks passed |
| 11122973 | Bounded CPU allocation for website service debugging | Website validation passed; releasing resources |
| 11123028 | Scratch-based image preparation and persistent archive | COMPLETED in 4m58s |

All use `cx`, `preempt`, `preempt_cpu_qos`. The first requests 2 CPUs/8 GB/10 minutes;
the second 4 CPUs/16 GB/4 hours; recovery 4 CPUs/16 GB/30 minutes. None requests a GPU. No duplicate replacements
have been submitted. Queue delay is not evidence of a failed runtime or environment.

Canonical remote project directory (created by the second CPU job; code and environment deployed):
`/data/user_data/yutengz/multitab-distill-rl-20261111/`.
The secret-free source bundle is about 0.5 MB, staged temporarily in the guide-permitted
small bootstrap directory `/home/yutengz/multitab-bootstrap-20261111/`. All environments,
datasets, caches, model weights, checkpoints and substantive results go under user_data.
No `.env`, API key, AWS credential, SSH key, local environment or cache was uploaded.

## Implemented, not yet live-validated

- `babel/cpu_prepare.sbatch`: exact-directory deployment, archive hash check, independent
  pinned Python stack, runtime inventory and CPU-only tests. Stops for review if an
  applicable remote `AGENTS.md` exists. No system install, Docker daemon modification,
  or automatic GPU submission.
- `build_pilot_tasks.py`: 60 training, 10 validation, 20 test configurations; two audited
  shopping templates, N=1/2/4; target-entity-disjoint splits and exclusion of old exact
  task configurations. Existing catalog exposure means this is a development pilot.
- `babel/site_probe.py`: live training-product prices and exact fresh-account carts at
  N=1/2/4. It makes zero teacher calls. Initial shop-only scope does not validate forums.
- `collect.py`: real observation/action snapshots, resumable valid-episode accounting,
  target 60 qualified trajectories, post-evaluation release and live-site hash gates,
  persistent cumulative initial-$5 ledger. No credential channel to Babel is set up yet.
- `sft_data.py`: exact tokenizer generation-prefix check and completion-only labels;
  overlength examples are reported/excluded for the mechanics pilot, not truncated.
- `babel/lora_smoke.sbatch`: eight actual torchrun/DDP ranks, BF16 LoRA on Qwen3-4B,
  10 updates then resume to 20; per-rank adapter consistency, real update checks,
  memory/loss reporting and saved-adapter validation. Requires at least 50 accepted
  training trajectories and passed website validation. No GPU job is submitted yet.

Twelve offline tests pass. These do not prove that website containers work on Babel,
that the training stack loads on L40S, or that the student improves at browser tasks.

## Dependencies still outstanding

1. CPU queue allocation and runtime output; choose/test a permitted isolated container
   runtime with all persistent image/server data under the project directory.
2. Actual website startup and live price/cart checks. Do not reuse the ongoing
   evaluation's EC2 websites or SSH forwarding ports.
3. Existing evaluation/review/publication completes before teacher API acquisition;
   verify final cumulative usage and create the separate release marker. No marker has
   been fabricated or copied from an unrelated run.
4. Configure the authorized teacher credential channel securely, collect/export/audit
   50–100 trajectories, download and verify the pinned student model through Slurm.
5. Submit and inspect the eight-GPU trial; report update/resume evidence separately
   from any later task-success measurement.

The local read-only watcher stores queue snapshots in ignored
`.runtime/training/babel-status.json`. It monitors already-submitted CPU jobs only;
it does not resolve runtime failures or automatically launch paid/GPU work.
The existing evaluation's protected-file hashes were rechecked unchanged.

## Preparation failure and recovery

At 21:05 ET, live squeue was empty. Accounting showed preflight succeeded at 20:50 ET; preparation ran 20:55–21:00 ET and failed because the source bundle omitted `tests/test_multitab.py`, imported by one recorder integration test. Eleven tests passed and one failed; dependency installation and Chromium download had already succeeded. This is a packaging error, not a confirmed training/runtime failure. Recovery job 11122656 reuses the installed environment and restores only the missing helper after checksum validation. No Sail calls or GPU work have started.

Preflight confirmed Apptainer, Singularity, Podman, unprivileged user namespaces, and network access on the allocated CPU node. Presence alone does not establish that the website images start successfully. The user-data filesystem reported 274 GB available at that check.

## Recovery verified and website validation submitted

Live accounting at 21:34 ET confirmed 11122656 completed at 21:14:21 ET in 11 seconds with exit 0:0. Logs confirm all 12 tests passed, 90 task configurations generated, Chromium local-page smoke passed, and scoped Podman info succeeded. These are task configurations, not collected teacher trajectories.

Job 11122853 requests 4 CPUs/24 GB/3 hours. It checks rootless UID/GID mappings, disk headroom and unused local ports before pulling the pinned shopping image, and validates actual training-product prices and fresh carts. Image/store data use `.runtime/sites/` under user_data; only its uniquely named test container is cleaned up. No Sail calls or GPU work are enabled.

## Rootless container limitation and alternate runtime

Job 11122853 correctly stopped before image download: rootless Podman only maps UID/GID 0 to the real account, with no subordinate ID ranges. No host permissions or cluster configuration were changed. Job 11122956 uses the supported Apptainer path to prepare the identical pinned shop image (5.049 GiB of compressed OCI layers); service startup must still be inspected and adapted to an unprivileged account and nonprivileged local ports. The application/checker semantics must remain unchanged.

Job 11122965 completed the exact-revision weight download/shard checks and an actual Qwen tokenizer tool-call completion-mask smoke. This used CPUs only and synthetic format-check input, not fabricated training trajectories. Its checksum-guarded code update fixes saved-adapter verification to select the same tensor by name rather than relying on safetensors ordering.

## Website validation passed; continuation awaiting credential authorization

The ordinary-user Apptainer runtime passed clean validation: 48 training products matched name/price, 12 search queries returned known targets, and fresh customer carts at N=1/2/4 had exactly the required products and quantities. Reports are `results/training_v1/site_validation.json` (first pass with Playwright shutdown warnings) and `site_validation_clean.json` (clean repeated pass). The earlier cart assertion was caused by reading before the AJAX mutation completed; the probe now waits for the response body and verifies actual cart contents. Frozen evaluation agent/checker code was not changed.

Service startup was adapted only in the private scratch copy: non-root service ownership, loopback listeners, web port 7770, mail ports 2525/1088, and the image-provided Magento base-URL/cache initialization. Cron and the environment-control HTTP server are not used in this price/cart pilot; broader forum/email/periodic-job behavior is not validated. The pinned original image archive and checksum live under `.runtime/sites/` in user_data.

A downstream coordinator and bounded CPU collection/eight-L40S scripts are prepared. Sixteen offline tests pass. The coordinator waits for existing evaluation, review and publication completion, stages only the Sail key through encrypted SSH/stdin with mode 600, collects toward 60 qualified demonstrations under the shared initial-$5 ledger, exports/audits the data, selects 8k/16k context without truncation, then submits the 10→20-step LoRA/resume trial. It is not running: automatic approval rejected its launch because explicit permission to transfer the key to Babel is missing. The user has been asked for that permission. No training Sail spend, trajectories or GPU job yet.

## Explicit credential authorization received; coordinator started

The user explicitly authorized the exact SSH/stdin Sail-key handoff to the mode-600 user_data `.env`, its cleanup, and continuation. Automatic approval subsequently allowed the coordinator to start. It is currently `waiting_for_existing_evaluation`; no key transfer or training API/GPU work has occurred yet. All 16 offline tests also passed in the deployed Babel environment, and absence of a credential file was verified before continuation. The earlier approval rejection is resolved, not a current blocker.

The website services were shut down cleanly and their private scratch runtime removed. The checksummed original-image archive, model weights, code and all validation reports remain under user_data. Existing evaluation protected-file hashes remain unchanged; at the last live check the mechanism phase had 178/336 valid episodes.

Live accounting at 2026-11-12 03:57 UTC confirms the validation CPU allocation was canceled after successful checks and cleanup; no Babel jobs remain queued or running. The local coordinator is alive and waiting for the three original completion markers. The original mechanism evaluation has 180/336 valid completed episodes. No teacher collection or GPU submission has started.

## Independent concurrent collection enabled

The user corrected the unnecessary scheduling dependency: Babel compute and shopping services are isolated from the original evaluation. The completion wait is removed. Collection uses one episode/API request at a time, a separate persistent $5 initial ledger, and a $100 training ceiling. The original frozen budget reserves $70 including unfinished work, keeping combined reserved spend at $170 below $200. Shared Sail service latency remains possible; this is not a compute or website conflict. Sixteen tests pass after the budget/authorization gate change. Original evaluation source and jobs are unchanged.

Collection job **11123602** is now submitted and was observed `PENDING (Priority)`. This is the Babel scheduler queue, not an evaluation-completion gate. The local coordinator monitors readiness and stages the authorized Sail-only credential once the job requests it. GPU training remains conditional on validated collected data.

## First collection attempt failed before teacher inference

Live Slurm accounting confirms collection job 11123602 ended FAILED (exit 1:0) after 5m49s. Its 16 tests and isolated shop product/search/cart checks passed; the first agent navigation to `http://localhost:7770/` timed out at 60 seconds before its first teacher request. The EXIT trap logged `TEMPORARY_SAIL_CREDENTIAL_REMOVED`. No GPU job was submitted. The prior website probe omitted the homepage and therefore did not cover the actual agent start page. No valid trajectory or training result is established by this attempt.

No-API CPU diagnosis job 11123871 is queued with reason Priority; estimated start unavailable. It will use the same TabManager navigation path, record pending network requests/document responses for the homepage and a search page, save diagnostics under user_data, and clean up the isolated services/scratch on exit. Root cause is not yet established; no blind retry or timeout extension was made.

## Homepage and browser API repairs verified; real collection running

Diagnosis 11123871 exposed `mysqld: Disk is full writing /var/tmp/#sql-temptable... (Errcode: 28)` during homepage navigation despite ample node scratch space. The ordinary-user image now creates `/var/lib/mysql-tmp` in its job-specific scratch filesystem and passes `--tmpdir=/var/lib/mysql-tmp` to mysqld. No application data or checker logic changed. Restarting the diagnostic site invalidated the old browser navigation; that diagnostic ended FAILED and was not counted as a passing run.

Retry 11123918 successfully navigated the homepage, then revealed a second preparation defect: Babel pinned Playwright 1.56, which lacks the frozen Agent code's `Page.aria_snapshot(mode="ai")`. The independent Babel environment is now pinned to the repository's verified 1.64.1 and matching Chromium. Its synthetic browser contract checks actual observation and interactions; the live probe additionally uses the actual TabManager homepage path before product/search/cart validation. These checks are required before any teacher call.

Collection job **11123982** passed the browser contract, all 16 offline tests, homepage observation, 48 products, 12 searches and fresh N=1/2/4 exact carts. The first verified progress snapshot shows **2 qualified trajectories, 12 saved decisions, $0.004236 recorded Sail cost**. Both initial demonstrations solved the first price-lookup task under sequential and multitab-parallel policies. This is an initial progress snapshot, not completion of the 60-trajectory target. The retained single crashed episode is from the pre-repair navigation failure.

Once collection/export/context audit succeeds, the CPU job submits the eight-L40S 10→20-step LoRA/resume trial directly from Babel, using the same lock and receipt as the local coordinator to prevent duplicate GPU jobs. GPU training has not started at this snapshot. Credential cleanup remains in the collection EXIT trap. The existing evaluation protected-file hashes remain unchanged.

## First Slurm preemption recovered automatically

Slurm accounting records 11123982 PREEMPTED on babel-y9-29 at 2026-11-12 01:06:06 ET after 1h15m05s, then RUNNING on babel-w9-20 from 01:09:45 ET with Restarts=1. This is scheduler preemption/requeue, not an application crash. Persistent user_data contains 55 completed task-condition pairs, all unique; 47 pass strict quality filtering. There are 491 recorded decisions costing $0.245885. The single interrupted attempt has zero saved responses and is retained as incomplete evidence. No GPU job has been submitted. The coordinator staged the authorized credential for restart 1; the new node is restoring and revalidating its private site before the collector skips completed pairs and resumes.

## Collection complete; eight-L40S pilot queued

Final artifact verification confirms 72 submitted episodes, 60 qualified trajectories, 655 saved model decisions and $0.335492 cumulative training Sail spend. The export contains 522 training examples; the context audit selects 16,384 tokens and retains 482 complete examples, excluding 40 overlength examples without truncation. Dataset SHA-256 hashes match the export manifest. Validation/test trajectories have not been collected in this pilot. The temporary Sail credential was confirmed absent.

The collector submitted GPU job **11124985** (8 L40S, 32 CPUs, 256 GB, 2-hour limit), currently PENDING Resources. It will train for 10 updates and then resume to 20 updates. No GPU result is claimed yet. Slurm preempted CPU job 11123982 during its completed handoff/exit and requeued it again; after verifying persistent data and the independent GPU submission, the redundant CPU restart was canceled. The local coordinator now honors verified export completion and monitors the existing GPU job; a regression check ensures it neither revisits canceled CPU work nor resubmits/transfers credentials. All 17 training tests pass locally.

## First GPU allocation failed; guarded retry submitted

Job 11124985 ran on babel-v9-28 from 04:16:37 to 04:37:26 ET on November 12, then failed (exit 1:0). Logs show NVML initialization failures, inability to obtain GPU0's device handle, and rank 7 failing at CUDA set_device with invalid device ordinal. Live cluster status independently marks the node draining with reason `reboot:GPU:count_mismatch`. There is no passing training/resume result from this attempt.

Retry **11126810** was submitted at 09:05:14 ET, PENDING Priority at verification, with the same 8 L40S/32 CPU/256 GB/2-hour request and babel-v9-28 explicitly excluded. Before loading/tokenizing training data, it now verifies eight distinct visible L40S devices, BF16 computation on each, and an eight-rank NCCL collective. Failed device availability will stop early rather than leave seven workers loading the model. The dataset, objective and checkpoint/resume semantics are unchanged. Small update files are checksum-verified before copying into user_data.

The monitor also falls back to Slurm accounting after completed jobs expire from scontrol; tests distinguish a true recorded failure from an SSH connectivity error. All 19 local training tests pass. No new teacher calls or credential transfer are involved. GPU mechanics/resume success is still pending.

## Authorized group resources checked before changing queues

On November 12, the user explicitly authorized available cx group resources, with live association and partition checks required. `sacctmgr` confirms brisket_qos, cx_ann_qos, earlybird_qos, preempt_cpu_qos and preempt_qos. Actual partition configuration permits brisket_qos on brisket (eight-A6000 nodes) and earlybird_qos on flame-earlybirds (eight-H100 nodes); this account belongs to the required hpcuser group. cx_ann_qos has a zero-GPU per-user limit; general requires normal QoS, absent from this association.

No extra GPU job was submitted. Slurm test-only forecasts put an eight-A6000 group allocation at November 14 09:16 ET and an eight-H100 group allocation at November 13 06:36 ET, both later than existing L40S job 11126810's November 12 13:10 ET estimate. Retained 11126810, PENDING Resources. These are mutable scheduler estimates, not reserved start times. GPU health checks, training and checkpoint-resume validation have not started. Group resources remain authorized options if availability changes; match hardware assertions and report the actual device type if changing hardware.

## Queue comparison refreshed; transient monitoring failure fixed

At the November 12 afternoon check, 11126810 remains PENDING Priority with no allocated node and no GPU log. The scheduler estimate moved to November 12 20:52:35 ET. Fresh association/partition checks still permit the same cx group routes; test-only estimates are November 13 06:36:28 ET for flame-earlybirds/earlybird_qos eight-H100 and November 13 23:04:43 ET for brisket/brisket_qos eight-A6000. Retained the existing earlier L40S job; no additional GPU jobs were submitted.

A local DNS resolution failure had stopped the monitor, without affecting the remote pending job. The monitor now records transient DNS/network failures and retries every minute within its existing deadline, preserving the job ID and never resubmitting it; unexpected accounting/record errors still fail visibly. Restarted monitoring 11126810. All 21 local training tests pass, including connection-loss recovery. GPU health, optimizer updates and checkpoint resume remain unexecuted until allocation.

## Eight-device check passed; NCCL failure isolated before training

Job 11126810 ran 49 seconds on babel-o9-28 and exited FAILED. All eight distinct L40S GPUs passed BF16 matrix computation; rank 0 saved the eight-device success report. Eight-rank NCCL all_reduce then failed with UnicodeDecodeError while reporting a lower-level communication error. The original log lacks NCCL diagnostics, so the underlying transport/driver cause is not yet established. Training and resume were not reached.

Retry **11138609** is submitted, currently PENDING Resources. GPU preflight now binds each process group to its CUDA device explicitly and saves NCCL INFO logs. It first tries native transport; on failure it tries one bounded single-node host-transport configuration (disable IB/P2P/cuMem, select loopback Socket), using NVIDIA-documented environment flags: https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/env.html and https://docs.nvidia.com/deeplearning/nccl/archives/nccl_2283/user-guide/docs/troubleshooting.html . Only a configuration that passes all-reduce and distinct-device gathering is exported to both training stages. This fallback is a mechanics compatibility experiment, not evidence of native transport performance. Each preflight attempt is limited to 240 seconds; failed process groups are terminated and logs retained. No success is claimed until live validation.

Account associations and actual brisket/flame-earlybirds partitions were rechecked. Slurm test-only predictions still favored public L40S over group H100 (Nov13 12:22 ET) and A6000 (Nov13 23:04 ET), so one public eight-card retry was submitted. No duplicate GPU allocation, new teacher call or credential transfer. All 21 local training tests and shell/Python syntax checks passed.

## Existing Babel root scripts supply a relevant communication workaround

At the user's suggestion, inspected the Bash files directly in `/home/yutengz` (skipping credential-related lines and the installer). Eight-GPU L40S training scripts including `bridge_qwen3_2b.sh`, `libero_qwen3_2b.sh`, `debug.sh`, and InternVL variants consistently set `NCCL_SHM_DISABLE=1` and `NCCL_P2P_LEVEL=NVL` at lines 19–20. These existing files provide a cluster-specific configuration lead; their presence is not proof of success for this workload. NVIDIA documents the former as disabling shared-memory transport and the latter as limiting P2P to NVLink connections (https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/env.html). The earlier host fallback did not disable SHM.

Updated the preflight order to `babel_scripts` with exactly those two flags, then native diagnostics if needed, then a socket-only fallback that also explicitly disables SHM. The chosen successful environment is reused for both training stages and recorded. No original user script or existing evaluation code was modified. Briefly held pending job 11138609, updated the small startup file/checksum manifest, verified all hashes and released the same job; no duplicate GPU job or fresh queue submission. All 21 local tests passed. Live eight-rank validation is still pending allocation.

## Two-GPU interactive debugging completed successfully

The user requested two GPUs for interactive communication and training diagnosis. Live account/partition checks were repeated. Direct interactive allocation in preempt was rejected by cluster policy (sbatch-only); the allowed H100 interactive alternative was queued later. Canceled that pending alternative and used the documented permitted sbatch allocation plus `srun --jobid --overlap --pty` to enter the own allocation. **11138767** obtained two L40S on babel-p9-16 and completed successfully (0:0) in 4m58s. The actual interactive shell confirmed job ID and CUDA_VISIBLE_DEVICES=0,1. All test code/data/checkpoints remain in the existing user_data project.

All three two-rank NCCL comparisons passed: existing home-script settings (`NCCL_SHM_DISABLE=1`, `NCCL_P2P_LEVEL=NVL`), native settings, and socket-only fallback. Thus the earlier eight-rank failure was not reproduced on this node/pair; these results do not establish which factor caused that earlier failure. The selected home-script settings were then used for actual Qwen3-4B BF16 rank-32 LoRA training using the audited 60-trajectory export (482 complete examples fit 16k).

Initial training performed two optimizer updates; both ranks had identical adapter checksums and a nonzero max parameter change of 0.000200132. The saved adapter was checked against live weights. Peak allocated GPU memory was 25.40 GiB on rank 0 and 24.21 GiB on rank 1. Checkpoint-2 includes optimizer, scheduler, trainer state, adapter and both RNG files. The next process loaded that checkpoint with start_step=2 and continued to step 4, again verifying actual new updates, finite loss, rank agreement and saved adapter equivalence. `verified-summary.json` confirms both stages. Initial training wall time was ~23s; resumed training reported ~19s excluding startup. Most allocation time was environment/model startup. Reported HF aggregate losses across resumed and initial runs are not a matched learning-curve comparison.

Artifacts: `results/training_v1/checkpoints/two-gpu-debug-11138767/{first-result,resume-result,verified-summary}.json`; NCCL comparisons under `results/training_v1/nccl-profiles-11138767-0.json`. These validate two-GPU training mechanics, not browser-task improvement or eight-GPU success. Eight-card job 11138609 was held and given an afterok dependency during debugging, then automatically released after the two-GPU checks passed. Its full eight-card validation remains outstanding. Local training tests remain 21 passing; eight-rank defaults are unchanged, with explicit two-rank diagnostic arguments and separate output paths.

## November 13 12:37 ET queue refresh

Job 11138609 remains PENDING(Resources), with no allocated node or training log. Its successful-debug dependency is cleared; bootstrap GPU code checksums pass, and it is the only user job in the queue. Eight-device, eight-rank communication, 10-step training and 10-to-20 checkpoint resume have not started. The prior two-L40S checks remain successful.

Rechecked cx associations and actual brisket/flame-earlybirds partition permissions. Scheduler forecasts: existing public eight-L40S November 13 14:35 ET; authorized eight-H100 flame-earlybirds/earlybird_qos November 14 01:02:36 ET; authorized eight-A6000 brisket/brisket_qos November 14 09:16 ET. Retained 11138609; test-only comparisons submitted no additional jobs. Forecasts are not reservations. No new Sail calls or changes to the original evaluation.

## November 13 15:33 ET queue refresh

11138609 is still PENDING(Resources), elapsed zero, with no node or training log. Eight-rank communication, training and resume remain unexecuted. Rechecked cx association and both group partition configurations: test-only eight-A6000 brisket/brisket_qos estimate November 13 23:04:43 ET, eight-H100 flame-earlybirds/earlybird_qos November 14 01:02:36 ET; existing eight-L40S estimate November 13 23:55 ET. Thirty-minute test-only requests did not reveal earlier slots (new public request November 14 00:25:27, group estimates unchanged). Retained the original L40S job and two-hour limit: the roughly 50-minute tentative A6000 advantage does not justify changing the hardware being validated. No additional allocation, teacher calls, or original evaluation changes. All estimates remain mutable, not reservations.

## November 13 19:20 ET: switched to authorized group A6000 resources

11138609 remained PENDING(Priority), no node, no log and zero elapsed time. Its forecast slipped to November 14 15:43:29 ET (temporarily N/A). Live cx association and partition/QoS checks permit brisket/brisket_qos eight-A6000; test-only predicted November 13 23:04:43 ET, versus November 19 17:02:36 for flame-earlybirds H100. Group A6000 is now materially earlier.

Submitted replacement **11142893** on account cx, partition brisket, QoS brisket_qos: 8 A6000, 32 CPUs, 256 GB, 2-hour limit. Held old/new jobs during transition, canceled old pending 11138609, then released the replacement. The remote receipt is updated under its existing submission lock, with the old receipt archived; the local monitor state is updated under its singleton lock. Only one eight-card job is eligible to run.

The new checksummed launcher explicitly asserts A6000 in device/NCCL preflight and training, keeps eight ranks and the 10-to-20 resume check, and writes to results/training_v1/checkpoints/lora-pilot-a6000. Code is copied into the canonical user_data project at launch. No model, dataset, teacher budget, or original evaluation was changed. No additional Sail calls or credentials were transferred. All eight-card mechanics remain unverified until execution; an A6000 pass will not establish resolution of the earlier L40S-specific communication failure. Forecasts are not reservations.

## November 14: eight-A6000 training and checkpoint resume verified

**11142893 completed successfully (0:0)** on babel-t9-28, November 13 23:04:55–23:15:22 ET, with total allocation time 10m27s. All eight distinct A6000 devices passed BF16 computation; eight-rank NCCL passed using the first `babel_scripts` profile (`NCCL_SHM_DISABLE=1`, `NCCL_P2P_LEVEL=NVL`). Other eight-rank transport profiles were not needed or tested in this allocation.

Qwen3-4B BF16 rank-32 LoRA completed updates 0→10, then a fresh process loaded checkpoint-10 and completed updates 10→20. Both stages recorded finite losses, actual nonzero adapter updates, identical adapter-probe checksums across all eight ranks, and agreement between saved and live adapter weights. The training-stage wall times were 143.84s and 150.80s; peak allocated memory across ranks was 37.37 GiB and 38.97 GiB respectively. Aggregate HF losses from the two stages are not a matched learning-curve comparison.

Independent CPU verification **11146198** completed successfully on babel-t9-20. It checked both result files, preflight UUIDs and selected NCCL profile, matching dataset audits, checkpoint-10 and checkpoint-20 trainer steps, nonempty adapter/optimizer/scheduler files and all eight RNG-state files per checkpoint. The final adapter exists and the temporary Sail `.env` is absent. The reader initially queued on public preempt and was moved, as the same single-CPU job, to authorized brisket/brisket_qos after a live permissions and availability check; no further GPU allocation was requested.

Canonical evidence: `/data/user_data/yutengz/multitab-distill-rl-20261111/results/training_v1/checkpoints/lora-pilot-a6000/{first-result,resume-result,verified-summary}.json`. Local ignored evidence: `.runtime/training/eight-gpu-a6000-verification.json` and `lora-11142893.log`. The coordinator state and handoff are marked complete under the singleton lock. GPU resources have been released; no retry is necessary. Recorded training Sail spend remains $0.335492 and the original evaluation was not changed.

This completes the authorized trajectory-collection and eight-card LoRA/resume pilot. It verifies A6000 training mechanics, not held-out browser improvement, exact equivalence to uninterrupted training, or the cause/resolution of the earlier L40S-node NCCL failure. Held-out base-versus-SFT evaluation remains a separate follow-up; RL has not run.

## November 14: expanded Gemma curriculum launched

User authorized Sail cumulative $300 and Fireworks $200, then explicitly excluded expensive B200 training. **11146293** is RUNNING on babel-t9-20 under cx/brisket/brisket_qos, 8 CPUs and 32 GiB RAM, no GPUs, 48-hour limit. All 26 local and remote tests and the browser contract passed. The private shop was initialized successfully; a new live catalog is being crawled across 40 terms. Startup measured 245.67 GiB free in user_data.

The target is 2,100 accepted teacher trajectories across six checker-audited curriculum families, 3,600 train candidates, 120 validation tasks and 240 fixed test tasks. This target is not a completion claim. Budget-reserved acquisition, immutable snapshots, restart handling, completion-only Fireworks export and the subsequent Gemma 31B Sail baseline are implemented. Only the authorized Sail credential was staged, mode 600, with exit cleanup; no Fireworks key was sent to Babel.

A separate live Sail tool-call probe for google/gemma-4-31B-it passed ($0.00001776). The official Fireworks Gemma renderer successfully audited 32 pilot decision examples: 283,231 total input tokens; 31 examples fit 16k (254,781 input tokens, 2,218 supervised tokens), one overlength example excluded without truncation. These are compatibility samples, not new SFT or effectiveness results.

Authenticated Fireworks queries confirm Gemma31B LoRA SFT/RL support but only public 4-B200 trainer shapes; the linked RL sampler also uses 4 B200. Custom single-H200 shape creation was denied by the platform. No paid training or inference deployment was created. See FIREWORKS_SCALEUP_PLAN.md for the same-model Babel QLoRA fallback and the remaining feasibility checks. Original evaluation and unrelated poster changes are untouched.

The subsequent live snapshot confirms **309 simple products** and **3,960 task specifications**, split into 3,600 train/120 validation/240 test (226/34/49 target entities). Homepage, all training product facts, 39 search queries and fresh exact carts for N=1/2/4/8 passed. Paid collection has now begun: the initial persistent snapshot contains two teacher episodes with two saved requests and one response, plus one Gemma validation episode with one request and response. A 12-case N=2/N=8 validation precheck runs in the same allocation under its own $2 contingency cap; the 240-case test baseline remains separate. These are initial execution counts, not completed or qualified trajectories. Local tests are now 27 passing, including the explicit B200 and budget launch guard.

## November 14: Gemma validation HTTP 500 recovery

The separate 12-case Gemma validation precheck stopped on its sixth case, `scale-v2-validation-unit_cost-0012`, at logical model request 18. The saved outcome reports Sail HTTP 500, `server_error: chat completion failed`; all 17 preceding browser actions completed without action errors. Provider-internal cause is not exposed. Charged/reserved usage was $0.48223376 under its existing $2 cap. Five other cases already have scorable results; those results, including model failures and turn limits, must not be rerun.

Added an independent `training.scaleup.recover_gemma` runner, without editing the active teacher collector or shared LLM implementation. It retries only transient request errors (HTTP 408/429/500/502/503/504, or connection/timeout failures), at most three attempts with 2s/5s delays. Each retry passes through the same durable budget reservation; unknown failed-request charges stay reserved. No browser action is executed for a failed model request. Permanent request errors and budget exhaustion are not retried.

The old collector treated saved infrastructure failures as completed, so simply restarting would skip the interrupted case. The new inventory counts a task as complete only when it has a submitted/turn-limit policy result, rejects duplicate scorable outcomes, preserves original failed episodes and restarts the interrupted case in a fresh isolated browser/cart. It then runs the six untouched cases with unchanged model, prompts, decoding and action/turn limits. New policy, progress, request-retry audit and final summary use separate recovery files in the existing validation folder; the original ledger and $2 cap are reused.

All 32 local training tests passed, including bounded transient retries, unchanged prompt snapshots, no permanent/budget retries and no cherry-picking of model failures. Recovery was launched as a one-CPU overlapping step inside 11146293; the independent main teacher collector continued growing past 1,200 accepted trajectories. Initial live recovery snapshot: 10 model responses, no transport retries/errors so far. Completion is still being checked; this is recovery progress, not a final 12-case result.

Recovery verification: the interrupted unit-cost case now has a scorable result (a model task failure, preserved without retrying for success). Six of twelve validation cases have valid results; the remaining six are continuing automatically. Charged/reserved validation cost is about $0.5081 of $2. Hashes confirm the active teacher collector, shared LLM code and original HTTP-500 outcome are unchanged. Main collection reached 1,202 qualified trajectories at this check.

## November 14: Gemma precheck complete; independent Babel Fireworks controller

Live verification now confirms **12/12 unique validation tasks scored**, with
**1/12 success (8.3%)**, 5 submitted outcomes and 7 turn-limit outcomes. A further
HTTP 500 was successfully recovered by the bounded request retry. The original
infrastructure-failed episode remains saved separately (13 saved attempts total).
Charged/reserved validation usage is **$0.82120072 / $2**. These are twelve
validation cases, not the 240-case held-out baseline; API recovery is not a claim
of adequate task performance.

At the same snapshot, teacher collection **11146293** on babel-t9-20 had **1,305
qualified trajectories / 1,677 completed attempts**, charged/reserved
**$10.90153879 / $60**. Qualified counts by family: budget subset cart 246, add
to cart 235, unit cost 236, price lookup 242, price threshold 242, cheapest-k cart
104. Target remains 2,100; the full teacher export and 240-case baseline are not
yet complete. The collector and shared LLM source hashes match the pre-repair
protected hashes.

User requested a control process independent of their laptop. **11155933** is
RUNNING on the other node, **babel-t9-28**, with cx/brisket/brisket_qos, 2 CPUs,
12 GiB, zero GPUs and a 48-hour limit. Live association/partition checks preceded
submission. The isolated environment has CPU torch 2.15.0, Fireworks SDK 1.2.33,
and official cookbook 2026.11.13.1 at pinned commit
74e103ab4249d508912ccf264793e655980eead0. Recipe imports/configuration, read-only
Fireworks authentication and two real pilot decisions all passed on Babel:
20,470 input tokens, 176 supervised tokens, both fitting 16k without truncation.
The dedicated Fireworks credential is mode 600 in a gitignored private runtime
file; no Sail/AWS/GitHub credentials were copied with it.

Controller status is `waiting_for_completed_teacher_export`. It will verify the
completed export hash and automatically audit the full dataset with Gemma's
renderer, writing a separate filtered copy and explicit overlength exclusions.
Its configured resumable checkpoint cadence is 20 optimizer steps. Laptop/SSH
disconnection does not stop this Slurm job. Original collection remains running
on the separate node and environment. All 35 local training tests pass.

**No paid Fireworks trainer or deployment was created.** The previously verified
Gemma public shape still reports four B200 in the authenticated check. Paid
launch remains disabled until an accessible economical non-B200 Gemma shape is
verified. This job completes environment/data preparation, not SFT or RL. See
`fireworks/BABEL_CONTROLLER.md` for the controller, budget gate and recovery
limitations. Private evidence: `.runtime/training/babel-controller-verified.json`
locally and `.runtime/fireworks-controller/verification.json` on Babel.

## November 14 23:06 ET: B200 authorized; first Fireworks SFT smoke passed

The user explicitly permitted B200 if required, with strict runtime control.
This supersedes the earlier no-B200 instruction; total Fireworks budget remains
**$200**. A fresh complete 51-shape catalog read still exposed only four-B200
Gemma31B LoRA/full-parameter shapes, and pre-launch account resource lists were
empty. Current published B200 rate is $13/GPU-hour ($52/hour for this trainer).

Added a separate bounded parent/worker runner and cost-policy opt-in. The parent
starts its 20-minute clock before resource creation, owns the stable trainer ID,
terminates the child at deadline and confirms deletion. Backend inactivity is
300 seconds, accepted in the live job. There is no sampler/deployment or automatic
paid retry. A conservative **$60 reservation** remains until billing is reconciled;
the budget retains a further $20 cleanup/storage margin. All 39 local tests pass,
including terminating a real child process and detecting unsuccessful deletion.

Babel CPU controller job **11156435** launched Fireworks trainer
`mt-gemma-smoke-20261115-v1`. The actual immutable training shape was
`gemma-4-31b-256k-b200-lora/versions/k1latkq7`, validated/public, one node and four
B200. From the 32 existing pilot decisions, 31 fit 16k (one overlength decision
excluded without truncation). This is a mechanics smoke, not expanded-data SFT.

Gemma4-31B LoRA rank/alpha 32, LR 1e-5, batch 8, seed 42 and one epoch completed
**4 optimizer steps** with finite losses and nonzero gradient norms. It processed
254,750 shifted training tokens; the unshifted renderer audit had 254,781 input
tokens and 2,218 supervised tokens. Recorded per-step throughput was roughly
5,835–6,976 tokens/s. Batch losses are not a matched before/after evaluation.

Final resumable DCP `step-4` and sampler-weight checkpoint were saved; saving a
sampler-weight artifact did not create a sampler deployment. Full application
resume has not been tested. The trainer was deleted immediately after completion.
**Create-to-confirmed-deletion time: 222.26 seconds (3m42s)**, well below the
20-minute limit. An independent API read confirmed `JOB_STATE_DELETED`, no active
trainers, no deployments and no pagination. GPU resources are released.

Wall-time × published rate is approximately $3.21; this is an estimate, not a
reconciled invoice. Cookbook telemetry reports 309 B200 accelerator-seconds,
which is not proof of the total bill including initialization/cleanup/storage.
The conservative $60 reservation is therefore retained. The independent teacher
collection and full-export preparation controller continue; no formal SFT
effectiveness result, full-data training or RL result is claimed.

Canonical private evidence: `.runtime/fireworks-controller/b200-smoke-v1/` on
Babel. Local copies: `.runtime/training/b200-smoke-evidence/` and
`.runtime/training/b200-final-resource-check.json`. The final-data audit and this
measured throughput must guide the next bounded training size, not an assumption
that all generated data or SFT+RL will fit the remaining budget.

## November 14 23:30 ET: bounded RL attempted; sampler startup timed out

The user requested current collection counts and a short, low-cost RL check.
The live collection snapshot is **1,391 qualified / 1,784 completed attempts**,
with **$11.64075256 charged/reserved / $60** for this phase. It continues under
11146293; the source hashes of its collector and shared LLM remain unchanged.
The independent full-export CPU preparation job 11155933 is also still running.

Prepared a separate single-terminal-answer diagnostic using four frozen, real
browser observations from the training partition (two price-lookup and two
unit-cost tasks, N=2). No teacher answer enters the prompt. Original task checker
plus a strict JSON gate, source/split hashes and Gemma tokenization passed CPU
validation. Intended paid run: current-policy G=4 sampling, at most one GRPO
update, weight sync, a post-update diagnostic and a final checkpoint. This is
not live multi-step browser RL or a held-out effectiveness experiment.

**11156601** attempted it using the pinned official synchronous RL recipe, with
4 B200 for training and 4 for sampling. Total resource deadline was 600 seconds
from before creation, backend trainer inactivity timeout 300 seconds, one fixed
sampler replica and no automatic retry. The prior $60 SFT reservation plus $110
RL reservation totals $170, within the unchanged $200 ceiling with at least $20
remaining for cleanup/storage uncertainty.

The trainer became healthy after 113 seconds. The sampler remained CREATING
(`initializing model server (1 replicas)`) and hit the SDK's **300-second
deployment-ready timeout**. This happened before checkpoint restoration,
rollout generation or optimization: **0 rollouts, 0 optimizer updates**. The
deeper platform startup cause was not exposed. Do not describe RL as passed.

Cleanup completed in **329.87 seconds (5m30s)** from initial resource creation:
sampler scaled to zero and deleted, trainer deleted. Independent API verification
confirmed no active trainers or inference deployments. Full-bundle wall-time
pricing estimates $9.53, not a reconciled invoice; conservative reservations
remain in place. There was no paid retry. All **44 local training tests** pass.

See `fireworks/RL_SMOKE.md`. Remote private evidence is under
`.runtime/fireworks-controller/rl-smoke-v1/`; local copies are under
`.runtime/training/rl-smoke-evidence/` with separate
`rl-final-resource-check.json`. The next RL attempt needs an explicit startup
strategy and remaining-budget assessment; simply waiting longer or repeating
cold starts would undermine the requested cost control.

## November 15 06:58 ET: Gemma 2x2 throughput comparison completed

Independent CPU controller job **11159415** completed four SFT systems-only
arms on one reused 4-B200 trainer, **48 optimizer calls total**, LR=0 and no
checkpoint promotion. Same 128 pilot training decisions per arm, actual Gemma
rendering, no held-out data. Full-epoch step rates: batch8/off 7,466; batch8/on
9,090; batch16/off 9,919; batch16/on 10,105 token/s. The first arm bears cold-start
overhead; grouping at batch16 differs by only 1.9%, not a reliable causal finding.

Selected formal configuration is batch16/grouping-on, rank/alpha32, max16k,
LR1e-5, initially one epoch, checkpoint every20steps, pipeline1. Final expanded
token audit and refreshed budget reconciliation are required before paid
formal launch. Full details and limitations: `fireworks/THROUGHPUT.md`;
machine-readable config: `fireworks/formal_sft_config.json` (launch disabled).

Resource lifetime612.66s, whole-walltime estimate$8.85, not invoice. Parent
verified deletion, then independent API showed `JOB_STATE_DELETED`, no active
trainers or deployments. No RL retry. Billing UI earlier showed $5.07 total
November spend; only old SFT reserve was reduced to$10, old RL$110 retained,
new comparison$60 reserved: $180 plus$20 margin under the unchanged$200 cap.

Collection11146293 continues: **1,913 qualified / 2,472 attempts**, teacher phase
**$16.47/$60**. Four task families reached350 each; budget_subset_cart348,
cheapest_k_cart165. CPU preparation job11155933 continues waiting for final
teacher export. User_data free241GiB; active collector/shared LLM source hashes
unchanged. All44local training tests passed. No changes to original evaluations.

## November 15 10:21 ET: collection complete; formal SFT running

Teacher collection completed at **1,984 qualified / 2,641 attempts**, not2,100:
five families350each, cheapest_k_cart234, remaining candidates exhausted.
Teacher-phase charged/reserved **$18.2858/$60**. Preparation11155933 completed
successfully. Its old status reason saying B200 forbidden is obsolete; the user
subsequently authorized B200 and now explicitly authorized formal SFT.

Actual Gemma-renderer audit: **10,332 decisions ->4,097 <=16k retained**;
6,235excluded without truncation; **37,963,702 input tokens,514,750 target tokens**.
All six families and1,984episodes contribute; only193episodes retain every step.
This is incomplete coverage of long trajectories. See `fireworks/FORMAL_SFT.md`
and `fireworks/formal_data_audit.json` for family counts and checksums.

Refreshed Fireworks billing showed **$12.51 spent**, $188.49prepaid, limit$200,
auto-reload off. Old reservations reconciled conservatively to$30 (above combined
whole-walltime estimates$21.59). New run reserves$110 plus at least$20margin,
so total planned$160 stays within$200. Sail cap remains$300. No RL retry.

**11160604** runs the independent2CPU/12GiB Babel controller undercx/brisket/
brisket_qos. Trainer **mt-gemma-sft-20261115-v1**,4B200,no sampler. Configuration:
batch16,grouping on,factor50,rank/alpha32,LR1e-5,max16k,oneepoch,257steps,
checkpoint every20steps. Input checksums verified and immutable run snapshot made.
From base model; no throughput-test adapter used. At10:21ET, **4/257steps**,
624,250tokens, finite loss and nonzero gradients, approximately8,700token/s.

Parent deadline7200seconds starts before creation (10:17:56ET), backend inactivity
timeout300seconds. On completion/error/deadline, terminate worker and delete
exact trainer ID with confirmation. Training and cleanup are **not yet complete**
at this snapshot. Run evidence `.runtime/fireworks-controller/formal-sft-v1/`.
Successful epoch additionally verifies257steps,37,959,605shifted tokens,finite
losses and final checkpoint. All46training tests pass. Existing baseline/website
job11146293 was left unchanged; no new RL or additional evaluation was launched.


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

Evidence: `fireworks/formal_sft_results.json` and private
`.runtime/training/formal-sft-evidence/`. Formal launch configuration disabled
again after completion to avoid accidental repeat. Model quality evaluation
remains outstanding.

## November 15: paired Gemma evaluation started (Sail base, no baseline GPU)

The user requested base-versus-SFT task success within the remaining budgets,
no RL retry, cleanup after evaluation, and Babel execution where possible. The
user then explicitly required the base model to use Sail `google/gemma-4-31B-it`.
No baseline GPU is requested on either Babel or Fireworks. SFT promotion succeeded:
`accounts/yutengz-f2m8mqx4vbwm/models/mt-gemma-sft-20261115-step257`, from final
inference checkpoint `step-257-481c7ab0`.

Current evaluation CPU job **11161885** runs on **babel-t9-20**, account cx,
partition brisket, QoS brisket_qos; 8 CPUs/32 GB, no GPUs, 4-hour maximum. The
independent post-job verifier **11161978** (1 CPU/2 GB, 15 minutes, no GPUs) depends
on its completion and packages evidence/checks GPU release. The controller is
`training/evaluation/controller.py`, with frozen test plan and explicit startup
amendments under `results/training_v1/scaleup_v2/paired_eval_v1/`.

The 24 fixed tests cover six families (four each), 24 distinct target groups and
42 target products with zero overlap with 226 training targets. Both arms use
`multitab_parallel`, temperature0/top_p1, no request seed (Sail rejected it),
requested reasoning_effort none, max8192 tokens, 8N+4 turns/actions, 30k character
observations and four workers. Explicit one-request transient retries apply to
both; completed policy failures are never retried. Six validation cases remain
separate. Sail native-tool/non-thinking preflight passed. Its six validation
cases ended normally (two successes); formal tests are running. No new paid
Fireworks deployment has started at this snapshot.

The original baseline11146293 independently failed after HTTP500 responses at
14:07 ET, preserving123 outcomes/$6.6253 charged/reserved. It cleaned its leased
Sail `.env`; the initial new CPU job11161753 then failed during client creation,
before any evaluation call. Website checks had passed. Restored only the Sail
key at the already-authorized project `.env` (600) with a cleanup lease belonging
to11161885; never uploaded local AWS/GitHub credentials. Diagnostic11161854 was
released. Original source hashes remain unchanged. The old partial baseline is
not merged into this new comparison, whose decoding settings are different.

Fireworks API-key model download was denied (requires console/OIDC sign-in), and
Sail currently does not host Gemma LoRAs. The fallback is **one SFT-only** Fireworks
4xB200 BF16 inference deployment, max44minutes including startup and verified
cleanup; no trainer or RL operations. Keep all prior$140 conservative budget
reservations, add$40 and keep$20 cleanup/accounting margin = $200. Latest billing
before evaluation was$73.84. Sail comparison has its own durable $10 limit within
the existing $300 aggregate authorization. `budget-amendment.json` retains$140
rather than the original draft's proposed$90 reconciliation; task selection did
not change. Provider/backend differences must be disclosed as a confound.

Progress: run `python -m training.evaluation.status` from the project on an active
allocation. Final evidence should include `summary.json`, `compact-outcomes.json`,
`sft-resource.json`, `complete.json`, `verification.json` and raw decisions. The
independent finalizer holds only one CPU for at most ten minutes to allow report
integration; set `evidence-copied.json` after copying evidence to release it early.
Local report draft is `reports/gemma_sft/README.md`; no quality claim yet. User did
not request a commit/push in this phase; unrelated poster changes are untouched.

Report integration constraint discovered during preparation: the earlier AI
adjudication manifest records a protected hash for `reports/results.md`. Keep
that historical manifest unchanged. Append the new study after an explicit
`<!-- GEMMA_SFT_EXTENSION_BEGIN -->` marker, preserving the original report bytes
exactly; update the paper preparation check to validate the original prefix
against the historical protected hash and hash the complete current report as
new evidence. The PDF also contains outdated statements that no trained-policy
result exists; qualify those as referring to the original inference grids and
add the new comparison separately. If touching the related-work status sentence,
retain the research bibliography/source audit and transparently refresh only its
text hash. PDF skill was read, but its artifact-start marker has NOT yet been run;
run it exactly once immediately before the first PDF authoring edit/build.


## November 15 final paired evaluation: completed and released

CPU-only controller11162308 COMPLETED exit0:0; independent watchdog11162307
COMPLETED exit0:0. Finalizer11162318 independently observed the SFT deployment
DELETED and temporary Sail.env removed. Baseline exclusively Sail, no Babel or
Fireworks baseline GPU. SFT only used Fireworks; no trainer/RL was restarted.
24/24 valid pairs: base2/24 (8.3%), SFT22/24 (91.7%), delta+83.33pp,
stratified paired95%CI[70.83,95.83], exact McNemar p=1.90735e-6. Twenty SFT-only
successes and no base-only successes. Endpoint/engine confounding, repeated
products and fixed-site scope remain explicit; not an SFT-only causal estimate.
Six validation cases separately: base2/6, SFT5/6. All final test task IDs unchanged.

Behavior diagnostics: model calls799/91, browser actions794/96, episodes with
concurrent browser actions1/24 versus16/24. Both SFT failures are cheapest-k cart
(missing target / extra item); other families4/4. No new experiments were added.

Sail comparison1.26696964 charged/reserved. Fireworks whole-resource inference
estimate10.62267931 including the first aborted attempt0.49080889 and cleanup.
Latest billing API snapshot73.84 accrued still lagged this run; not a final invoice.
Prior140 + evaluation40 + cleanup20 budget reservations remain within200.
Runtime recovery: provider ignored expireTime, so first resource was deleted;
second used separate CPU deadline watchdog. Recent-use delete required official
ignoreChecks=true; patched and meaningful regression test passed (3 evaluation
checks total). Final model/checkpoints are retained. Raw evidence stays under
results/training_v1/scaleup_v2/paired_eval_v1; public compact evidence is in
reports/gemma_sft. Scientific source hashes match the local checkout.

Total report extension preserves the historical report byte prefix and prior
AI-adjudication manifest. README and PDF appendix are updated separately; no
original grid or unrelated poster change is overwritten. No commit/push requested.
