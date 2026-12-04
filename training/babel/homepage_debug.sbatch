#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=00:45:00
#SBATCH --job-name=multitab-homepage-debug
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
INCOMING=/home/yutengz/multitab-bootstrap-20261111
PYTHON=.runtime/environments/train/bin/python
cp "$INCOMING/homepage_probe.py" training/babel/homepage_probe.py
SERVER_PID=''
cleanup() {
  if test -n "$SERVER_PID"; then kill "$SERVER_PID" 2>/dev/null || true; wait "$SERVER_PID" 2>/dev/null || true; fi
  if test -f ".runtime/sites/debug-work-$SLURM_JOB_ID.txt"; then
    WORK=$(cat ".runtime/sites/debug-work-$SLURM_JOB_ID.txt")
    case "$WORK" in /scratch/yutengz-multitab-debug-"$SLURM_JOB_ID".*) rm -rf -- "$WORK" ;; esac
  fi
}
trap cleanup EXIT
bash "$INCOMING/debug_prepare.sh" > ".runtime/logs/collect-prepare-$SLURM_JOB_ID.log" 2>&1
bash "$INCOMING/run_shop_debug.sh" &
SERVER_PID=$!
WORK=$(cat ".runtime/sites/debug-work-$SLURM_JOB_ID.txt")
export APPTAINER_CONFIGDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-config"
export APPTAINER_CACHEDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-cache"
export APPTAINER_TMPDIR="$TMPDIR/apptainer"
mkdir -p "$APPTAINER_TMPDIR"
READY=0
for attempt in $(seq 1 60); do
  if curl -fsS --max-time 5 http://127.0.0.1:9200/_cluster/health > /dev/null; then READY=1; break; fi
  kill -0 "$SERVER_PID"
  sleep 5
done
test "$READY" = 1
apptainer exec --writable --containall --cleanenv --no-home --no-mount bind-paths,cwd,hostfs \
  --env PYTHONPATH=/usr/local "$WORK/rootfs" python3 -c \
  'from environment_control.ops.sites.shopping import ShoppingOps; r=ShoppingOps._init(base_url="http://localhost:7770/"); assert r.success; print("SITE_BASE_URL_INITIALIZED")'

"$PYTHON" -m training.babel.homepage_probe
"$PYTHON" - <<'REPORT'
import pathlib,json
r=pathlib.Path('results/training_v1')
ledger=r/'sail-ledger.jsonl'
print(json.dumps({'recorded_api_calls':len(ledger.read_text().splitlines()) if ledger.exists() else 0,'outcomes':len(list(r.glob('pilot/episodes/*/outcome.json'))),'credential_absent':not pathlib.Path('.env').exists()}))
REPORT
echo DIAGNOSTICS_READY
sleep 900
