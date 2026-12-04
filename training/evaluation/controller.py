"""Bounded CPU orchestration: sequential dedicated inference, never RL/trainer."""
import datetime, fcntl, json, os, signal, subprocess, sys, time, urllib.request, urllib.error
from pathlib import Path
from dotenv import load_dotenv
from training.evaluation.paired import ROOT,OUT,save
ACCOUNT='accounts/yutengz-f2m8mqx4vbwm'
MODEL='accounts/fireworks/models/gemma-4-31b-it'
SFT=ACCOUNT+'/models/mt-gemma-sft-20261115-step257'
SHAPE='accounts/fireworks/deploymentShapes/rft-gemma-4-31b-it/versions/wocy12fz'
STATE=ROOT/'.runtime/fireworks-controller'
DEPLOYMENT=ACCOUNT+'/deployments/mt-paired-v2-sft'
ATTEMPT='recovery-v2'

def api(path,method='GET',body=None):
    req=urllib.request.Request('https://api.fireworks.ai/v1/'+path,method=method,data=json.dumps(body).encode() if body is not None else None,headers={'Authorization':'Bearer '+os.environ['FIREWORKS_API_KEY'],'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code==404:return None
        # Provider error text is useful but omit any accidental credential reflection.
        text=e.read().decode().replace(os.environ['FIREWORKS_API_KEY'],'<redacted>')
        raise RuntimeError(f'HTTP {e.code}: {text[:3000]}') from None

def delete(name):
    start=time.time()
    for _ in range(20):
        try:
            current=api(name)
            if current is None or current.get('state')=='DELETED':return {'confirmed':True,'seconds':time.time()-start}
            if current.get('state')!='DELETING':api(name+'?ignoreChecks=true','DELETE')
        except Exception as e:print('CLEANUP_RETRY',str(e),flush=True)
        time.sleep(6)
    raise RuntimeError('Deployment cleanup unconfirmed: '+name)

def stop(signum,frame):raise InterruptedError('Controller termination')

def run():
    load_dotenv(STATE/'credentials.env')
    # Keep Sail auth in inherited process memory if its older collection lease ends.
    load_dotenv(ROOT/'.env')
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    lock=(STATE/'paired-evaluation.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    launch=json.loads((OUT/'launch-approved.json').read_text())
    assert launch['max_new_resource_usd']==40 and launch['prior_reserved_usd']==140
    assert 140+40+20==200
    existing=api(ACCOUNT+'/deployments')
    assert not existing.get('deployments'), 'Other deployment active; do not overlap spend'
    results=[]
    # User requires the baseline on Sail, never on a dedicated GPU deployment.
    for phase in ('validation','test'):
        ids=json.loads((OUT/'plan.json').read_text())[phase+'_ids' if phase=='validation' else 'test_ids']
        if all((OUT/'base'/phase/tid/'outcome.json').exists() for tid in ids):continue
        subprocess.run([sys.executable,'-m','training.evaluation.paired','worker','--arm','base','--route','google/gemma-4-31B-it','--phase',phase,'--deadline',str(time.time()+3600)],check=True)
        if phase=='validation':
            rows=[json.loads(p.read_text()) for p in (OUT/'base'/'validation').glob('*/outcome.json')]
            assert len(rows)==6 and all(r['status'] in ('submitted','turn_limit') for r in rows),'Sail validation infrastructure failure; stop before test'
    for arm,model in [('sft',SFT)]:
        deployment=DEPLOYMENT.rsplit('/',1)[-1]
        name=DEPLOYMENT
        assert api(name) is None,'Never silently reuse a deployment'
        assert not api(ACCOUNT+'/deployments').get('deployments'),'Another GPU deployment appeared; stop'
        plan=json.loads((OUT/'plan.json').read_text())
        assert all((OUT/'base'/'test'/tid/'outcome.json').exists() for tid in plan['test_ids']), 'Baseline incomplete; do not provision GPU'
        prior=json.loads((OUT/'sft-resource-attempt1.json').read_text())
        assert prior['cleanup']['confirmed'] and prior['walltime_estimate_usd']<1
        watch=json.loads((OUT/'watchdog-heartbeat.json').read_text())
        assert watch['attempt']==ATTEMPT and time.time()-watch['time']<30,'Independent CPU watchdog is not active'
        started=time.time();deadline=started+2520
        expiry=datetime.datetime.fromtimestamp(deadline,datetime.timezone.utc).isoformat().replace('+00:00','Z')
        record={'attempt':ATTEMPT,'watchdog_job':watch['job_id'],'prior_attempt_estimate_usd':prior['walltime_estimate_usd'],'arm':arm,'model':model,'deployment':name,'started_unix':started,'deadline_unix':deadline,'hourly_usd':52}
        save(OUT/(arm+'-resource.json'),record)
        try:
            body={'baseModel':model,'displayName':'Bounded paired browser evaluation '+arm,'minReplicaCount':1,'maxReplicaCount':1,'deploymentShape':SHAPE,'enableHotLoad':False,'expireTime':expiry}
            created=api(ACCOUNT+'/deployments?deploymentId='+deployment+'&disableSpeculativeDecoding=true','POST',body)
            save(OUT/(arm+'-deployment.json'),created)
            # The live API drops expireTime. A separately allocated CPU watchdog
            # enforces this deadline even when the controller job exits.
            record['server_expiry_retained']=bool(created.get('expireTime'))
            save(OUT/(arm+'-resource.json'),record)
            while time.time()<min(deadline-900,started+900):
                d=api(name);save(OUT/(arm+'-deployment.json'),d)
                print(json.dumps({'arm':arm,'stage':'deployment','state':d.get('state'),'elapsed':round(time.time()-started)}),flush=True)
                if d.get('state')=='READY':break
                if d.get('state') in ('FAILED','DELETED'):raise RuntimeError('Deployment failed')
                time.sleep(15)
            else:raise TimeoutError('Deployment readiness exceeded 15 minutes')
            route=model+'#'+name
            for phase in ('validation','test'):
                cmd=[sys.executable,'-m','training.evaluation.paired','worker','--arm',arm,'--route',route,'--phase',phase,'--deadline',str(deadline-120)]
                child=subprocess.Popen(cmd,start_new_session=True)
                try:rc=child.wait(timeout=max(1,deadline-120-time.time()))
                finally:
                    if child.poll() is None:
                        os.killpg(child.pid,signal.SIGTERM)
                        try:child.wait(timeout=10)
                        except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
                if rc:raise RuntimeError(f'{phase} worker failed: {rc}')
                if phase=='validation':
                    rows=[json.loads(p.read_text()) for p in (OUT/arm/'validation').glob('*/outcome.json')]
                    assert len(rows)==6 and all(r['status'] in ('submitted','turn_limit') for r in rows),'Validation infrastructure failure; stop before test'
        except Exception as e:
            record['error']=str(e);raise
        finally:
            record['cleanup']=delete(name);record['ended_unix']=time.time()
            record['walltime_estimate_usd']=(time.time()-started)*52/3600
            save(OUT/(arm+'-resource.json'),record);results.append(record)
        assert prior['walltime_estimate_usd']+sum(r['walltime_estimate_usd'] for r in results)<40
    subprocess.run([sys.executable,'-m','training.evaluation.paired','summary'],check=True)
    summary=json.loads((OUT/'summary.json').read_text())
    status='complete' if all(a['completed']==summary['assigned_pairs'] for a in summary['arms'].values()) else 'incomplete_budget'
    save(OUT/'complete.json',{'status':status,'resources':results,'active_deployments':api(ACCOUNT+'/deployments'),'completed_unix':time.time()})
    # A bounded CPU-only window for copying evidence; GPUs are already gone.
    print('EVALUATION_FINISHED_GPU_RELEASED_EVIDENCE_READY',flush=True)
    for _ in range(12):
        if (OUT/'evidence-copied.json').exists():break
        time.sleep(10)

if __name__=='__main__':run()
