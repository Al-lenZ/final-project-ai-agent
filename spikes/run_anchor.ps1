# Anchor: official WebArena-Verified shopping tasks (126 retrieve + navigate), DeepSeek, sequential and
# multitab_parallel, 1 repetition = 252 episodes, about $2-3. Scored by the official evaluator afterwards.
# Start it after the timing run (it would load Sail while timing is measured).
# Run from final-project/. Rerunning resumes; finished episodes are skipped.
$env:PYTHONIOENCODING = "utf-8"
uv run python -m multitab.webarena run --condition sequential multitab_parallel --reps 1 `
    --concurrency 6 --budget 6 --out results/anchor_wav_deepseek 2>&1 | Tee-Object -Append -FilePath results/anchor_wav_deepseek.log
uv run --with webarena-verified==1.2.3 python -m multitab.webarena evaluate results/anchor_wav_deepseek
uv run python -m multitab.webarena summary results/anchor_wav_deepseek
