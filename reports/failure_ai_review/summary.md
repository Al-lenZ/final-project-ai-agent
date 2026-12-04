# Separate AI review of the original 100 failures

Saved AI reviews with validated citations: 100/100. Reviewer: Current Codex assistant (exact model snapshot not exposed); recorded Sail review cost estimate $0.000000.

This is a second AI review, not human validation. Neither human annotation column was filled or modified. Prior per-case DeepSeek/automatic labels were not used to assign the review labels. Review uses locally generated structured evidence views plus targeted source inspection. Existing compact transcripts omit page observations and truncate some messages, and the structured views select excerpts. Causal labels with insufficient evidence are flagged for human review. Quotes and line ranges are machine-validated, not proof that the causal label is correct.

Confidence is subjective and uncalibrated. The sample is stratified by agent condition among failures; label shares are not overall episode failure rates. Evidence citation checks cannot substitute for two independent human annotators.

| Primary label | sequential | multitab | multitab_parallel | orchestrated |
|---|---:|---:|---:|---:|
| cross_item_confusion | 0 | 0 | 0 | 1 |
| item_dropped | 1 | 3 | 0 | 0 |
| duplicate_write | 0 | 1 | 1 | 2 |
| misread_value | 1 | 1 | 0 | 3 |
| constraint_violation | 0 | 4 | 2 | 1 |
| dependency_error | 0 | 0 | 1 | 0 |
| navigation_failure | 17 | 12 | 3 | 15 |
| budget_exhausted | 1 | 0 | 0 | 0 |
| other | 8 | 8 | 8 | 6 |

Subjective confidence: {'high': 61, 'medium': 29, 'low': 10}.
Flagged for human review: 39.

Possible task-spec issues flagged in 19 cases. The read-only [task-spec audit](task_spec_audit.json) identifies two frozen task instances: leading-digit stripping in the eight-step chain and whole-token versus substring keyword matching in the four-item cart task. Original tasks, checker answers and scores are unchanged. Only the chain appears in the follow-up 28-instance subset, so a 27-instance sensitivity analysis was declared before follow-up website outcomes. These cases need human adjudication.

## Agreement with previous non-human labels

| Comparison | Cases | Agreement | Cohen kappa |
|---|---:|---:|---:|
| Prior DeepSeek AI labels | 100 | 39.0% | 0.260 |
| Automatic heuristic labels | 100 | 7.0% | 0.032 |

Agreement is between AI/heuristic sources and does not establish annotation accuracy or human agreement.

Per-case labels and evidence: [reviews.csv](reviews.csv), [reviews.jsonl](reviews.jsonl), and [cases/](cases/). Source hashes, review guidance and human-sheet hash: [manifest.json](manifest.json).
