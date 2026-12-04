#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=12:00:00
#SBATCH --requeue
#SBATCH --job-name=multitab-teacher-pilot
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
INCOMING=/home/yutengz/multitab-bootstrap-20261111
# Only the reviewed training-code update is unpacked; no frozen src or old evaluation files.
cd "$INCOMING"
sha256sum -c pilot-update.tgz.sha256
cd "$TRAIN_PROJECT"
.runtime/environments/train/bin/python - "$INCOMING/pilot-update.tgz" <<'PY'
import pathlib,sys,tarfile
root=pathlib.Path.cwd()
with tarfile.open(sys.argv[1]) as a:
    for member in a.getmembers():
        p=root/member.name
        assert member.isfile() and member.name.startswith('training/') and p.resolve().is_relative_to(root/'training')
    a.extractall(root,filter='data')
PY
mkdir -p .runtime/training .runtime/logs
exec 9>.runtime/training/collection.lock
flock -n 9 || { echo 'Another collection job holds the project lock'; exit 1; }
cp "$INCOMING/evaluation-release.json" .runtime/training/evaluation-release.json
PYTHON=.runtime/environments/train/bin/python
SERVER_PID=''
cleanup() {
  rc=$?
  trap - EXIT
  if test -n "$SERVER_PID"; then kill "$SERVER_PID" 2>/dev/null || true; wait "$SERVER_PID" 2>/dev/null || true; fi
  "$PYTHON" - <<'PY'
import hashlib,json,os,pathlib
lease=pathlib.Path('.runtime/training/credential-lease.json');env=pathlib.Path('.env')
if lease.exists() and env.exists():
    data=json.loads(lease.read_text())
    if data['job_id']==os.environ['SLURM_JOB_ID'] and hashlib.sha256(env.read_bytes()).hexdigest()==data['sha256']:
        env.unlink();lease.unlink();print('TEMPORARY_SAIL_CREDENTIAL_REMOVED')
PY
  if test -f ".runtime/sites/debug-work-$SLURM_JOB_ID.txt"; then
    WORK=$(cat ".runtime/sites/debug-work-$SLURM_JOB_ID.txt")
    case "$WORK" in /scratch/yutengz-multitab-debug-"$SLURM_JOB_ID".*) rm -rf -- "$WORK" ;; esac
  fi
  echo "COLLECTION_JOB_EXIT=$rc"
  exit "$rc"
}
trap cleanup EXIT
# Match the agent API used by the frozen source; keep this independent env pinned.
if ! "$PYTHON" -c 'import importlib.metadata; assert importlib.metadata.version("playwright") == "1.64.1"'; then
  uv pip install --python "$PYTHON" 'playwright==1.64.1'
fi
"$PYTHON" -m playwright install chromium
"$PYTHON" -m training.babel.browser_contract
"$PYTHON" -m pytest -q training/tests --basetemp=".runtime/pytest-collect-$SLURM_JOB_ID-${SLURM_RESTART_COUNT:-0}"
echo WAITING_FOR_SECURE_CREDENTIAL_HANDOFF
for attempt in $(seq 1 180); do
  if test -f .env; then break; fi
  sleep 5
done
test -f .env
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
# A new runtime copy gets a new immutable validation report.
VALIDATION="results/training_v1/site-validation-$SLURM_JOB_ID-${SLURM_RESTART_COUNT:-0}.json"
"$PYTHON" -m training.babel.site_probe --out "$VALIDATION"
"$PYTHON" -m training.collect collect --tasks results/training_v1/tasks/tasks.jsonl \
  --splits results/training_v1/tasks/splits.json --max-tasks 60 --target-qualified 60 \
  --conditions sequential multitab_parallel --model deepseek-flash --budget 5 \
  --site-validation "$VALIDATION" --out results/training_v1/pilot
if ! test -f results/training_v1/sft_export/manifest.json; then
  if test -e results/training_v1/sft_export; then
    mv results/training_v1/sft_export "results/training_v1/sft_export.partial-$SLURM_JOB_ID-${SLURM_RESTART_COUNT:-0}"
  fi
  "$PYTHON" -m training.collect export --raw results/training_v1/pilot \
    --splits results/training_v1/tasks/splits.json --out results/training_v1/sft_export
fi
"$PYTHON" -m training.babel.profile_sft
touch .runtime/training/collection-and-export-complete
echo QUALIFIED_PILOT_DATA_READY_FOR_EIGHT_GPU_TRIAL

# Submit the next stage from Babel so it does not depend on a laptop process.
# The same lock/receipt is used by the local coordinator, preventing duplicates.
flock "$INCOMING/submit-lora.lock" bash -c '
  set -e
  receipt=/home/yutengz/multitab-bootstrap-20261111/lora-pilot-job-id
  if ! test -s "$receipt"; then
    sbatch --parsable --output=/home/yutengz/multitab-bootstrap-20261111/lora-%j.log \
      /home/yutengz/multitab-bootstrap-20261111/lora_smoke.sbatch > "$receipt"
  fi
  echo "EIGHT_GPU_TRIAL_SUBMITTED=$(cat "$receipt")"
'
