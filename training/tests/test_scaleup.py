import asyncio
import json
from pathlib import Path
import random

import pytest
from training.scaleup.tasks import build, make_task, FAMILIES
from training.scaleup.collect import DurableLedger, BOUND
from training.scaleup.export_fireworks import convert
from training.trajectories import load_split_manifest
from multitab.tasks import check_read, check_write
from sameweights.llm import BudgetExceeded


def products(n=240):
    return [{'name':f'Product {i}', 'url':f'http://localhost:7770/product-{i}.html','price':1+i*.37,'query':'product','simple':True,'rating':None,'options':None,'option_target':None} for i in range(n)]


def test_generated_curriculum_has_disjoint_entities_and_no_answer_exposure(tmp_path):
    audit=build(products(),tmp_path,per_family={'train':15,'validation':12,'test':12})
    _,assign=load_split_manifest(tmp_path/'tasks/splits.json')
    rows=[json.loads(s) for s in (tmp_path/'tasks/tasks.jsonl').read_text().splitlines()]
    assert len(rows)==len(assign)==234
    assert set(r['template'] for r in rows)==set(FAMILIES)
    assert all('answer' not in r['instruction'] for r in rows)
    assert sum(audit['entity_counts'].values())==240


def test_cart_selection_ties_and_threshold_are_explicit():
    ps=products(4)
    ps[0]['price']=ps[1]['price']=1.
    t=make_task('cheapest_k_cart',ps,'train',1,random.Random(2))
    assert t.extra['expected_cart'][0]['name']=='Product 0'
    assert 'Break equal-price ties' in t.instruction
    t=make_task('budget_subset_cart',ps,'train',1,random.Random(2))
    assert len(t.extra['expected_cart'])<4
    wanted=[{'name':x['name'],'qty':1} for x in t.extra['expected_cart']]
    assert check_write(t,wanted,'[]')['success']
    assert not check_write(t,wanted[1:],'[]')['success']


def test_unit_cost_and_threshold_checker_detect_wrong_answers():
    for family in ('unit_cost','price_threshold'):
        t=make_task(family,products(4),'train',1,random.Random(2))
        right={str(i):p['answer'] for i,p in enumerate(t.products,1)}
        assert check_read(t,json.dumps(right))['success']
        right['1']+=.01
        assert not check_read(t,json.dumps(right))['success']


def test_durable_budget_crash_and_concurrent_reservations(tmp_path):
    path=tmp_path/'ledger.jsonl'
    ledger=DurableLedger(path,{'sail':1})
    async def call(settle):
        tok=BOUND.set(.6)
        try:
            ledger.reserve('sail',.01)
            await asyncio.sleep(0)
            if settle:ledger.settle('sail',.01,{'cost':.1,'usage_reported':True})
        finally:BOUND.reset(tok)
    async def run():
        results=await asyncio.gather(call(False),call(True),return_exceptions=True)
        assert sum(isinstance(r,BudgetExceeded) for r in results)==1
    asyncio.run(run())
    assert DurableLedger(path,{'sail':1}).spent['sail']==pytest.approx(.6)
    ledger.reserve('sail',.2);ledger.settle('sail',.2,{'cost':.05,'usage_reported':True})
    assert DurableLedger(path,{'sail':1}).spent['sail']==pytest.approx(.65)


def test_fireworks_export_masks_history():
    row={'prompt':[{'role':'user','content':'task'},{'role':'assistant','content':'old decision'},{'role':'user','content':'new observation'}], 'completion':[{'role':'assistant','content':'new decision','tool_calls':[{'id':'c1','type':'function','function':{'name':'submit_answer','arguments':{'answer':'done'}}}]}], 'tools':[{'type':'function','function':{'name':'submit_answer','parameters':{'type':'object','properties':{'answer':{'type':'string'}}}}}]}
    got=convert(row)
    assert got['messages'][1]['weight']==0
    assert got['messages'][-1]['weight']==1
    assert 'weight' not in row['prompt'][1]


def test_fireworks_policy_blocks_public_b200_and_budget_overrun():
    from training.fireworks.resource_policy import validate_plan,MODEL
    shape={'baseModel':MODEL,'acceleratorType':'NVIDIA_B200_180GB','acceleratorCount':4,'validated':True}
    with pytest.raises(ValueError):validate_plan(shape,run_hours=.1)
    shape.update(acceleratorType='NVIDIA_H200_141GB',acceleratorCount=1)
    assert validate_plan(shape,run_hours=10)['hourly_usd']==8
    with pytest.raises(ValueError):validate_plan(shape,run_hours=23)
    shape['validated']=False
    with pytest.raises(ValueError):validate_plan(shape,run_hours=1)
