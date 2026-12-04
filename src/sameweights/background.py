"""Sail Flex Responses adapter; existing Balanced chat routes are unchanged.

Qwen is Flex-only. Persist accepted response IDs and poll the same request after
transport errors; a polling timeout must never cause a second generation request.
Full message history is converted because Sail does not support previous_response_id.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import openai


def response_input(messages: list[dict]) -> list[dict]:
    items = []
    for m in messages:
        role = m['role']
        if role == 'tool':
            items.append({'type': 'function_call_output', 'call_id': m['tool_call_id'], 'output': m.get('content') or ''})
            continue
        if role == 'assistant':
            reasoning = m.get('reasoning_content') or m.get('reasoning')
            if reasoning:
                items.append({'type': 'reasoning', 'summary': [{'type': 'summary_text', 'text': reasoning}]})
            if m.get('content'):
                items.append({'role': 'assistant', 'content': m['content']})
            for c in m.get('tool_calls') or []:
                fn = c['function']
                items.append({'type': 'function_call', 'call_id': c['id'], 'name': fn['name'], 'arguments': fn['arguments']})
        else:
            items.append({'role': role, 'content': m.get('content') or ''})
    return items


def chat_result(data: dict) -> dict:
    texts, reasoning, calls = [], [], []
    for item in data.get('output') or []:
        kind = item.get('type')
        if kind == 'function_call':
            calls.append({'id': item['call_id'], 'type': 'function', 'function': {
                'name': item['name'], 'arguments': item['arguments']}})
        elif kind == 'message':
            texts.extend(c['text'] for c in item.get('content', []) if c.get('type') == 'output_text')
        elif kind == 'reasoning':
            reasoning.extend(c['text'] for c in item.get('summary', []) if c.get('text'))
            reasoning.extend(c['text'] for c in item.get('content', []) if c.get('text'))
    usage = data.get('usage') or {}
    finish = 'length' if data.get('status') == 'incomplete' else ('tool_calls' if calls else 'stop')
    return {'model': data.get('model'), 'choices': [{'finish_reason': finish, 'message': {
                'content': '\n'.join(texts), 'reasoning_content': '\n'.join(reasoning), 'tool_calls': calls}}],
            'usage': ({'prompt_tokens': usage.get('input_tokens', 0), 'completion_tokens': usage.get('output_tokens', 0),
                       'prompt_tokens_details': usage.get('input_tokens_details') or {},
                       'completion_tokens_details': usage.get('output_tokens_details') or {}} if usage else {}),
            '_background_status': data.get('status'), '_background_id': data.get('id'),
            '_background_error': data.get('error')}


async def background_completion(client, chat_kwargs: dict, state_root: Path, tag: str) -> dict:
    request = {'model': chat_kwargs['model'], 'input': response_input(chat_kwargs['messages']),
               'background': True, 'max_output_tokens': chat_kwargs.get('max_completion_tokens', 8192),
               'metadata': {'completion_window': 'flex'}}
    if chat_kwargs.get('tools'):
        request['tools'] = [{'type': 'function', **t['function']} for t in chat_kwargs['tools']]
    for key in ('temperature', 'top_p'):
        if key in chat_kwargs: request[key] = chat_kwargs[key]
    if 'tool_choice' in chat_kwargs:
        choice = chat_kwargs['tool_choice']
        request['tool_choice'] = ({'type': 'function', 'name': choice['function']['name']}
                                  if isinstance(choice, dict) and 'function' in choice else choice)
    # The per-episode tag includes rep; independent repetitions must not share a response.
    key = hashlib.sha256(json.dumps({'request': request, 'tag': tag}, sort_keys=True).encode()).hexdigest()
    state_root.mkdir(parents=True, exist_ok=True)
    path = state_root / (key + '.json')
    state = json.loads(path.read_text()) if path.exists() else None
    endpoint = client.with_options(timeout=45, max_retries=3).responses
    if state is None:
        response = await endpoint.create(**request, extra_headers={'Idempotency-Key': key})
        data = response.model_dump()
        state = {'response_id': data['id'], 'tag': tag, 'response': data}
        path.write_text(json.dumps(state) + '\n')
    else:
        data = state['response']
    terminal = {'completed', 'incomplete', 'failed', 'cancelled'}
    while data.get('status') not in terminal:
        await asyncio.sleep(3)
        # Retrieving an accepted ID never submits a new generation.
        try:
            response = await endpoint.retrieve(state['response_id'])
        except (openai.APIConnectionError, openai.APITimeoutError):
            await asyncio.sleep(10)
            continue
        except openai.APIStatusError as exc:
            if exc.status_code == 429 or exc.status_code >= 500:
                await asyncio.sleep(10)
                continue
            raise
        data = response.model_dump()
        state['response'] = data
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(state) + '\n'); temporary.replace(path)
    return chat_result(data)
