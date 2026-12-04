"""Completion-only tool-action tokenization. Never silently truncate a trajectory step."""
import hashlib
import json
from pathlib import Path


def tokenize_row(row, tokenizer):
    prompt = tokenizer.apply_chat_template(row['prompt'], tools=row['tools'],
                                           tokenize=True, add_generation_prompt=True)
    full = tokenizer.apply_chat_template(row['prompt'] + row['completion'], tools=row['tools'],
                                         tokenize=True, add_generation_prompt=False)
    if full[:len(prompt)] != prompt:
        raise ValueError('Chat template does not preserve the exact generation prefix')
    if len(full) <= len(prompt):
        raise ValueError('No supervised completion tokens')
    return {'input_ids': full, 'attention_mask': [1] * len(full),
            'labels': [-100] * len(prompt) + full[len(prompt):]}


def load_tokenized(path, tokenizer, max_length):
    path = Path(path)
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    samples, lengths, supervised = [], [], []
    for row in rows:
        sample = tokenize_row(row, tokenizer)
        lengths.append(len(sample['input_ids']))
        supervised.append(sum(x != -100 for x in sample['labels']))
        if len(sample['input_ids']) <= max_length:
            samples.append(sample)
    audit = {'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
             'source_steps': len(rows), 'source_episodes': len({r['episode_id'] for r in rows}),
             'source_tasks': len({r['task_id'] for r in rows}), 'used_steps': len(samples),
             'overlength_steps': len(rows) - len(samples), 'max_length': max_length,
             'lengths': lengths, 'supervised_tokens_per_step': supervised,
             'length_policy': 'Exclude overlength steps for this mechanics pilot; never truncate. '
                              'This selection is not a formal effectiveness dataset.'}
    if not samples:
        raise ValueError('No complete examples fit the chosen context length')
    return samples, audit


class CompletionCollator:
    def __init__(self, pad_token_id):
        self.pad_token_id = pad_token_id

    def __call__(self, features):
        import torch
        length = max(len(f['input_ids']) for f in features)
        return {key: torch.tensor([f[key] + [pad] * (length - len(f[key])) for f in features])
                for key, pad in [('input_ids', self.pad_token_id), ('attention_mask', 0), ('labels', -100)]}
