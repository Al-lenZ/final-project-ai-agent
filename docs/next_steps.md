# Next steps (updated 2026-11-11)

The authoritative list is section 7 of [reports/results.md](../reports/results.md). This file replaces the 2026-11-08 notes, whose GLM rerun and pilot items are done.

## Done

- Main grid (DeepSeek, 4 conditions, 3 reps), subtask ledger, and forum site.
- Ablation repetitions, GLM full-observation run, oracle-split run (2026-11-09).
- Controlled timing run (results section 5.8).
- Ablation repetitions, GLM full-observation, and oracle-split results written up (results sections 5.4, 5.6, 5.10).
- Offline fork policies (results section 5.12).
- Failure taxonomy: codebook, automatic labels, LLM labels on 100 failures (results section 5.11).
- External anchor on official WebArena-Verified shopping tasks, compared with published scores (results section 5.9, [reports/anchor_webarena.md](../reports/anchor_webarena.md)).
- Supplemental DeepSeek controls: 95 N = 4/8 instances, seven conditions, three repetitions; single-tab batching and strong-baseline ledger ablations (results section 5.13).
- Matched 28-instance GLM validation and six-instance independent batching-control timing (results sections 5.13 and 5.8). These do not establish a model-independent success benefit or an extra ledger benefit on the strong parallel baseline.
- Supplemental reports integrated into the README and total results report; raw-data coverage/hash audit passed and temporary AWS resources were cleaned up.

- Separate local Codex and Sail GLM AI reviews of the same 100 failure cases, with exact evidence citations; the human sheet remains unchanged.
- A 336-episode 2×2 mechanism study of observation retention and serial/concurrent cross-tab actions, with actual-overlap checks and a prespecified task-spec sensitivity analysis.
- A matched 252-episode Qwen validation on 28 instances, with model/API-stack limitations and separate all-28/27-instance analyses.

## Open

1. Hand labels: two annotators label the 100 sampled failures in `reports/failure_labels/sheet.csv` following [failure_codebook.md](failure_codebook.md), then run `python -m multitab.failures agree reports/failure_labels`. The codebook, automatic labels, and LLM labels are done (results section 5.11).
2. Add per-site WebArena-Verified numbers from the paper to the anchor table if they become available.
3. Extend model coverage beyond the completed 28-instance GLM and Qwen subsets if broader claims are needed; no full second-model grid or frontier-model run is complete.
4. Extend the completed 2×2 mechanism study beyond its 28-instance subset, and control context length/representation and actual batching if more specific memory or hardware claims are needed. The present factors manipulate visible snapshots and execution settings while physical browser state remains.

Code, task manifests, supplemental summary artifacts, and integrated reports are committed.
Raw trajectories, `.env`, SSH/runtime state, and environment caches remain git-ignored.
