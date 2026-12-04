import importlib.util
import json
from pathlib import Path
import pytest


spec = importlib.util.spec_from_file_location('babel_controller', Path(__file__).parents[1]/'fireworks/babel_controller.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def test_waits_for_immutable_export_and_detects_corruption(tmp_path):
    assert c.ready_dataset(tmp_path) is None
    (tmp_path/'teacher').mkdir()
    (tmp_path/'fireworks').mkdir()
    (tmp_path/'teacher/complete.json').write_text('{}')
    source=tmp_path/'fireworks/train.jsonl'
    source.write_text('training data')
    (tmp_path/'fireworks/manifest.json').write_text(json.dumps({'sha256':c.sha(source)}))
    assert c.ready_dataset(tmp_path)[0] == source
    source.write_text('modified')
    with pytest.raises(ValueError, match='checksum'):
        c.ready_dataset(tmp_path)


def test_disabled_launch_never_reads_credentials_or_calls_api(tmp_path, monkeypatch):
    def forbidden(*a, **kw):
        pytest.fail('Disabled launch must make no request')
    monkeypatch.setattr(c, 'api_get', forbidden)
    with pytest.raises(ValueError, match='disabled'):
        c.train(tmp_path, tmp_path, {'launch_enabled':False}, None)


def test_recipe_config_keeps_checkpoint_mask_and_no_serving():
    cfg=c.config_kwargs('/data/train.jsonl','/data/logs',None)
    assert cfg['dcp_save_interval']==20 and cfg['checkpoint_interval_minutes']==0
    assert cfg['output_model_id'] is None and cfg['eval_auto_carveout'] is False
    assert cfg['tokenizer_revision']==c.REVISION
    assert cfg['max_seq_len']==16384 and cfg['render_workers']==1
