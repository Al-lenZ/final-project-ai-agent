import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import pytest
from training.fireworks.resource_policy import MODEL, validate_plan

folder=Path(__file__).parents[1]/'fireworks'
sys.path.insert(0,str(folder))
spec=importlib.util.spec_from_file_location('bounded_b200',folder/'bounded_b200.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)


def test_b200_requires_optin_and_has_no_sampler():
    shape={'baseModel':MODEL,'acceleratorType':'NVIDIA_B200_180GB','acceleratorCount':4,'validated':True}
    with pytest.raises(ValueError):validate_plan(shape,run_hours=.5)
    assert validate_plan(shape,run_hours=.5,allow_b200=True)['hourly_usd']==52
    with pytest.raises(ValueError):validate_plan(shape,shape,run_hours=.5,allow_b200=True)
    with pytest.raises(ValueError):validate_plan(shape,run_hours=4,allow_b200=True)


def test_budget_reserves_uncertain_cost_and_prevents_repeat(tmp_path):
    p=tmp_path/'ledger.json'
    b.reserve(p,'a')
    with pytest.raises(ValueError):b.reserve(p,'a')
    b.reserve(p,'b');b.reserve(p,'c')
    with pytest.raises(ValueError):b.reserve(p,'d')
    assert sum(x['reserved_usd'] for x in json.loads(p.read_text()))==180


def test_cleanup_requires_actual_confirmation(tmp_path):
    class Manager:
        def __init__(self):self.n=0
        def try_get(self,job):return None if self.n else {'state':'JOB_STATE_RUNNING'}
        def delete(self,job):self.n+=1
    assert b.delete_confirmed(Manager(),'own-id',tmp_path,attempts=2,interval=0)
    class Broken(Manager):
        def delete(self,job):pass  # SDK may swallow a deletion error.
    assert not b.delete_confirmed(Broken(),'own-id',tmp_path,attempts=2,interval=0)


def test_watchdog_terminates_real_child_process():
    worker=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'],start_new_session=True)
    try:
        b.stop_worker(worker)
        assert worker.poll() is not None
        b.stop_worker(worker)  # A second cleanup remains harmless.
    finally:
        if worker.poll() is None:
            worker.kill();worker.wait()
