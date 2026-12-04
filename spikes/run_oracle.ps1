# Item 10: orchestrator with the correct subtask split given (orchestrated_oracle), DeepSeek, N = 4 and 8,
# 3 repetitions; compare with `orchestrated` in the main grids (multitab.oracle). search_chain is left out:
# its later steps depend on earlier answers, so its split cannot be given up front.
# Run from final-project/. Rerunning resumes; finished episodes are skipped.
$env:PYTHONIOENCODING = "utf-8"
foreach ($file in @("data/tasks_v3.jsonl", "data/tasks_forum.jsonl")) {
    uv run python -m multitab.run run --tasks-file $file --model deepseek-flash --max-obs-chars 30000 --n 4 8 `
        --exclude-template search_chain --condition orchestrated_oracle --reps 3 `
        --concurrency 8 --budget 8 --out results/oracle_deepseek 2>&1 | Tee-Object -Append -FilePath results/oracle_deepseek.log
}
