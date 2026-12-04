#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=03:00:00
#SBATCH --job-name=multitab-site-validate
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
test -f .runtime/bootstrap/cpu-environment-ready
test -f results/training_v1/browser-smoke.json
test ! -f results/training_v1/site_validation.json
LOG="$TRAIN_PROJECT/.runtime/logs/site-$SLURM_JOB_ID"
mkdir -p "$LOG" .runtime/sites/podman
# Do not let separate Slurm allocations share this project's database concurrently.
exec 9>.runtime/sites/validation.lock
flock -n 9 || { echo 'Another site validation holds the project lock'; exit 1; }
export XDG_CONFIG_HOME="$TRAIN_PROJECT/.runtime/sites/config"
export XDG_DATA_HOME="$TRAIN_PROJECT/.runtime/sites/data"
export XDG_RUNTIME_DIR="$TRAIN_PROJECT/.runtime/sites/podman/runtime"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
PODMAN=(podman --root "$TRAIN_PROJECT/.runtime/sites/podman/storage"
  --runroot "$TRAIN_PROJECT/.runtime/sites/podman/run" --storage-driver=vfs)
NAME="multitab-pilot-shop-$SLURM_JOB_ID"
cleanup() {
  rc=$?
  trap - EXIT
  if "${PODMAN[@]}" container exists "$NAME"; then
    "${PODMAN[@]}" logs "$NAME" > "$LOG/container.log" 2>&1 || true
    "${PODMAN[@]}" rm -f "$NAME" > "$LOG/cleanup.log" 2>&1 || true
  fi
  echo "SITE_VALIDATION_JOB_EXIT=$rc"
  exit "$rc"
}
trap cleanup EXIT
"${PODMAN[@]}" info --format json > "$LOG/podman-info.json"
.runtime/environments/train/bin/python - "$LOG/podman-info.json" <<'PY'
import json,os,pathlib,socket,sys
info=json.loads(pathlib.Path(sys.argv[1]).read_text())
host=info.get('host',{})
mapping=host.get('idMappings',{})
print('ROOTLESS_ID_MAPPINGS='+json.dumps(mapping),flush=True)
uidmap=mapping.get('uidmap',[])
gidmap=mapping.get('gidmap',[])
if sum(x.get('size',0) for x in uidmap)<1001 or sum(x.get('size',0) for x in gidmap)<1001:
    pathlib.Path('results/training_v1/site_runtime_blocker.json').write_text(json.dumps({
        'stage':'blocked_before_image_download','reason':'Insufficient rootless UID/GID mappings for website service users',
        'mappings':mapping,'job_id':os.environ['SLURM_JOB_ID']},indent=2))
    raise SystemExit('Website image needs multiple service users; do not ignore ownership failures')
stat=os.statvfs('.')
assert stat.f_bavail*stat.f_frsize>80*2**30,'Require 80 GiB free before pulling the website'
for port in (7770,7771):
    with socket.socket() as s:
        s.bind(('127.0.0.1',port))
print('ROOTLESS_MAPPING_STORAGE_PORT_PREFLIGHT_PASSED',flush=True)
PY
IMAGE=docker.io/am1n3e/webarena-verified-shopping@sha256:3e8cb9b945ea9b1c94ab26dba53e8d12dd0406abbf4bf686fd3bb2b6a5908feb
echo PULLING_PINNED_ISOLATED_SHOP
"${PODMAN[@]}" pull "$IMAGE" > "$LOG/pull.log" 2>&1
"${PODMAN[@]}" image inspect "$IMAGE" > "$LOG/image-inspect.json"
"${PODMAN[@]}" run -d --name "$NAME" -p 127.0.0.1:7770:80 -p 127.0.0.1:7771:8877 "$IMAGE"
READY=0
for attempt in $(seq 1 90); do
  if curl -fsS --max-time 10 http://127.0.0.1:7770/ -o "$LOG/home.html"; then
    if grep -qi 'Magento\|store.menu\|Shop New Yoga' "$LOG/home.html"; then READY=1; break; fi
  fi
  sleep 10
done
test "$READY" = 1 || { echo 'Shop did not become ready'; exit 1; }
.runtime/environments/train/bin/python -m training.babel.site_probe
echo ISOLATED_SHOP_LIVE_VALIDATION_PASSED
