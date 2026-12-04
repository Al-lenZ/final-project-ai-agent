#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:L40S:2
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=01:00:00
#SBATCH --exclude=babel-v9-28
#SBATCH --job-name=multitab-two-gpu-debug
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
INCOMING=/home/yutengz/multitab-bootstrap-20261111
(cd "$INCOMING" && sha256sum -c two-gpu-update.sha256)
cp "$INCOMING/gpu_preflight_two.py" training/babel/gpu_preflight.py
cp "$INCOMING/nccl_profiles_two.py" training/babel/nccl_profiles.py
cp "$INCOMING/lora_smoke_two.py" training/lora_smoke.py
ENV_BIN="$TRAIN_PROJECT/.runtime/environments/train/bin"
echo "TWO_GPU_ALLOCATION=$SLURM_JOB_ID NODE=$(hostname)"
# Normal Slurm allocation; interactive inspection uses srun --jobid --overlap.
"$ENV_BIN/python" -m training.babel.gpu_preflight --world-size 2 --gpu-kind L40S
"$ENV_BIN/python" -m training.babel.nccl_profiles --world-size 2 --gpu-kind L40S --compare-all
source ".runtime/training/nccl-env-$SLURM_JOB_ID-${SLURM_RESTART_COUNT:-0}.sh"
OUT="results/training_v1/checkpoints/two-gpu-debug-$SLURM_JOB_ID"
"$ENV_BIN/torchrun" --standalone --nnodes=1 --nproc_per_node=2 -m training.lora_smoke \
  --data results/training_v1/sft_export/train.jsonl --model .runtime/models/Qwen3-4B-Instruct-2507 \
  --out "$OUT" --steps 2 --max-length 16384 --expected-world-size 2 --gpu-kind L40S \
  --save-steps 2 --result-name first-result.json
for name in trainer_state.json optimizer.pt scheduler.pt adapter_model.safetensors rng_state_0.pth rng_state_1.pth; do
  test -f "$OUT/checkpoint-2/$name"
done
"$ENV_BIN/torchrun" --standalone --nnodes=1 --nproc_per_node=2 -m training.lora_smoke \
  --data results/training_v1/sft_export/train.jsonl --model .runtime/models/Qwen3-4B-Instruct-2507 \
  --out "$OUT" --steps 4 --max-length 16384 --expected-world-size 2 --gpu-kind L40S \
  --save-steps 2 --resume "$OUT/checkpoint-2" --result-name resume-result.json
"$ENV_BIN/python" - "$OUT" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);first=json.loads((p/'first-result.json').read_text());resume=json.loads((p/'resume-result.json').read_text())
assert first['world_size']==resume['world_size']==2
assert first['start_step']==0 and first['steps']==resume['start_step']==2 and resume['steps']==4
summary={'stage':'two_gpu_training_and_resume_passed','first_loss':first['loss'],'resume_loss':resume['loss'],
         'world_size':2,'node_devices':[r['device'] for r in resume['ranks']],
         'nccl_profile':resume['nccl_profile'],'scope':'Two-GPU debug only; eight-GPU validation still required'}
(p/'verified-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
PY
# Release the existing eight-card job only after the complete debug succeeds.
scontrol release 11138609
echo TWO_GPU_DEBUG_COMPLETE_EIGHT_GPU_JOB_RELEASED
