"""Choose a bounded pilot context from actual teacher data, never silently truncate."""
import json
from pathlib import Path
from transformers import AutoTokenizer
from training.sft_data import load_tokenized


def main():
    root = Path(__file__).resolve().parents[2]
    exported = root / 'results/training_v1/sft_export'
    manifest = json.loads((exported / 'manifest.json').read_text())
    assert 50 <= manifest['accepted_episodes'] <= 100, 'Require 50–100 qualified pilot trajectories'
    tokenizer = AutoTokenizer.from_pretrained(root / '.runtime/models/Qwen3-4B-Instruct-2507', local_files_only=True)
    selected = None
    for limit in (8192, 16384):
        _, audit = load_tokenized(exported / 'train.jsonl', tokenizer, limit)
        if audit['overlength_steps'] / audit['source_steps'] <= .25:
            selected = limit
            break
    report = {'selected_max_length': selected, 'audit': audit,
              'scope': 'Context selection for a mechanics trial, not a task-success result'}
    (root / 'results/training_v1/context-profile.json').write_text(json.dumps(report, indent=2))
    if selected is None:
        raise ValueError('More than 25% of steps exceed 16k; revisit observation/context policy before GPU use')
    path = root / '.runtime/training/lora-max-length'
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(str(selected) + '\n')
    print(json.dumps({'qualified_episodes': manifest['accepted_episodes'], 'context': selected,
                      'used_steps': audit['used_steps'], 'excluded_overlength_steps': audit['overlength_steps']}), flush=True)


if __name__ == '__main__':
    main()
