#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=04:00:00
#SBATCH --job-name=multitab-cpu-prepare
set -euo pipefail
umask 077
PROJECT=/data/user_data/yutengz/multitab-distill-rl-20261111
INCOMING=/home/yutengz/multitab-bootstrap-20261111
for RULES in /data/AGENTS.md /data/user_data/AGENTS.md /data/user_data/yutengz/AGENTS.md "$PROJECT/AGENTS.md"; do
  if test -f "$RULES"; then echo "REVIEW_REQUIRED: $RULES"; exit 42; fi
done
test -d /data/user_data/yutengz
mkdir -p "$PROJECT/.runtime/bootstrap" "$PROJECT/results/training_v1"
cd "$INCOMING"
sha256sum -c source.tgz.sha256
python3 - "$INCOMING/source.tgz" "$PROJECT" <<'PY'
import pathlib,sys,tarfile
root=pathlib.Path(sys.argv[2]).resolve()
with tarfile.open(sys.argv[1]) as archive:
    for member in archive.getmembers():
        dest=root/member.name
        if not member.isfile() or not dest.resolve().is_relative_to(root):
            raise ValueError('Unsafe archive member')
        if dest.exists() and dest.read_bytes()!=archive.extractfile(member).read():
            raise ValueError('Existing remote code differs; refuse overwrite')
    for member in archive.getmembers():
        dest=root/member.name
        if not dest.exists():
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(archive.extractfile(member).read())
PY
source "$PROJECT/training/babel/env.sh"
test -f tests/test_multitab.py || { echo 'Deployment bundle omitted recorder test dependency'; exit 1; }
cp "$INCOMING/source.tgz.sha256" .runtime/bootstrap/source.tgz.sha256
python3 - <<'PY'
import json,os,pathlib,shutil,subprocess
commands=['podman','apptainer','singularity','docker','dockerd-rootless.sh','rootlesskit','unshare','newuidmap','newgidmap','squashfuse']
probe={'stage':'runtime_inventory_complete','slurm_job_id':os.environ['SLURM_JOB_ID'],
       'host':os.uname().nodename,'commands':{x:shutil.which(x) for x in commands},
       'site_validation_passed':False,'teacher_calls':0,'gpu_jobs_submitted':False}
r=subprocess.run(['unshare','-Ur','true'],capture_output=True,text=True)
probe['user_namespace']={'returncode':r.returncode,'stderr':r.stderr[:1000]}
pathlib.Path('results/training_v1/babel-runtime.json').write_text(json.dumps(probe,indent=2))
print(json.dumps(probe),flush=True)
PY
# Install only into user_data, through this CPU allocation. No system installs.
python3 -m venv .runtime/environments/bootstrap
.runtime/environments/bootstrap/bin/python -m pip install --disable-pip-version-check uv==0.9.5
mkdir -p .runtime/bin
ln -sfn "$PROJECT/.runtime/environments/bootstrap/bin/uv" .runtime/bin/uv
uv venv --python 3.12 .runtime/environments/train
uv pip install --python .runtime/environments/train/bin/python -r training/babel/requirements.txt
.runtime/environments/train/bin/python -m playwright install chromium
.runtime/environments/train/bin/python -m pytest -q training/tests --basetemp=.runtime/pytest-tmp
.runtime/environments/train/bin/python -m training.build_pilot_tasks
uv pip freeze --python .runtime/environments/train/bin/python > .runtime/bootstrap/installed-requirements.txt
touch .runtime/bootstrap/cpu-environment-ready
echo CPU_ENVIRONMENT_READY_WEBSITE_RUNTIME_REVIEW_REQUIRED
# Model download and GPU submission deliberately require the subsequent live-site gate.
