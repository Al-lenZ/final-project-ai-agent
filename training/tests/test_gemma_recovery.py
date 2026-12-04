import asyncio
import json
import pytest
from sameweights.llm import InfraError,BudgetExceeded
from training.scaleup.recover_gemma import RetryModelRequests,inventory


def test_transient_retry_preserves_prompt_and_bounds_attempts(tmp_path):
    class Inner:
        calls=[]
        async def chat(self,key,messages,**kwargs):
            self.calls.append(messages[0]['content'])
            messages[0]['content']='mutated'
            if len(self.calls)<3:raise InfraError('server_error',500)
            return 'ok'
    inner=Inner();delays=[]
    async def sleep(delay):delays.append(delay)
    messages=[{'role':'user','content':'original'}]
    wrapper=RetryModelRequests(inner,tmp_path/'retry.jsonl',sleep=sleep)
    assert asyncio.run(wrapper.chat('gemma',messages))=='ok'
    assert inner.calls==['original']*3 and messages[0]['content']=='original' and delays==[2,5]
    assert len((tmp_path/'retry.jsonl').read_text().splitlines())==2


@pytest.mark.parametrize('exception',[InfraError('bad request',400),BudgetExceeded('limit')])
def test_permanent_or_budget_errors_are_not_retried(tmp_path,exception):
    class Inner:
        calls=0
        async def chat(self,*args,**kwargs):self.calls+=1;raise exception
    inner=Inner()
    with pytest.raises(type(exception)):
        asyncio.run(RetryModelRequests(inner,tmp_path/'retries').chat('gemma',[]))
    assert inner.calls==1


def test_exhausted_transient_error_stops_after_three(tmp_path):
    class Inner:
        calls=0
        async def chat(self,*args,**kwargs):self.calls+=1;raise InfraError('server_error',503)
    async def sleep(_):pass
    inner=Inner()
    with pytest.raises(InfraError):asyncio.run(RetryModelRequests(inner,tmp_path/'retries',sleep=sleep).chat('g',[]))
    assert inner.calls==3


def test_recovery_keeps_model_failures_final_and_infra_unscored(tmp_path):
    def save(name,task,status,success=False):
        d=tmp_path/'episodes'/name;d.mkdir(parents=True)
        (d/'episode.json').write_text(json.dumps({'task_id':task}))
        (d/'outcome.json').write_text(json.dumps({'status':status,'task':{'n':2,'template':'price_lookup'},'check':{'success':success}}))
    save('a','model-fail','turn_limit');save('b','infra','infra')
    rows,attempts=inventory(tmp_path,{'model-fail','infra'})
    assert set(rows)=={'model-fail'} and not rows['model-fail']['success'] and attempts['infra']==1
    save('c','infra','submitted',True)
    rows,attempts=inventory(tmp_path,{'model-fail','infra'})
    assert len(rows)==2 and attempts['infra']==2
    save('d','model-fail','submitted',True)
    with pytest.raises(ValueError):inventory(tmp_path,{'model-fail','infra'})
