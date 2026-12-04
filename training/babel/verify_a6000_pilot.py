"""Verify saved eight-A6000 smoke artifacts on a CPU allocation; no model calls."""
import hashlib
import json
import math
import os
from pathlib import Path

ROOT = Path('/data/user_data/yutengz/multitab-distill-rl-20261111')
JOB = '11142893'
assert os.environ.get('SLURM_JOB_ID'), 'Read user_data on an allocated compute node'
base = ROOT / 'results/training_v1'
out = base / 'checkpoints/lora-pilot-a6000'
first = json.loads((out / 'first-result.json').read_text())
resume = json.loads((out / 'resume-result.json').read_text())
assert (first['start_step'], first['steps']) == (0, 10)
assert (resume['start_step'], resume['steps']) == (10, 20)
assert Path(resume['resume_from']).name == 'checkpoint-10'
for r in (first, resume):
    assert r['stage'] == 'eight_gpu_lora_mechanics_passed' and r['world_size'] == 8
    assert math.isfinite(r['loss'])
    assert len(r['ranks']) == 8 and {x['rank'] for x in r['ranks']} == set(range(8))
    assert len({x['adapter_probe_sha256'] for x in r['ranks']}) == 1
    assert all('A6000' in x['device'] and x['adapter_max_abs_change_this_run'] > 0 for x in r['ranks'])
assert first['ranks'][0]['adapter_probe_sha256'] != resume['ranks'][0]['adapter_probe_sha256']
assert first['data_audit'] == resume['data_audit']
checks = {}
for step in (10, 20):
    cp = out / f'checkpoint-{step}'
    required = ['adapter_model.safetensors','optimizer.pt','scheduler.pt','trainer_state.json']
    required += [f'rng_state_{rank}.pth' for rank in range(8)]
    sizes = {name: (cp / name).stat().st_size for name in required}
    assert all(sizes.values())
    state = json.loads((cp / 'trainer_state.json').read_text())
    assert state['global_step'] == step
    checks[str(step)] = {'global_step': step, 'files_bytes': sizes}
assert (out / 'adapter-final/adapter_model.safetensors').stat().st_size > 0
preflights = [json.loads(p.read_text()) for p in sorted(base.glob(f'gpu-preflight-{JOB}-*.json'))]
assert {r['stage'] for r in preflights} == {'eight_devices_passed','eight_rank_nccl_passed'}
assert all(r['world_size'] == 8 and len(set(r['uuids'])) == 8 for r in preflights)
assert set(preflights[0]['uuids']) == set(preflights[1]['uuids'])
profiles = json.loads((base / f'nccl-profiles-{JOB}-0.json').read_text())
assert profiles['selected'] == first['nccl_profile'] == resume['nccl_profile'] == 'babel_scripts'
assert profiles['attempts'][0]['exit_code'] == 0
source_files = [out / 'first-result.json', out / 'resume-result.json', base / f'nccl-profiles-{JOB}-0.json']
source_files += sorted(base.glob(f'gpu-preflight-{JOB}-*.json'))
report = {'job': JOB, 'status': 'eight_a6000_training_and_resume_verified',
          'first': first, 'resume': resume, 'preflights': preflights, 'profiles': profiles,
          'checkpoints': checks, 'credential_absent': not (ROOT / '.env').exists(),
          'source_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files},
          'scope': 'Mechanics only; not held-out browser improvement, L40S transport verification, or bitwise equivalence to uninterrupted training.'}
(out / 'verified-summary.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report), flush=True)
