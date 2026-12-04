#!/usr/bin/env bash
# Pilot 2: harder templates, N=16, DeepSeek and Gemma 4 12B. Run from final-project/.
set -u
export PYTHONIOENCODING=utf-8
CONDS="sequential multitab multitab_parallel orchestrated"
TASKS=data/tasks_v2.jsonl

deepseek() {
  uv run python -m multitab.run run --tasks-file $TASKS --model deepseek-flash --condition $CONDS \
    --template cheapest_in_search cheapest_rated_to_cart add_with_options \
    --concurrency 6 --budget 5.0 --out results/pilot2
  uv run python -m multitab.run run --tasks-file $TASKS --model deepseek-flash --condition $CONDS \
    --template price_lookup add_to_cart --n 16 \
    --concurrency 6 --budget 5.0 --out results/pilot2
  echo "DEEPSEEK DONE"
}

gemma() {
  # Warm-up: the first Gemma call on Sail waited 853 s (cold start); later calls took ~4 s.
  uv run python - <<'EOF'
import asyncio
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(".env")
from sameweights.llm import BudgetLedger, make_llm
from sameweights.providers import PROVIDERS
llm = make_llm(PROVIDERS["sail"], BudgetLedger(Path("results/pilot2_gemma/ledger.jsonl"), {"sail": 5.0}))
reply = asyncio.run(llm.chat("gemma-12b", [{"role": "user", "content": "Reply with ok."}], max_tokens=50, tag="warmup"))
print(f"gemma warm-up done in {reply.latency_s:.0f} s")
EOF
  uv run python -m multitab.run run --tasks-file $TASKS --model gemma-12b --condition $CONDS \
    --template cheapest_in_search cheapest_rated_to_cart add_with_options --n 4 8 --similarity diverse \
    --concurrency 6 --budget 5.0 --out results/pilot2_gemma
  echo "GEMMA DONE"
}

deepseek > results/pilot2.log 2>&1 &
gemma > results/pilot2_gemma.log 2>&1 &
wait
echo "ALL DONE"
