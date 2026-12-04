# Forum + cross-site main grid, then subtask-ledger runs, all on DeepSeek. Run from final-project/.
# Rerunning resumes; finished episodes are skipped.
$env:PYTHONIOENCODING = "utf-8"
$common = @("--model", "deepseek-flash", "--max-obs-chars", "30000")

# 1. Forum and cross-site templates: 4 conditions x 3 repetitions.
uv run python -m multitab.run run --tasks-file data/tasks_forum.jsonl @common `
    --condition sequential multitab multitab_parallel orchestrated --reps 3 `
    --concurrency 8 --budget 15 --out results/main_forum_deepseek 2>&1 | Tee-Object -FilePath results/main_forum_deepseek.log

# 2. Ledger, full mechanisms, at N = 4 and 8: 3 repetitions (compare with multitab / orchestrated in the main grids).
foreach ($file in @("data/tasks_v3.jsonl", "data/tasks_forum.jsonl")) {
    uv run python -m multitab.run run --tasks-file $file @common --n 4 8 `
        --condition multitab_ledger orchestrated_ledger --reps 3 `
        --concurrency 8 --budget 25 --out results/ledger_deepseek 2>&1 | Tee-Object -Append -FilePath results/ledger_deepseek.log
}

# 3. Ablations: remove one mechanism at a time, 1 repetition.
foreach ($file in @("data/tasks_v3.jsonl", "data/tasks_forum.jsonl")) {
    uv run python -m multitab.run run --tasks-file $file @common --n 4 8 `
        --condition multitab_ledger_nobind multitab_ledger_nogate multitab_ledger_noguard orchestrated_ledger_nogate orchestrated_ledger_noguard `
        --concurrency 8 --budget 35 --out results/ledger_deepseek 2>&1 | Tee-Object -Append -FilePath results/ledger_deepseek.log
}
