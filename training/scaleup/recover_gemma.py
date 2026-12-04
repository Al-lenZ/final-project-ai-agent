"""Resume only the Gemma validation precheck without changing the teacher runner.

Retry transport/server failures before any browser action is executed. Old model
failures are final; only infrastructure-interrupted cases get a fresh browser run.
"""
import asyncio
from collections import Counter
import copy
import fcntl
import hashlib
import json
import os
import random
import time
import uuid

from sameweights.llm import InfraError, make_llm
from sameweights.providers import PROVIDERS
from training.scaleup.collect import BASE, ROOT, BoundedLLM, DurableLedger, register_routes
from training.trajectories import RecordingLLM, digest, load_split_manifest, write_new

SCORABLE = {'submitted', 'turn_limit'}
TRANSIENT = {408, 429, 500, 502, 503, 504}


class RetryModelRequests:
    def __init__(self, inner, audit_path, delays=(2, 5), sleep=asyncio.sleep):
        self.inner=inner;self.path=audit_path;self.delays=delays;self.sleep=sleep

    async def chat(self, model_key, messages, tools=None, **kwargs):
        snapshot=copy.deepcopy({'messages':messages,'tools':tools,'kwargs':kwargs})
        request_hash=digest(snapshot)
        for attempt in range(len(self.delays)+1):
            try:
                # Every attempt passes through BoundedLLM + durable reservation.
                return await self.inner.chat(model_key,copy.deepcopy(snapshot['messages']),
                    tools=copy.deepcopy(snapshot['tools']),**copy.deepcopy(snapshot['kwargs']))
            except InfraError as exc:
                transient=exc.status is None or exc.status in TRANSIENT
                retry=transient and attempt<len(self.delays)
                row={'time':time.time(),'request_sha256':request_hash,'attempt':attempt+1,
                     'http_status':exc.status,'retry':retry,'exception_type':type(exc).__name__,
                     'unknown_request_cost_kept_reserved':True}
                with self.path.open('a') as f:
                    f.write(json.dumps(row)+'\n');f.flush();os.fsync(f.fileno())
                print(json.dumps({'stage':'gemma_request_retry',**row}),flush=True)
                if not retry:raise
                await self.sleep(self.delays[attempt])


def inventory(output, selected_ids):
    rows={};attempts=Counter()
    for directory in (output/'episodes').glob('*'):
        if not (directory/'episode.json').exists():continue
        meta=json.loads((directory/'episode.json').read_text());tid=meta['task_id']
        if tid not in selected_ids:raise ValueError('Unexpected task in validation folder')
        attempts[tid]+=1
        path=directory/'outcome.json'
        if not path.exists():continue
        record=json.loads(path.read_text())
        if record['status'] in SCORABLE:
            if tid in rows:raise ValueError('Duplicate scorable attempt; refuse outcome selection')
            rows[tid]={'episode_id':directory.name,'task_id':tid,'status':record['status'],
                       'success':bool(record['check']['success']),'n':record['task']['n'],
                       'template':record['task']['template']}
    return rows,attempts


def save_progress(output, tasks, ledger, stage):
    rows,attempts=inventory(output,{t.id for t in tasks})
    result={'stage':stage,'job':os.environ.get('SLURM_JOB_ID'),'updated_unix':time.time(),
            'selected_tasks':len(tasks),'scorable_unique_tasks':len(rows),
            'task_successes':sum(r['success'] for r in rows.values()),
            'unresolved_tasks':sorted({t.id for t in tasks}-rows.keys()),
            'saved_attempts':sum(attempts.values()),'charged_or_reserved_usd':ledger.spent['sail'],
            'cap_usd':2.0,'model_failures_not_retried':True,'original_failures_preserved':True}
    path=output/'recovery-progress.json';tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,indent=2)+'\n');tmp.replace(path)
    print(json.dumps(result),flush=True)
    return result,rows


async def main():
    from dotenv import load_dotenv
    from multitab.run import load_tasks,run_episode
    from playwright.async_api import async_playwright
    load_dotenv(ROOT/'.env');register_routes()
    output=BASE/'validation'
    lock=(output/'collector.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    manifest,assignments=load_split_manifest(BASE/'tasks/splits.json')
    config=json.loads((output/'config.json').read_text())
    assert config['phase']=='validation' and config['model']=='gemma-31b' and config['budget_usd']==2
    assert config['manifest_sha256']==digest(manifest) and config['concurrency']==1
    assert (config['max_obs_chars'],config['turns_per_subtask'],config['actions_per_subtask'])==(30000,8,8)
    taskfile=BASE/'tasks/tasks.jsonl'
    proof=json.loads((BASE/f'site-validation-{os.environ["SLURM_JOB_ID"]}.json').read_text())
    assert proof['stage']=='passed' and proof['tasks_sha256']==hashlib.sha256(taskfile.read_bytes()).hexdigest()
    tasks=[t for t in load_tasks(taskfile) if assignments[t.id]['split']=='validation']
    random.Random(20261114).shuffle(tasks)
    tasks=[t for t in tasks if t.id.endswith(('-0011','-0012'))];assert len(tasks)==12
    rows,attempts=inventory(output,{t.id for t in tasks})
    ledger=DurableLedger(BASE/'validation-ledger.jsonl',{'sail':2})
    original=make_llm(PROVIDERS['sail'],ledger,1);original.client.max_retries=0
    inner=BoundedLLM(original.provider,original.client,ledger,1)
    llm=RetryModelRequests(inner,output/'request-retries.jsonl')
    policy={'request_max_attempts':3,'delays_seconds':[2,5],'retry_http_statuses':sorted(TRANSIENT),
            'retry_connection_or_timeout':True,'total_sail_cap_usd':2,'same_existing_ledger':True,
            'scorable_cases_never_rerun':True,'interrupted_episode_restart':'fresh isolated browser context/cart',
            'maximum_episode_attempts_per_task':3,'original_runner_unchanged':True}
    if not (output/'recovery-policy.json').exists():write_new(output/'recovery-policy.json',policy)
    else:assert json.loads((output/'recovery-policy.json').read_text())==policy
    save_progress(output,tasks,ledger,'recovering')
    try:
        async with async_playwright() as p:
            browser=await p.chromium.launch(headless=True)
            try:
                # Recover the interrupted case first, then the six untouched cases.
                pending=[t for t in tasks if t.id not in rows]
                pending.sort(key=lambda t:0 if attempts[t.id] else 1)
                for task in pending:
                    if attempts[task.id]>=3:raise RuntimeError('Episode recovery limit reached')
                    rec=RecordingLLM(llm,output/'episodes'/uuid.uuid4().hex,
                        {**assignments[task.id],'condition':'multitab_parallel','rep':0,
                         'split_manifest_sha256':digest(manifest),'recovery_attempt':attempts[task.id],
                         'recovery_policy':'bounded_transport_retries_v1'})
                    try:
                        record=await run_episode(browser,rec,task,'multitab_parallel','gemma-31b',0,
                            turns_per_subtask=8,max_obs_chars=30000,actions_per_subtask=8)
                    except Exception as exc:
                        rec.finish({'task':task.to_dict(),'status':'crashed','error_type':type(exc).__name__})
                        raise
                    rec.finish(record)
                    save_progress(output,tasks,ledger,'recovering')
                    if record['status'] not in SCORABLE:
                        raise RuntimeError('Non-scorable episode after bounded retries; preserve and inspect')
            finally:await browser.close()
    finally:await inner.client.close()
    result,rows=save_progress(output,tasks,ledger,'complete')
    assert result['scorable_unique_tasks']==12 and not result['unresolved_tasks']
    result.update(episodes=sorted(rows.values(),key=lambda x:x['task_id']),
                  success_rate=result['task_successes']/12,
                  scope='12 validation cases only, no held-out test or teacher data changed.')
    write_new(output/'recovery-complete.json',result)


if __name__=='__main__':asyncio.run(main())
