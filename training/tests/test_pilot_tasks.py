import json
from pathlib import Path
import shutil

from training.build_pilot_tasks import build
from training.babel.resume_stage import select_checkpoint
from training.trajectories import load_split_manifest


def test_pilot_is_unique_and_split_by_target_entity(tmp_path):
    (tmp_path / 'data').mkdir()
    source = Path(__file__).resolve().parents[2] / 'data'
    for path in source.glob('*.jsonl'):
        shutil.copy2(path, tmp_path / 'data' / path.name)
    shutil.copy2(source / 'shopping_pool.json', tmp_path / 'data/shopping_pool.json')
    build(tmp_path)
    directory = tmp_path / 'results/training_v1/tasks'
    _, assignments = load_split_manifest(directory / 'splits.json')
    tasks = [json.loads(line) for line in (directory / 'tasks.jsonl').read_text().splitlines()]
    identities = {(t['template'], tuple(sorted(p['url'] for p in t['products']))) for t in tasks}
    assert len(tasks) == len(assignments) == len(identities) == 90
    assert sum(a['split'] == 'train' for a in assignments.values()) == 60


def test_resume_refuses_partial_and_wrong_target_checkpoints(tmp_path):
    folder = tmp_path / 'checkpoint-5'
    folder.mkdir()
    (folder / 'trainer_state.json').write_text('{"global_step":5}')
    for name in ['optimizer.pt', 'scheduler.pt', 'adapter_model.safetensors']:
        (folder / name).touch()
    assert select_checkpoint(tmp_path, 10) == ''
    for rank in range(8):
        (folder / f'rng_state_{rank}.pth').touch()
    assert select_checkpoint(tmp_path, 10) == str(folder)
    assert select_checkpoint(tmp_path, 5) == ''
