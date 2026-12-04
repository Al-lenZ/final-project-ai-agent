import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

folder=Path(__file__).parents[1]/'fireworks';sys.path.insert(0,str(folder))
from prepare_rl_snapshot import build_messages,reward_check
from bounded_rl import reserve,validate_bundle,cleanup_deployment,MODEL,DEPLOY_SHAPE


def test_reward_rejects_wrong_partial_malformed_and_exploits():
    task={'n':2,'products':[{'price':2.5},{'price':9.9}]}
    assert reward_check(task,'{"1":2.5,"2":9.9}')==1
    for answer in ['{}','{"1":2.5}','{"1":-2.5,"2":9.9}',
                   '{"1":"-2.5","2":9.9}','{"1":true,"2":9.9}',
                   '{"1":2.5,"2":9.9,"3":0}','{"1":NaN,"2":9.9}','```json\n{"1":2.5,"2":9.9}\n```']:
        assert reward_check(task,answer)==0


def test_prompt_contains_only_instruction_and_observation():
    msgs=build_messages('Find two prices','page with $2.50 and $9.90')
    assert [m['role'] for m in msgs]==['system','user']
    assert 'Find two prices' in msgs[1]['content']
    assert 'ground_truth' not in json.dumps(msgs)


def test_rl_cost_reservation_preserves_prior_spend_and_prevents_retry(tmp_path):
    p=tmp_path/'ledger.json';p.write_text(json.dumps([{'run':'sft','reserved_usd':60}]))
    reserve(p);assert sum(r['reserved_usd'] for r in json.loads(p.read_text()))==170
    with pytest.raises(ValueError):reserve(p)
    p.write_text(json.dumps([{'run':'other','reserved_usd':80}]))
    with pytest.raises(ValueError):reserve(p)


def test_bundle_rejects_extra_gpus_or_unvalidated_versions():
    s={'baseModel':MODEL,'acceleratorType':'NVIDIA_B200_180GB','acceleratorCount':4,
       'deploymentShapeVersion':DEPLOY_SHAPE}
    t={'validated':True,'snapshot':dict(s)};d={'validated':True,'snapshot':dict(s)}
    assert validate_bundle(t,d)==104
    d['snapshot']['acceleratorCount']=8
    with pytest.raises(ValueError):validate_bundle(t,d)


def test_sampler_cleanup_verifies_deletion_not_just_zero_replicas(tmp_path):
    class Manager:
        deleted=False
        def get(self,_):return SimpleNamespace(state='DELETED' if self.deleted else 'READY')
        def scale_to_zero(self,_):pass
        def delete(self,_):self.deleted=True
    assert cleanup_deployment(Manager(),tmp_path,attempts=2,interval=0)
    class Broken(Manager):
        def delete(self,_):pass
    assert not cleanup_deployment(Broken(),tmp_path,attempts=2,interval=0)
