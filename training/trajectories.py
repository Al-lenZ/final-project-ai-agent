"""Immutable per-decision recording and conservative, split-aware SFT export.

This is behavior distillation, not logit distillation or an RL trainer. Raw records
preserve the actual prompt at each call; SFT prompts omit provider reasoning fields.
No transport headers, credentials, or full provider response objects are recorded.
"""
from __future__ import annotations

from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import re

SPLITS = ('train', 'validation', 'test')
KNOWN_AMBIGUOUS = {'search_chain-n8-chain-s0', 'cheapest_search_to_cart-n4-diverse-s1'}
QUALITY_COUNTERS = ('action_errors', 'malformed_calls', 'ignored_calls', 'no_call_turns', 'length_stops')


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def guard_secrets(value):
    text = json.dumps(value, ensure_ascii=False)
    for key in ('SAIL_API_KEY', 'FIREWORKS_API_KEY', 'FORUM_TEST_PASSWORD',
                'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN'):
        secret = os.environ.get(key)
        if secret and len(secret) >= 8 and secret in text:
            raise ValueError(f'Configured credential detected ({key}); record blocked')
    if re.search(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bsk_[A-Za-z0-9]{16,}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----', text):
        raise ValueError('Credential-like content detected; record blocked')


def write_new(path, value):
    guard_secrets(value)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(encoded(value))


def load_split_manifest(path):
    manifest = json.loads(Path(path).read_text())
    if manifest.get('schema_version') != 1 or manifest.get('task_specs_audited') is not True:
        raise ValueError('Require schema_version=1 and audited task specifications')
    assignments, groups, entities = {}, {}, {}
    for entry in manifest['tasks']:
        task, split, group = entry['task_id'], entry['split'], entry['group_id']
        ids = entry['entity_ids']
        if not isinstance(task, str) or not task or task in assignments or task in KNOWN_AMBIGUOUS:
            raise ValueError('Duplicate, empty or known-ambiguous task ID')
        if split not in SPLITS or not isinstance(group, str) or not group:
            raise ValueError('Invalid task split/group')
        if not isinstance(ids, list) or not ids or any(not isinstance(x, str) or not x for x in ids):
            raise ValueError('Declare the target entity IDs used for split leakage checks')
        for key, seen in [(group, groups), *((entity, entities) for entity in ids)]:
            if key in seen and seen[key] != split:
                raise ValueError('Task group or target entity appears in multiple splits')
            seen[key] = split
        assignments[task] = copy.deepcopy(entry)
    if not assignments:
        raise ValueError('Empty split manifest')
    return manifest, assignments


class RecordingLLM:
    """One instance per episode. Wraps the existing LLM without changing its behavior."""

    def __init__(self, inner, directory, metadata):
        self.inner = inner
        self.directory = Path(directory)
        self.metadata = copy.deepcopy(metadata)
        self.calls = 0
        self.directory.mkdir(parents=True, exist_ok=False, mode=0o700)
        write_new(self.directory / 'episode.json', self.metadata)

    async def chat(self, model_key, messages, tools=None, **kwargs):
        self.calls += 1
        stem = f'turn_{self.calls:04d}'
        # Snapshot before awaiting the model: the agent later mutates old observations.
        request = copy.deepcopy({
            'turn': self.calls, 'model_key': model_key, 'messages': messages,
            'tools': tools or [], 'tag': kwargs.get('tag', ''),
            'decoding': kwargs.get('decoding', 'default'),
            'max_tokens': kwargs.get('max_tokens', 4096),
        })
        write_new(self.directory / (stem + '.request.json'), request)
        request_hash = digest(request)
        try:
            reply = await self.inner.chat(model_key, messages, tools=tools, **kwargs)
        except BaseException as exc:
            # Exception messages can contain credentials or transport details.
            write_new(self.directory / (stem + '.error.json'), {
                'request_sha256': request_hash, 'exception_type': type(exc).__name__,
            })
            raise
        assistant = {'role': 'assistant', 'content': reply.content or ''}
        if reply.tool_calls:
            assistant['tool_calls'] = copy.deepcopy(reply.tool_calls)
        write_new(self.directory / (stem + '.reply.json'), {
            'request_sha256': request_hash, 'assistant': assistant,
            'finish_reason': reply.finish_reason, 'served_model': reply.served_model,
            'usage_reported': reply.usage_reported,
            'input_tokens': reply.input_tokens, 'output_tokens': reply.output_tokens,
            'cost_usd': reply.cost,
        })
        return reply

    def finish(self, record):
        if record['task']['id'] != self.metadata['task_id']:
            raise ValueError('Outcome task does not match recording')
        write_new(self.directory / 'outcome.json', record)


def terminal_reward(record):
    """Prototype verifier reward; infrastructure failures are unscored, not policy failures."""
    if record.get('status') not in ('submitted', 'turn_limit'):
        return None
    check = record.get('check') or {}
    if type(check.get('success')) is not bool or type(check.get('state_success')) is not bool:
        raise ValueError('A deterministic final checker result is required')
    if check['success'] and (record['status'] != 'submitted' or not check['state_success']):
        raise ValueError('Inconsistent checker success/submission state')
    return float(check['success'])


def canonical_message(message):
    # Provider-only reasoning fields are deliberately not SFT targets or prompt fields.
    result = {key: copy.deepcopy(message[key]) for key in
              ('role', 'content', 'tool_calls', 'tool_call_id', 'name') if key in message}
    for call in result.get('tool_calls', []):
        function = call['function']
        if isinstance(function['arguments'], str):
            function['arguments'] = json.loads(function['arguments'])
        if not isinstance(function['arguments'], dict):
            raise ValueError('Tool arguments must be JSON objects')
    return result


def validate_tools(prompt, completion, tools):
    names = {tool['function']['name'] for tool in tools}
    pending = set()
    for message in prompt:
        if message['role'] == 'tool':
            call_id = message.get('tool_call_id')
            if call_id not in pending:
                raise ValueError('Tool response has no pending call')
            pending.remove(call_id)
        else:
            if pending:
                raise ValueError('Unanswered tool calls in prompt')
            for call in message.get('tool_calls', []):
                if not call.get('id') or call['id'] in pending or call['function']['name'] not in names:
                    raise ValueError('Invalid historical tool call')
                pending.add(call['id'])
    if pending:
        raise ValueError('Prompt ends with unanswered tool calls')
    calls = completion.get('tool_calls', [])
    if not calls or len(calls) != len({c.get('id') for c in calls}):
        raise ValueError('Target must contain distinct tool calls')
    for call in calls:
        if not call.get('id') or call['function']['name'] not in names:
            raise ValueError('Unknown target tool or missing call ID')


def export_sft(raw_root, split_manifest, output):
    manifest, assignments = load_split_manifest(split_manifest)
    manifest_hash = digest(manifest)
    samples = {split: [] for split in SPLITS}
    excluded = Counter()
    accepted = 0
    for episode in sorted(Path(raw_root).glob('episodes/*')):
        if not (episode / 'episode.json').exists():
            excluded['incomplete_episode_metadata'] += 1
            continue
        meta = json.loads((episode / 'episode.json').read_text())
        if meta.get('split_manifest_sha256') != manifest_hash:
            raise ValueError('Split manifest differs from collection manifest')
        assignment = assignments[meta['task_id']]
        if any(meta[k] != assignment[k] for k in ('task_id', 'split', 'group_id', 'entity_ids')):
            raise ValueError('Episode split metadata differs from manifest')
        outcome = episode / 'outcome.json'
        if not outcome.exists():
            excluded['incomplete_episode'] += 1
            continue
        record = json.loads(outcome.read_text())
        if record['task']['id'] != meta['task_id']:
            raise ValueError('Outcome task mismatch')
        if terminal_reward(record) != 1.0:
            excluded['not_verified_success'] += 1
            continue
        trace = record.get('trace') or {}
        if any(trace.get(k) != 0 for k in QUALITY_COUNTERS):
            excluded['tool_or_protocol_errors'] += 1
            continue
        requests = sorted(episode.glob('turn_*.request.json'))
        replies = sorted(episode.glob('turn_*.reply.json'))
        if not requests or len(requests) != trace.get('llm_calls') or len(replies) != len(requests):
            raise ValueError('Successful episode lacks a complete decision record')
        episode_samples = []
        for turn, request_path in enumerate(requests, 1):
            request = json.loads(request_path.read_text())
            reply_path = request_path.with_name(request_path.name.replace('.request.json', '.reply.json'))
            reply = json.loads(reply_path.read_text())
            if request['turn'] != turn or reply['request_sha256'] != digest(request):
                raise ValueError('Turn order or snapshot hash mismatch')
            prompt = [canonical_message(m) for m in request['messages']]
            completion = canonical_message(reply['assistant'])
            validate_tools(prompt, completion, request['tools'])
            row = {'prompt': prompt, 'completion': [completion], 'tools': request['tools'],
                   'task_id': meta['task_id'], 'group_id': meta['group_id'],
                   'condition': meta['condition'], 'episode_id': episode.name, 'turn': turn,
                   'source_request_sha256': digest(request)}
            guard_secrets(row)
            episode_samples.append(row)
        samples[meta['split']].extend(episode_samples)
        accepted += 1
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    hashes = {}
    for split, rows in samples.items():
        path = output / (split + '.jsonl')
        with path.open('x', encoding='utf-8') as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        path.chmod(0o600)
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    summary = {'accepted_episodes': accepted, 'excluded_episodes': dict(excluded),
               'steps_by_split': {s: len(rows) for s, rows in samples.items()},
               'split_manifest_sha256': manifest_hash, 'dataset_sha256': hashes,
               'format': 'TRL conversational prompt-completion; completion-only loss',
               'provider_reasoning_fields_removed': True, 'tokenization_validated': False,
               'max_prompt_characters': max((len(json.dumps(r['prompt'])) for xs in samples.values() for r in xs), default=0),
               'limitations': 'Successful-episode filtering is not proof every action is optimal. '
                   'Target-entity disjointness is only as complete as the declared entity IDs. '
                   'Validate the student chat template, masks, context lengths and action references before training.'}
    write_new(output / 'manifest.json', summary)
    return summary
