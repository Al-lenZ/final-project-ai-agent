#!/bin/bash
# EC2 experiment pipeline, supervised by systemd and the independent budget-stop timer.
set -euo pipefail
cd /home/ubuntu/final-project-ai-agent
mkdir -p .runtime/logs
status() {
    python3 - "$1" <<'PY'
import datetime, json, sys
from pathlib import Path
Path('.runtime/experiment-status.json').write_text(json.dumps({
    'stage':sys.argv[1], 'updated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()
},indent=2)+'\n')
PY
    echo "STAGE=$1"
}
trap 'status failed; ./scripts/repo-run uv run --offline python -m multitab.supplement report || true' ERR
status waiting_for_sites
for attempt in $(seq 1 120); do
    if ./scripts/repo-run uv run --offline python -m multitab.supplement doctor; then break; fi
    sleep 10
done
./scripts/repo-run uv run --offline python -m multitab.supplement doctor
status forum_setup
./scripts/repo-run uv run --offline python -m multitab.run forum-setup
status verifying_ground_truth
if test -f results/supplement_v3/environment_validation.json; then
    ./scripts/repo-run uv run --offline python scripts/verify_environment_exception.py
else
    ./scripts/repo-run uv run --offline python -m multitab.run verify || \
        ./scripts/repo-run uv run --offline python scripts/verify_environment_exception.py
fi
for phase in smoke run timing validation; do
    status "$phase"
    # The runner skips every finished episode, including incorrect ones. Only infrastructure,
    # budget and crashed episodes are retried; their original records are preserved below.
    COMPLETE=0
    for attempt in 1 2 3; do
        if ./scripts/repo-run uv run --offline python -m multitab.supplement "$phase"; then
            COMPLETE=1
            break
        fi
        if test -d "results/supplement_v3/$phase/episodes"; then
            mkdir -p "results/supplement_v3/$phase/retry_snapshots/attempt_$attempt"
            cp results/supplement_v3/"$phase"/episodes/*.json \
                "results/supplement_v3/$phase/retry_snapshots/attempt_$attempt/"
        fi
    done
    test "$COMPLETE" = 1
done
status exporting
./scripts/repo-run uv run --offline python -m multitab.supplement report
tar --zstd -cf .runtime/experiment-results.tar.zst results reports/supplement_v2 reports/supplement_v3 \
    .runtime/experiment-status.json .runtime/docker-image-digests.jsonl .runtime/experiment.log \
    .runtime/site-setup.log .runtime/tests-v3.log
touch .runtime/experiment.done
status complete
