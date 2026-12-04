"""Behavior checks for the follow-up mechanism controls and evidence validator."""
import importlib.util
import asyncio
import json
from pathlib import Path

import pytest
from multitab.agent import BrowserAgent, MECHANISM_SYSTEM
from test_multitab import FakeTabs, make_llm, reply, run

spec = importlib.util.spec_from_file_location('review_failures', Path(__file__).parents[1] / 'scripts/review_failures.py')
review_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review_module)


def example():
    return {'primary': 'navigation_failure', 'secondary': [], 'confidence': 'medium',
            'needs_human_review': True, 'explanation': 'Repeated search failures.', 'limitations': [],
            'evidence': [{'line_start': 3, 'line_end': 3, 'quote': 'Search returned no result'}]}


def test_review_requires_verbatim_evidence():
    source = 'Outcome: wrong\n## Trajectory\nSearch returned no result\n'
    assert review_module.validate_review(json.dumps(example()), source)['primary'] == 'navigation_failure'
    bad = example(); bad['evidence'][0]['quote'] = 'Invented evidence'
    with pytest.raises(ValueError, match='exact substring'):
        review_module.validate_review(json.dumps(bad), source)


def test_review_outcome_alone_is_not_causal_evidence():
    source = 'Outcome: wrong\n## Trajectory\nSearch returned no result\n'
    bad = example(); bad['evidence'] = [{'line_start': 1, 'line_end': 1, 'quote': 'Outcome: wrong'}]
    with pytest.raises(ValueError, match='causal evidence'):
        review_module.validate_review(json.dumps(bad), source)


@pytest.mark.parametrize('retain', [True, False])
def test_visibility_toggle_preserves_current_batch_but_drops_prior_untouched_tabs(tmp_path, retain):
    llm, client = make_llm(tmp_path, [
        reply(('open_tab', {'url': 'http://localhost:7770/a'}), ('open_tab', {'url': 'http://localhost:7770/b'})),
        reply(('goto', {'tab': 'tab-2', 'url': 'http://localhost:7770/c'})),
        reply(('submit_answer', {'answer': 'done'})),
    ])
    agent = BrowserAgent(llm, 'deepseek-flash', FakeTabs(0), 'http://localhost:7770/', 4,
                         multitab=True, system=MECHANISM_SYSTEM, retain_tab_observations=retain)
    run(agent.run('task'))
    at_two = '\n'.join(m.get('content', '') for m in client.requests[1] if m['role'] == 'user')
    assert '[tab-2] page at http://localhost:7770/a' in at_two
    assert '[tab-3] page at http://localhost:7770/b' in at_two
    at_three = '\n'.join(m.get('content', '') for m in client.requests[2] if m['role'] == 'user')
    assert ('[tab-3] page at http://localhost:7770/b' in at_three) == retain
    assert '[tab-2] page at http://localhost:7770/c' in at_three
    assert (agent.trace.prior_tab_observations_dropped > 0) == (not retain)
    assert (agent.trace.prior_tab_observations_retained > 0) == retain


@pytest.mark.parametrize('parallel', [True, False])
def test_execution_toggle_changes_overlap_without_changing_within_tab_order(tmp_path, parallel):
    class RecordingTabs(FakeTabs):
        active = 0
        peak = 0
        async def act(self, *args):
            self.active += 1
            self.peak = max(self.peak, self.active)
            try:
                return await super().act(*args)
            finally:
                self.active -= 1
    llm, _ = make_llm(tmp_path, [])
    tabs = RecordingTabs(.01)
    agent = BrowserAgent(llm, 'deepseek-flash', tabs, 'http://localhost:7770/', 4,
                         multitab=True, parallel_tabs=parallel, canonical_observation_order=True)
    async def check():
        for _ in range(2): await tabs.open_tab('http://localhost:7770/')
        agent.current='tab-1'
        _, touched = await agent._execute([
            ('a', 'click', {'tab':'tab-2','ref':'a'}),
            ('b', 'click', {'tab':'tab-1','ref':'b'}),
            ('c', 'click', {'tab':'tab-2','ref':'c'}),
        ])
        assert touched == ['tab-1', 'tab-2']
    run(check())
    assert tabs.peak == (2 if parallel else 1)
    assert agent.trace.max_concurrent_browser_actions == tabs.peak
    assert [x[1] for x in tabs.log if x[0]=='tab-2'] == ['click','click']


def test_qwen_uses_background_flex_without_changing_existing_model_tier(tmp_path, monkeypatch):
    from test_offline import FakeClient, reply as api_reply
    from sameweights.llm import LLM, BudgetLedger
    from sameweights.providers import PROVIDERS
    client=FakeClient([api_reply(),api_reply()])
    requests=[]
    async def background(_client, kwargs, state_root, tag):
        requests.append(kwargs)
        return api_reply()
    monkeypatch.setattr('sameweights.background.background_completion',background)
    llm=LLM(PROVIDERS['sail'],client,BudgetLedger(tmp_path/'ledger.jsonl',{'sail':1}))
    run(llm.chat('qwen',[{'role':'user','content':'test'}]))
    run(llm.chat('deepseek-flash',[{'role':'user','content':'test'}]))
    assert requests[0]['extra_headers']['X-Sail-Completion-Window']=='flex'
    assert client.requests[0]['extra_headers']['X-Sail-Completion-Window']=='balanced'


def test_responses_adapter_roundtrips_tools_and_usage():
    from sameweights.background import response_input, chat_result
    source=[{'role':'user','content':'task'},
            {'role':'assistant','content':'','tool_calls':[{'id':'c1','function':{'name':'goto','arguments':'{"url":"x"}'}}]},
            {'role':'tool','tool_call_id':'c1','content':'done'}]
    items=response_input(source)
    assert items[1]=={'type':'function_call','call_id':'c1','name':'goto','arguments':'{"url":"x"}'}
    assert items[2]=={'type':'function_call_output','call_id':'c1','output':'done'}
    result=chat_result({'id':'r1','model':'qwen','status':'incomplete','usage':{
        'input_tokens':123,'output_tokens':45,'input_tokens_details':{'cached_tokens':10}},
        'output':[{'type':'function_call','call_id':'c2','name':'submit_answer','arguments':'{}'}]})
    assert result['choices'][0]['finish_reason']=='length'
    assert result['choices'][0]['message']['tool_calls'][0]['id']=='c2'
    assert result['usage']['prompt_tokens']==123 and result['usage']['completion_tokens']==45
    assert result['usage']['prompt_tokens_details']['cached_tokens']==10


def test_background_resume_retrieves_same_id_without_second_create(tmp_path):
    from sameweights.background import background_completion
    class Response:
        def model_dump(self):return {'id':'existing','model':'qwen','status':'completed','output':[],
                                     'usage':{'input_tokens':1,'output_tokens':1}}
    class Client:
        creates=0
        def __init__(self):self.responses=self
        def with_options(self,**kwargs):return self
        async def create(self,**kwargs):self.creates+=1;return Response()
    c=Client(); kwargs={'model':'qwen','messages':[{'role':'user','content':'test'}]}
    run(background_completion(c,kwargs,tmp_path,'episode:r0'))
    run(background_completion(c,kwargs,tmp_path,'episode:r0'))
    assert c.creates==1
    run(background_completion(c,kwargs,tmp_path,'episode:r1'))
    assert c.creates==2


def test_factorial_recovers_known_main_effects_and_interaction():
    from multitab.followup import factorial, MECHANISM_SETTINGS
    # cs=0, cp=2, rs=4, rp=10: retention main=6, execution main=4, interaction=4.
    rows=[{'task':{'id':tid},'condition':c,'trace':{'example':v},'_success':False}
          for tid in ('a','b') for c,v in zip(MECHANISM_SETTINGS,(4,10,0,2)) for _ in range(3)]
    effects=factorial(rows,'example')
    for key,want in [('retention_main',6),('parallel_execution_main',4),('interaction',4)]:
        assert effects[key]=={'point':want,'lo':want,'hi':want,'instances':2}


def test_prespecified_sensitivity_keeps_primary_and_removes_only_ambiguous_chain():
    from multitab.followup import analysis_sets
    rows=[{'task':{'id':tid}} for tid in ('search_chain-n8-chain-s0','price_lookup-n4-similar-s0')]
    sets=analysis_sets(rows)
    assert sets['all28']==rows
    assert sets['sensitivity27']==[rows[1]]


def test_background_poll_transport_error_does_not_resubmit_generation(tmp_path, monkeypatch):
    import httpx
    import openai
    from sameweights import background
    class Response:
        def __init__(self,status):self.status=status
        def model_dump(self):return {'id':'accepted','model':'qwen','status':self.status,'output':[],
                                     'usage':{'input_tokens':1,'output_tokens':1} if self.status=='completed' else None}
    class Client:
        creates=0;polls=0
        def __init__(self):self.responses=self
        def with_options(self,**kwargs):return self
        async def create(self,**kwargs):self.creates+=1;return Response('queued')
        async def retrieve(self,response_id):
            assert response_id=='accepted';self.polls+=1
            if self.polls==1:raise openai.APIConnectionError(request=httpx.Request('GET','https://example.test'))
            return Response('completed')
    async def no_wait(_):pass
    monkeypatch.setattr(background.asyncio,'sleep',no_wait)
    client=Client()
    result=run(background.background_completion(client,{'model':'qwen','messages':[]},tmp_path,'r0'))
    assert result['_background_status']=='completed'
    assert client.creates==1 and client.polls==2


def test_sail_review_input_guard_blocks_credentials(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    from review_failures_sail import check_payload
    monkeypatch.setenv('SAIL_API_KEY','test-secret-value-12345')
    with pytest.raises(ValueError,match='not sent'):
        check_payload('Benchmark text contains test-secret-value-12345')
    with pytest.raises(ValueError,match='not sent'):
        check_payload('A'+'KIA'+'X'*16)


def test_sail_review_input_guard_accepts_benchmark_text(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    from review_failures_sail import check_payload
    check_payload('Task: post P123: $4.99 on the local test forum; source line 12.')


def test_publication_blocks_a_configured_secret_in_staged_blob(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    import finalize_followup
    monkeypatch.chdir(tmp_path)
    subprocess.run(['git','init','-q'],check=True)
    (tmp_path/'.env').write_text('SAIL_API_KEY=private-test-key-56789\n')
    (tmp_path/'result.txt').write_text('accidental private-test-key-56789')
    subprocess.run(['git','add','result.txt'],check=True)
    with pytest.raises(AssertionError,match='Credential value found'):
        finalize_followup.scan_index({'stage_paths':['result.txt']})


def test_publication_blocks_raw_results_even_if_listed_in_plan(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    import finalize_followup
    monkeypatch.chdir(tmp_path)
    subprocess.run(['git','init','-q'],check=True)
    (tmp_path/'results').mkdir()
    (tmp_path/'results/raw.json').write_text('{}')
    subprocess.run(['git','add','results/raw.json'],check=True)
    with pytest.raises(AssertionError,match='Unapproved or ignored path'):
        finalize_followup.scan_index({'stage_paths':['results/raw.json']})


def test_publication_blocks_changes_to_original_scientific_table(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    import finalize_followup
    monkeypatch.chdir(tmp_path)
    old='## Main result\n| Model | Success |\n|---|---|\n| original | 80% |\n\n## Findings\n'
    (tmp_path/'README.md').write_text(old.replace('80%','90%'))
    monkeypatch.setattr(finalize_followup,'git',lambda *args:old)
    with pytest.raises(AssertionError,match='original scientific table changed'):
        finalize_followup.verify_old_tables('baseline')


def test_retry_snapshot_preserves_originals_and_refuses_overwrite(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    from followup_local import archive_attempt
    source=tmp_path/'episodes';source.mkdir()
    (source/'case.json').write_text('{"status":"turn_limit"}')
    destination=tmp_path/'attempt_2'
    archive_attempt(source,destination)
    (source/'case.json').write_text('{"status":"infra"}')
    assert (destination/'case.json').read_text()=='{"status":"turn_limit"}'
    with pytest.raises(AssertionError,match='already exists'):
        archive_attempt(source,destination)


def test_recovery_uses_actual_tool_errors_regardless_of_success(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    from recover_followup import infrastructure_hits
    for success in (True,False):
        r={'check':{'success':success},'messages':[{'role':'tool','content':'Error: net::ERR_CONNECTION_REFUSED'}]}
        assert infrastructure_hits(r)==['ERR_CONNECTION_REFUSED']
    assert not infrastructure_hits({'messages':[{'role':'assistant','content':'Maybe ERR_CONNECTION_REFUSED?'}]})
    assert not infrastructure_hits({'messages':[{'role':'tool','content':'Error: locator did not match any element'}]})


def test_runtime_sensitivity_excludes_pairs_across_browser_distributions(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    from analyze_runtime_sensitivity import contrasts
    rows=[];old=set()
    for task in ('mixed','same'):
        for c,success,wall in [('mechanism_retain_serial',False,20),('mechanism_retain_parallel',True,10)]:
            rows.append({'task':{'id':task},'condition':c,'rep':0,'model':'deepseek-flash','_success':success,'wall_s':wall})
            if task=='same' or c.endswith('_serial'):old.add(f'{task}__{c}__deepseek-flash__r0.json')
    effects=contrasts(rows,old)
    assert effects['parallel_with_retention / success']['instances']==1
    assert effects['parallel_with_retention / success']['within_distribution_rep_pairs']==1
    assert effects['parallel_with_retention / success']['point']==100
    assert effects['parallel_with_retention / wall_s']['point']==pytest.approx(.5)


def test_review_reply_cap_increases_only_after_provider_truncation(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    from review_failures_sail import reply_limit, CAP
    assert reply_limit(None)==16384
    assert reply_limit({'finish_reason':'stop'})==16384
    assert reply_limit({'finish_reason':'length'})==65536
    assert CAP==8
