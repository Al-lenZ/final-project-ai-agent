"""Regression checks for controls used in the supplemental experiments."""
from multitab.agent import BrowserAgent, MULTITAB_PARALLEL_SYSTEM, SEQUENTIAL_BATCH_SYSTEM
from multitab.ledger import Ledger
from test_multitab import FakeTabs, make_llm, reply, run
import json
from pathlib import Path
import pytest


def test_single_tab_batch_allows_eight_calls_but_cannot_open_tabs(tmp_path):
    llm, client = make_llm(tmp_path, [
        reply(*[("click", {"ref": f"e{i}"}) for i in range(9)]),
        reply(("submit_answer", {"answer": "done"})),
    ])
    tabs = FakeTabs(delay=0)
    agent = BrowserAgent(llm, 'deepseek-flash', tabs, 'http://localhost:7770/', 3,
                         system=SEQUENTIAL_BATCH_SYSTEM, max_actions_per_turn=8)
    result = run(agent.run('task'))
    assert result.status == 'submitted'
    assert len(tabs.log) == 8 and len(tabs.tabs) == 1
    assert [x[0] for x in tabs.log] == ['tab-1'] * 8
    assert agent.trace.ignored_calls == 1
    assert not any(t['function']['name'] == 'open_tab' for t in agent.tools)
    assert 'at most 8' in next(m['content'] for m in client.requests[1]
                              if m.get('tool_call_id') == 'c8')


def test_equal_action_budget_blocks_extra_batched_actions(tmp_path):
    llm, _ = make_llm(tmp_path, [
        reply(("click", {"ref": "e1"}), ("click", {"ref": "e2"}), ("click", {"ref": "e3"})),
        reply(("submit_answer", {"answer": "done"})),
    ])
    tabs = FakeTabs(delay=0)
    agent = BrowserAgent(llm, 'deepseek-flash', tabs, 'http://localhost:7770/', 3,
                         max_actions_per_turn=8, max_browser_actions=2)
    result = run(agent.run('task'))
    assert result.status == 'submitted'
    assert len(tabs.log) == 2 and agent.trace.browser_actions == 2
    assert agent.trace.action_errors == 1


def test_strong_parallel_prompt_and_ledger_are_both_active(tmp_path):
    llm, _ = make_llm(tmp_path, [])
    agent = BrowserAgent(llm, 'deepseek-flash', FakeTabs(delay=0), 'http://localhost:7770/', 3,
                         multitab=True, system=MULTITAB_PARALLEL_SYSTEM, ledger=Ledger(['A']))
    assert 'Work in parallel whenever' in agent.system
    assert 'subtask ledger' in agent.system
    assert {'open_tab', 'ledger_update'} <= {t['function']['name'] for t in agent.tools}
    assert agent.max_actions_per_turn == 8


def test_supplement_plan_is_outcome_blind_and_reproducible(tmp_path, monkeypatch):
    from multitab.supplement import prepare
    repo = Path(__file__).resolve().parents[1]
    (tmp_path / 'data').mkdir()
    for filename in ('tasks_v3.jsonl', 'tasks_forum.jsonl'):
        (tmp_path / 'data' / filename).write_bytes((repo / 'data' / filename).read_bytes())
    monkeypatch.chdir(tmp_path)
    prepare()
    first = (tmp_path / 'data/supplement_v3.jsonl').read_bytes()
    prepare()
    assert (tmp_path / 'data/supplement_v3.jsonl').read_bytes() == first
    tasks = [json.loads(line) for line in first.splitlines()]
    assert len({t['id'] for t in tasks}) == 95
    assert len({(t['template'], t['n']) for t in tasks}) == 28
    assert {t['n'] for t in tasks} == {4, 8}


def test_resume_does_not_change_a_frozen_plan(tmp_path):
    from multitab.supplement import write_once
    path = tmp_path / 'manifest.json'
    write_once(path, 'original')
    with pytest.raises(SystemExit, match='differs from the frozen plan'):
        write_once(path, 'changed')
    assert path.read_text() == 'original'


def test_software_smoke_accepts_model_failure_but_not_missing_browser_execution():
    from multitab.supplement import CONDITIONS, software_smoke_ok
    records = [{'condition': c, '_success': i != 1, 'status': 'turn_limit' if i == 1 else 'submitted',
                'trace': {'llm_calls': 3, 'browser_actions': 3}} for i, c in enumerate(CONDITIONS)]
    assert software_smoke_ok(records)
    records[1]['trace']['browser_actions'] = 0
    assert not software_smoke_ok(records)


def test_legacy_batches_can_append_to_the_same_output_folder(tmp_path):
    from multitab.run import persist_schedule
    persist_schedule(tmp_path, {'shuffle_seed': None, 'schedule': ['batch1']})
    persist_schedule(tmp_path, {'shuffle_seed': None, 'schedule': ['batch2']})
    assert not (tmp_path / 'schedule.json').exists()


def test_frozen_schedule_cannot_be_overwritten_by_another_batch(tmp_path):
    from multitab.run import persist_schedule
    original = {'shuffle_seed': 123, 'schedule': ['batch1']}
    persist_schedule(tmp_path, original)
    persist_schedule(tmp_path, original)
    with pytest.raises(SystemExit, match='configuration differs'):
        persist_schedule(tmp_path, {'shuffle_seed': None, 'schedule': ['batch2']})
    assert json.loads((tmp_path / 'schedule.json').read_text()) == original
