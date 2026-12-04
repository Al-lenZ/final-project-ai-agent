"""Read pilot counts/cost/checkpoints without printing prompts or credentials."""
from collections import Counter
import json
from pathlib import Path

root = Path('/data/user_data/yutengz/multitab-distill-rl-20261111')
results = root / 'results/training_v1'
counts, qualified = Counter(), 0
for path in results.glob('pilot/episodes/*/outcome.json'):
    row = json.loads(path.read_text())
    counts[row['status']] += 1
    qualified += int(row['status'] == 'submitted' and row.get('check', {}).get('success') is True
                     and all(row.get('trace', {}).get(k) == 0 for k in
                             ('action_errors', 'malformed_calls', 'ignored_calls', 'no_call_turns', 'length_stops')))
ledger = results / 'sail-ledger.jsonl'
rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()] if ledger.exists() else []
report = {'episode_statuses': dict(counts), 'qualified_trajectories': qualified,
          'recorded_api_calls': len(rows), 'sail_cost_usd': round(sum(r['cost'] for r in rows), 6),
          'recorded_decisions': len(list(results.glob('pilot/episodes/*/turn_*.reply.json'))),
          'credential_file_present': (root / '.env').exists()}
for name in ('first-result', 'resume-result'):
    path = results / f'checkpoints/lora-pilot/{name}.json'
    if path.exists():
        data = json.loads(path.read_text())
        report[name] = {k: data.get(k) for k in ('stage', 'steps', 'start_step', 'loss', 'wall_s')}
path = results / 'sft_export/manifest.json'
if path.exists():
    data = json.loads(path.read_text())
    report['export'] = {k: data[k] for k in ('accepted_episodes', 'steps_by_split', 'excluded_episodes')}
print(json.dumps(report, indent=2))
