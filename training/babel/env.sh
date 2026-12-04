#!/usr/bin/env bash
# Source only inside this project's Slurm allocation.
set -euo pipefail
export TRAIN_PROJECT=/data/user_data/yutengz/multitab-distill-rl-20261111
test -n "${SLURM_JOB_ID:-}" || { echo 'A Slurm allocation is required'; exit 2; }
cd "$TRAIN_PROJECT"
export UV_CACHE_DIR="$TRAIN_PROJECT/.runtime/cache/uv"
export UV_PYTHON_INSTALL_DIR="$TRAIN_PROJECT/.runtime/python"
export XDG_CACHE_HOME="$TRAIN_PROJECT/.runtime/cache"
export HF_HOME="$TRAIN_PROJECT/.runtime/cache/huggingface"
export PIP_CACHE_DIR="$TRAIN_PROJECT/.runtime/cache/pip"
export TMPDIR="$TRAIN_PROJECT/.runtime/tmp/$SLURM_JOB_ID"
export PLAYWRIGHT_BROWSERS_PATH="$TRAIN_PROJECT/.runtime/playwright"
export PYTHONPYCACHEPREFIX="$TRAIN_PROJECT/.runtime/cache/pycache"
export PYTHONPATH="$TRAIN_PROJECT/src:$TRAIN_PROJECT"
export PYTHONUNBUFFERED=1
export TOKENIZERS_PARALLELISM=false
export WANDB_DISABLED=true
export OMP_NUM_THREADS=4
export PATH="$TRAIN_PROJECT/.runtime/bin:$PATH"
umask 077
mkdir -p "$TMPDIR" "$UV_CACHE_DIR" "$HF_HOME" "$PLAYWRIGHT_BROWSERS_PATH"
