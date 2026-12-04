import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from training.collect import validate_release
from training.trajectories import (
    QUALITY_COUNTERS, RecordingLLM, digest, export_sft, load_split_manifest, terminal_reward,
)


def manifest_file(tmp_path):
    manifest = {'schema_version': 1, 'task_specs_audited': True, 'tasks': [
        {'task_id': 'new-train', 'split': 'train', 'group_id': 'group-a', 'entity_ids': ['product-a']},
        {'task_id': 'new-test', 'split': 'test', 'group_id': 'group-b', 'entity_ids': ['product-b']},
    ]}
    path = tmp_path / 'splits.json'
    path.write_text(json.dumps(manifest))
    return path, manifest


def reply():
    return SimpleNamespace(content='', tool_calls=[{'id': 'c1', 'type': 'function',
        'function': {'name': 'submit_answer', 'arguments': '{"answer":"ok"}'}}],
        finish_reason='tool_calls', served_model='mock', usage_reported=True,
        input_tokens=10, output_tokens=4, cost=0.0)


class FakeLLM:
    calls = 0

    async def chat(self, model, messages, **kwargs):
        self.calls += 1
        return reply()


TOOLS = [{'type': 'function', 'function': {'name': 'submit_answer',
          'parameters': {'type': 'object', 'properties': {'answer': {'type': 'string'}}}}}]


def save_episode(tmp_path, manifest, task_id='new-train', success=True):
    assignment = next(t for t in manifest['tasks'] if t['task_id'] == task_id)
    recorder = RecordingLLM(FakeLLM(), tmp_path / 'raw/episodes' / task_id, {
        **assignment, 'condition': 'multitab_parallel', 'split_manifest_sha256': digest(manifest),
    })
    messages = [{'role': 'user', 'content': 'Visible page before action'}]
    asyncio.run(recorder.chat('teacher', messages, tools=TOOLS))
    recorder.finish({'task': {'id': task_id}, 'status': 'submitted',
        'check': {'success': success, 'state_success': success},
        'trace': {'llm_calls': 1, **{k: 0 for k in QUALITY_COUNTERS}}})
    return recorder, messages


def test_prompt_snapshot_survives_agent_history_mutation(tmp_path):
    _, manifest = manifest_file(tmp_path)
    recorder, messages = save_episode(tmp_path, manifest)
    messages[0]['content'] = 'FUTURE PAGE / superseded'
    saved = json.loads((recorder.directory / 'turn_0001.request.json').read_text())
    assert saved['messages'][0]['content'] == 'Visible page before action'
    assert 'FUTURE PAGE' not in json.dumps(saved)


def test_export_retains_split_and_only_verified_success(tmp_path):
    path, manifest = manifest_file(tmp_path)
    save_episode(tmp_path, manifest)
    save_episode(tmp_path, manifest, 'new-test', success=False)
    result = export_sft(tmp_path / 'raw', path, tmp_path / 'dataset')
    assert result['steps_by_split'] == {'train': 1, 'validation': 0, 'test': 0}
    assert result['excluded_episodes'] == {'not_verified_success': 1}
    row = json.loads((tmp_path / 'dataset/train.jsonl').read_text())
    assert row['completion'][0]['tool_calls'][0]['function']['arguments'] == {'answer': 'ok'}
    assert 'check' not in row and 'success' not in json.dumps(row['prompt'])


def test_reject_entity_leakage_between_splits(tmp_path):
    path, manifest = manifest_file(tmp_path)
    manifest['tasks'][1]['entity_ids'] = ['product-a']
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='multiple splits'):
        load_split_manifest(path)


def test_reject_tampered_snapshot(tmp_path):
    path, manifest = manifest_file(tmp_path)
    recorder, _ = save_episode(tmp_path, manifest)
    p = recorder.directory / 'turn_0001.request.json'
    row = json.loads(p.read_text()); row['messages'][0]['content'] = 'future state'
    p.write_text(json.dumps(row))
    with pytest.raises(ValueError, match='hash mismatch'):
        export_sft(tmp_path / 'raw', path, tmp_path / 'dataset')
    assert not (tmp_path / 'dataset').exists()


def test_preempted_empty_episode_is_excluded(tmp_path):
    path, manifest = manifest_file(tmp_path)
    save_episode(tmp_path, manifest)
    (tmp_path / 'raw/episodes/preempted-before-metadata').mkdir()
    result = export_sft(tmp_path / 'raw', path, tmp_path / 'dataset')
    assert result['accepted_episodes'] == 1
    assert result['excluded_episodes']['incomplete_episode_metadata'] == 1


def test_secret_blocked_before_provider_call_or_prompt_write(tmp_path, monkeypatch):
    monkeypatch.setenv('SAIL_API_KEY', 'private-fixture-key-7654321')
    inner = FakeLLM()
    recorder = RecordingLLM(inner, tmp_path / 'episode', {'task_id': 'fake'})
    with pytest.raises(ValueError, match='credential'):
        asyncio.run(recorder.chat('teacher', [{'role': 'user', 'content': 'private-fixture-key-7654321'}]))
    assert inner.calls == 0
    assert not list(recorder.directory.glob('*.request.json'))


def test_collection_release_requires_authorization_and_budget_reserve():
    release = {'parallel_collection_authorized': True, 'maximum_training_sail_usd': 100,
               'initial_acquisition_cap_usd': 5, 'cumulative_sail_ceiling_usd': 200,
               'prior_cumulative_sail_usd': 30, 'original_evaluation_reserved_usd': 70}
    validate_release(release)
    with pytest.raises(ValueError, match='authorized'):
        validate_release({**release, 'parallel_collection_authorized': False})
    with pytest.raises(ValueError, match='budget'):
        validate_release({**release, 'original_evaluation_reserved_usd': 101})


def test_reward_excludes_infrastructure_and_requires_submission():
    assert terminal_reward({'status': 'crashed'}) is None
    assert terminal_reward({'status': 'turn_limit', 'check': {'success': False, 'state_success': True}}) == 0
    with pytest.raises(ValueError, match='Inconsistent'):
        terminal_reward({'status': 'turn_limit', 'check': {'success': True, 'state_success': True}})


def test_real_agent_observation_replacement_does_not_destroy_recorded_input(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / 'tests'))
    from test_multitab import FakeTabs, make_llm, reply as fake_reply
    from multitab.agent import BrowserAgent
    llm, client = make_llm(tmp_path, [
        fake_reply(('goto', {'url': 'http://localhost:7770/next'})),
        fake_reply(('submit_answer', {'answer': 'ok'})),
    ])
    recorder = RecordingLLM(llm, tmp_path / 'recorded', {'task_id': 'fake'})
    agent = BrowserAgent(recorder, 'deepseek-flash', FakeTabs(0), 'http://localhost:7770/', max_turns=2)
    outcome = asyncio.run(agent.run('Read the page'))
    assert outcome.status == 'submitted'
    first = json.loads((recorder.directory / 'turn_0001.request.json').read_text())
    second = json.loads((recorder.directory / 'turn_0002.request.json').read_text())
    assert first['messages'] == client.requests[0]
    assert second['messages'] == client.requests[1]
    assert 'superseded' not in json.dumps(first['messages'])
    assert 'superseded' in json.dumps(second['messages'])
    assert '/next' not in json.dumps(first['messages'])
