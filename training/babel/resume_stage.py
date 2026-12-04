"""Select only complete distributed Trainer checkpoints for a bounded smoke stage."""
import argparse
import json
from pathlib import Path


def select_checkpoint(output, target):
    candidates = []
    for path in Path(output).glob('checkpoint-*'):
        required = ['trainer_state.json', 'optimizer.pt', 'scheduler.pt', 'adapter_model.safetensors']
        required += [f'rng_state_{rank}.pth' for rank in range(8)]
        if not all((path / name).is_file() for name in required):
            continue
        try:
            step = json.loads((path / 'trainer_state.json').read_text())['global_step']
        except (ValueError, KeyError):
            continue
        if 0 < step < target:
            candidates.append((step, path))
    return str(max(candidates)[1]) if candidates else ''


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('output')
    p.add_argument('target', type=int)
    args = p.parse_args()
    print(select_checkpoint(args.output, args.target))
