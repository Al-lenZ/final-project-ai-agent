#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=02:00:00
#SBATCH --job-name=multitab-image-scratch
#SBATCH --requeue
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
mkdir -p .runtime/sites .runtime/logs
exec 9>.runtime/sites/validation.lock
flock -n 9 || { echo 'Another site job holds the project lock'; exit 1; }
WORK=$(mktemp -d "/scratch/yutengz-multitab-image-$SLURM_JOB_ID.XXXXXX")
chmod 700 "$WORK"
LOG="$TRAIN_PROJECT/.runtime/logs/image-scratch-$SLURM_JOB_ID"
mkdir -p "$LOG"
printf '%s\n' "$WORK" > "$LOG/scratch-path.txt"
cleanup() {
  rc=$?
  trap - EXIT
  case "$WORK" in /scratch/yutengz-multitab-image-"$SLURM_JOB_ID".*) rm -rf -- "$WORK" ;; esac
  exit "$rc"
}
trap cleanup EXIT
export APPTAINER_CACHEDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-cache"
export APPTAINER_TMPDIR="$WORK/tmp"
export APPTAINER_CONFIGDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-config"
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$APPTAINER_CONFIGDIR"
cp /home/yutengz/multitab-bootstrap-20261111/apptainer_prepare_v2.sbatch training/babel/apptainer_prepare_v2.sbatch
ARCHIVE="$TRAIN_PROJECT/.runtime/sites/shop-rootfs.tar.gz"
if ! test -f "$ARCHIVE.sha256"; then
  IMAGE=docker://docker.io/am1n3e/webarena-verified-shopping@sha256:3e8cb9b945ea9b1c94ab26dba53e8d12dd0406abbf4bf686fd3bb2b6a5908feb
  apptainer build --ignore-fakeroot-command --fix-perms --sandbox "$WORK/rootfs" "$IMAGE" > "$LOG/build.log" 2>&1
  echo APPTAINER_SCRATCH_ROOTFS_BUILT
  tar -C "$WORK/rootfs" -I 'gzip -1' -cf "$ARCHIVE.part-$SLURM_JOB_ID" .
  mv "$ARCHIVE.part-$SLURM_JOB_ID" "$ARCHIVE"
  sha256sum "$ARCHIVE" > "$ARCHIVE.sha256"
else
  sha256sum -c "$ARCHIVE.sha256"
  mkdir "$WORK/rootfs"
  tar -xzf "$ARCHIVE" -C "$WORK/rootfs"
fi
echo PERSISTENT_ROOTFS_ARCHIVE_VERIFIED
# Read startup configuration, without starting arbitrary image entrypoints.
apptainer exec --containall --no-home --no-mount bind-paths,cwd,hostfs "$WORK/rootfs" /bin/sh -c '
  id
  cat /etc/os-release
  cat /.singularity.d/runscript
  for tool in mysqld mariadbd nginx apache2 php-fpm php-fpm7.4 php-fpm8.1 supervisord redis-server; do command -v "$tool" || true; done
  for file in /custom-entrypoint.sh /entrypoint.sh /docker-entrypoint.sh /start.sh /etc/supervisor/supervisord.conf /etc/supervisor/conf.d/supervisord.conf /etc/supervisord.conf; do
    if test -f "$file"; then printf "\nFILE %s\n" "$file"; head -n 240 "$file"; fi
  done
  for folder in /etc/supervisor/conf.d /etc/nginx/conf.d /etc/mysql /etc/php /var/www /root; do ls "$folder" 2>/dev/null || true; done
' > "$LOG/inspection.log" 2>&1
cat "$LOG/inspection.log"
touch .runtime/sites/shop-archive-ready
echo APPTAINER_ARCHIVE_AND_INSPECTION_COMPLETE_NO_WEBSITE_STARTED
