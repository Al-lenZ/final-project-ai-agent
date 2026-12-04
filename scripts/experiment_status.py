"""Compact progress and persistent spend; never prints messages or credentials."""
from collections import Counter
import datetime as dt
import json
import sys
from pathlib import Path

root = Path('.')
cache_path = root / '.runtime/progress-cache.json'
cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
status = root / '.runtime/experiment-status.json'
result = {'utc': dt.datetime.now(dt.timezone.utc).isoformat(),
          'state': json.loads(status.read_text()) if status.exists() else None, 'phases': {}}
legacy_path = root / 'results/supplement_v2/systems_pilot.json'
probe_path = root / 'results/supplement_probe/check.json'
legacy = json.loads(legacy_path.read_text()).get('sail_spend_usd', 0) if legacy_path.exists() else 0
legacy += json.loads(probe_path.read_text()).get('cost_usd', 0) if probe_path.exists() else 0
result['legacy_sail_usd'] = legacy
for phase, expected in [('smoke', 7), ('run', 1995), ('timing', 54), ('validation', 252)]:
    folder = root / 'results/supplement_v3' / phase
    records = []
    for p in (folder / 'episodes').glob('*.json'):
        try:
            signature = [p.stat().st_mtime_ns, p.stat().st_size]
            cached = cache.get(str(p))
            if cached is None or cached['signature'] != signature:
                r = json.loads(p.read_text())
                cached = {'signature': signature, 'status': r['status'],
                          'success': bool((r.get('check') or {}).get('success'))}
                cache[str(p)] = cached
            records.append(cached)
        except json.JSONDecodeError:
            pass  # A concurrent writer may still be completing this file.
    finished = [r for r in records if r['status'] not in ('infra', 'budget', 'crashed')]
    ledger = folder / 'ledger.jsonl'
    spend = sum(json.loads(l)['cost'] for l in ledger.read_text().splitlines() if l.strip()) if ledger.exists() else 0
    result['phases'][phase] = {
        'finished': len(finished), 'expected': expected,
        'successes': sum(r['success'] for r in finished),
        'statuses': dict(Counter(r['status'] for r in records)), 'sail_usd': round(spend, 6),
    }
result['total_sail_usd'] = round(legacy + sum(p['sail_usd'] for p in result['phases'].values()), 6)
cache_path.write_text(json.dumps(cache))
if "--brief" in sys.argv:
    stage = (result['state'] or {}).get('stage', 'unknown')
    current = result['phases'].get(stage, {})
    spend = result['total_sail_usd']
    print(f"{result['utc'][:19]} {stage}: {current.get('finished',0)}/{current.get('expected',0)} "
          f"success={current.get('successes',0)} statuses={current.get('statuses',{})} SailTotal=${spend:.5f}")
else:
    print(json.dumps(result, indent=None if "--compact" in sys.argv else 2))
