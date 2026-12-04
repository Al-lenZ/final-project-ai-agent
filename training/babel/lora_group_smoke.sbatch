#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --nodes=1
#SBATCH --gres=gpu:A6000:8
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=02:00:00
#SBATCH --requeue
#SBATCH --exclude=babel-v9-28
#SBATCH --open-mode=append
#SBATCH --job-name=multitab-lora-a6000
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
# Authorized cx/brisket A6000 mechanics trial; does not validate L40S-specific transport.
# Small reviewed code updates only; datasets/checkpoints remain in user_data.
INCOMING=/home/yutengz/multitab-bootstrap-20261111
(cd "$INCOMING" && sha256sum -c gpu-update.sha256 && sha256sum -c group-update.sha256)
cp "$INCOMING/lora_group_smoke.sbatch" training/babel/lora_group_smoke.sbatch
cp "$INCOMING/gpu_preflight.py" training/babel/gpu_preflight.py
cp "$INCOMING/nccl_profiles.py" training/babel/nccl_profiles.py
cp "$INCOMING/lora_smoke.py" training/lora_smoke.py
test -f results/training_v1/sft_export/manifest.json
test -f results/training_v1/site_validation.json
ENV_BIN="$TRAIN_PROJECT/.runtime/environments/train/bin"
"$ENV_BIN/python" -m training.babel.gpu_preflight --world-size 8 --gpu-kind A6000
"$ENV_BIN/python" -m training.babel.nccl_profiles --world-size 8 --gpu-kind A6000
source ".runtime/training/nccl-env-$SLURM_JOB_ID-${SLURM_RESTART_COUNT:-0}.sh"
OUT=results/training_v1/checkpoints/lora-pilot-a6000
MAX_LENGTH=$(cat .runtime/training/lora-max-length)
case "$MAX_LENGTH" in 8192|16384) ;; *) echo 'Invalid audited context length'; exit 1 ;; esac
# The 10 -> 20 update split explicitly tests full optimizer/sampler/RNG resume.
for TARGET in 10 20; do
  RESULT=first-result.json
  if test "$TARGET" = 20; then RESULT=resume-result.json; fi
  if test -f "$OUT/$RESULT"; then continue; fi
  RESUME_PATH=$("$ENV_BIN/python" -m training.babel.resume_stage "$OUT" "$TARGET")
  RESUME_ARGS=()
  if test -n "$RESUME_PATH"; then RESUME_ARGS=(--resume "$RESUME_PATH"); fi
  "$ENV_BIN/torchrun" --standalone --nnodes=1 --nproc_per_node=8 -m training.lora_smoke \
    --data results/training_v1/sft_export/train.jsonl \
    --model .runtime/models/Qwen3-4B-Instruct-2507 --out "$OUT" --steps "$TARGET" \
    --expected-world-size 8 --gpu-kind A6000 --max-length "$MAX_LENGTH" "${RESUME_ARGS[@]}"
done
