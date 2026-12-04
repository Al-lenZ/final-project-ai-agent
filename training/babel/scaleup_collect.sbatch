#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=brisket
#SBATCH --qos=brisket_qos
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=2-00:00:00
#SBATCH --no-requeue
#SBATCH --job-name=multitab-scaleup-v2
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
BOOT=/home/yutengz/multitab-bootstrap-20261111
cd "$BOOT"
sha256sum -c scaleup-update.tgz.sha256
cd "$TRAIN_PROJECT"
PYTHON=.runtime/environments/train/bin/python
"$PYTHON" - "$BOOT/scaleup-update.tgz" <<'PY'
import pathlib,sys,tarfile
root=pathlib.Path.cwd()
with tarfile.open(sys.argv[1]) as a:
 for m in a.getmembers():
  assert m.isfile() and m.name.startswith('training/') and (root/m.name).resolve().is_relative_to(root/'training')
 a.extractall(root,filter='data')
PY
mkdir -p results/training_v1/scaleup_v2 .runtime/logs
exec 9>.runtime/training/collection.lock
flock -n 9 || { echo 'Another collection owns the site';exit 1; }
SERVER_PID=''
cleanup() {
 rc=$?;trap - EXIT
 if test -n "$SERVER_PID";then kill "$SERVER_PID" 2>/dev/null || true;wait "$SERVER_PID" 2>/dev/null || true;fi
 "$PYTHON" - <<'PY'
import hashlib,json,os,pathlib
lease=pathlib.Path('.runtime/training/credential-lease.json');env=pathlib.Path('.env')
if lease.exists() and env.exists():
 d=json.loads(lease.read_text())
 if d['job_id']==os.environ['SLURM_JOB_ID'] and hashlib.sha256(env.read_bytes()).hexdigest()==d['sha256']:
  env.unlink();lease.unlink();print('TEMPORARY_SAIL_CREDENTIAL_REMOVED')
PY
 if test -f ".runtime/sites/debug-work-$SLURM_JOB_ID.txt";then
  WORK=$(cat ".runtime/sites/debug-work-$SLURM_JOB_ID.txt")
  case "$WORK" in /scratch/yutengz-multitab-debug-"$SLURM_JOB_ID".*) rm -rf -- "$WORK";; esac
 fi
 echo "SCALEUP_JOB_EXIT=$rc";exit "$rc"
}
trap cleanup EXIT
"$PYTHON" -m pytest -q training/tests
"$PYTHON" -m training.babel.browser_contract
"$PYTHON" - <<'PY'
import json,pathlib,shutil
p=pathlib.Path('results/training_v1/scaleup_v2/budget.json')
d={'authorized_on':'2026-11-14','total_sail_cap_usd':300,'previous_work_reserved_usd':200,'collection_cap_usd':60,'baseline_cap_usd':20,'contingency_usd':20,'fireworks_total_cap_usd':200,'b200_forbidden':True}
if p.exists():assert json.loads(p.read_text())==d
else:p.write_text(json.dumps(d,indent=2))
u=shutil.disk_usage('.');print(json.dumps({'stage':'storage_preflight','user_data_free_gib':u.free/2**30}),flush=True)
assert u.free>30*2**30,'Need 30 GiB remaining user_data storage headroom'
PY
bash "$BOOT/debug_prepare.sh" > ".runtime/logs/scaleup-prepare-$SLURM_JOB_ID.log" 2>&1
bash "$BOOT/run_shop_debug.sh" &
SERVER_PID=$!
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
apptainer exec --writable --containall --cleanenv --no-home --no-mount bind-paths,cwd,hostfs \
 --env PYTHONPATH=/usr/local "$WORK/rootfs" python3 -c \
 'from environment_control.ops.sites.shopping import ShoppingOps; r=ShoppingOps._init(base_url="http://localhost:7770/"); assert r.success; print("SITE_BASE_URL_INITIALIZED")'
"$PYTHON" -m training.scaleup.tasks --catalog
VALIDATION="results/training_v1/scaleup_v2/site-validation-$SLURM_JOB_ID.json"
"$PYTHON" -m training.babel.site_probe --out "$VALIDATION" --tasks results/training_v1/scaleup_v2/tasks/tasks.jsonl --fanouts 1 2 4 8
# Credentials are not needed for crawling or live validation.
echo WAITING_FOR_SECURE_CREDENTIAL_HANDOFF
for attempt in $(seq 1 720);do if test -f .env;then break;fi;sleep 5;done
test -f .env
for phase in teacher baseline;do
 if test -f "results/training_v1/scaleup_v2/$phase/complete.json";then continue;fi
 PASSED=0
 for attempt in 1 2 3;do
  if "$PYTHON" -m training.scaleup.collect --validation "$VALIDATION" --phase "$phase" --concurrency 2;then PASSED=1;break;fi
  echo "RETRYING_INFRASTRUCTURE_ONCE_PRESERVING_TERMINAL_CASES attempt=$attempt phase=$phase"
  sleep 30
 done
 test "$PASSED" = 1
 if test "$phase" = teacher && ! test -f results/training_v1/scaleup_v2/fireworks/manifest.json;then
  "$PYTHON" -m training.scaleup.export_fireworks results/training_v1/scaleup_v2/sft_export/train.jsonl results/training_v1/scaleup_v2/fireworks
 fi
done
echo SCALEUP_COLLECTION_EXPORT_AND_BASELINE_COMPLETE
