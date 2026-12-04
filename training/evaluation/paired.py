"""Prespecified paired Gemma evaluation. No training or RL operations."""
import argparse, asyncio, hashlib, json, math, os, random, time
from collections import Counter, defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'results/training_v1/scaleup_v2'
OUT=BASE/'paired_eval_v1'

def save(path, value):
    from training.trajectories import guard_secrets
    guard_secrets(value)
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,indent=2)+'\n');tmp.replace(path)

def select(tasks, assignments):
    selected=[]; validation=[]
    for family in sorted({t.template for t in tasks}):
        pool=[t for t in tasks if t.template==family and assignments[t.id]['split']=='test']
        levels=[1,2,4,8] if any(t.n==1 for t in pool) else [2,4,4,8]
        for index,n in enumerate(levels):
            candidates=[t for t in pool if t.n==n and t.id not in selected]
            candidates.sort(key=lambda t:hashlib.sha256(('paired-eval-v1:42:'+t.id).encode()).hexdigest())
            selected.append(candidates[0].id)
        vals=[t for t in tasks if t.template==family and assignments[t.id]['split']=='validation']
        validation.append(sorted(vals,key=lambda t:(t.n,t.id))[0].id)
    random.Random(42).shuffle(selected)
    return selected,validation

def prepare():
    from multitab.run import load_tasks
    from training.trajectories import load_split_manifest,digest,write_new
    source=BASE/'tasks/tasks.jsonl';split=BASE/'tasks/splits.json'
    manifest, assignments=load_split_manifest(split)
    tasks=load_tasks(source);ids,validation=select(tasks,assignments)
    plan={'test_ids':ids,'validation_ids':validation,'seed':42,'condition':'multitab_parallel',
      'selection':'4 per family; one per N=1,2,4,8 where available, else N=2,4,4,8. SHA256 selection independent of outcomes.',
      'tasks_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'split_sha256':digest(manifest),
      'temperature':0,'top_p':1,'max_tokens':8192,'reasoning_effort':'none','turns_per_subtask':8,
      'actions_per_subtask':8,'max_obs_chars':30000,'concurrency':4,'episode_timeout_s':600,
      'api_timeout_s':90,'api_retries':0,'max_context_length':262144,'arm_resource_deadline_s':2640,
      'prior_conservative_reserved_usd':140,'evaluation_max_resource_usd':40,'sail_evaluation_cap_usd':10,'total_cap_usd':200,
      'cleanup_and_accounting_margin_usd':20,'primary_metric':'submitted AND exact deterministic checker success',
      'infrastructure':'Report separately; primary paired inference uses pairs with two valid terminal outcomes. Also report all-assigned conservative success.',
      'order':'Sail base then Fireworks SFT; identical scaffold and fresh browser/cart per episode; provider/engine is a confound; no causal speed claim',
      'created_unix':time.time()}
    OUT.mkdir(parents=True,exist_ok=True)
    write_new(OUT/'plan.json',plan)
    print(json.dumps({'selected':len(ids),'validation':len(validation),'plan':str(OUT/'plan.json')}),flush=True)

async def worker(arm, route, phase, deadline):
    from dotenv import load_dotenv
    import openai
    from playwright.async_api import async_playwright
    from multitab.run import load_tasks,run_episode
    from sameweights.llm import LLM,BudgetLedger,BudgetExceeded
    from sameweights.providers import MODELS,PROVIDERS,ModelRoute,Price
    from training.trajectories import RecordingLLM,load_split_manifest
    load_dotenv(ROOT/'.runtime/fireworks-controller/credentials.env')
    load_dotenv(ROOT/'.env')
    plan=json.loads((OUT/'plan.json').read_text());tasks={t.id:t for t in load_tasks(BASE/'tasks/tasks.jsonl')}
    _,assign=load_split_manifest(BASE/'tasks/splits.json')
    provider='sail' if arm=='base' else 'fireworks'
    from training.scaleup.collect import DurableLedger,BoundedLLM
    price=Price(.12,.08,.60) if arm=='base' else Price(0,0,0)
    MODELS[arm]={provider:ModelRoute(route,price,completion_window='balanced' if arm=='base' else None)}
    class Fixed(BoundedLLM):
        async def chat(self,*a,**kw):
            if time.time()>deadline:raise BudgetExceeded('Evaluation deadline')
            kw['decoding']='default';kw['max_tokens']=plan['max_tokens']
            kw['extra']={'temperature':0,'top_p':1,'reasoning_effort':'none'}
            return await super().chat(*a,**kw)
    client=openai.AsyncOpenAI(api_key=PROVIDERS[provider].api_key,base_url=PROVIDERS[provider].base_url,timeout=90,max_retries=0)
    llm=Fixed(PROVIDERS[provider],client,DurableLedger(OUT/arm/'calls.jsonl',{provider:10 if arm=='base' else 0}),concurrency=4)
    from training.scaleup.recover_gemma import RetryModelRequests
    llm=RetryModelRequests(llm,OUT/arm/'transport-retries.jsonl',delays=(2,))
    sem=asyncio.Semaphore(4)
    ids=plan['validation_ids'] if phase=='validation' else plan['test_ids']
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        async def one(tid):
            async with sem:
                dest=OUT/arm/phase/tid
                if (dest/'outcome.json').exists():return
                task=tasks[tid]
                if time.time()>deadline-60:return
                recorder=RecordingLLM(llm,dest,{'task_id':tid,'arm':arm,'route':route,'config':plan,**assign[tid]})
                try:
                    result=await asyncio.wait_for(run_episode(browser,recorder,task,plan['condition'],arm,0,8,max_obs_chars=30000,actions_per_subtask=8),timeout=min(600,max(1,deadline-time.time())))
                except Exception as e:
                    result={'task':task.to_dict(),'status':'infra','exception_type':type(e).__name__,'check':None}
                recorder.finish(result)
                print(json.dumps({'arm':arm,'phase':phase,'task':tid,'status':result['status'],'success':bool((result.get('check') or {}).get('success'))}),flush=True)
        await asyncio.gather(*(one(tid) for tid in ids))
        await browser.close()
    await client.close()


def summarize():
    plan=json.loads((OUT/'plan.json').read_text());pairs=[];arms={}
    for arm in ('base','sft'):
        rows={}
        for tid in plan['test_ids']:
            path=OUT/arm/'test'/tid/'outcome.json'
            if path.exists():rows[tid]=json.loads(path.read_text())
        arms[arm]={'completed':len(rows),'valid':sum(r['status'] in ('submitted','turn_limit') for r in rows.values()),'success':sum(bool((r.get('check') or {}).get('success')) for r in rows.values()),'statuses':dict(Counter(r['status'] for r in rows.values()))}
        if arm=='base':base=rows
        else:sft=rows
    for tid in plan['test_ids']:
        a=base.get(tid,{});b=sft.get(tid,{})
        valid=all(x.get('status') in ('submitted','turn_limit') for x in (a,b))
        pairs.append({'id':tid,'family':(a.get('task') or b.get('task') or {}).get('template'),'n':(a.get('task') or b.get('task') or {}).get('n'),'valid':valid,'base_success':bool((a.get('check') or {}).get('success')),'sft_success':bool((b.get('check') or {}).get('success'))})
    valid=[p for p in pairs if p['valid']];n=len(valid)
    wins=sum(p['sft_success'] and not p['base_success'] for p in valid);losses=sum(p['base_success'] and not p['sft_success'] for p in valid)
    d=wins+losses;pval=min(1,2*sum(math.comb(d,k) for k in range(min(wins,losses)+1))/2**d) if d else 1
    # Resample task pairs, retaining six-family stratification; products can recur across test tasks.
    rng=random.Random(42);groups=defaultdict(list)
    for p in valid:groups[p['family']].append(int(p['sft_success'])-int(p['base_success']))
    boots=sorted(sum(sum(rng.choices(g,k=len(g))) for g in groups.values())/n for _ in range(10000)) if n else []
    result={'assigned_pairs':len(pairs),'arms':arms,'valid_pairs':n,'sft_only':wins,'base_only':losses,'paired_delta':(wins-losses)/n if n else None,'paired_bootstrap_ci95':[boots[249],boots[9749]] if n else None,'mcnemar_exact_p':pval,'pairs':pairs,'warning':'Exploratory small fixed-site subset; task bootstrap may understate dependence from repeated products. No repeated training seeds or unseen-site claim.'}
    save(OUT/'summary.json',result);print(json.dumps({k:v for k,v in result.items() if k!='pairs'},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','worker','summary']);p.add_argument('--arm');p.add_argument('--route');p.add_argument('--phase',default='test');p.add_argument('--deadline',type=float);a=p.parse_args()
    if a.mode=='prepare':prepare()
    elif a.mode=='summary':summarize()
    else:asyncio.run(worker(a.arm,a.route,a.phase,a.deadline))
