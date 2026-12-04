#!/usr/bin/env bash
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
INCOMING=/home/yutengz/multitab-bootstrap-20261111
cp "$INCOMING/adapt_shop.py" training/babel/adapt_shop.py
cp "$INCOMING/run_shop_debug.sh" training/babel/run_shop_debug.sh
WORK=$(.runtime/environments/train/bin/python -m training.babel.adapt_shop)
mkdir -p ".runtime/logs/shop-debug-$SLURM_JOB_ID"
export APPTAINER_CACHEDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-cache"
export APPTAINER_CONFIGDIR="$TRAIN_PROJECT/.runtime/sites/apptainer-config"
export APPTAINER_TMPDIR="$TMPDIR/apptainer"
mkdir -p "$APPTAINER_TMPDIR"
exec apptainer exec --writable --containall --cleanenv --no-home --no-mount bind-paths,cwd,hostfs \
  --env WA_CONTAINER_PORT=7770 --env WA_ENV_CTRL_EXTERNAL_SITE_URL=http://localhost:7770 \
  --pwd /var/www/html "$WORK/rootfs" supervisord -c /etc/supervisord-pilot.conf \
  > ".runtime/logs/shop-debug-$SLURM_JOB_ID/services.log" 2>&1
