#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=04:00:00
#SBATCH --job-name=multitab-apptainer-prep
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
mkdir -p .runtime/sites .runtime/logs
exec 9>.runtime/sites/validation.lock
flock -n 9 || { echo 'Another site job holds the project lock'; exit 1; }
export APPTAINER_CACHEDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-cache"
export APPTAINER_TMPDIR="$TMPDIR/apptainer"
export APPTAINER_CONFIGDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-config"
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$APPTAINER_CONFIGDIR"
cp /home/yutengz/multitab-bootstrap-20261111/apptainer_prepare.sbatch training/babel/apptainer_prepare.sbatch
LOG="$TRAIN_PROJECT/.runtime/logs/apptainer-$SLURM_JOB_ID"
mkdir -p "$LOG"
.runtime/environments/train/bin/python - <<'PY'
import json,os,pathlib,urllib.request
stat=os.statvfs('.')
assert stat.f_bavail*stat.f_frsize>80*2**30,'Require 80 GiB free before website preparation'
repository='am1n3e/webarena-verified-shopping'
digest='sha256:3e8cb9b945ea9b1c94ab26dba53e8d12dd0406abbf4bf686fd3bb2b6a5908feb'
token=json.load(urllib.request.urlopen('https://auth.docker.io/token?service=registry.docker.io&scope=repository:'+repository+':pull',timeout=30))['token']
def read(path):
    request=urllib.request.Request('https://registry-1.docker.io/v2/'+repository+'/'+path,
        headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json'})
    return json.load(urllib.request.urlopen(request,timeout=60))
manifest=read('manifests/'+digest)
config=read('blobs/'+manifest['config']['digest'])
pathlib.Path('.runtime/sites/shop-oci-manifest.json').write_text(json.dumps(manifest,indent=2))
pathlib.Path('.runtime/sites/shop-oci-config.json').write_text(json.dumps(config,indent=2))
print(json.dumps({'compressed_layer_gib':sum(x['size'] for x in manifest['layers'])/2**30,
                  'entrypoint':config['config'].get('Entrypoint'),'cmd':config['config'].get('Cmd'),
                  'workdir':config['config'].get('WorkingDir')},indent=2),flush=True)
PY
IMAGE=docker://docker.io/am1n3e/webarena-verified-shopping@sha256:3e8cb9b945ea9b1c94ab26dba53e8d12dd0406abbf4bf686fd3bb2b6a5908feb
ROOTFS="$TRAIN_PROJECT/.runtime/sites/shop-sandbox"
if ! test -f .runtime/sites/shop-sandbox-ready; then
  test ! -e "$ROOTFS"
  apptainer build --ignore-fakeroot-command --fix-perms --sandbox "$ROOTFS.build-$SLURM_JOB_ID" "$IMAGE" > "$LOG/build.log" 2>&1
  mv "$ROOTFS.build-$SLURM_JOB_ID" "$ROOTFS"
  touch .runtime/sites/shop-sandbox-ready
fi
apptainer exec --fakeroot --ignore-fakeroot-command --writable --containall --no-home \
  --no-mount bind-paths,cwd "$ROOTFS" /bin/sh -c '
    id
    cat /etc/os-release
    cat /.singularity.d/runscript
    for tool in mysqld mariadbd nginx apache2 php-fpm php-fpm7.4 php-fpm8.1 supervisord redis-server; do command -v "$tool" || true; done
    for file in /entrypoint.sh /docker-entrypoint.sh /start.sh /opt/start.sh /etc/supervisor/conf.d/supervisord.conf /etc/supervisord.conf; do
      if test -f "$file"; then printf "\nFILE %s\n" "$file"; head -n 200 "$file"; fi
    done
    ls /var/www /etc/nginx /etc/apache2 /etc/mysql /etc/php /root 2>/dev/null || true
  ' > "$LOG/inspection.log" 2>&1
cat "$LOG/inspection.log"
echo APPTAINER_ROOTFS_INSPECTION_COMPLETE_NO_WEBSITE_STARTED
