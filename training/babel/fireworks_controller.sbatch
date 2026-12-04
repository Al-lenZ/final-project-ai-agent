#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=2-00:00:00
#SBATCH --no-requeue
#SBATCH --job-name=gemma-fw-controller
#SBATCH --output=/data/user_data/yutengz/multitab-distill-rl-20261111/.runtime/fireworks-controller/slurm-%j.log
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export WANDB_MODE=disabled
export HF_HUB_DISABLE_TELEMETRY=1
export UV_LINK_MODE=copy
unset PYTHONPATH
CONTROL="$TRAIN_PROJECT/.runtime/fireworks-controller"
CONTROLLER_ENV="$TRAIN_PROJECT/.runtime/environments/fireworks-controller"
mkdir -p "$CONTROL"
exec 8>"$CONTROL/job.lock"
flock -n 8 || { echo 'Another Fireworks controller owns this project'; exit 1; }
if ! test -f "$CONTROL/environment-ready.json"; then
  uv venv --python "$TRAIN_PROJECT/.runtime/environments/train/bin/python" "$CONTROLLER_ENV"
  uv pip install --python "$CONTROLLER_ENV/bin/python" --torch-backend cpu \
    'fireworks-ai==1.2.33' 'torch==2.15.0' -e "$CONTROL/cookbook/training"
  cd "$CONTROL/cookbook"
  "$CONTROLLER_ENV/bin/python" - <<'PY'
import importlib.metadata,json,pathlib,torch
assert torch.version.cuda is None, 'Controller needs CPU torch only'
from training.recipes.sft_loop import Config
p=pathlib.Path('../environment-ready.json')
p.write_text(json.dumps({'torch':torch.__version__, 'fireworks-ai':importlib.metadata.version('fireworks-ai'), 'cookbook':importlib.metadata.version('fireworks-training-cookbook'), 'cuda':False},indent=2)+'\n')
print(p.read_text())
PY
fi
cd "$CONTROL/cookbook"
exec "$CONTROLLER_ENV/bin/python" "$TRAIN_PROJECT/training/fireworks/babel_controller.py" "$@"
