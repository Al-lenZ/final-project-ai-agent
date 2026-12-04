"""Budget-reserved, resumable collection; one shared ledger and isolated carts."""
import argparse
import asyncio
from collections import Counter
import contextvars
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import time
import uuid

from training.scaleup.tasks import BASE, ROOT, FAMILIES
from training.trajectories import RecordingLLM, digest, export_sft, load_split_manifest, write_new
from training.collect import qualifies
from sameweights.llm import BudgetExceeded, BudgetLedger, LLM, make_llm
from sameweights.providers import MODELS, ModelRoute, Price, PROVIDERS, cost_usd

BOUND = contextvars.ContextVar('reservation_bound', default=0.)
ACTIVE = contextvars.ContextVar('active_reservation', default=None)


class DurableLedger(BudgetLedger):
    """Charge a conservative reservation before sending; refund only known usage.

    A killed/timed-out request retains its reservation. One process owns the file;
    its concurrent coroutines share the same ledger. No paid request auto-retries.
    """
    def _append(self, row):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open('a') as f:
            f.write(json.dumps(row)+'\n');f.flush();os.fsync(f.fileno())
    def reserve(self, provider, amount):
        amount=max(amount,BOUND.get());super().reserve(provider,amount)
        rid=uuid.uuid4().hex
        self._append({'provider':provider,'cost':amount,'event':'reserved','reservation':rid,'time':time.time()})
        self.spent[provider]+=amount;self.reserved[provider]-=amount
        ACTIVE.set((rid,amount))
    def settle(self, provider, reserved, row):
        active=ACTIVE.get()
        if active is None:raise RuntimeError('Missing reservation')
        rid,amount=active;ACTIVE.set(None)
        if row is None or not row.get('usage_reported'):
            return  # Unknown billing retains worst-case reservation, including crash/restart.
        if row['cost']>amount:
            self._append({'provider':provider,**row,'cost':row['cost']-amount,'event':'underreserved','reservation':rid})
            self.spent[provider]+=row['cost']-amount
            raise RuntimeError('Reported charge exceeds reserved bound; stop immediately')
        self._append({'provider':provider,**row,'actual_cost':row['cost'],'cost':row['cost']-amount,'event':'settled','reservation':rid})
        self.spent[provider]+=row['cost']-amount


class BoundedLLM(LLM):
    async def chat(self, model_key, messages, tools=None, max_tokens=4096, **kwargs):
        route=MODELS[model_key][self.provider.name]
        # UTF-8 bytes conservatively bound text token count; include tool schema.
        upper=len(json.dumps({'messages':messages,'tools':tools or []},ensure_ascii=False).encode())+4096
        token=BOUND.set(cost_usd(route.price,upper,0,max_tokens))
        try:return await super().chat(model_key,messages,tools=tools,max_tokens=max_tokens,**kwargs)
        finally:BOUND.reset(token)


def register_routes():
    # Metadata verified via Sail GET /v1/models on November 14. No frozen route edit.
    MODELS['gemma-31b']={'sail':ModelRoute('google/gemma-4-31B-it',Price(.12,.08,.60),completion_window='balanced')}


def scan(output):
    completed=set();counts=Counter();by_family=Counter();success=0
    for directory in (output/'episodes').glob('*'):
        if not (directory/'outcome.json').exists():continue
        meta=json.loads((directory/'episode.json').read_text());record=json.loads((directory/'outcome.json').read_text())
        # Any saved attempt is terminal for this stage: preserve failures, never retry to select luck.
        completed.add(meta['task_id']);counts[record['status']]+=1
        if qualifies(record):by_family[record['task']['template']]+=1;success+=1
    return completed,counts,by_family,success


async def collect(args):
    register_routes()
    from dotenv import load_dotenv
    load_dotenv(ROOT/'.env')
    from multitab.run import load_tasks,run_episode
    from playwright.async_api import async_playwright
    manifest,assignments=load_split_manifest(BASE/'tasks/splits.json')
    tasks_path=BASE/'tasks/tasks.jsonl'
    validation=json.loads(Path(args.validation).read_text())
    assert validation['stage']=='passed' and validation['homepage_check']['agent_navigation_passed']
    assert validation['tasks_sha256']==hashlib.sha256(tasks_path.read_bytes()).hexdigest()
    release=json.loads((BASE/'budget.json').read_text())
    assert release['total_sail_cap_usd']==300 and release['previous_work_reserved_usd']==200
    assert release['collection_cap_usd']==60 and release['baseline_cap_usd']==20
    assert sum(release[k] for k in ('previous_work_reserved_usd','collection_cap_usd','baseline_cap_usd','contingency_usd'))<=300
    split={'teacher':'train','baseline':'test','validation':'validation'}[args.phase]
    model='deepseek-flash' if args.phase=='teacher' else 'gemma-31b'
    limit={'teacher':release['collection_cap_usd'],'baseline':release['baseline_cap_usd'],'validation':2.0}[args.phase]
    output=BASE/args.phase;output.mkdir(parents=True,exist_ok=True)
    lock=(output/'collector.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    tasks=[t for t in load_tasks(tasks_path) if assignments[t.id]['split']==split]
    random.Random(20261114).shuffle(tasks)
    if args.phase=='validation':
        tasks=[t for t in tasks if t.id.endswith(('-0011','-0012'))]
        assert len(tasks)==12
    cfg={'phase':args.phase,'split':split,'model':model,'condition':'multitab_parallel','target_per_family':350 if args.phase=='teacher' else None,'budget_usd':limit,'manifest_sha256':digest(manifest),'concurrency':args.concurrency,'max_obs_chars':30000,'turns_per_subtask':8,'actions_per_subtask':8}
    if (output/'config.json').exists():assert json.loads((output/'config.json').read_text())==cfg
    else:write_new(output/'config.json',cfg)
    ledger=DurableLedger(BASE/(args.phase+'-ledger.jsonl'),{'sail':limit})
    original=make_llm(PROVIDERS['sail'],ledger,concurrency=args.concurrency)
    # Disable automatic billed retries: unknown-result requests stay charged conservatively.
    original.client.max_retries=0
    llm=BoundedLLM(original.provider,original.client,ledger,concurrency=args.concurrency)
    completed,statuses,qualified,total=scan(output)
    inflight=Counter();stop=asyncio.Event();progress_lock=asyncio.Lock()
    queue=asyncio.Queue()
    for task in tasks:
        if task.id not in completed:queue.put_nowait(task)
    async def progress():
        state={'stage':args.phase,'updated_unix':time.time(),'qualified':dict(qualified),'qualified_total':sum(qualified.values()),'completed':len(completed),'status_counts':dict(statuses),'charged_or_reserved_usd':ledger.spent['sail'],'cap_usd':limit,'remaining_candidates':queue.qsize(),'job':os.environ.get('SLURM_JOB_ID')}
        dest=output/'progress.json';temp=dest.with_suffix('.tmp');temp.write_text(json.dumps(state,indent=2));temp.replace(dest)
        print(json.dumps(state),flush=True)
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        async def worker():
            nonlocal total
            while not stop.is_set():
                try:task=queue.get_nowait()
                except asyncio.QueueEmpty:return
                family=task.template
                if args.phase=='teacher' and qualified[family]+inflight[family]>=350:continue
                inflight[family]+=1
                rec=RecordingLLM(llm,output/'episodes'/uuid.uuid4().hex,{**assignments[task.id],'condition':'multitab_parallel','rep':0,'split_manifest_sha256':digest(manifest)})
                try:
                    record=await run_episode(browser,rec,task,'multitab_parallel',model,0,turns_per_subtask=8,max_obs_chars=30000,actions_per_subtask=8)
                    rec.finish(record);completed.add(task.id);statuses[record['status']]+=1
                    if qualifies(record):qualified[family]+=1
                    if record['status'] in ('infra','budget'):stop.set()
                except Exception as exc:
                    rec.finish({'task':task.to_dict(),'status':'crashed','error_type':type(exc).__name__})
                    statuses['crashed']+=1;completed.add(task.id);stop.set()
                    print(json.dumps({'stage':'collection_error','error_type':type(exc).__name__}),flush=True)
                finally:
                    inflight[family]-=1
                    async with progress_lock:await progress()
            return
        try:await asyncio.gather(*(worker() for _ in range(args.concurrency)))
        finally:await browser.close();await llm.client.close()
    await progress()
    if stop.is_set():raise RuntimeError('Stopped on infrastructure or budget error; inspect preserved evidence')
    # Export only train; sealed test episodes never feed SFT or threshold selection.
    if args.phase=='teacher':
        export=BASE/'sft_export'
        if not export.exists():export_sft(output,BASE/'tasks/splits.json',export)
        write_new(output/'complete.json',{'qualified':dict(qualified),'total':sum(qualified.values()),'all_candidates_exhausted_or_quota_met':True,'cost_usd':ledger.spent['sail']})
    else:
        outcomes=[json.loads(p.read_text()) for p in (output/'episodes').glob('*/outcome.json')]
        scorable=[r for r in outcomes if r['status'] in ('submitted','turn_limit')]
        task_successes=sum(bool(r.get('check',{}).get('success')) for r in scorable)
        write_new(output/'complete.json',{'attempted':len(completed),'scorable_policy_episodes':len(scorable),'unscored_infrastructure_or_budget':len(outcomes)-len(scorable),'success':task_successes,'success_rate':task_successes/len(scorable) if scorable else None,'strict_quality_successes':sum(qualified.values()),'cost_usd':ledger.spent['sail'],'model':'google/gemma-4-31B-it','split':split,'scope':'Sail baseline; provider/precision parity with Fireworks must be checked before attributing differences solely to training.'})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--validation',required=True);p.add_argument('--phase',choices=['teacher','baseline','validation'],default='teacher');p.add_argument('--concurrency',type=int,default=2)
    args=p.parse_args()
    if not 1<=args.concurrency<=4:raise SystemExit('concurrency must be 1–4')
    asyncio.run(collect(args))
