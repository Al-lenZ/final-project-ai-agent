"""Babel-only CPU controller for the pinned official Fireworks SFT recipe.

Preparation never provisions resources. Paid execution requires a separately
materialized economical shape, completed immutable dataset audit, and a bounded
budget reservation. No website, teacher collector, or shared Python env is changed.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time
import urllib.request

ROOT = Path('/data/user_data/yutengz/multitab-distill-rl-20261111')
REVISION = '842da3794eaa0b77d5f08bae87a17459d91ff475'
COOKBOOK = '74e103ab4249d508912ccf264793e655980eead0'
MODEL = 'accounts/fireworks/models/gemma-4-31b-it'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def write(path, data):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, indent=2) + '\n')
    tmp.replace(path)


def ready_dataset(base):
    source = base / 'fireworks/train.jsonl'
    manifest = base / 'fireworks/manifest.json'
    if not (base / 'teacher/complete.json').exists() or not manifest.exists():
        return None
    meta = json.loads(manifest.read_text())
    if sha(source) != meta['sha256']:
        raise ValueError('Completed export checksum mismatch')
    return source, meta


def load_official(root):
    vendor = root / '.runtime/fireworks-controller/cookbook'
    sys.path.insert(0, str(vendor))
    import training
    if not Path(training.__file__).resolve().is_relative_to(vendor):
        raise RuntimeError('Project training package shadows the official cookbook')
    from training.recipes import sft_loop
    from training.utils import TrainerConfig, WandBConfig
    return sft_loop, TrainerConfig, WandBConfig


def api_get(path):
    request = urllib.request.Request('https://api.fireworks.ai/v1/' + path,
                                    headers={'Authorization': 'Bearer ' + os.environ['FIREWORKS_API_KEY']})
    with urllib.request.urlopen(request, timeout=40) as r:
        return json.load(r)


def audit(source, dest, limit=0):
    from training.utils.tokenizers import load_tokenizer
    from training.renderer import get_renderer
    from training.utils.supervised import render_messages_to_datums
    renderer = get_renderer('gemma4', load_tokenizer('google/gemma-4-31B-it',
                           tokenizer_revision=REVISION, trust_remote_code=False))
    retained = tokens = targets = rows = 0
    exclusions = []
    partial = dest / 'train-16k.jsonl.partial'
    with source.open() as stream, partial.open('w') as out:
        for index, line in enumerate(stream):
            if limit and index >= limit:
                break
            row = json.loads(line)
            if row['messages'][-1].get('weight') != 1 or any(
                m.get('weight') != 0 for m in row['messages'][:-1] if m['role'] == 'assistant'
            ):
                raise ValueError('Completion-only loss mask is invalid')
            datums = render_messages_to_datums(row['messages'], renderer=renderer,
                tools=row['tools'], train_on_what='all_assistant_messages', include_loss_mask=True)
            if len(datums) != 1:
                raise ValueError('Expected exactly one supervised decision')
            d = datums[0]
            n = len(d.token_ids)
            nt = sum(w > 0 for w in d.token_weights)
            if not 0 < nt < n:
                raise ValueError('Invalid target mask')
            rows += 1
            if n > 16384:
                exclusions.append({'row': index, 'tokens': n})
                continue
            out.write(line)
            retained += 1
            tokens += n
            targets += nt
    if not retained:
        raise ValueError('No usable examples')
    partial.replace(dest / 'train-16k.jsonl')
    report = dict(source_sha256=sha(source), dataset_sha256=sha(dest / 'train-16k.jsonl'),
        rows=rows, retained=retained, excluded_overlength=len(exclusions), input_tokens=tokens,
        supervised_tokens=targets, max_seq_len=16384, truncation=False,
        renderer='gemma4', tokenizer_revision=REVISION, cookbook_commit=COOKBOOK,
        partial_audit=bool(limit), paid_training_started=False)
    write(dest / 'overlength.json', exclusions)
    write(dest / 'audit.json', report)
    return report


def config_kwargs(dataset, log_path, shape, resume=None):
    return dict(log_path=str(log_path), base_model=MODEL, dataset=str(dataset),
        tokenizer_model='google/gemma-4-31B-it', tokenizer_revision=REVISION,
        tokenizer_trust_remote_code=False, renderer_name='gemma4',
        train_on_what='all_assistant_messages', learning_rate=1e-5,
        epochs=1, batch_size=8, lora_rank=32, lora_alpha=32, max_seq_len=16384,
        dcp_save_interval=20, checkpoint_interval_minutes=0,
        sampler_save_interval=0, save_final_checkpoint=True, output_model_id=None,
        eval_auto_carveout=False, seed=42, render_workers=1, pipeline_depth=1,
        step_timeout=600, grad_norm_metrics='basic', init_from_checkpoint=resume)


def train(root, state, plan, official):
    # Never silently fall back to the platform's B200 default.
    if plan.get('launch_enabled') is not True:
        raise ValueError('Paid launch disabled: no verified economical Gemma shape yet')
    if not os.environ.get('FIREWORKS_API_KEY'):
        raise ValueError('Dedicated Fireworks credential is missing')
    from resource_policy import validate_plan
    shape = api_get(plan['shape']['name'])
    fields = ('name', 'baseModel', 'acceleratorType', 'acceleratorCount', 'nodeCount', 'trainerMode', 'trainerImageTag')
    if any(shape.get(k) != plan['shape'].get(k) for k in fields):
        raise ValueError('Live shape differs from the reviewed shape')
    if shape.get('trainerMode') != 'LORA_TRAINER':
        raise ValueError('Need a validated LoRA shape')
    shape['validated'] = plan['shape'].get('validated') is True
    previous = state / 'paid-reservations.json'
    reservations = json.loads(previous.read_text()) if previous.exists() else []
    spent = max(float(plan.get('previous_fireworks_usd', 0)), sum(r['reserved_usd'] for r in reservations))
    hours = float(plan['max_run_hours'])
    if not 0 < hours <= 8:
        raise ValueError('Controller runtime must be within 8 hours')
    # Reserve the bounded run plus a 15-minute backend inactivity fallback.
    cost = validate_plan(shape, already_spent_usd=spent, run_hours=hours + .25)
    prepared = state / 'prepared'
    report = json.loads((prepared / 'audit.json').read_text())
    if report['partial_audit'] or sha(prepared / 'train-16k.jsonl') != report['dataset_sha256']:
        raise ValueError('Need a complete unchanged audited export')
    run = state / ('run-' + str(time.time_ns()))
    run.mkdir()
    write(run / 'plan.json', plan)
    reservations.append({'run': run.name, 'reserved_usd': cost['hourly_usd'] * (hours + .25),
                         'note': 'Conservative: retained until actual bill reconciled'})
    write(previous, reservations)
    loop, TrainerConfig, WandBConfig = official
    config = loop.Config(**config_kwargs(prepared / 'train-16k.jsonl', run, shape,
                                         plan.get('resume_checkpoint')),
        trainer=TrainerConfig(training_shape_id=shape['name'], inactivity_timeout='900s',
                              timeout_s=900, pending_timeout_s=900),
        wandb=WandBConfig(project='multitab-gemma'))
    os.environ['COOKBOOK_STATUS_FILE'] = str(run / 'status.json')
    os.environ['COOKBOOK_METRICS_FILE'] = str(run / 'metrics.jsonl')
    os.environ['COOKBOOK_METADATA_FILE'] = str(run / 'metadata.json')
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(SystemExit('Runtime budget reached')))
    signal.alarm(int(hours * 3600))
    try:
        result = loop.main(config)
        write(run / 'result.json', result)
    finally:
        signal.alarm(0)
    # Cookbook owns provisioning/cleanup; on errors its kept trainer expires
    # after inactivity. Preserve kept_trainer.json and dataloader.json for resume.


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--mode', choices=['prepare', 'train', 'smoke'], default='prepare')
    p.add_argument('--wait-hours', type=float, default=40)
    p.add_argument('--smoke-dataset')
    a = p.parse_args()
    if not os.environ.get('SLURM_JOB_ID'):
        raise RuntimeError('Run on a Babel Slurm CPU allocation')
    root = ROOT
    state = root / '.runtime/fireworks-controller'
    state.mkdir(parents=True, exist_ok=True)
    with (state / 'controller.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        official = load_official(root)
        from dotenv import load_dotenv
        load_dotenv(state / 'credentials.env', override=False)
        plan_path = root / 'training/fireworks/babel-plan.json'
        plan = json.loads(plan_path.read_text())
        if a.mode == 'train':
            train(root, state, plan, official)
            return
        # Check recipe compatibility without creating a client or trainer.
        loop, TrainerConfig, WandBConfig = official
        loop.Config(**config_kwargs('/dry-run/train.jsonl', state / 'dry-run', None),
                    trainer=TrainerConfig(inactivity_timeout='900s'), wandb=WandBConfig(project='check'))
        health = dict(stage='environment_ready', job=os.environ['SLURM_JOB_ID'],
                      cookbook_commit=COOKBOOK, paid_training_started=False,
                      checkpoint_every_steps=20, local_control_host='Babel')
        write(state / 'health.json', health)
        print(json.dumps(health), flush=True)
        if a.mode == 'smoke':
            dest = state / 'smoke'
            dest.mkdir(exist_ok=True)
            print(json.dumps(audit(Path(a.smoke_dataset), dest, limit=2)), flush=True)
            return
        deadline = time.monotonic() + a.wait_hours * 3600
        base = root / 'results/training_v1/scaleup_v2'
        while (ready := ready_dataset(base)) is None:
            write(state / 'status.json', dict(stage='waiting_for_completed_teacher_export',
                updated_unix=time.time(), job=os.environ['SLURM_JOB_ID'], paid_training_started=False))
            if time.monotonic() >= deadline:
                raise TimeoutError('Dataset wait exceeded; resubmit CPU controller safely')
            time.sleep(60)
        source, manifest = ready
        dest = state / 'prepared'
        dest.mkdir(exist_ok=True)
        write(state / 'status.json', dict(stage='auditing_complete_export', updated_unix=time.time()))
        report = audit(source, dest)
        write(state / 'status.json', dict(stage='data_ready_paid_launch_disabled', audit=report,
            reason='Economic Gemma shape not yet verified; B200 forbidden',
            paid_training_started=False, updated_unix=time.time()))
        print(json.dumps({'stage': 'data_ready_paid_launch_disabled', **report}), flush=True)


if __name__ == '__main__':
    main()
