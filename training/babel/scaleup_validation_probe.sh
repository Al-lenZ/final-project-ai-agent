#!/usr/bin/env bash
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
VALIDATION="results/training_v1/scaleup_v2/site-validation-$SLURM_JOB_ID.json"
for attempt in $(seq 1 180);do
 if test -f "$VALIDATION";then break;fi
 sleep 5
done
test -f "$VALIDATION"
if ! test -f results/training_v1/scaleup_v2/validation/complete.json;then
 .runtime/environments/train/bin/python -m training.scaleup.collect --validation "$VALIDATION" --phase validation --concurrency 1
fi
