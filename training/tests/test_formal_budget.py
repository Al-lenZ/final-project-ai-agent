import importlib.util
import json
from pathlib import Path
import sys
import pytest

folder = Path(__file__).parents[1] / 'fireworks'
sys.path.insert(0, str(folder))
spec = importlib.util.spec_from_file_location('formal_sft', folder / 'formal_sft.py')
formal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formal)


def test_formal_reservation_covers_deadline_and_inactivity_tail(tmp_path):
    ledger = tmp_path / 'ledger.json'
    ledger.write_text(json.dumps([{'run': 'previous', 'reserved_usd': 30}]))
    assert formal.RESERVE_USD >= 52 * (formal.MAX_SECONDS + 300) / 3600
    formal.reserve(ledger, 'formal-v1')
    assert sum(x['reserved_usd'] for x in json.loads(ledger.read_text())) == 140
    with pytest.raises(ValueError):
        formal.reserve(ledger, 'formal-v1')
    with pytest.raises(ValueError):
        formal.reserve(ledger, 'automatic-retry')


def test_formal_fails_closed_on_mutated_audited_input(tmp_path, monkeypatch):
    monkeypatch.setattr(formal, 'ROOT', tmp_path)
    prepared = tmp_path / '.runtime/fireworks-controller/prepared'
    base = tmp_path / 'results/training_v1/scaleup_v2'
    prepared.mkdir(parents=True)
    (base / 'teacher').mkdir(parents=True)
    (base / 'fireworks').mkdir()
    source = prepared / 'train-16k.jsonl'
    source.write_text('mutated data')
    (prepared / 'audit.json').write_text(json.dumps({'partial_audit': False, 'dataset_sha256': 'old_hash'}))
    (base / 'teacher/complete.json').write_text(json.dumps({'all_candidates_exhausted_or_quota_met': True}))
    (base / 'fireworks/manifest.json').write_text('{}')
    with pytest.raises(ValueError, match='checksum'):
        formal.verify_prepared(source, tmp_path / 'run')
