#!/bin/bash
# Website-only EC2 stage. Generate benchmark credentials here; never upload Sail keys.
set -euo pipefail
cd /home/ubuntu/final-project-ai-agent
test -f .runtime/site-setup.ok
READY=0
for attempt in $(seq 1 120); do
    if ./scripts/repo-run uv run --offline python -m multitab.supplement doctor; then
        READY=1
        break
    fi
    sleep 10
done
test "$READY" = 1
if ! test -f .env; then
    python3 - <<'PY'
import os,secrets
from pathlib import Path
os.umask(0o077)
Path('.env').write_text('FORUM_TEST_PASSWORD=Ft-'+secrets.token_hex(20)+'\n')
PY
fi
./scripts/repo-run uv run --offline python -m multitab.run forum-setup
./scripts/repo-run uv run --offline python -m multitab.run verify > .runtime/experiment.log 2>&1 || \
    ./scripts/repo-run uv run --offline python scripts/verify_environment_exception.py
./scripts/repo-run uv run --offline python - <<'PY'
import json
from pathlib import Path
for line in Path('data/followup_v4_tasks.jsonl').read_text().splitlines():
    t=json.loads(line)
    assert '/f/books' not in line and all(p.get('forum')!='books' for p in t['products'])
print('Follow-up subset does not refer to books.')
PY
touch .runtime/followup-sites-verified.ok
