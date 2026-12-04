# Method and harness

Details behind the [README](../README.md): pipeline, conditions, subtask ledger, task templates, code layout, and data-cleanliness rules. Results are in [reports/results.md](../reports/results.md).

## 1. Pipeline

```mermaid
flowchart TD
    SHOP["Shop: WebArena-Verified Magento<br/>Docker, localhost:7770"]
    FORUM["Forum: WebArena-Verified Postmill (Reddit clone)<br/>Docker, 127.0.0.1:9999"]
    DATA["Ground truth (committed)<br/>data/shopping_pool.json, search_pages.json, search_details.json,<br/>search_chains.json, forum_pages.json<br/>check with: multitab.run verify"]
    TASKS["Task instances (committed)<br/>data/tasks_v3.jsonl (shop, 117)<br/>data/tasks_forum.jsonl (forum + cross-site, 50)"]
    RUN["multitab.run run<br/>per episode: fresh shop customer and empty cart;<br/>pooled forum account for forum writes"]
    SEQ["(a) sequential<br/>1 tab, 1 action per turn"]
    MT["(b) multitab<br/>N tabs, up to 8 actions per turn"]
    MTP["(b') multitab_parallel<br/>(b) + prompt that encourages parallel tabs"]
    ORC["(c) orchestrated<br/>planner + 1 sub-agent per subtask"]
    LED["Subtask ledger (optional, on b and c)<br/>tab binding · completion gate · write guard"]
    TAB["TabManager (Playwright + Chrome)<br/>accessibility-tree observations (up to 30,000 chars),<br/>tab IDs, site API endpoints blocked"]
    LLM["LLM via Sail API<br/>DeepSeek-V4.1-Flash (main) / Kimi-K3, GLM-5.3-Flash (pilot)<br/>BudgetLedger: hard spend cap per run"]
    CHECK["Checkers<br/>read: answer vs ground truth<br/>write: final cart state / new forum comments"]
    OUT["results/RUN/episodes/*.json + ledger.jsonl<br/>raw traces, git-ignored"]
    REP["multitab.analyze / stats / export<br/>tables, paired bootstrap CIs, crossover fit"]

    SHOP & FORUM --> DATA --> TASKS --> RUN
    RUN --> SEQ & MT & MTP & ORC
    LED -.-> MT & ORC
    SEQ & MT & MTP & ORC <--> TAB
    SEQ & MT & MTP & ORC <--> LLM
    TAB <--> SHOP & FORUM
    SEQ & MT & MTP & ORC --> CHECK --> OUT --> REP
```

Every task instance runs under every condition. The conditions differ only in how the N subtasks are scheduled. The following are held constant across conditions:

- model;
- observation format (accessibility tree, no screenshots, same character cap);
- action set, apart from the tab tools;
- step budget per subtask.

### Conditions

| Condition | What changes |
|---|---|
| `sequential` (a) | One tab, one tool call per turn. Baseline. |
| `multitab` (b) | Adds tab tools (`open_tab`, `switch_tab`, `close_tab`, `list_tabs`) and allows up to 8 calls per turn. Calls on different tabs run concurrently. One context window. |
| `multitab_parallel` (b') | Same as (b), plus one prompt paragraph that encourages one tab per item and acting on all waiting tabs in the same turn. |
| `orchestrated` (c) | A planner calls `dispatch(subtasks)`. Each sub-agent has its own tab and fresh context, all in one browser session. |
| `multitab_ledger`, `orchestrated_ledger` | (b) or (c) plus the subtask ledger (section 1.1). |
| `*_nobind`, `*_nogate`, `*_noguard` | Ablations: the ledger with one mechanism switched off. The prompt is unchanged. |
| `orchestrated_oracle` | The task's correct subtask split is dispatched before the planner's first turn; the planner merges the reports (and may retry a failed piece). Running at N = 4, 8. |
| `orchestrated_isolated` | Implemented, smoke-tested only. Each sub-agent gets its own browser context. |

### 1.1 Subtask ledger

The harness keeps one row per subtask and shows it at the top of every observation (or after every dispatch). The agent updates rows with `ledger_update`. Three mechanisms can be switched off one at a time:

- **Tab binding.** Every browser action names its ledger row (`item`). A row binds to the tab of its first action, and an action in a tab bound to another unfinished row is refused.
- **Completion gate.** `submit_answer` is refused until every row is `done` or `impossible` (with a reason).
- **Write guard.** A second state-changing click (Add to Cart, Post, ...) for a row that already has one is refused unless the agent sets `confirm_repeat=true`. In the orchestrator, re-dispatching a row whose sub-agent already wrote needs `confirm_repeat`.

Code: `src/multitab/ledger.py`. More detail: [docs/v3_forum_ledger.md](v3_forum_ledger.md).

### 1.2 Task templates

| Template | Site | Kind | Task | N |
|---|---|---|---|---|
| `price_lookup` | shop | read | Report the price of each of N products. | 1–8 |
| `cheapest_in_search` | shop | read | For each of N keywords, find the cheapest product on the search results page. | 1–8 |
| `count_under_price` | shop | read | For each of N keywords, count results under a price. | 1–8 |
| `highest_rated_in_search` | shop | read | For each of N keywords, find the highest-rated result. | 1–8 |
| `search_chain` | shop | read | **Dependency control.** Each search term comes from the previous answer, so the subtasks cannot run in parallel. | 2–8 |
| `add_to_cart` | shop | write | Add one of each of N products to the cart. | 1–8 |
| `add_with_options` | shop | write | Add N products with specific options (size, color, ...). | 1–8 |
| `cheapest_rated_to_cart` | shop | read-then-write | Of N products, add the cheapest one rated at least 80%. A cheaper, lower-rated trap exists. | 2–8 |
| `cheapest_search_to_cart` | shop | read-then-write | For each of N keywords, add the cheapest result to the cart. | 1–8 |
| `forum_score_lookup` | forum | read | Report the score of each of N posts. | 1–8 |
| `most_commented_in_forum` | forum | read | For each of N forums, find the post with the most comments. | 1–8 |
| `forum_comment` | forum | write | Post a given comment on each of N posts. | 1–8 |
| `price_to_forum` | cross-site | read-then-write | Look up N product prices in the shop, then post them on the forum. | 1–8 |
| `mixed_lookup` | cross-site | read | N lookups, split between the shop and the forum. | 2–8 |

Similarity is `similar` (same category, look-alike pages) or `diverse`; `search_chain` is labelled `chain` and cross-site templates `cross`. Shop suite: `data/tasks_v3.jsonl`, 117 instances. Forum suite: `data/tasks_forum.jsonl`, 50 instances.

---

## 2. Code layout

```
final-project/
├── src/multitab/          # main harness
│   ├── browser.py         # TabManager: tab IDs, aria snapshots, actions, API blocking
│   ├── agent.py           # BrowserAgent (sequential / multitab), Orchestrator, prompts, ledger hooks, Trace
│   ├── ledger.py          # subtask ledger: tab binding, completion gate, write guard
│   ├── tasks.py           # shop ground truth (scrape, verify), 9 shop templates, checkers
│   ├── forum.py           # forum ground truth, account pool, comment checker, 5 forum / cross-site templates
│   ├── run.py             # CLI: pool / pool-extra / verify / tasks / forum-* / run; resumable runs
│   ├── summarize.py       # per-folder summary table
│   ├── analyze.py         # cross-run tables, failure tags, confident-incomplete
│   ├── stats.py           # paired bootstrap CIs vs a baseline, logistic crossover fit on log2 N
│   ├── timing.py          # wall vs critical-path time (LLM latency + browser time, no queueing), paired speedups
│   ├── oracle.py          # planner split vs oracle split; oracle-merge breakdown (merge vs execution errors)
│   ├── policy.py          # adaptive fork policies evaluated offline (fixed, rule, learned, per-instance oracle)
│   ├── webarena.py        # anchor: official WebArena-Verified shopping tasks, HAR capture, official evaluator
│   ├── failures.py        # failure taxonomy: automatic labels, labelling sample, LLM labeller, Cohen's kappa
│   └── export.py          # writes the compact CSVs in reports/
├── src/sameweights/       # LLM client, model prices, budget ledger (shared); also an earlier, dropped project idea
├── tests/                 # offline tests (fake LLM, fake tabs); 66 tests
├── data/                  # ground truth and task instances
├── docs/                  # env_validation.md, harness.md, v3_forum_ledger.md, next_steps.md, failure_codebook.md
├── spikes/                # environment checks, prototypes, launch scripts (run_*.ps1)
├── reports/               # committed result summaries
└── results/               # raw episodes and traces (git-ignored; see [reproduce.md](reproduce.md#4-raw-traces))
```

`src/sameweights/llm.py` provides `LLM.chat` (OpenAI-compatible Chat Completions to Sail) and `BudgetLedger`. The budget ledger reserves the worst-case cost before each call and refuses calls once the output folder's cap is reached. Model IDs and prices are in `src/sameweights/providers.py`.

**Success rule.** An episode succeeds only if the checker passes on the final state **and** the agent submitted an answer.

**Data cleanliness.**

1. *API shortcuts.* In the first pilots, agents called the shop's GraphQL and REST APIs instead of browsing. API paths are now blocked (`BLOCKED_PATH_PREFIXES` in `browser.py`); keyword-search results from before 2026-11-08 are excluded.
2. *Observation truncation.* The pilots cut every observation at 12,000 characters. Search result pages are 18–23k characters, so the last 2–4 products were invisible: 23 of 80 keyword-search targets, in 8 of 10 tasks. All runs from v3 on use `--max-obs-chars 30000`, and every episode records its cap. Pilot keyword-search numbers ([results, section 5.6](../reports/results.md)) measure the truncated setting.
