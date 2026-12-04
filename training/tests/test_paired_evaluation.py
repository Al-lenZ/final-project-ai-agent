import json
from types import SimpleNamespace
from training.evaluation import paired

def test_selection_is_stratified_deterministic_and_ignores_non_test_rows():
    tasks=[];assignment={}
    for family in ('price_lookup','add_to_cart','unit_cost','price_threshold','cheapest_k_cart','budget_subset_cart'):
        for split in ('train','validation','test'):
            for n in ((1,2,4,8) if family in ('price_lookup','add_to_cart') else (2,4,8)):
                for i in range(3):
                    t=SimpleNamespace(id=f'{split}-{family}-{n}-{i}',template=family,n=n)
                    tasks.append(t);assignment[t.id]={'split':split}
    ids,validation=paired.select(tasks,assignment)
    assert len(ids)==len(set(ids))==24 and len(validation)==6
    assert all(assignment[i]['split']=='test' for i in ids)
    assert all(assignment[i]['split']=='validation' for i in validation)
    assert paired.select(list(reversed(tasks)),assignment)==(ids,validation)
    assert {sum(next(t for t in tasks if t.id==i).template==f for i in ids) for f in {t.template for t in tasks}}=={4}

def test_paired_metric_keeps_infrastructure_separate(tmp_path,monkeypatch):
    monkeypatch.setattr(paired,'OUT',tmp_path)
    (tmp_path/'plan.json').write_text(json.dumps({'test_ids':['win','loss','infra','missing']}))
    for arm,values in {'base':[False,True,False],'sft':[True,False,True]}.items():
        for tid,success in zip(['win','loss','infra'],values):
            p=tmp_path/arm/'test'/tid;p.mkdir(parents=True)
            (p/'outcome.json').write_text(json.dumps({'task':{'template':'f','n':2},'status':'infra' if arm=='base' and tid=='infra' else 'submitted','check':{'success':success}}))
    paired.summarize();r=json.loads((tmp_path/'summary.json').read_text())
    assert r['assigned_pairs']==4 and r['valid_pairs']==2
    assert r['sft_only']==r['base_only']==1 and r['paired_delta']==0 and r['mcnemar_exact_p']==1
    assert r['arms']['base']['statuses']['infra']==1

def test_delete_recently_used_deployment_uses_provider_flag_and_verifies(monkeypatch):
    from training.evaluation import controller
    name='accounts/test/deployments/owned-evaluation'
    calls=[]
    def fake_api(path,method='GET',body=None):
        calls.append((method,path))
        if method=='DELETE':
            assert path==name+'?ignoreChecks=true'
            return {}
        assert path==name
        return {'state':'READY' if len(calls)==1 else 'DELETED'}
    monkeypatch.setattr(controller,'api',fake_api)
    monkeypatch.setattr(controller.time,'sleep',lambda seconds:None)
    assert controller.delete(name)['confirmed']
    assert calls==[('GET',name),('DELETE',name+'?ignoreChecks=true'),('GET',name)]
