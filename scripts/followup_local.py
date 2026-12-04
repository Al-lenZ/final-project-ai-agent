"""Supervise the authorized local agent runs and a website-only SSH tunnel.

Run from the repository root through repo-run. No keys are uploaded. Website
validation and credential download must have completed before this starts.
"""
import datetime as dt
import json
import os
import signal
from pathlib import Path
import subprocess
import sys
import time
from threading import Event, Thread

from multitab.followup import BASE, PHASES, audit, require_review


def archive_attempt(source, destination):
    """An immutable snapshot: never merge a resumed attempt into an older one."""
    import hashlib
    import shutil
    assert not destination.exists(),f'Attempt snapshot already exists: {destination}'
    shutil.copytree(source,destination)
    for p in source.rglob('*'):
        if p.is_file():
            assert hashlib.sha256(p.read_bytes()).digest()==hashlib.sha256((destination/p.relative_to(source)).read_bytes()).digest()


def main():
    require_review()
    state_dir=Path('.runtime/aws_followup')
    state=json.loads((state_dir/'instance.json').read_text())
    assert state['name'].startswith('ai-agent-followup-'), 'Use only the recorded follow-up instance'
    assert Path('results/followup_v4/environment_validation.json').exists()
    deadline=dt.datetime.fromisoformat(state['watchdog_deadline_utc'])-dt.timedelta(minutes=30)
    BASE.mkdir(parents=True,exist_ok=True)
    logroot=Path('.runtime/followup');logroot.mkdir(parents=True,exist_ok=True)
    stop=Event();tunnel=[None];child=None
    def interrupted(signum,frame):raise KeyboardInterrupt(f'Signal {signum}')
    signal.signal(signal.SIGTERM,interrupted)
    def status(stage,**kwargs):
        (logroot/'status.json').write_text(json.dumps({'stage':stage,'utc':dt.datetime.now(dt.timezone.utc).isoformat(),**kwargs},indent=2)+'\n')
        print(stage,kwargs,flush=True)
    ssh=['ssh','-F','/dev/null','-N','-i',str(state_dir/'id_ed25519'),'-o',f'UserKnownHostsFile={state_dir}/known_hosts',
         '-o','StrictHostKeyChecking=yes','-o','IdentitiesOnly=yes','-o','ExitOnForwardFailure=yes',
         '-o','ConnectTimeout=10','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3',
         '-L','127.0.0.1:7770:127.0.0.1:7770','-L','127.0.0.1:9999:127.0.0.1:9999','ubuntu@'+state['public_ip']]
    def tunnel_watch():
        with (logroot/'tunnel.log').open('a') as log:
            while not stop.is_set():
                if tunnel[0] is None or tunnel[0].poll() is not None:
                    tunnel[0]=subprocess.Popen(ssh,stdout=log,stderr=log)
                stop.wait(5)
    thread=Thread(target=tunnel_watch,daemon=True);thread.start()
    try:
        # Readiness is retried without starting paid model calls.
        import urllib.request
        for _ in range(30):
            try:
                for url in ('http://localhost:7770/','http://127.0.0.1:9999/'):
                    with urllib.request.urlopen(url,timeout=10) as r:assert r.status==200
                break
            except Exception:time.sleep(2)
        else:raise RuntimeError('Website forwards not ready')
        import asyncio
        import importlib.metadata
        import platform
        from playwright.async_api import async_playwright
        async def chrome_version():
            async with async_playwright() as p:
                browser=await p.chromium.launch(channel='chrome',headless=True)
                version=browser.version
                await browser.close()
                return version
        environment={'python':sys.version,'os':platform.system(),'os_release':platform.release(),
                     'architecture':platform.machine(),'chrome':asyncio.run(chrome_version()),
                     'playwright':importlib.metadata.version('playwright'),
                     'openai_sdk':importlib.metadata.version('openai'),
                     'sites':'EC2 us-east-1, Docker loopback ports over SSH',
                     'agent_and_browser':'local host; all four mechanism cells share this setup'}
        original=BASE/'runtime_environment.json'
        if original.exists():
            previous=json.loads(original.read_text())
            for k in ('python','os','os_release','architecture','chrome','playwright','openai_sdk'):
                assert environment[k]==previous[k],f'Runtime changed on resume: {k}; inspect before mixing timings'
            stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            (BASE/f'runtime_environment_recovery_{stamp}.json').write_text(json.dumps(environment,indent=2)+'\n')
        else:original.write_text(json.dumps(environment,indent=2)+'\n')
        for phase,(_,tasks,conditions,reps,_,_) in PHASES.items():
            if len(audit(phase))==len(tasks.read_text().splitlines())*len(conditions)*reps:
                audit(phase,True);continue
            complete=False
            snapshots=BASE/phase/'retry_snapshots'
            used=[int(p.name.removeprefix('attempt_')) for p in snapshots.glob('attempt_*') if p.is_dir()]
            for attempt in range(max(used,default=0)+1,4):
                status(phase,attempt=attempt)
                with (logroot/f'{phase}.log').open('a') as log:
                    child=subprocess.Popen([sys.executable,'-m','multitab.followup',phase],stdout=log,stderr=log,start_new_session=True)
                    while child.poll() is None:
                        if dt.datetime.now(dt.timezone.utc)>=deadline:
                            os.killpg(child.pid,signal.SIGTERM)
                            child.wait(timeout=30)
                            raise RuntimeError('Stopped before cloud budget deadline')
                        time.sleep(5)
                if child.returncode==0:
                    audit(phase,True);complete=True;break
                # Retain every unsuccessful infrastructure attempt before retry.
                source=BASE/phase/'episodes';dest=BASE/phase/'retry_snapshots'/f'attempt_{attempt}'
                if source.exists():archive_attempt(source,dest)
                audit(phase)
                # Budget failures require inspection, never automatic budget enlargement.
                if any(json.loads(p.read_text()).get('status')=='budget' for p in source.glob('*.json')):
                    raise RuntimeError(f'{phase} hit its frozen spend cap')
            if not complete:raise RuntimeError(f'{phase} incomplete after three infrastructure attempts')
        status('complete')
    except BaseException as exc:
        status('failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        if child is not None and child.poll() is None:
            os.killpg(child.pid,signal.SIGTERM)
            child.wait(timeout=30)
        stop.set();thread.join(timeout=10)
        if tunnel[0] is not None and tunnel[0].poll() is None:
            tunnel[0].terminate();tunnel[0].wait(timeout=15)


if __name__=='__main__':main()
