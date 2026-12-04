#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --job-name=multitab-cpu-resume
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
INCOMING=/home/yutengz/multitab-bootstrap-20261111
cd "$INCOMING"
sha256sum -c test_multitab.py.sha256
cd "$TRAIN_PROJECT"
mkdir -p tests .runtime/logs
if test -f tests/test_multitab.py; then
  cmp tests/test_multitab.py "$INCOMING/test_multitab.py"
else
  cp "$INCOMING/test_multitab.py" tests/test_multitab.py
fi
PYTHON=.runtime/environments/train/bin/python
"$PYTHON" -m pytest -q training/tests --basetemp=".runtime/pytest-resume-$SLURM_JOB_ID"
if ! test -f results/training_v1/tasks/audit.json; then
  "$PYTHON" -m training.build_pilot_tasks
fi
uv pip freeze --python "$PYTHON" > .runtime/bootstrap/installed-requirements.txt
touch .runtime/bootstrap/cpu-environment-ready
echo CPU_ENVIRONMENT_READY
"$PYTHON" - <<'PY'
import asyncio,json,pathlib
from playwright.async_api import async_playwright
async def check():
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        try:
            page=await browser.new_page()
            await page.set_content('<title>Isolated browser smoke</title><button>Ready</button>')
            assert await page.title()=='Isolated browser smoke'
            assert await page.get_by_role('button',name='Ready').count()==1
        finally:
            await browser.close()
asyncio.run(check())
pathlib.Path('results/training_v1/browser-smoke.json').write_text(json.dumps({'stage':'passed','scope':'local HTML, not website validation'}))
print('BROWSER_SMOKE_PASSED',flush=True)
PY
export XDG_CONFIG_HOME="$TRAIN_PROJECT/.runtime/config"
export XDG_DATA_HOME="$TRAIN_PROJECT/.runtime/data"
export XDG_RUNTIME_DIR="$TMPDIR/run"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
apptainer --version
podman --version
if podman --root "$TRAIN_PROJECT/.runtime/containers/storage" --runroot "$XDG_RUNTIME_DIR/podman" \
    --storage-driver=vfs info > .runtime/logs/podman-info.log 2>&1; then
  echo PODMAN_ISOLATED_INFO_PASSED
else
  echo PODMAN_ISOLATED_INFO_FAILED
  tail -n 30 .runtime/logs/podman-info.log
fi
echo RUNTIME_PROBE_COMPLETE_NO_WEBSITE_OR_GPU_STARTED
