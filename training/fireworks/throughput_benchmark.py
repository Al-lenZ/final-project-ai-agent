"""Bounded 2x2 throughput study using the pinned official SFT loop.

The supervising parent alone owns the trainer lifetime. Each arm attaches to
that trainer; no sampler, checkpoint promotion, or RL is involved. LR=0 keeps
this a systems measurement, not a model-quality comparison.
"""
import json
import math
import os
import random
import time

import bounded_b200 as bounded
from babel_controller import ROOT, config_kwargs, load_official, sha, write

original_audit = bounded.audit


def prepare(source, dest, limit=0):
    report = original_audit(source, dest, limit=0)
    path = dest / 'train-16k.jsonl'
    rows = path.read_text().splitlines()
    random.Random(20261115).shuffle(rows)
    if len(rows) < 128:
        raise ValueError('Need 128 distinct audited training decisions')
    path.write_text('\n'.join(rows[:128]) + '\n')
    # Re-audit the frozen selected set so the token totals describe all arms.
    selected = dest / 'selected-input.jsonl'
    selected.write_bytes(path.read_bytes())
    selected_report = original_audit(selected, dest, limit=0)
    selected_report['pool_audit'] = report
    write(dest / 'audit.json', selected_report)
    return selected_report


def child(run, job_id):
    loop, TrainerConfig, WandBConfig = load_official(ROOT)
    original_build = loop.build_service_client

    def parent_owned(**kwargs):
        if kwargs['trainer'].job_id != job_id:
            raise ValueError('Unexpected trainer identity')
        kwargs['cleanup_trainer_on_close'] = False
        return original_build(**kwargs)

    loop.build_service_client = parent_owned
    results = []
    # Fixed order; all four arms use the identical 128 rows. First step is
    # excluded separately as warm-up; full-epoch throughput stays comparable.
    for batch, grouped in [(8, False), (16, True), (16, False), (8, True)]:
        label = f'b{batch}-group{int(grouped)}'
        arm = run / label
        arm.mkdir()
        kwargs = config_kwargs(run / 'train-16k.jsonl', arm / 'recipe', bounded.SHAPE)
        kwargs.update(batch_size=batch, group_by_length=grouped,
                      length_group_factor=50, learning_rate=0.0, epochs=1,
                      dcp_save_interval=0, save_final_checkpoint=False,
                      step_timeout=180)
        cfg = loop.Config(**kwargs,
            trainer=TrainerConfig(job_id=job_id, training_shape_id=bounded.SHAPE,
                                  inactivity_timeout='300s', timeout_s=300, pending_timeout_s=300),
            wandb=WandBConfig(project=None))
        for env, name in [('STATUS', 'status.json'), ('METRICS', 'metrics.jsonl'),
                          ('METADATA', 'metadata.json')]:
            os.environ[f'COOKBOOK_{env}_FILE'] = str(arm / name)
        started = time.monotonic()
        loop.main(cfg)
        elapsed = time.monotonic() - started
        metrics = [json.loads(line) for line in (arm / 'metrics.jsonl').read_text().splitlines()]
        metrics = [m for m in metrics if 'train/total_tokens' in m]
        if len(metrics) != 128 // batch:
            raise ValueError('Incomplete arm')
        if any(not math.isfinite(m['train/ce_loss']) for m in metrics):
            raise ValueError('Nonfinite loss')
        tokens = sum(m['train/total_tokens'] for m in metrics)
        duration = sum(m['perf/fwd_bwd_time'] + m['perf/optim_step_time'] for m in metrics)
        warm = metrics[1:]
        warm_duration = sum(m['perf/fwd_bwd_time'] + m['perf/optim_step_time'] for m in warm)
        row = dict(arm=label, batch_size=batch, group_by_length=grouped,
                   dataset_sha256=sha(run / 'train-16k.jsonl'), steps=len(metrics),
                   tokens=tokens, step_seconds=duration, arm_wall_seconds=elapsed,
                   step_tokens_per_second=tokens / duration,
                   wall_tokens_per_second=tokens / elapsed,
                   warm_tokens_per_second=sum(m['train/total_tokens'] for m in warm) / warm_duration)
        results.append(row)
        write(run / 'partial-results.json', results)
    if len({r['tokens'] for r in results}) != 1:
        raise ValueError('Arms processed different token totals')
    write(run / 'result.json', {'arms': results, 'learning_rate': 0,
          'quality_claim': False, 'formal_learning_rate': 1e-5,
          'limitations': 'Single pass, fixed arm order, pilot training distribution; no measured GPU memory. Grouping uses official JSON byte-length proxy.'})


if __name__ == '__main__':
    bounded.audit = prepare
    bounded.child = child
    # The parent uses __file__ to launch its child: redirect to this module.
    bounded.__file__ = __file__
    bounded.main()
