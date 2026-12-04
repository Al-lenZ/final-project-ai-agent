#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=00:40:00
#SBATCH --signal=B:TERM@180
#SBATCH --no-requeue
#SBATCH --job-name=gemma-throughput
#SBATCH --output=/data/user_data/yutengz/multitab-distill-rl-20261111/.runtime/fireworks-controller/throughput-%j.log
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
unset PYTHONPATH
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 WANDB_MODE=disabled HF_HUB_DISABLE_TELEMETRY=1
cd "$TRAIN_PROJECT/.runtime/fireworks-controller/cookbook"
exec "$TRAIN_PROJECT/.runtime/environments/fireworks-controller/bin/python" \
 "$TRAIN_PROJECT/training/fireworks/throughput_benchmark.py" \
 --run "$TRAIN_PROJECT/.runtime/fireworks-controller/throughput-v1" \
 --job-id mt-gemma-smoke-throughput-20261115-v1 \
 --source "$TRAIN_PROJECT/.runtime/fireworks-controller/throughput-input.jsonl"
