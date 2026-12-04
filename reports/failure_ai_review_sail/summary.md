# Additional Sail AI review

Saved AI reviews with validated citations: 100/100. Model: GLM-5.3, Balanced; recorded Sail token-cost estimate $6.343794.

These are AI judgments, not human validation. The original human sheet, previous DeepSeek labels and completed local Codex review remain separate. No prior case labels or local task-spec audit were sent in prompts. Compact source limitations and uncalibrated confidence remain.

Primary counts: {'navigation_failure': 40, 'budget_exhausted': 7, 'cross_item_confusion': 2, 'misread_value': 31, 'item_dropped': 2, 'duplicate_write': 6, 'other': 4, 'dependency_error': 3, 'constraint_violation': 5}.
Confidence: {'medium': 78, 'high': 16, 'low': 6}.
Flagged for human review: 39.

| Primary label | sequential | multitab | multitab_parallel | orchestrated |
|---|---:|---:|---:|---:|
| cross_item_confusion | 0 | 0 | 0 | 2 |
| item_dropped | 1 | 1 | 0 | 0 |
| duplicate_write | 0 | 1 | 1 | 4 |
| misread_value | 7 | 9 | 7 | 8 |
| constraint_violation | 0 | 3 | 1 | 1 |
| dependency_error | 0 | 0 | 1 | 2 |
| navigation_failure | 19 | 13 | 2 | 6 |
| budget_exhausted | 1 | 1 | 1 | 4 |
| other | 0 | 1 | 2 | 1 |

| Non-human comparison | Cases | Agreement | Cohen kappa |
|---|---:|---:|---:|
| Original DeepSeek AI | 100 | 67.0% | 0.576 |
| Automatic heuristic | 100 | 29.0% | 0.161 |
| Separate local Codex AI | 100 | 48.0% | 0.330 |

Agreement is not accuracy or human agreement. The sample is stratified among failures, so label shares are not overall episode error rates. The local Codex review also used targeted generator references and selected excerpts, so reviewer disagreement is not a controlled model-quality benchmark. See [reviews.csv](reviews.csv), [case evidence](cases/), and [protocol/source hashes](manifest.json).

11 cases exhausted the original 16,384-token reply allowance before producing final JSON. Their subsequent attempts allow 65,536 tokens, with the same model, prompt, inputs, strict evidence checks and persistent $8 phase cap. Previously validated cases are unchanged. These mixed reply caps are disclosed in [per-case recovery records](length_recovery/); this is not a controlled annotation-model benchmark.
