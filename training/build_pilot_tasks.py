"""Fresh pilot configurations with deterministic target-entity-disjoint splits.

Only the audited direct-product price and cart templates are used initially.
These are development/pilot tasks on a previously studied catalog, not a new benchmark.
"""
import hashlib
import json
import math
from pathlib import Path
import random

from multitab.tasks import Product, SiteData, TEMPLATES, check_read
from training.trajectories import load_split_manifest, write_new


def build(root):
    root = Path(root)
    products = json.loads((root / 'data/shopping_pool.json').read_text())
    names = [p['name'] for p in products]
    products = [p for p in products if names.count(p['name']) == 1 and p['simple']
                and math.isfinite(p['price']) and p['price'] > 0]
    products.sort(key=lambda p: p['url'])
    random.Random(20261111).shuffle(products)
    assert len(products) >= 60, 'Insufficient distinct simple products'
    n = len(products)
    pools = {'train': products[:int(n*.6)], 'validation': products[int(n*.6):int(n*.8)],
             'test': products[int(n*.8):]}
    old = set()
    for path in (root / 'data').glob('*.jsonl'):
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if row.get('template') in ('price_lookup', 'add_to_cart'):
                old.add((row['template'], tuple(sorted(p['url'] for p in row['products']))))
    seen, tasks, assignments = set(old), [], []
    for split, size in [('train', 60), ('validation', 10), ('test', 20)]:
        data = SiteData(products=[Product(**p) for p in pools[split]], search_pages={})
        for index in range(size):
            template = ('price_lookup', 'add_to_cart')[index % 2]
            fanout = (1, 2, 4)[(index // 2) % 3]
            for offset in range(1000):
                seed = 2026111100 + index * 1000 + offset
                task = TEMPLATES[template](data, fanout, 'diverse', seed)
                identity = (template, tuple(sorted(p['url'] for p in task.products)))
                if identity not in seen:
                    break
            else:
                raise ValueError('Cannot generate the requested number of genuinely distinct configurations')
            seen.add(identity)
            task.id = f'pilot-v1-{split}-{template}-n{fanout}-{index:03d}'
            group = hashlib.sha256(json.dumps(sorted(p['url'] for p in task.products)).encode()).hexdigest()[:20]
            if template == 'price_lookup':
                correct = json.dumps({str(i): p['price'] for i, p in enumerate(task.products, 1)})
                wrong = json.dumps({str(i): p['price'] + 1 for i, p in enumerate(task.products, 1)})
                assert check_read(task, correct)['success'] and not check_read(task, wrong)['success']
            assert all(p['simple'] and p['name'] in task.instruction for p in task.products)
            tasks.append(task.to_dict())
            assignments.append({'task_id': task.id, 'split': split, 'group_id': group,
                                'entity_ids': ['shop:' + p['url'].split(':7770/')[-1] for p in task.products]})
    output = root / 'results/training_v1/tasks'
    output.mkdir(parents=True, exist_ok=False)
    manifest = {'schema_version': 1, 'task_specs_audited': True, 'tasks': assignments,
                'audit_scope': 'Price lookup instructions and numeric checker agree; cart instructions '
                               'require exact one-per-item and distinct fresh customer. Live price/cart validation '
                               'is a separate mandatory gate before collection.',
                'limitations': 'Pilot configurations only. Catalog appeared in earlier development. '
                               'Target entity disjointness does not exclude incidental observation exposure.'}
    write_new(output / 'splits.json', manifest)
    load_split_manifest(output / 'splits.json')
    with (output / 'tasks.jsonl').open('x') as stream:
        for task in tasks:
            stream.write(json.dumps(task) + '\n')
    write_new(output / 'audit.json', {'counts': {'train': 60, 'validation': 10, 'test': 20},
        'templates': ['price_lookup', 'add_to_cart'], 'fanouts': [1, 2, 4],
        'old_configurations_excluded': len(old), 'target_products': {k: len(v) for k,v in pools.items()},
        'live_site_validation_required': True})
    print('PILOT_TASKS_BUILT_90', flush=True)


if __name__ == '__main__':
    build(Path(__file__).resolve().parents[1])
