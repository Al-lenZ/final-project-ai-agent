# v3: harder templates, a second site, and the subtask ledger (2026-11-08)

## What changed

| Area | Change |
|---|---|
| Observations | `--max-obs-chars` (default 12000 for old runs; **v3 runs use 30000**). At 12000 the last 2–4 products of a search page (18–23k characters) were cut off: 23 of 80 `cheapest_in_search` targets in `tasks_v2` were invisible, and 8 of 10 tasks had at least one. Pilot results for search templates are affected by this. Every episode now records `max_obs_chars`. |
| Shop templates | 4 new: `count_under_price` (read), `highest_rated_in_search` (read), `cheapest_search_to_cart` (read-then-write), `search_chain` (dependency control: each search term comes from the previous answer). Ground truth in `data/search_details.json` and `data/search_chains.json` (`multitab.run pool-extra`). |
| Fan-out | `data/tasks_v3.jsonl`: N ∈ {1, 2, 4, 8}, 117 instances. The 40 instances shared with v2 are identical. Chains exist for N = 2, 4 (4 each) and N = 8 (1). |
| Second site | Forum (Postmill, Reddit clone) at `127.0.0.1:9999`; `src/multitab/forum.py`. 3 forum templates (`forum_score_lookup`, `most_commented_in_forum`, `forum_comment`) and 2 cross-site templates (`price_to_forum`, `mixed_lookup`); `data/tasks_forum.jsonl`, 50 instances. Total templates: 14. |
| Ledger | `src/multitab/ledger.py`; conditions `multitab_ledger`, `orchestrated_ledger`, and ablations `*_nobind`, `*_nogate`, `*_noguard`. Episode records hold the final ledger and its counters (`bind_blocks`, `gate_blocks`, `guard_blocks`, `writes`). |
| Statistics | `python -m multitab.stats <roots>`: paired bootstrap CIs vs a baseline condition (by model, task kind, template) and the H2 crossover (logistic fit on log2 N per condition, bootstrap CI). |

## Forum setup (once per container)

```bash
docker run -d --name webarena-verified-reddit -p 9999:80 -p 9998:8877 am1n3e/webarena-verified-reddit
# add FORUM_TEST_PASSWORD=<any password> to .env, then:
uv run python -m multitab.run forum-setup     # creates mtpool_000..mtpool_299, lifts per-IP limits
uv run python -m multitab.run forum-pool      # only if rebuilding ground truth; data/forum_pages.json is committed
uv run python -m multitab.run verify          # checks shop and forum ground truth
```

Why `forum-setup` exists: Postmill limits sign-ups to 3 accounts per hour, and comments to 10 per 5 minutes and logins to 20 per 10 minutes per IP. Concurrent episodes share one IP, so the setup (a) inserts a pool of 300 test accounts directly into the container's database and (b) sets `RATELIMIT_WHITELIST=0.0.0.0/0,::/0` in the container's `.env`, which removes the per-IP part of those limits (the per-account comment limit stays). Each write episode takes the next pooled account; the checker compares that account's comments before and after the episode.

Why `127.0.0.1`: the shop and the forum both use a `PHPSESSID` cookie, and cookies ignore ports. On one hostname the two sessions overwrite each other.

Forums are split into 60 read forums and 35 write forums (alphabetical), so comments posted by write tasks never change the counts that read tasks ask about. `verify` requires read forums to be unchanged and write forums to keep the same submissions.

## Ledger mechanisms

- **Tab binding**: every browser action carries `item` (the ledger row). A row binds to the tab of its first action; an action in a tab bound to another unfinished row is refused.
- **Completion gate**: `submit_answer` is refused until every row is `done` or `impossible` (with a reason).
- **Write guard**: a second click on a state-changing control (Add to Cart, Post, Submit, Upvote, ...) for a row that already has a write is refused unless `confirm_repeat=true`. In the orchestrator, re-dispatching a row whose sub-agent already ran a write subtask needs `confirm_repeat`.

The orchestrator variant marks rows done from sub-agent reports automatically and requires `items` on every dispatch (binding).

## Runs

| Script | Output | Content |
|---|---|---|
| `spikes/run_main_v3.ps1` | `results/main_v3_deepseek` | 117 shop instances × 4 conditions × 3 reps (1404 episodes) |
| `spikes/run_forum_and_ledger.ps1` | `results/main_forum_deepseek` | 50 forum/cross-site instances × 4 conditions × 3 reps (600) |
| same | `results/ledger_deepseek` | N = 4, 8: full ledger × 2 conditions × 3 reps, then 5 ablations × 1 rep |

```bash
uv run python -m multitab.analyze results/main_v3_deepseek results/main_forum_deepseek results/ledger_deepseek
uv run python -m multitab.stats results/main_v3_deepseek results/main_forum_deepseek
```
