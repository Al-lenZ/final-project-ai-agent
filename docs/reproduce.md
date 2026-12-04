# Reproducing the experiments

Setup, ground-truth check, run scripts, analysis commands, and raw traces. Back to the [README](../README.md).

## 3. Reproducing the experiments

### 3.1 Requirements

| Need | Notes |
|---|---|
| Docker | Shop image about 19.5 GB, forum image about 13 GB. Give Docker at least 40 GB of free disk. |
| Google Chrome | The harness launches the installed Chrome (`channel="chrome"`), not Playwright's bundled Chromium. |
| Python 3.12+ and [uv](https://docs.astral.sh/uv/) | `uv sync` installs everything from `uv.lock`. |
| A Sail API key | Put it in `.env` (see `.env.example`). `.env` is git-ignored: never commit or share a key. |

### 3.2 Setup

```bash
git clone <this repo> && cd final-project
uv sync
cp .env.example .env          # then set SAIL_API_KEY and FORUM_TEST_PASSWORD (any password)
docker run -d --name webarena-verified-shopping -p 7770:80 -p 7771:8877 am1n3e/webarena-verified-shopping
docker run -d --name webarena-verified-reddit -p 9999:80 -p 9998:8877 am1n3e/webarena-verified-reddit
uv run python -m multitab.run forum-setup     # once per forum container
```

The first start takes a few minutes. Open http://localhost:7770 and http://127.0.0.1:9999 to confirm both sites load. Use `127.0.0.1` for the forum, not `localhost`: both sites use a `PHPSESSID` cookie, and cookies ignore ports.

`forum-setup` inserts 300 test accounts (`mtpool_000`…`mtpool_299`) into the forum database and lifts Postmill's per-IP rate limits, which otherwise stop concurrent episodes after 3 sign-ups per hour. See [docs/v3_forum_ledger.md](v3_forum_ledger.md).

After a reboot, the containers do not restart on their own: `docker start webarena-verified-shopping webarena-verified-reddit`. Restarting keeps the forum setup; only a recreated container needs `forum-setup` again.

### 3.3 Check that your sites match our ground truth

```bash
uv run python -m multitab.run verify
```

This is read-only. It re-reads the shop's search and product pages and the forum's listing pages and compares them with `data/`. It should report 0 mismatches. If it does not, recreate the container and check again.

> Do **not** run `multitab.run pool`, `pool-extra`, `forum-pool`, `tasks`, or `forum-tasks` to reproduce our results. They rebuild the ground truth or the task suites and overwrite `data/`. `pool` also adds products to guest carts.

Then run the offline tests, which need no site and no API key:

```bash
uv run pytest -q
```

### 3.4 Rerun the main experiments

Each script writes to its own folder and resumes on rerun: finished episodes are skipped, and episodes that hit infra, budget, or crash errors are retried. `--budget` is a hard USD cap per folder. Run them from `final-project/` in a terminal that stays open (PowerShell).

| Script | Output folder | Content | Episodes | Our cost | Time |
|---|---|---|---:|---:|---|
| `spikes/run_main_v3.ps1` | `results/main_v3_deepseek` | shop, 4 conditions × 3 reps | 1,404 | $12.02 | ~10 h |
| `spikes/run_forum_and_ledger.ps1` (part 1) | `results/main_forum_deepseek` | forum + cross-site, 4 conditions × 3 reps | 600 | $6.75 | ~6 h |
| `spikes/run_forum_and_ledger.ps1` (parts 2–3) | `results/ledger_deepseek` | ledger at N = 4, 8 (3 reps) + 5 ablations (1 rep) | 1,045 | $13.98 | ~8 h |
| `spikes/run_ablation_reps_and_glm.ps1 -Part ablation` | `results/ledger_deepseek` | 2 more reps of 3 ablations | 570 | ~$7.7 | ~6 h |
| `spikes/run_ablation_reps_and_glm.ps1 -Part glm` | `results/search_glm_fullobs` | GLM keyword search, full observations | 40 | $0.38 | |
| `spikes/run_oracle.ps1` | `results/oracle_deepseek` | `orchestrated_oracle` at N = 4, 8 (no `search_chain`), 3 reps | 270 | $4.11 | |
| `spikes/run_timing.ps1` | `results/timing_deepseek` | controlled timing: 18 instances × 4 conditions × 2 reps, one episode at a time | 144 | $1.76 | 5.5 h |
| `spikes/run_anchor.ps1` | `results/anchor_wav_deepseek` | **anchor**: official WebArena-Verified shopping tasks (126 retrieve + navigate), `sequential` and `multitab_parallel`, 1 rep, official evaluator | 252 | ~$2 | ~1.5 h |

`run_timing.ps1` refuses to start while another experiment is running, so its times are not confounded. Start `run_anchor.ps1` after it.

**Anchor run.** Our task suite compares conditions on the same instances, but its absolute numbers cannot be set next to published results. The anchor runs the same agent on WebArena-Verified's own shopping tasks (`data/webarena/webarena-verified.json`, downloaded from [ServiceNow/webarena-verified](https://github.com/ServiceNow/webarena-verified)) and scores them with the official `webarena-verified==1.2.3` evaluator: exact match on a structured answer (`task_type`, `status`, `retrieved_data`) plus HAR network checks for navigation tasks. Every episode records a HAR file. `mutate` tasks (61) are left out because they change the shared demo customer's account. The demo customer is signed in with the image's `X-M2-Customer-Auto-Login` header, as the environment README documents. The evaluator runs in a temporary environment (`uv run --with webarena-verified==1.2.3`), so it is not a project dependency.

Notes:

- **Time.** Wall time depends on Sail load. GLM is much slower than DeepSeek on Sail (up to about 1 hour per hard episode).
- **Variance.** Runs use each model's default sampling. Single-repetition cells can move by about ±7 points ([results, section 5.4](../reports/results.md)).
- **Write tasks.** Each shop write episode registers a throwaway customer; each forum write episode takes the next pooled forum account. The checker compares that account's comments before and after the episode.
- **Debugging.** Add `--headed` to watch the browser, and `--limit 1` to run one episode.

### 3.5 Analyze

```bash
R="results/main_v3_deepseek results/main_forum_deepseek"
uv run python -m multitab.analyze $R                      # tables by condition, template, N, similarity; failure tags
uv run python -m multitab.stats $R                        # paired bootstrap CIs vs sequential; H2 crossover fit
uv run python -m multitab.analyze results/ledger_deepseek # ledger and ablations
uv run python -m multitab.timing results/timing_deepseek  # wall vs critical-path time, speedup vs sequential
uv run python -m multitab.oracle $R results/oracle_deepseek  # planner vs oracle split, merge vs execution errors
uv run python -m multitab.policy $R                       # adaptive fork policies, offline
uv run python -m multitab.failures auto $R                # failure taxonomy, automatic labels by condition
uv run python -m multitab.failures sample $R              # 100-episode labelling sheet + trajectories (reports/failure_labels)
uv run python -m multitab.failures llm reports/failure_labels    # LLM labeller (DeepSeek)
uv run python -m multitab.failures agree reports/failure_labels  # Cohen's kappa between annotators, LLM, auto
uv run --with webarena-verified==1.2.3 python -m multitab.webarena evaluate results/anchor_wav_deepseek  # official scoring
uv run python -m multitab.webarena summary results/anchor_wav_deepseek   # anchor success by condition and task type
uv run --with matplotlib python -m multitab.figures      # figures in reports/figures
```

---

## 4. Raw traces

The raw traces are not in git (`results/` is several hundred MB). Each episode JSON holds the full prompt and response history, every tool call with its tab, sub-agent transcripts, ledger rows and counters, token and cost traces, and the check result.

You do **not** need them to rerun the experiments: section 3 above regenerates them. You **do** need our copies to:

- reproduce our exact tables, since a rerun gives different numbers because of sampling;
- label failures by hand (wrong-tab actions, cross-tab mix-ups, merge errors), which means reading the trajectories;
- compute new metrics on existing data without paying for new runs.

They are published as a zip attached to the GitHub release. Unzip it into `results/` and run the commands in section 3.5.
