# Supplemental experiments (frozen plan v1, 2026-11-10)

The goal is to test two alternative explanations of the existing results and evaluate the ledger
against the strongest prompt baseline. No outcomes were used to choose instances.

## Questions and comparisons

1. **Incremental value of the ledger:** `multitab_parallel_ledger` vs `multitab_parallel`.
2. **Batching vs multiple tabs:** `sequential` (one call/turn), `sequential_batch` (up to eight
   calls/turn, one tab, actions sequential), and `multitab_parallel` (up to eight calls/turn,
   different tabs concurrent). A batch sees new observations only after all its actions finish;
   element refs from before a navigation cannot safely be reused afterward.
3. **Mechanism robustness:** full strongest-prompt ledger vs `nobind`, `nogate`, and `noguard`.
   All get three repetitions, including the completion-gate control. The prompts and tool schemas
   of the ledger variants are unchanged; only enforcement changes.

These comparisons test the *strong-prompt* ledger, not an exact replication of the old plain-prompt
ledger. The seven conditions run together, with a fixed randomized schedule saved before execution.

## Tasks, budget, and statistical limits

- One uniformly sampled existing instance per template and N in {4, 8}: 28 instances across
  all 14 templates. Sampling uses seed 20261110 and task IDs, without consulting outcomes.
- The manifest records source hashes and selected IDs in `data/supplement_v1.manifest.json`.
- All seven main conditions: 28 instances x 3 repetitions x 7 = **588 episodes**.
- Model: DeepSeek-V4.1-Flash-1017 through Sail, balanced window. The registered token rates
  match the [official pricing](https://docs.sailresearch.com/pricing), checked 2026-11-10.
- Every condition gets a 30,000-character observation cap, 8*N+4 model turns, and 8*N+4
  browser action attempts. Browser actions count navigation, click, typing, select, and back;
  tab management, ledger updates, and submission do not count against the action ceiling.
- No pinned decoding was added: use the existing model-default sampling in every condition.
- Primary metric: all-items task success, including an explicit final submission.
- Report paired differences and instance-level bootstrap CIs; repetitions are not treated as
  independent task instances. Report calls, actions, cost, and incomplete/excluded runs too.
- **Exploratory subset:** 28 instances cannot reliably resolve a few percentage points.
  Inspect uncertainty and stratified behavior before deciding on a larger preregistered run;
  do not retain only favorable task types or selectively repeat unsuccessful conditions.

## Execution phases

| Phase | Episodes | Concurrency | Cumulative Sail cap |
|---|---:|---:|---:|
| Connectivity probe | 1 small tool call | 1 | $0.05 |
| Smoke: one N=4 price task, every condition | 7 | 1 | $0.20 |
| Main supplemental subset | 588 | 3 | $9.00 |
| Controlled timing: 3 shop templates x N=4/8 x 3 conditions x 3 reps | 54 | 1 | $0.75 |
| **Total** | | | **$10.00** |

The main run's wall times are affected by simultaneous episodes. Only the separate timing
phase is suitable for comparing local end-to-end times. Do not run other Sail jobs during it;
external Sail service load remains outside our control. Compare success as well as timing, since
quickly failing a task is not a useful speedup. The comparison still bundles tab persistence and
cross-tab concurrency; it does not isolate those two mechanisms from each other.

Each phase resumes from its existing episode files. Infrastructure and budget failures are
excluded, explicitly reported, and retried. Finished incorrect episodes are never selectively
rerun. A run records source hashes and rejects a changed configuration or implementation on resume.
Probe and phase budgets persist across restarts in `ledger.jsonl`. Caps use the harness's token
accounting; they are not an account-wide Sail billing limit.

## Repo-local environment

`scripts/repo-run` confines the virtual environment, uv downloads, Python bytecode, caches,
Playwright profiles, and temporary files to `.venv/` and `.runtime/`. Secrets are in `.env`
(mode 600); `.env`, `.venv`, `.runtime`, and raw `results` are ignored by Git.
It reads the already-installed Python and Chrome; it does not install global packages.

Docker Desktop normally stores its VM and images outside this repo. At setup time its daemon
was not running. Starting it and downloading images requires the user's directory-scope exception.
No such exception is implied by the scripts below. The sites must be the original Docker apps;
there is no mock-site fallback and no fabricated experiment data.

```bash
./scripts/repo-run uv sync --locked --python /usr/local/bin/python3
./scripts/repo-run uv run --offline pytest -q --basetemp=.runtime/pytest-tmp
./scripts/repo-run uv run --offline python scripts/check_sail.py
./scripts/repo-run uv run --offline python -m multitab.supplement prepare
```

Once the two sites are available and forum accounts have been created (see `reproduce.md`):

```bash
./scripts/repo-run uv run --offline python -m multitab.supplement doctor
./scripts/repo-run uv run --offline python -m multitab.run verify
./scripts/repo-run uv run --offline python -m multitab.supplement smoke
./scripts/repo-run uv run --offline python -m multitab.supplement run
./scripts/repo-run uv run --offline python -m multitab.supplement timing
./scripts/repo-run uv run --offline python -m multitab.supplement report
```

Raw traces go to `results/supplement_v1/<phase>/`. Summaries and episode metrics go to
`reports/supplement_v1/`. An empty/partial summary is explicitly marked incomplete and is
not evidence for an experimental conclusion. Do not regenerate the original ground truth.
