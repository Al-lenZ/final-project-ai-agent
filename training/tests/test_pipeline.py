import ast
import json
import re
import shlex

from training.babel import pipeline


def test_parallel_release_reserves_unfinished_evaluation(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setattr(pipeline, 'ROOT', tmp_path)
    (tmp_path / 'data').mkdir()
    (tmp_path / 'data/followup_v4.manifest.json').write_text(json.dumps({
        'legacy_sail_reserved_usd': 30, 'new_phase_caps_usd': {'mechanism': 14, 'qwen': 15, 'review': 8}}))
    release = pipeline.budget_release(31)
    assert release['original_evaluation_reserved_usd'] == 67
    assert release['parallel_collection_authorized'] is True
    with pytest.raises(ValueError, match='budget'):
        pipeline.budget_release(101)


def test_only_sail_credential_uses_encrypted_stdin_not_arguments(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, 'ROOT', tmp_path)
    fixture = 'dummy-sail-key-123456789'
    (tmp_path / '.env').write_text('SAIL_API_KEY=' + fixture + '\nAWS_SECRET_ACCESS_KEY=not-forwarded\nFORUM_TEST_PASSWORD=also-not-forwarded\n')
    captured = {}

    def fake_ssh(command, **kwargs):
        captured.update(command=command, **kwargs)
        return 'SECURE_CREDENTIAL_STAGED'

    monkeypatch.setattr(pipeline, 'ssh', fake_ssh)
    pipeline.stage_credential('12345')
    assert captured['input'] == 'SAIL_API_KEY=' + fixture + '\n'
    assert fixture not in captured['command']
    assert 'not-forwarded' not in captured['command'] + captured['input']
    args = shlex.split(captured['command'])
    code = args[args.index('python3') + 2]
    tree = ast.parse(code)
    check = next(node.test for node in tree.body if isinstance(node, ast.Assert))
    assert eval(compile(ast.Expression(check), '<credential-validation>', 'eval'), {'re': re, 'data': captured['input'].encode()})


def test_restart_count_is_read_from_current_job(monkeypatch):
    monkeypatch.setattr(pipeline, 'ssh', lambda _: 'JobId=12345 JobState=RUNNING Restarts=2 NodeList=babel-example')
    assert pipeline.job_state('12345') == ('RUNNING', 2)


def test_verified_export_monitors_gpu_after_cpu_requeue(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, 'ROOT', tmp_path)
    folder = tmp_path / '.runtime/training'
    folder.mkdir(parents=True)
    state = folder / 'pipeline-state.json'
    monkeypatch.setattr(pipeline, 'STATE', state)
    state.write_text(json.dumps({'collection_job': '123', 'gpu_job': '456',
                                'collection_verified_complete': True}))
    (folder / 'credential-authorization.json').write_text(json.dumps({
        'authorized': True, 'destination': 'babel:' + pipeline.REMOTE + '/.env',
        'parallel_collection_authorized': True}))
    (folder / 'site_validation_clean.json').write_text(json.dumps({
        'stage': 'passed', 'search_checks': [True] * 12,
        'cart_checks': [{'n': n} for n in (1, 2, 4)]}))
    (folder / 'collection-completion-verified.json').write_text(json.dumps({
        'dataset_hashes_verified': True, 'accepted_episodes': 60, 'used_steps': 482}))
    checked = []
    def job_state(job):
        checked.append(job)
        assert job == '456', 'Do not revisit the successfully finished CPU phase'
        return 'COMPLETED', 0
    monkeypatch.setattr(pipeline, 'job_state', job_state)
    monkeypatch.setattr(pipeline, 'submit_once', lambda *a: (_ for _ in ()).throw(AssertionError('Duplicate submission')))
    monkeypatch.setattr(pipeline, 'stage_credential', lambda *a: (_ for _ in ()).throw(AssertionError('Unexpected credential transfer')))
    pipeline.main()
    assert checked == ['456']
    assert json.loads(state.read_text())['stage'] == 'complete'


def test_finished_job_uses_accounting_after_scontrol_expiry(monkeypatch):
    def ssh(command):
        if command.startswith('scontrol'):
            raise RuntimeError('slurm_load_jobs error: Invalid job id specified')
        return '12345|FAILED|1:0|\n'
    monkeypatch.setattr(pipeline, 'ssh', ssh)
    assert pipeline.job_state('12345') == ('FAILED', 0)


def test_network_error_is_not_misreported_as_job_completion(monkeypatch):
    import pytest
    def ssh(command):
        raise RuntimeError('Connection timed out')
    monkeypatch.setattr(pipeline, 'ssh', ssh)
    with pytest.raises(RuntimeError, match='Connection timed out'):
        pipeline.job_state('12345')


def test_gpu_monitor_recovers_from_dns_without_resubmitting(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, 'STATE', tmp_path / 'state.json')
    state = {'gpu_job': '12345'}
    def disconnected(job):
        raise RuntimeError('ssh: Could not resolve hostname login2.babel.cs.cmu.edu')
    monkeypatch.setattr(pipeline, 'job_state', disconnected)
    assert pipeline.monitor_gpu_state(state) is None
    assert state['stage'] == 'monitor_connection_retrying'
    assert state['gpu_job'] == '12345'
    monkeypatch.setattr(pipeline, 'job_state', lambda job: ('RUNNING', 0))
    assert pipeline.monitor_gpu_state(state) == 'RUNNING'
    assert state['stage'] == 'eight_gpu_trial_running'
    assert 'monitor_connection_error' not in state


def test_gpu_monitor_does_not_hide_nonconnection_errors(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setattr(pipeline, 'STATE', tmp_path / 'state.json')
    def broken(job):
        raise RuntimeError('Unexpected job record')
    monkeypatch.setattr(pipeline, 'job_state', broken)
    with pytest.raises(RuntimeError, match='Unexpected job record'):
        pipeline.monitor_gpu_state({'gpu_job': '12345'})
