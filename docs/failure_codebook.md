# Failure codebook

Used for hand labels, the LLM labeller (`python -m multitab.failures llm`, which reads this file), and the
automatic labeller (`python -m multitab.failures auto`). Each failed episode gets **one primary label**: the
earliest failure that explains the outcome. It may also get **secondary labels** for other failures that clearly
happened in the same episode.

Items are the numbered lines of the task (one product, search, or post each). "Tab" labels describe failures
of keeping several items apart. They are most expected in multi-tab conditions, but a sequential agent can also
mix up items within its one context, so they apply in any condition.

## Tab and multi-item labels

| Label | Use when | Example |
|---|---|---|
| `cross_item_confusion` | The agent reports or uses a value, page, or product that belongs to another item of the same task. | Item 3's answer is item 5's price; the comment for post A quotes product B's price. |
| `wrong_tab_action` | The agent acts in a tab (or with a ref from a tab) that holds another item's page, so the action hits the wrong item or fails. | Clicks "Add to Cart" in tab-2, which shows item 4's product, while working on item 2. |
| `item_dropped` | An item is never worked on, or its result is found and then lost (left out of the answer, its tab abandoned, never written). | Answer has `"4": null`; no tab ever opened item 6's post. |
| `merge_error` | Orchestrator only: the sub-agents' reports contain the right results, but the planner's final answer or write is wrong. | Sub-agent reports $12.99; the final answer says $21.99. |
| `duplicate_write` | The same write is done twice, for example by two tabs or two sub-agents. | Two units of a product in the cart; the same comment posted twice. |

## General labels

| Label | Use when | Example |
|---|---|---|
| `misread_value` | The agent is on the right page but reads or picks the wrong value or product, for reasons unrelated to other items. | Reports the regular price instead of the sale price; picks the second-cheapest product. |
| `constraint_violation` | The agent breaks an explicit rule of the task: keyword filter, first page only, default sort, options, exact comment text, "nothing else". | Picks the cheapest product without the keyword in its name. |
| `dependency_error` | In a task where one step uses an earlier result (`search_chain`, `price_to_forum`), a step uses a wrong or missing earlier result, or the result is not carried into the next step. | Searches for the wrong word in step 2 because step 1 found the wrong product. |
| `navigation_failure` | The agent cannot reach the needed page or make the action land: wrong search, lost in the site, repeated failed clicks, the write never registered. | Loops on the search page for 20 turns. |
| `budget_exhausted` | The episode ends at the turn limit without an answer and no earlier failure above explains it (the agent was making progress). If it was stuck, use `navigation_failure`; if it lost track of items, use the tab label. | 70 turns used on an 8-item task with steady progress. |
| `other` | None of the above; say why in the notes. | |

## How to label

1. Read the outcome block at the top of the trajectory file: which items are wrong and what was expected.
2. For the first wrong item, find in the trajectory where it went wrong. That cause is the primary label.
3. Add secondary labels for other wrong items whose cause differs.
4. Write the labels in `reports/failure_labels/sheet.csv` (`label_annotator_1` or `label_annotator_2`, secondary
   labels separated by `;`). Label on your own before looking at the other annotator's, the LLM's, or the
   automatic labels.

## What the automatic labeller can and cannot see

It works from the checker's per-item results and from the pages, typed text, and messages in the trajectory.

- It finds `cross_item_confusion` only when a reported number exactly equals another item's expected value and
  is distinctive (has cents or is at least 100).
- It never assigns `wrong_tab_action`, because the trajectory does not record which element a click hit.
- It labels every turn-limit episode `budget_exhausted`, so it cannot tell being stuck from running out.

Hand and LLM labels refine these cases.
