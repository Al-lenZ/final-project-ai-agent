#!/usr/bin/env bash
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
cp /home/yutengz/multitab-bootstrap-20261111/debug_prepare.sh training/babel/debug_prepare.sh
test -f .runtime/sites/shop-archive-ready
POINTER=".runtime/sites/debug-work-$SLURM_JOB_ID.txt"
REUSE=0
if test -f "$POINTER"; then
  WORK=$(cat "$POINTER")
  if test -f "$WORK/extracted.ok"; then
    OLD_RESTART=0
    if test -f "$WORK/restart-count"; then OLD_RESTART=$(cat "$WORK/restart-count"); fi
    if test "$OLD_RESTART" = "${SLURM_RESTART_COUNT:-0}"; then REUSE=1; fi
  fi
fi
if test "$REUSE" = 0; then
  WORK=$(mktemp -d "/scratch/yutengz-multitab-debug-$SLURM_JOB_ID.XXXXXX")
  chmod 700 "$WORK"
  printf '%s\n' "$WORK" > "$POINTER"
  sha256sum -c .runtime/sites/shop-rootfs.tar.gz.sha256
  mkdir "$WORK/rootfs"
  tar -xzf .runtime/sites/shop-rootfs.tar.gz -C "$WORK/rootfs"
  printf '%s\n' "${SLURM_RESTART_COUNT:-0}" > "$WORK/restart-count"
  touch "$WORK/extracted.ok"
fi
for f in "$WORK/rootfs/docker-entrypoint.sh" "$WORK/rootfs/etc/supervisor.d/"*.ini \
  "$WORK/rootfs/etc/nginx/nginx.conf" "$WORK/rootfs/etc/nginx/conf.d/default.conf" \
  "$WORK/rootfs/etc/my.cnf" "$WORK/rootfs/etc/my.cnf.d/"*.cnf \
  "$WORK/rootfs/etc/php"*/php-fpm.d/www.conf "$WORK/rootfs/etc/elasticsearch/elasticsearch.yml"; do
  if test -f "$f"; then
    printf '\nFILE %s\n' "$f"
    sed -e '/^[[:space:]]*#/d' -e '/^[[:space:]]*;/d' -e '/^[[:space:]]*$/d' "$f" | head -n 180
  fi
done
echo DEBUG_RUNTIME_EXTRACTED_AND_INSPECTED
