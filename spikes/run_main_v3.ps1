# Main grid v3 on DeepSeek: 117 task instances x 4 conditions x 3 repetitions, full observations.
# Run from final-project/. Rerunning resumes; finished episodes are skipped.
$env:PYTHONIOENCODING = "utf-8"
uv run python -m multitab.run run --tasks-file data/tasks_v3.jsonl --model deepseek-flash `
    --condition sequential multitab multitab_parallel orchestrated --reps 3 `
    --concurrency 12 --budget 40 --max-obs-chars 30000 --out results/main_v3_deepseek `
    2>&1 | Tee-Object -FilePath results/main_v3_deepseek.log
