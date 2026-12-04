"""CLI for the independently gated teacher-trajectory pilot; no GPU training here."""
import argparse
import asyncio
import json
from pathlib import Path
import random
import uuid

from training.trajectories import QUALITY_COUNTERS, RecordingLLM, digest, export_sft, load_split_manifest, terminal_reward, write_new

ROOT = Path(__file__).resolve().parents[1]


def in_repo(path, output=False):
    resolved = Path(path).resolve()
    parent = ROOT / 'results' / 'training_v1' if output else ROOT
    if not resolved.is_relative_to(parent):
        raise ValueError(f'Path must be within {parent}')
    return resolved


def validate_release(release):
    if release.get('parallel_collection_authorized') is not True or release.get('maximum_training_sail_usd') != 100:
        raise ValueError('Require an authorized independent collection budget release')
    if release.get('initial_acquisition_cap_usd') != 5 or release.get('cumulative_sail_ceiling_usd') != 200:
        raise ValueError('Unexpected Sail budget limits')
    reserved = max(release['prior_cumulative_sail_usd'], release['original_evaluation_reserved_usd'])
    if reserved + 100 > 200:
        raise ValueError('Insufficient remaining cumulative Sail budget')


def plan(args):
    from multitab.run import load_tasks
    manifest, assignments = load_split_manifest(in_repo(args.splits))
    tasks = load_tasks(in_repo(args.tasks))
    if len({t.id for t in tasks}) != len(tasks) or any(t.id not in assignments for t in tasks):
        raise ValueError('Every unique input task needs a split assignment')
    tasks = [t for t in tasks if assignments[t.id]['split'] == args.split]
    random.Random(args.seed).shuffle(tasks)
    tasks = tasks[:args.max_tasks]
    if args.max_tasks < 1 or not tasks:
        raise ValueError('Select at least one task')
    return manifest, assignments, tasks


async def collect(args):
    # Gate before loading credentials, creating a client, or launching a browser.
    if args.budget is None or not 0 < args.budget <= 5:
        raise ValueError('Initial collection requires an explicit budget between $0 and $5')
    release = json.loads(in_repo(args.release).read_text())
    validate_release(release)
    site = json.loads(in_repo(args.site_validation, output=True).read_text())
    if site.get('stage') != 'passed' or not site.get('homepage_check', {}).get('agent_navigation_passed'):
        raise ValueError('Live isolated website validation must pass before collection')
    manifest, assignments, tasks = plan(args)
    import hashlib
    if site['tasks_sha256'] != hashlib.sha256(in_repo(args.tasks).read_bytes()).hexdigest():
        raise ValueError('Task file changed after live validation')
    output = in_repo(args.out, output=True)
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env')
    from sameweights.llm import BudgetLedger, make_llm
    from sameweights.providers import PROVIDERS
    from multitab.run import run_episode
    from playwright.async_api import async_playwright
    if not PROVIDERS['sail'].api_key:
        raise ValueError('Configure the local Sail credential before collection')
    collection = {
        'model': args.model, 'conditions': args.conditions, 'task_ids': [t.id for t in tasks],
        'split_manifest_sha256': digest(manifest), 'budget_usd': args.budget,
        'phase': 'teacher collection, separate from frozen evaluation', 'episode_concurrency': 1,
        'target_qualified': args.target_qualified,
    }
    for name, value in [('split_manifest.json', manifest), ('collection.json', collection)]:
        path = output / name
        if path.exists():
            if json.loads(path.read_text()) != value:
                raise ValueError('Refusing to resume with changed collection configuration')
        else:
            write_new(path, value)
    completed, qualified = set(), 0
    for directory in output.glob('episodes/*'):
        if not (directory / 'episode.json').exists() or not (directory / 'outcome.json').exists():
            continue
        meta = json.loads((directory / 'episode.json').read_text())
        record = json.loads((directory / 'outcome.json').read_text())
        if record['status'] in ('submitted', 'turn_limit'):
            completed.add((meta['task_id'], meta['condition']))
            qualified += int(qualifies(record))
    # One cumulative ledger across output directories and retries.
    inner = make_llm(PROVIDERS['sail'], BudgetLedger(ROOT / 'results/training_v1/sail-ledger.jsonl',
                                                   {'sail': args.budget}), concurrency=1)
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            try:
                for task in tasks:
                    for condition in args.conditions:
                        if qualified >= args.target_qualified:
                            print(json.dumps({'stage': 'target_reached', 'qualified_episodes': qualified}), flush=True)
                            return
                        if (task.id, condition) in completed:
                            continue
                        episode_id = uuid.uuid4().hex
                        recorder = RecordingLLM(inner, output / 'episodes' / episode_id, {
                            **assignments[task.id], 'condition': condition, 'rep': 0,
                            'split_manifest_sha256': digest(manifest),
                        })
                        try:
                            record = await run_episode(browser, recorder, task, condition, args.model, 0,
                                                       turns_per_subtask=8, max_obs_chars=30000, actions_per_subtask=8)
                        except Exception as exc:
                            recorder.finish({'task': {'id': task.id}, 'status': 'crashed',
                                             'error_type': type(exc).__name__})
                            raise
                        recorder.finish(record)
                        qualified += int(qualifies(record))
                        print(json.dumps({'task_id': task.id, 'condition': condition,
                                          'status': record['status'], 'success': record['check']['success'],
                                          'qualified_total': qualified}), flush=True)
                        if record['status'] in ('infra', 'budget'):
                            raise RuntimeError('Collection stopped on infrastructure/budget failure; partial records preserved')
            finally:
                await browser.close()
    finally:
        await inner.client.close()


def qualifies(record):
    return terminal_reward(record) == 1 and all(record.get('trace', {}).get(k) == 0 for k in QUALITY_COUNTERS)


def main():
    if Path.cwd().resolve() != ROOT:
        raise SystemExit('Run from the repository root through scripts/repo-run')
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('plan', 'collect'):
        p = sub.add_parser(command)
        p.add_argument('--tasks', required=True)
        p.add_argument('--splits', required=True)
        p.add_argument('--split', choices=['train', 'validation', 'test'], default='train')
        p.add_argument('--conditions', nargs='+', choices=['sequential', 'multitab_parallel'], default=['sequential', 'multitab_parallel'])
        p.add_argument('--max-tasks', type=int, default=10)
        p.add_argument('--seed', type=int, default=0)
        p.add_argument('--model', choices=['deepseek-flash', 'glm-flash'], default='deepseek-flash')
        p.add_argument('--out', default='results/training_v1/pilot')
        p.add_argument('--budget', type=float)
        p.add_argument('--release', default='.runtime/training/evaluation-release.json')
        p.add_argument('--site-validation', default='results/training_v1/site_validation.json')
        p.add_argument('--target-qualified', type=int, default=60)
    p = sub.add_parser('export')
    p.add_argument('--raw', required=True)
    p.add_argument('--splits', required=True)
    p.add_argument('--out', required=True)
    args = parser.parse_args()
    if args.command == 'plan':
        _, _, tasks = plan(args)
        print(json.dumps({'tasks': len(tasks), 'episodes': len(tasks) * len(args.conditions),
                          'split': args.split, 'paid_calls_started': False}, indent=2))
    elif args.command == 'collect':
        asyncio.run(collect(args))
    else:
        print(json.dumps(export_sft(in_repo(args.raw, True), in_repo(args.splits), in_repo(args.out, True)), indent=2))


if __name__ == '__main__':
    main()
