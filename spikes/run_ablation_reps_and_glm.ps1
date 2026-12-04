# Two more repetitions of the binding and write-guard ablations (DeepSeek), then GLM keyword search with full
# observations. Run from final-project/. Rerunning resumes; finished episodes are skipped.
# The two parts use different models and can run at the same time: -Part ablation, -Part glm, or both (default).
param([ValidateSet("ablation", "glm", "both")] [string]$Part = "both")
$env:PYTHONIOENCODING = "utf-8"

# 1. Ablations: --reps 3 adds r1 and r2 next to the existing r0.
if ($Part -ne "glm") { foreach ($file in @("data/tasks_v3.jsonl", "data/tasks_forum.jsonl")) {
    uv run python -m multitab.run run --tasks-file $file --model deepseek-flash --max-obs-chars 30000 --n 4 8 `
        --condition multitab_ledger_nobind multitab_ledger_noguard orchestrated_ledger_noguard --reps 3 `
        --concurrency 8 --budget 45 --out results/ledger_deepseek 2>&1 | Tee-Object -Append -FilePath results/ledger_deepseek.log
} }

# 2. GLM keyword search, same 40 episodes as results/pilot3_search_glm but with 30000-character observations.
if ($Part -ne "ablation") { uv run python -m multitab.run run --tasks-file data/tasks_v2.jsonl --model glm-flash --max-obs-chars 30000 `
    --condition sequential multitab multitab_parallel orchestrated --template cheapest_in_search `
    --concurrency 6 --budget 12 --out results/search_glm_fullobs 2>&1 | Tee-Object -FilePath results/search_glm_fullobs.log }
