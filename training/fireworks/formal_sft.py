"""One bounded formal Gemma SFT epoch, supervised outside the recipe process.

The parent owns the stable trainer ID, reserves spend before creation, terminates
the worker at deadline, deletes ONLY its own trainer and verifies deletion. No
sampler is provisioned. The backend inactivity timer covers loss of the Babel job.
"""
import argparse
import fcntl
import json
import logging
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from babel_controller import ROOT, MODEL, REVISION, COOKBOOK, api_get, config_kwargs, load_official, sha, write
from resource_policy import validate_plan

SHAPE = 'accounts/fireworks/trainingShapes/gemma-4-31b-256k-b200-lora'
MAX_SECONDS = 7200
RESERVE_USD = 110


def reserve(path, run):
    rows = json.loads(path.read_text()) if path.exists() else []
    if any(r['run'] == run for r in rows):
        raise ValueError('This paid attempt was already reserved; reconcile before retry')
    if sum(r['reserved_usd'] for r in rows) + RESERVE_USD > 180:
        raise ValueError('Would exceed $200 cap with $20 cleanup/storage reserve')
    rows.append({'run': run, 'reserved_usd': RESERVE_USD,
                 'max_seconds': MAX_SECONDS, 'created_unix': time.time(),
                 'note': 'Retained until actual bill is reconciled; no automatic refund'})
    write(path, rows)


def delete_confirmed(manager, job_id, run, *, attempts=12, interval=10):
    observations = []
    for _ in range(attempts):
        try:
            job = manager.try_get(job_id)
            state = job.get('state') if job else 'NOT_FOUND'
            observations.append({'time': time.time(), 'state': state})
            # Stopped/suspended is not deletion; keep requesting deletion.
            if state in ('NOT_FOUND', 'JOB_STATE_DELETED'):
                write(run / 'cleanup.json', {'deleted_confirmed': True, 'observations': observations})
                return True
            manager.delete(job_id)
        except Exception as e:
            observations.append({'time': time.time(), 'error_type': type(e).__name__})
        write(run / 'cleanup.json', {'deleted_confirmed': False, 'observations': observations})
        time.sleep(interval)
    return False


def stop_worker(worker):
    if worker is None or worker.poll() is not None:
        return
    try:
        os.killpg(worker.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        worker.wait(timeout=15)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(worker.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        worker.wait(timeout=10)


def verify_prepared(source, run, limit=0):
    prepared = ROOT / '.runtime/fireworks-controller/prepared'
    base = ROOT / 'results/training_v1/scaleup_v2'
    report = json.loads((prepared / 'audit.json').read_text())
    completed = json.loads((base / 'teacher/complete.json').read_text())
    manifest = json.loads((base / 'fireworks/manifest.json').read_text())
    if not completed['all_candidates_exhausted_or_quota_met'] or report['partial_audit']:
        raise ValueError('Collection and full token audit must be complete')
    if source != (prepared / 'train-16k.jsonl').resolve():
        raise ValueError('Use only the immutable fully audited training export')
    if sha(source) != report['dataset_sha256']:
        raise ValueError('Training dataset checksum mismatch')
    if sha(base / 'fireworks/train.jsonl') != report['source_sha256'] or manifest['sha256'] != report['source_sha256']:
        raise ValueError('Audit does not match completed source export')
    if report['retained'] != 4097 or report['input_tokens'] != 37963702 or report['supervised_tokens'] != 514750:
        raise ValueError('Unexpected dataset; recalculate runtime and budget')
    if report['tokenizer_revision'] != REVISION or report['cookbook_commit'] != COOKBOOK or report['max_seq_len'] != 16384:
        raise ValueError('Tokenizer or training configuration changed')
    # Keep the controller independent of mutable paths after launch.
    import shutil
    shutil.copyfile(source, run / 'train-16k.jsonl')
    if sha(run / 'train-16k.jsonl') != report['dataset_sha256']:
        raise ValueError('Snapshot checksum mismatch')
    write(run / 'audit.json', report)
    return report


def child(run, job_id):
    loop, TrainerConfig, WandBConfig = load_official(ROOT)
    kwargs = config_kwargs(run / 'train-16k.jsonl', run / 'recipe', SHAPE)
    kwargs.update(step_timeout=300, batch_size=16, group_by_length=True,
                  length_group_factor=50, epochs=1, learning_rate=1e-5)
    cfg = loop.Config(**kwargs,
        trainer=TrainerConfig(job_id=job_id, training_shape_id=SHAPE,
                              inactivity_timeout='300s', timeout_s=600, pending_timeout_s=600),
        wandb=WandBConfig(project=None))
    for label, name in [('STATUS', 'recipe-status.json'), ('METRICS', 'metrics.jsonl'), ('METADATA', 'metadata.json')]:
        os.environ[f'COOKBOOK_{label}_FILE'] = str(run / name)
    result = loop.main(cfg)
    metrics = [json.loads(line) for line in (run / 'metrics.jsonl').read_text().splitlines()]
    steps = [m for m in metrics if 'train/total_tokens' in m]
    if result['steps'] != 257 or not result['final_training_checkpoint'] or len(steps) != 257:
        raise ValueError('Formal epoch/checkpoint incomplete')
    if sum(m['train/total_tokens'] for m in steps) != 37963702 - 4097:
        raise ValueError('Epoch did not process the audited shifted token total')
    if any(not math.isfinite(m['train/ce_loss']) for m in steps):
        raise ValueError('Nonfinite training loss')
    result['verified_input_tokens'] = sum(m['train/total_tokens'] for m in steps)
    result['quality_evaluation_completed'] = False
    write(run / 'result.json', result)


audit = verify_prepared


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--worker', action='store_true')
    p.add_argument('--run', required=True)
    p.add_argument('--job-id', required=True)
    p.add_argument('--source')
    a = p.parse_args()
    if not os.environ.get('SLURM_JOB_ID'):
        raise RuntimeError('A Babel Slurm CPU allocation is required')
    state = ROOT / '.runtime/fireworks-controller'
    run = Path(a.run).resolve()
    if not run.is_relative_to(state) or not a.job_id.startswith('mt-gemma-sft-'):
        raise ValueError('Must use this experiment own path and trainer ID')
    from dotenv import load_dotenv
    load_dotenv(state / 'credentials.env')
    if a.worker:
        child(run, a.job_id)
        return
    load_official(ROOT)
    from fireworks.training.sdk import TrainerJobConfig, TrainerJobManager
    run.mkdir(exist_ok=True)
    with (state / 'paid.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (run / 'plan.json').exists():
            raise ValueError('Run already exists; do not automatically retry paid jobs')
        shape = api_get(SHAPE)
        if shape['acceleratorType'] != 'NVIDIA_B200_180GB' or shape['acceleratorCount'] != 4 or shape['nodeCount'] != 1:
            raise ValueError('Unexpected hardware change')
        if shape['trainerMode'] != 'LORA_TRAINER':
            raise ValueError('Expected the public LoRA shape')
        shape['validated'] = True  # Named public shape, server-side validation kept on.
        cost = validate_plan(shape, run_hours=(MAX_SECONDS + 300) / 3600, allow_b200=True)
        source = Path(a.source).resolve()
        if not source.is_relative_to(state):
            raise ValueError('Source must be within the controller directory')
        report = audit(source, run, limit=32)
        manager = TrainerJobManager(api_key=os.environ['FIREWORKS_API_KEY'])
        # No existing run or concurrent inference resource may be silently adopted.
        for resource in ('rlorTrainerJobs', 'deployments'):
            listing = api_get(f'accounts/{manager.account_id}/{resource}')
            if listing.get(resource) or listing.get('nextPageToken'):
                raise ValueError('Existing account resource needs reconciliation before formal SFT')
        reserve(state / 'paid-reservations.json', run.name)
        plan = dict(trainer_id=a.job_id, shape=shape, hourly_usd=cost['hourly_usd'],
            max_seconds=MAX_SECONDS, inactivity_timeout='300s', reserved_usd=RESERVE_USD,
            total_cap_usd=200, sampler=False, smoke_only=False, batch_size=16, group_by_length=True, epochs=1, learning_rate=1e-5, expected_optimizer_steps=257, audit=report,
            source_sha256=sha(source), authorization='User requests formal SFT after complete audit within original budget, no RL')
        write(run / 'plan.json', plan)
        started = time.time()
        deadline = started + MAX_SECONDS
        write(run / 'watchdog.json', {'started_unix': started, 'deadline_unix': deadline,
                                     'pid': os.getpid(), 'trainer_id': a.job_id})
        worker = None
        def interrupted(*_):
            raise SystemExit('Slurm/OS requested shutdown')
        signal.signal(signal.SIGTERM, interrupted)
        signal.signal(signal.SIGINT, interrupted)
        signal.signal(signal.SIGALRM, interrupted)
        # Includes create and startup; a stuck create cannot evade the deadline.
        signal.alarm(MAX_SECONDS)
        try:
            cfg = TrainerJobConfig(base_model=MODEL, lora_rank=32,
                max_context_length=16384, learning_rate=1e-5,
                training_shape_ref=SHAPE, requested_job_id=a.job_id,
                inactivity_timeout='300s', display_name='Formal Gemma SFT, one epoch, 2 hour cap')
            created = manager.create(cfg)
            if created.job_id != a.job_id:
                raise RuntimeError('Server returned a different trainer ID')
            write(run / 'created.json', {'name': created.job_name, 'time': time.time()})
            with (run / 'worker.log').open('a') as log:
                worker = subprocess.Popen([sys.executable, __file__, '--worker', '--run', str(run),
                    '--job-id', a.job_id], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                while worker.poll() is None:
                    if time.time() >= deadline:
                        raise TimeoutError('Two hour resource deadline reached')
                    write(run / 'watchdog-status.json', {'time': time.time(), 'worker_pid': worker.pid,
                        'remaining_seconds': max(0, deadline-time.time())})
                    time.sleep(5)
                if worker.returncode:
                    raise RuntimeError('Training worker failed; inspect worker.log')
        except BaseException as e:
            write(run / 'failure.json', {'type': type(e).__name__, 'time': time.time()})
            raise
        finally:
            signal.alarm(0)
            try:
                stop_worker(worker)
            finally:
                # Even worker teardown failure or an ambiguous create must
                # reconcile the stable resource ID.
                ok = delete_confirmed(manager, a.job_id, run)
            write(run / 'finished.json', {'time': time.time(), 'elapsed_seconds': time.time()-started,
                'result_saved': (run / 'result.json').exists(), 'cleanup_confirmed': ok})
            if not ok:
                raise RuntimeError('Cleanup not confirmed; never launch another paid attempt')


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    main()
