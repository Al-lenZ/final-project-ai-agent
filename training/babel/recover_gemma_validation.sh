#!/usr/bin/env bash
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
BOOT=/home/yutengz/multitab-bootstrap-20261111
cd "$BOOT"
sha256sum -c recover_gemma.py.sha256
cd "$TRAIN_PROJECT"
cp "$BOOT/recover_gemma.py" training/scaleup/recover_gemma.py
.runtime/environments/train/bin/python -m training.scaleup.recover_gemma
