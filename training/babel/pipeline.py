"""Run the authorized pilot independently of the original evaluation.

The local coordinator submits bounded Slurm jobs, stages only the Sail key over SSH
into the user's private user_data directory, and never copies AWS/GitHub credentials.
The collection job removes its temporary credential on normal exit. No paid work is
started merely by preparing files. State is persistent and submission is idempotent.
"""
import hashlib
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
REMOTE = '/data/user_data/yutengz/multitab-distill-rl-20261111'
BOOT = '/home/yutengz/multitab-bootstrap-20261111'
STATE = ROOT / '.runtime/training/pipeline-state.json'


def command(argv, **kwargs):
    result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=180, **kwargs)
    if result.returncode:
        raise RuntimeError(f'Command failed with exit {result.returncode}: {result.stderr[-1200:]}')
    return result.stdout.strip()


def ssh(remote, **kwargs):
    return command(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15', 'babel', remote], **kwargs)


def save(state, stage):
    state['stage'] = stage
    state['updated_unix'] = time.time()
    temp = STATE.with_suffix('.tmp')
    temp.write_text(json.dumps(state, indent=2)); temp.replace(STATE)
    print(json.dumps({'stage': stage, 'collection_job': state.get('collection_job'),
                      'gpu_job': state.get('gpu_job')}), flush=True)


def budget_release(prior):
    # Reserve the original pipeline's full frozen budget, including unfinished
    # work; a current-spend snapshot alone would underestimate concurrent spend.
    manifest = json.loads((ROOT / 'data/followup_v4.manifest.json').read_text())
    reserve = manifest['legacy_sail_reserved_usd'] + sum(manifest['new_phase_caps_usd'].values())
    if max(prior, reserve) + 100 > 200:
        raise ValueError('Insufficient cumulative Sail budget after reserving original evaluation')
    return {'parallel_collection_authorized': True, 'maximum_training_sail_usd': 100,
            'initial_acquisition_cap_usd': 5, 'prior_cumulative_sail_usd': prior,
            'original_evaluation_reserved_usd': reserve, 'cumulative_sail_ceiling_usd': 200}


def submit_once(kind, script):
    # The remote receipt survives an SSH disconnect after successful submission.
    receipt = f'{BOOT}/{kind}-pilot-job-id'
    cmd = (f'flock {shlex.quote(BOOT+"/submit-"+kind+".lock")} sh -c ' + shlex.quote(
        f'set -e; if test ! -s {receipt}; then '
        f'sbatch --parsable --output={BOOT}/{kind}-%j.log {BOOT}/{script} > {receipt}; fi; cat {receipt}'))
    value = ssh(cmd)
    if not re.fullmatch(r'\d+', value):
        raise ValueError('Unexpected Slurm submission receipt')
    return value


def job_state(job):
    assert re.fullmatch(r'\d+', job)
    try:
        text = ssh(f'scontrol show job {job} -o')
    except RuntimeError as exc:
        if 'Invalid job id specified' not in str(exc):
            raise
        # Finished jobs age out of scontrol; accounting retains their outcome.
        rows = ssh(f'sacct -n -P -X -j {job} --format=JobIDRaw,State,ExitCode')
        matches = [line.split('|') for line in rows.splitlines()
                   if line.split('|')[0].strip() == job]
        if not matches:
            raise RuntimeError(f'No accounting record for job {job}') from exc
        return matches[-1][1].strip().split()[0].rstrip('+'), 0
    fields = dict(re.findall(r'(\w+)=([^\s]+)', text))
    if fields.get('JobId') != job:
        raise ValueError('Unexpected job record')
    return fields['JobState'], int(fields.get('Restarts', '0'))


def monitor_gpu_state(state):
    """A transient local connection failure is not a remote job failure."""
    try:
        status, _ = job_state(state['gpu_job'])
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        transient = isinstance(exc, subprocess.TimeoutExpired) or any(
            text in str(exc).lower() for text in ('could not resolve hostname',
            'connection timed out', 'operation timed out', 'connection reset',
            'connection closed', 'no route to host', 'network is unreachable'))
        if not transient:
            raise
        state['monitor_connection_error'] = str(exc)
        save(state, 'monitor_connection_retrying')
        return None
    state.pop('monitor_connection_error', None)
    stage = 'eight_gpu_trial_running' if status == 'RUNNING' else 'eight_gpu_trial_waiting'
    if state.get('stage') != stage:
        save(state, stage)
    return status


def stage_credential(job):
    from dotenv import dotenv_values
    value = dotenv_values(ROOT / '.env').get('SAIL_API_KEY')
    if not value or not re.fullmatch(r'[A-Za-z0-9_-]{16,}', value):
        raise ValueError('Missing/invalid local Sail credential')
    payload = 'SAIL_API_KEY=' + value + '\n'
    code = '''import hashlib,json,os,pathlib,re,sys,tempfile
root=pathlib.Path(sys.argv[1]);job=sys.argv[2];data=sys.stdin.buffer.read()
assert re.fullmatch(rb'SAIL_API_KEY=[A-Za-z0-9_-]{16,}\\n',data)
assert root==pathlib.Path('/data/user_data/yutengz/multitab-distill-rl-20261111')
target=root/'.env';lease=root/'.runtime/training/credential-lease.json'
os.umask(0o077)
if target.exists() and target.read_bytes()!=data: raise ValueError('Existing remote credential file differs; refusing overwrite')
with tempfile.NamedTemporaryFile(dir=root,prefix='.credential-',delete=False) as f:
    f.write(data);temp=pathlib.Path(f.name)
temp.chmod(0o600);temp.replace(target)
lease.write_text(json.dumps({'job_id':job,'sha256':hashlib.sha256(data).hexdigest()}));lease.chmod(0o600)
print('SECURE_CREDENTIAL_STAGED')
'''
    args = ['srun', f'--jobid={job}', '--overlap', '-n', '1', '-c', '1', 'python3', '-c', code, REMOTE, job]
    assert ssh(shlex.join(args), input=payload) == 'SECURE_CREDENTIAL_STAGED'


def main():
    STATE.parent.mkdir(exist_ok=True, parents=True)
    singleton = STATE.with_suffix('.lock').open('a')
    fcntl.flock(singleton, fcntl.LOCK_EX | fcntl.LOCK_NB)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    authorization = json.loads((STATE.parent / 'credential-authorization.json').read_text())
    assert authorization.get('authorized') is True
    assert authorization.get('destination') == 'babel:' + REMOTE + '/.env'
    state.pop('approval_block', None)
    # These were pre-launch snapshots, not live metrics. Read actual collection
    # ledgers/manifests when reporting results rather than retaining stale zeroes.
    for key in ('qualified_trajectories', 'sail_training_spend_usd', 'gpu_job_submitted'):
        state.pop(key, None)
    state['credential_transfer_authorized'] = True
    deadline = time.monotonic() + 48 * 3600
    try:
        if state.get('stage') == 'complete':
            return
        proof = ROOT / '.runtime/training/site_validation_clean.json'
        validation = json.loads(proof.read_text())
        assert validation['stage'] == 'passed' and len(validation['search_checks']) == 12
        assert {r['n'] for r in validation['cart_checks']} == {1, 2, 4}
        assert authorization.get('parallel_collection_authorized') is True
        if state.get('collection_verified_complete'):
            # Slurm may requeue the CPU allocation after successful GPU handoff.
            # A verified persistent export takes precedence over that job state.
            completed = json.loads((STATE.parent / 'collection-completion-verified.json').read_text())
            assert completed.get('dataset_hashes_verified') is True
            assert 50 <= completed['accepted_episodes'] <= 100 and completed['used_steps'] > 0
        else:
            save(state, 'preparing_independent_collection')
            if not state.get('collection_job'):
                usage = json.loads(command([sys.executable, 'scripts/followup_status.py']))
                release = budget_release(usage['cumulative_recorded_sail_usd'])
                release['site_validation_sha256'] = hashlib.sha256(proof.read_bytes()).hexdigest()
                path = ROOT / '.runtime/training/evaluation-release.json'
                path.write_text(json.dumps(release, indent=2))
                command(['scp', str(path), f'babel:{BOOT}/evaluation-release.json'])
                state['collection_job'] = submit_once('collection', 'collect_pilot.sbatch')
                save(state, 'collection_submitted')
            job = state['collection_job']
            while True:
                status, restart = job_state(job)
                if status == 'COMPLETED':
                    break
                if status in ('FAILED', 'CANCELLED', 'TIMEOUT', 'OUT_OF_MEMORY', 'NODE_FAIL', 'DEADLINE'):
                    raise RuntimeError(f'Collection job {job}: {status}; no GPU job submitted')
                if status == 'RUNNING' and state.get('credential_restart') != restart:
                    log = ssh(f'tail -n 15 {BOOT}/collection-{job}.log')
                    if 'WAITING_FOR_SECURE_CREDENTIAL_HANDOFF' in log:
                        stage_credential(job)
                        state['credential_restart'] = restart
                        save(state, 'collection_running')
                if time.monotonic() >= deadline:
                    raise TimeoutError('Coordinator deadline reached; inspect submitted job before any retry')
                time.sleep(60)
        save(state, 'collection_and_export_complete')
        if not state.get('gpu_job'):
            state['gpu_job'] = submit_once('lora', 'lora_smoke.sbatch')
            save(state, 'eight_gpu_trial_submitted')
        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError('Coordinator deadline reached; inspect submitted GPU job before retry')
            status = monitor_gpu_state(state)
            if status is None:
                time.sleep(60)
                continue
            if status == 'COMPLETED':
                save(state, 'complete')
                return
            if status in ('FAILED', 'CANCELLED', 'TIMEOUT', 'OUT_OF_MEMORY', 'NODE_FAIL', 'DEADLINE'):
                raise RuntimeError(f'LoRA job {state["gpu_job"]}: {status}')
            if time.monotonic() >= deadline:
                raise TimeoutError('Coordinator deadline reached; inspect submitted GPU job before retry')
            time.sleep(60)
    except Exception as exc:
        state['error_type'] = type(exc).__name__
        state['error'] = str(exc)
        save(state, 'needs_attention')
        raise


if __name__ == '__main__':
    main()
