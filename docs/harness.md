# Multi-tab harness: how it works and how to run it

Code: `src/multitab/`. Tests: `tests/test_multitab.py` (offline, fake LLM and fake tabs). End-to-end smoke test with a scripted fake model on the real shop: `spikes/harness_smoke.py`.

## Prerequisites

- Shopping site running: `docker run -d --name webarena-verified-shopping -p 7770:80 -p 7771:8877 am1n3e/webarena-verified-shopping`
- `.env` with `SAIL_API_KEY` (git-ignored).
- `uv sync` in `final-project/`.

## Pipeline

```bash
uv run python -m multitab.run pool    # scrape ground truth into data/shopping_pool.json
uv run python -m multitab.run tasks   # generate data/tasks.jsonl
uv run python -m multitab.run run --condition sequential multitab orchestrated \
    --template price_lookup --n 2 --limit 2 --budget 1.0 --out results/pilot0
```

Each episode writes `results/<out>/episodes/<task>__<condition>__<model>__r<rep>.json`. It holds the check result, wall time, the token and cost trace, an event log of every tool call with its tab, the full messages, and the sub-agent transcripts. `ledger.jsonl` records every LLM call. `--budget` is a hard Sail spending ceiling for that output folder. Episodes that crashed or hit infra or budget errors are retried on rerun; finished ones are skipped.

## Modules

| File | Role |
|---|---|
| `browser.py` | `TabManager`: stable tab IDs (`tab-1`, ...), observations from Playwright `aria_snapshot(mode="ai")` (elements carry refs like `[ref=e97]`), actions `goto`, `click`, `type_text`, `select_option`, `go_back`. Waits for load and network idle so buttons are enabled. Only the test site's host is allowed. |
| `agent.py` | `BrowserAgent` (sequential or multitab) and `Orchestrator`. Only the latest observation of each tab stays in the prompt; older ones are replaced by a marker in every condition. |
| `tasks.py` | Product pool, templates `price_lookup` (read) and `add_to_cart` (write), checkers. |
| `run.py` | CLI, per-episode setup, checking, logging. |

## Conditions

| Condition | What changes |
|---|---|
| `sequential` | One tab, one tool call per turn (extra calls are rejected with a message). |
| `multitab` | Tab tools (`open_tab`, `switch_tab`, `close_tab`, `list_tabs`) and up to 8 calls per turn. Calls on different tabs run concurrently, calls on the same tab run in order. One context window. |
| `multitab_parallel` | Same as `multitab` plus one paragraph telling the agent to open one tab per independent item and act on all waiting tabs in the same turn. Tools, limits, and budget are identical. |
| `orchestrated` | A planner calls `dispatch(subtasks)`; one sequential sub-agent per subtask runs in parallel, each with its own tab and context window, all in the same browser session. |
| `orchestrated_isolated` | Same, but each sub-agent gets its own browser context, signed in as the same customer. |
| `orchestrated_oracle` | The correct subtask split is dispatched before the planner's first call; the planner only merges. |

Turn budget: `--turns-per-subtask` (default 8) × N + 4 for single agents, 8 + 2 per sub-agent, 6 planner turns.

## Write tasks

Each write episode registers a throwaway customer on the local test shop (random email, random secret kept in memory only), so every run has its own empty cart. The image's `X-M2-Customer-Auto-Login` header is not used: add-to-cart fails under it with "Your session has expired". Isolated sub-agent contexts sign in through the login form.

## Checkers

- Read: parse the JSON object in the answer; each price must match within $0.005. Reports success (all correct), recall, whether every item was answered, and per-item results.
- Write: read the run's cart page. Success needs every product at quantity exactly 1 and no extra items. Also reports duplicate units and extra items.
- `confident_incomplete` is true when the agent submitted but the check failed (H4).
