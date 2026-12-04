#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:15:00
#SBATCH --no-requeue
#SBATCH --job-name=gemma-eval-evidence
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
.runtime/environments/train/bin/python -m training.evaluation.finalize
