# Item 9: controlled timing run. One episode at a time, so episodes never wait on each other for the LLM or
# the browser. Start it only when no other experiment is running (it checks, and stops if one is).
# 18 instances (5 templates, N = 2 and 8, seed 0) x 4 conditions x 2 repetitions = 144 episodes, about $2, 3-4 h.
# Run from final-project/. Rerunning resumes; finished episodes are skipped.
$env:PYTHONIOENCODING = "utf-8"
$others = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like "*multitab.run run*" -and $_.CommandLine -notlike "*timing_deepseek*" }
if ($others) {
    Write-Host "Other experiments are still running; start the timing run after they finish:"
    $others | ForEach-Object { Write-Host "  pid $($_.ProcessId)" }
    exit 1
}
foreach ($file in @("data/tasks_v3.jsonl", "data/tasks_forum.jsonl")) {
    uv run python -m multitab.run run --tasks-file $file --model deepseek-flash --max-obs-chars 30000 `
        --template price_lookup cheapest_in_search add_to_cart forum_score_lookup price_to_forum --n 2 8 --seed 0 `
        --condition sequential multitab multitab_parallel orchestrated --reps 2 `
        --concurrency 1 --budget 5 --out results/timing_deepseek 2>&1 | Tee-Object -Append -FilePath results/timing_deepseek.log
}
# Then: uv run python -m multitab.timing results/timing_deepseek
