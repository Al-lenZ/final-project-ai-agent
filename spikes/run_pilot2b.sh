#!/usr/bin/env bash
# Pilot 2b: same tasks and conditions as the DeepSeek pilot 2, for GLM 5.3 Flash and Kimi K3.
set -u
export PYTHONIOENCODING=utf-8
CONDS="sequential multitab multitab_parallel orchestrated"
TASKS=data/tasks_v2.jsonl

run_model() {  # model, budget, out
  uv run python -m multitab.run run --tasks-file $TASKS --model "$1" --condition $CONDS \
    --template cheapest_in_search cheapest_rated_to_cart add_with_options \
    --concurrency 6 --budget "$2" --out "$3"
  uv run python -m multitab.run run --tasks-file $TASKS --model "$1" --condition $CONDS \
    --template price_lookup add_to_cart --n 16 \
    --concurrency 6 --budget "$2" --out "$3"
  echo "$1 DONE"
}

run_model glm-flash 5.0 results/pilot2_glm > results/pilot2_glm.log 2>&1 &
run_model kimi 40.0 results/pilot2_kimi > results/pilot2_kimi.log 2>&1 &
wait
echo "ALL DONE"
