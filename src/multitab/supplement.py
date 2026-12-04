"""Prepare and run preregistered supplemental controls; all artifacts stay in the repo.

Usage: python -m multitab.supplement prepare|doctor|smoke|run|timing|report
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
import subprocess
import sys
import urllib.request
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from pathlib import Path
from statistics import mean, median

from multitab.analyze import load
from multitab.stats import instance_scores, paired_diff

SEED = 20261110
ROOT = Path(__file__).resolve().parents[2]
TASKS = Path('data/supplement_v3.jsonl')
TIMING_TASKS = Path('data/supplement_timing_v3.jsonl')
SMOKE_TASKS = Path('data/supplement_smoke_v3.jsonl')
MANIFEST = Path('data/supplement_v3.manifest.json')
VALIDATION_TASKS = Path('data/supplement_validation_v3.jsonl')
CONDITIONS = [
    'sequential', 'sequential_batch', 'multitab_parallel', 'multitab_parallel_ledger',
    'multitab_parallel_ledger_nobind', 'multitab_parallel_ledger_nogate', 'multitab_parallel_ledger_noguard',
]
BASE = Path('results/supplement_v3')
# New phase caps total $97; reserve $3 for the retained v2 systems pilot and connectivity probe.
PHASES = {
    'smoke': (SMOKE_TASKS, CONDITIONS, 1, 1, 0.95),
    'run': (TASKS, CONDITIONS, 3, 8, 66.05),
    'timing': (TIMING_TASKS, CONDITIONS[:3], 3, 1, 5.00),
    'validation': (VALIDATION_TASKS, [CONDITIONS[0], CONDITIONS[2], CONDITIONS[3]], 3, 8, 25.00),
}


def write_once(path: Path, text: str) -> None:
    if path.exists() and path.read_text(encoding='utf-8') != text:
        raise SystemExit(f'{path} differs from the frozen plan; use a new plan version.')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def task_text(tasks: list[dict]) -> str:
    return ''.join(json.dumps(t, ensure_ascii=False) + '\n' for t in tasks)


def prepare() -> None:
    sources = [Path('data/tasks_v3.jsonl'), Path('data/tasks_forum.jsonl')]
    groups = defaultdict(list)
    for path in sources:
        for line in path.read_text(encoding='utf-8').splitlines():
            task = json.loads(line)
            if task['n'] in (4, 8):
                groups[task['template'], task['n']].append(task)
    rng = random.Random(SEED)
    pilot = [rng.choice(sorted(groups[k], key=lambda t: t['id'])) for k in sorted(groups)]
    selected = [t for k in sorted(groups) for t in sorted(groups[k], key=lambda t: t['id'])]
    timing = [t for t in pilot if t['template'] in ('price_lookup', 'cheapest_in_search', 'add_to_cart')]
    smoke = [t for t in pilot if t['template'] == 'price_lookup' and t['n'] == 4]
    assert len(selected) == 95 and len(timing) == 6 and len(smoke) == 1
    for path, tasks in ((TASKS, selected), (TIMING_TASKS, timing), (SMOKE_TASKS, smoke), (VALIDATION_TASKS, pilot)):
        write_once(path, task_text(tasks))
    manifest = {
        'version': 3, 'legacy_pilot_reserve_usd': 3.0, 'selection_seed': SEED, 'selection': 'all 95 existing instances with N in {4,8}; validation uniformly samples one per template x N',
        'outcome_blind': True, 'models': ['deepseek-flash', 'glm-flash'], 'max_obs_chars': 30000,
        'turns_per_subtask': 8, 'actions_per_subtask': 8,
        'source_sha256': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        'task_ids': [t['id'] for t in selected], 'conditions': CONDITIONS,
        'phases': {name: {'tasks_file': str(file), 'reps': reps, 'concurrency': concurrency,
                         'budget_usd': budget, 'conditions': conditions}
                   for name, (file, conditions, reps, concurrency, budget) in PHASES.items()},
        'caveat': 'Same fixed tasks and prompts as v2; all partial v2 data retained as systems pilot. New main grid restarts uniformly with concurrency8 for measured resource headroom.',
    }
    write_once(MANIFEST, json.dumps(manifest, indent=2) + '\n')
    print('Frozen v3: 95 instances, 1995 main + 54 timing + 252 GLM validation + 7 smoke episodes; new phase cap $97 plus $3 reserved legacy spend.')


def doctor() -> bool:
    checks = {}
    process = subprocess.run(['docker', 'info', '--format', '{{.OSType}}'], capture_output=True, text=True)
    checks['docker_daemon'] = process.returncode == 0
    for name, url in [('shop', 'http://localhost:7770/'), ('forum', 'http://127.0.0.1:9999/')]:
        try:
            with urllib.request.urlopen(url, timeout=10) as response:
                checks[name] = response.status == 200
        except Exception:
            checks[name] = False
    print(json.dumps(checks, indent=2))
    return all(checks.values())


def software_smoke_ok(records: list[dict]) -> bool:
    """A genuine model failure is allowed; infrastructure failure or unexercised tools are not."""
    return (
        len(records) == len(CONDITIONS)
        and {r['condition'] for r in records} == set(CONDITIONS)
        and any(r['_success'] for r in records)
        and all(r['status'] in ('submitted', 'turn_limit')
                and r['trace']['llm_calls'] > 0 and r['trace']['browser_actions'] > 0 for r in records)
    )


def run_phase(name: str) -> None:
    if not doctor():
        raise SystemExit('Sites are not ready. Start the Docker sites, set up forum accounts, and verify ground truth first.')
    prepare()
    tasks, conditions, reps, concurrency, budget = PHASES[name]
    out = BASE / name
    out.mkdir(parents=True, exist_ok=True)
    expected_count = {'smoke': 7, 'run': 1995, 'timing': 54, 'validation': 252}[name]
    completed, excluded = load([str(out)])
    if len(completed) == expected_count and not excluded:
        print(f'{name} already complete; retaining original episodes and provenance without rerunning.')
        return
    # Save exact code provenance as well as the randomized CLI schedule.
    provenance = {
        'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
        'python': sys.version, 'sources': {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                                           for p in sorted(Path('src').rglob('*.py'))},
        'manifest_sha256': hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
        'timing_control': name == 'timing',
    }
    write_once(out / 'provenance.json', json.dumps(provenance, indent=2) + '\n')
    if name in ('run', 'timing', 'validation'):
        expected_previous = {'run': 'smoke', 'timing': 'run', 'validation': 'timing'}[name]
        records, excluded = load([str(BASE / expected_previous)])
        expected = {'smoke': 7, 'run': 1995, 'timing': 54}[expected_previous]
        if len(records) != expected or excluded:
            raise SystemExit(f'Finish {expected_previous} first: {len(records)}/{expected}, excluded={dict(excluded)}')
        if expected_previous == 'smoke' and not software_smoke_ok(records):
            raise SystemExit('Smoke has a software/infrastructure issue or did not exercise the tools; inspect traces.')
    command = [
        sys.executable, '-m', 'multitab.run', 'run', '--model', 'glm-flash' if name == 'validation' else 'deepseek-flash',
        '--tasks-file', str(tasks), '--condition', *conditions, '--reps', str(reps),
        '--concurrency', str(concurrency), '--llm-concurrency', '8', '--budget', str(budget),
        '--out', str(out), '--max-obs-chars', '30000', '--turns-per-subtask', '8',
        '--actions-per-subtask', '8', '--shuffle-seed', str(SEED),
    ]
    print('Launching:', ' '.join(command), flush=True)
    subprocess.run(command, check=True)
    report()
    records, excluded = load([str(out)])
    if excluded:
        raise SystemExit(f'Incomplete phase; excluded statuses: {dict(excluded)}. Resume with the same command.')


def report() -> None:
    destination = Path('reports/supplement_v3')
    destination.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    rows = []
    with redirect_stdout(buf):
        print('# Supplemental experiments v3\n')
        print('Full fixed N=4/8 suite: 95 paired instances, 14 templates, 3 repetitions. GLM validation uses 28 outcome-blind sampled instances.\n')
        print('Equal browser action ceiling: 8*N+4; navigation/click/type/select/back attempts count, tab controls do not.\n')
        print('Main phase uses concurrent episodes; only the timing phase provides controlled local wall times.\n')
        for phase, (_, conditions, reps, _, _) in PHASES.items():
            folder = BASE / phase
            records, excluded = load([str(folder)])
            expected = {'smoke': 7, 'run': 1995, 'timing': 54, 'validation': 252}[phase]
            print(f'## {phase}\n\nFinished {len(records)}/{expected}; excluded: {dict(excluded)}.\n')
            print('| Condition | Finished | Success | LLM calls (mean) | Actions (mean) | Wall s (median) | USD (mean) |')
            print('|---|---:|---:|---:|---:|---:|---:|')
            for condition in conditions:
                items = [r for r in records if r['condition'] == condition]
                if not items:
                    continue
                rate = mean(r['_success'] for r in items)
                print(f'| {condition} | {len(items)} | {rate:.1%} | '
                      f'{mean(r["trace"]["llm_calls"] for r in items):.1f} | '
                      f'{mean(r["trace"]["browser_actions"] for r in items):.1f} | '
                      f'{median(r["wall_s"] for r in items):.1f} | '
                      f'{mean(r["trace"]["cost"] for r in items):.5f} |')
            # Require complete per-instance cells; infrastructure failures must not silently unpair comparisons.
            counts = Counter((r['task']['id'], r['condition']) for r in records)
            scores = instance_scores(records)
            scores = {i: s for i, s in scores.items() if all(counts[i, c] == reps for c in conditions)}
            if phase == 'smoke':
                print('\nSoftware smoke only; no inferential comparisons are made from its one task instance.\n')
            else:
                print(f'\nComplete paired instances: {len(scores)}. 95% CIs below resample instances, not episodes.\n')
            contrasts = [('sequential_batch', 'sequential'), ('multitab_parallel', 'sequential_batch'),
                         ('multitab_parallel_ledger', 'multitab_parallel')]
            contrasts += [(f'multitab_parallel_ledger_{suffix}', 'multitab_parallel_ledger')
                          for suffix in ('nobind', 'nogate', 'noguard')]
            for a, b in (contrasts if phase != 'smoke' else []):
                diff = paired_diff(scores, a, b, 2000, random.Random(SEED))
                if diff:
                    value, lo, hi, n = diff
                    print(f'- {a} minus {b}: {100*value:+.1f} pp [{100*lo:+.1f}, {100*hi:+.1f}], n={n}.')
            if phase == 'timing' and len(records) == expected and not excluded:
                from multitab.timing import speedup
                speedup(records, 'wall', 'sequential', seed=SEED)
                speedup(records, 'wall', 'sequential_batch', seed=SEED)
            for r in records:
                rows.append({'phase': phase, 'task': r['task']['id'], 'template': r['task']['template'],
                             'n': r['task']['n'], 'condition': r['condition'], 'rep': r['rep'],
                             'success': r['_success'], 'wall_s': r['wall_s'], 'cost': r['trace']['cost'],
                             'llm_calls': r['trace']['llm_calls'], 'actions': r['trace']['browser_actions']})
            if folder.exists():
                charged = sum(json.loads(line)['cost'] for line in (folder / 'ledger.jsonl').read_text().splitlines()) \
                    if (folder / 'ledger.jsonl').exists() else 0
                print(f'\nRecorded Sail spend (including excluded episodes): ${charged:.6f}.\n')
    (destination / 'results.md').write_text(buf.getvalue().rstrip() + '\n', encoding='utf-8')
    if rows:
        with (destination / 'episodes.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    print(f'Summary written to {destination}/results.md')


def main() -> None:
    if Path.cwd().resolve() != ROOT:
        raise SystemExit(f'Run from repo root: {ROOT}')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'doctor', 'smoke', 'run', 'timing', 'validation', 'report'])
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare()
    elif args.command == 'doctor':
        if not doctor():
            raise SystemExit(1)
    elif args.command == 'report':
        report()
    else:
        run_phase(args.command)


if __name__ == '__main__':
    main()
