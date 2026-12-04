"""Deterministic, entity-disjoint shop curriculum with live-grounded answers."""
import argparse
import asyncio
from collections import Counter
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import random
from urllib.parse import quote, urlparse

from multitab.tasks import TaskInstance, check_read, check_write, _product_details
from multitab.browser import _settle
from training.trajectories import write_new, load_split_manifest

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'results/training_v1/scaleup_v2'
FAMILIES = ('price_lookup', 'unit_cost', 'price_threshold', 'add_to_cart', 'cheapest_k_cart', 'budget_subset_cart')
QUERIES = ('coffee','tea','chocolate','vitamin','shampoo','candle','socks','notebook','phone case','headphones','cookies','soap','pasta','rice','snack','cereal','honey','sauce','protein','juice','towel','pillow','kitchen','bottle','toothpaste','lotion','cleaner','pen','paper','battery','mouse','cable','bag','gloves','dog','cat','oil','spice','brush','cream')


def entity(p):
    return 'shop:' + urlparse(p['url']).path.lstrip('/')


def cents(price):
    return int(Decimal(str(price)).quantize(Decimal('.01')) * 100)


async def catalog():
    """Read the actual isolated website; never ask an LLM to invent state."""
    from playwright.async_api import async_playwright
    BASE.mkdir(parents=True, exist_ok=True)
    dest = BASE / 'catalog.json'
    if dest.exists():
        return json.loads(dest.read_text())
    cache = BASE / 'catalog-progress.json'
    state = json.loads(cache.read_text()) if cache.exists() else {'products': {}, 'queries': []}
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()
        for query in QUERIES:
            if query in state['queries']:
                continue
            await page.goto('http://localhost:7770/catalogsearch/result/?q='+quote(query), wait_until='domcontentloaded')
            await _settle(page)
            links = await page.locator('a.product-item-link').evaluate_all('els => els.map(e => e.href)')
            for url in list(dict.fromkeys(links))[:24]:
                if url in state['products']:
                    continue
                await page.goto(url, wait_until='domcontentloaded'); await _settle(page)
                d = await _product_details(page)
                if d['simple'] and d['name'] and math.isfinite(d['price']) and d['price'] > 0:
                    state['products'][url] = {'name':d['name'], 'price':d['price'], 'url':url, 'query':query, 'simple':True, 'rating':d['rating'], 'options':None, 'option_target':None}
            state['queries'].append(query)
            temp=cache.with_suffix('.tmp');temp.write_text(json.dumps(state));temp.replace(cache)
            print(json.dumps({'stage':'catalog','queries':len(state['queries']),'products':len(state['products'])}),flush=True)
        await browser.close()
    counts=Counter(p['name'] for p in state['products'].values())
    rows=sorted([p for p in state['products'].values() if counts[p['name']]==1],key=entity)
    if len(rows)<120:
        raise ValueError('Expanded catalog needs at least 120 unique simple live products')
    write_new(dest, rows)
    return rows


def make_task(family, products, split, index, rng):
    ps=[dict(p) for p in products];n=len(ps)
    names='\n'.join(f'{i}. "{p["name"]}"' for i,p in enumerate(ps,1))
    prefix=f'Use the shopping website (http://localhost:7770/). Inspect these {n} named products:\n{names}\n\n'
    extra={'sites':['shop'], 'curriculum_version':2}
    kind='read'
    if family=='price_lookup':
        request='Return their current prices as a JSON object mapping each product number to its numeric price.'
    elif family=='unit_cost':
        quantities=[rng.randint(2,6) for _ in ps]
        for p,q in zip(ps,quantities): p['answer']=cents(p['price'])*q/100
        extra['quantities']=quantities
        request='For each product, calculate the subtotal for the following quantity, before tax or shipping: '+', '.join(f'product {i}: {q} units' for i,q in enumerate(quantities,1))+'. Return JSON mapping each product number to its subtotal. Do not modify the cart.'
    elif family=='price_threshold':
        threshold=sorted(cents(p['price']) for p in ps)[n//2]/100
        for p in ps: p['answer']=int(cents(p['price'])<=cents(threshold))
        extra['threshold']=threshold
        request=f'For each product, determine whether its current price is at most {threshold:.2f}. Return JSON mapping each product number to 1 if yes, otherwise 0. Do not modify the cart.'
    else:
        kind='write' if family=='add_to_cart' else 'read_write'
        if family=='add_to_cart':
            chosen=ps
            request='You are logged in. Add exactly one unit of every listed product and nothing else.'
        elif family=='cheapest_k_cart':
            k=rng.randint(1,n-1);extra['k']=k
            chosen=sorted(enumerate(ps,1),key=lambda x:(cents(x[1]['price']),x[0]))[:k]
            chosen=[p for _,p in chosen]
            request=f'You are logged in. Compare current prices and add exactly one unit of each of the {k} cheapest listed products, and nothing else. Break equal-price ties by the smaller product number.'
        else:
            prices=sorted(set(cents(p['price']) for p in ps))
            if len(prices)<2: raise ValueError('Need a nontrivial budget filter')
            threshold=rng.choice(prices[:-1])/100;extra['threshold']=threshold
            chosen=[p for p in ps if cents(p['price'])<=cents(threshold)]
            request=f'You are logged in. Add exactly one unit of each listed product whose current price is at most {threshold:.2f}; add no other products.'
        extra['expected_cart']=[{'name':p['name'],'options':None} for p in chosen]
        request+=' When finished, submit a JSON list of the original product numbers you added.'
    task=TaskInstance(id=f'scale-v2-{split}-{family}-{index:04d}',template=family,kind=kind,n=n,similarity='diverse',seed=index,instruction=prefix+request,subtasks=[],products=ps,extra=extra)
    if kind=='read':
        answer={str(i):p.get('answer',p['price']) for i,p in enumerate(ps,1)}
        assert check_read(task,json.dumps(answer))['success']
        answer['1']+=1;assert not check_read(task,json.dumps(answer))['success']
    else:
        correct=[{'name':p['name'],'qty':1,'options':None} for p in extra['expected_cart']]
        assert check_write(task,correct,'[]')['success']
        assert not check_write(task,correct+[{'name':'NONEXISTENT EXTRA ITEM','qty':1}], '[]')['success']
        bad=[dict(x) for x in correct];bad[0]['qty']=2
        assert not check_write(task,bad,'[]')['success']
    return task


def build(rows, base=BASE, pilot_manifest=None, per_family=None):
    base=Path(base);out=base/'tasks'
    if (out/'audit.json').exists():
        return json.loads((out/'audit.json').read_text())
    prior={}
    if pilot_manifest and Path(pilot_manifest).exists():
        _,assignments=load_split_manifest(pilot_manifest)
        for a in assignments.values():
            for eid in a['entity_ids']: prior[eid]=a['split']
    # Preserve every existing pilot target's split; newly crawled products use stable hashes.
    pools={s:[] for s in ('train','validation','test')}
    for p in rows:
        bucket=int(hashlib.sha256(('scale-v2:'+entity(p)).encode()).hexdigest()[:8],16)%100
        split=prior.get(entity(p), 'train' if bucket<75 else 'validation' if bucket<85 else 'test')
        pools[split].append(p)
    if any(len(ps)<10 for ps in pools.values()): raise ValueError('Insufficient entity-disjoint pools')
    sizes=per_family or {'train':600,'validation':20,'test':40}
    seen=set();tasks=[];assignments=[]
    for split,size in sizes.items():
        for family in FAMILIES:
            for i in range(size):
                rng=random.Random(f'scale-v2-{split}-{family}-{i}')
                n=1 if family in ('price_lookup','add_to_cart') and i<min(10,len(pools[split])//2) else (2,4,8)[i%3]
                for attempt in range(2000):
                    ps=rng.sample(pools[split],n)
                    try:task=make_task(family,ps,split,i,rng)
                    except ValueError:continue
                    signature=(family,tuple(sorted(entity(p) for p in ps)),json.dumps({k:v for k,v in task.extra.items() if k in ('k','threshold','quantities')},sort_keys=True))
                    if signature not in seen:break
                else:raise ValueError('Task space exhausted')
                seen.add(signature);tasks.append(task.to_dict())
                group=hashlib.sha256(json.dumps(sorted(entity(p) for p in ps)).encode()).hexdigest()[:20]
                assignments.append({'task_id':task.id,'split':split,'group_id':group,'entity_ids':[entity(p) for p in ps]})
    out.mkdir(parents=True,exist_ok=True)
    write_new(out/'splits.json',{'schema_version':1,'task_specs_audited':True,'tasks':assignments,'scope':'Live shopping site, fixed generated curriculum; target entity-disjoint, not new website generalization. Pilot assignments preserved; incidental search exposure can cross splits.'})
    load_split_manifest(out/'splits.json')
    with (out/'tasks.jsonl').open('x') as f:
        for t in tasks:f.write(json.dumps(t,ensure_ascii=False)+'\n')
    audit={'family_counts_per_split':sizes,'tasks':len(tasks),'catalog_products':len(rows),'entity_counts':{s:len(ps) for s,ps in pools.items()},'families':FAMILIES,'original_pilot_assignments_preserved':len(prior),'test_is_sealed':True,'requires_live_validation':True}
    write_new(out/'audit.json',audit);return audit


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--catalog',action='store_true');a=p.parse_args()
    rows=asyncio.run(catalog()) if a.catalog else json.loads((BASE/'catalog.json').read_text())
    print(json.dumps(build(rows,pilot_manifest=ROOT/'results/training_v1/tasks/splits.json')),flush=True)
