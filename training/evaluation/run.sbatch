#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH --no-requeue
#SBATCH --job-name=gemma-paired-eval
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
BOOT=/home/yutengz/multitab-bootstrap-20261111
PYTHON=.runtime/environments/train/bin/python
OUT=results/training_v1/scaleup_v2/paired_eval_v1
mkdir -p "$OUT" .runtime/logs
SERVER_PID=''
cleanup() {
 rc=$?;trap - EXIT
 if test -n "$SERVER_PID";then kill "$SERVER_PID" 2>/dev/null || true;wait "$SERVER_PID" 2>/dev/null || true;fi
 if test -f ".runtime/sites/debug-work-$SLURM_JOB_ID.txt";then
  WORK=$(cat ".runtime/sites/debug-work-$SLURM_JOB_ID.txt")
  case "$WORK" in /scratch/yutengz-multitab-debug-"$SLURM_JOB_ID".*) rm -rf -- "$WORK";; esac
 fi
 "$PYTHON" - <<'PYLEASE'
import hashlib,json,os
from pathlib import Path
lease=Path('.runtime/training/evaluation-credential-lease.json');env=Path('.env')
if lease.exists() and env.exists():
 d=json.loads(lease.read_text())
 if d['job_id']==os.environ['SLURM_JOB_ID'] and hashlib.sha256(env.read_bytes()).hexdigest()==d['sha256']:
  env.unlink();lease.unlink();print('EVALUATION_SAIL_CREDENTIAL_REMOVED')
PYLEASE
 echo "EVALUATION_JOB_EXIT=$rc";exit "$rc"
}
trap cleanup EXIT
# No shared source overwrite, no Sail credential handling, no collector locks.
sed '/^cp /d' "$BOOT/debug_prepare.sh" > "$TMPDIR/prepare.sh"
sed '/^cp /d' "$BOOT/run_shop_debug.sh" > "$TMPDIR/site.sh"
bash "$TMPDIR/prepare.sh" > "$OUT/site-prepare.log" 2>&1
bash "$TMPDIR/site.sh" & SERVER_PID=$!
WORK=$(cat ".runtime/sites/debug-work-$SLURM_JOB_ID.txt")
export APPTAINER_CONFIGDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-config"
export APPTAINER_CACHEDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-cache"
export APPTAINER_TMPDIR="$TMPDIR/apptainer"
mkdir -p "$APPTAINER_TMPDIR"
READY=0
for attempt in $(seq 1 60);do
 if curl -fsS --max-time 5 http://127.0.0.1:9200/_cluster/health > /dev/null;then READY=1;break;fi
 kill -0 "$SERVER_PID";sleep 5
done
test "$READY" = 1
apptainer exec --writable --containall --cleanenv --no-home --no-mount bind-paths,cwd,hostfs --env PYTHONPATH=/usr/local "$WORK/rootfs" python3 -c 'from environment_control.ops.sites.shopping import ShoppingOps; r=ShoppingOps._init(base_url="http://localhost:7770/"); assert r.success; print("SITE_BASE_URL_INITIALIZED")'
if ! test -f "$OUT/plan.json";then "$PYTHON" -m training.evaluation.paired prepare;fi
"$PYTHON" -m training.babel.site_probe --out "$OUT/site-validation-$SLURM_JOB_ID.json" --tasks results/training_v1/scaleup_v2/tasks/tasks.jsonl --fanouts 1 2 4 8
printf 'SITE_READY\n'
for attempt in $(seq 1 360);do if test -f "$OUT/launch-approved.json";then break;fi;sleep 5;done
test -f "$OUT/launch-approved.json"
"$PYTHON" -m training.evaluation.controller
