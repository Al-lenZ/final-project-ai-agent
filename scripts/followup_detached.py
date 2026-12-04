"""Repo-contained detached supervisor with a live heartbeat and exclusive lock.

The launcher exits immediately; the supervisor is reparented independently of the
interactive tool session. Scientific sources, grids, API limits and caps are unchanged.
"""
import argparse
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
RUNTIME=ROOT/'.runtime/followup'
STATE=RUNTIME/'detached-status.json'


def alive(pid):
    try:os.kill(pid,0);return True
    except ProcessLookupError:return False


def main(command):
    assert Path.cwd().resolve()==ROOT
    RUNTIME.mkdir(parents=True,exist_ok=True)
    if command=='start':
        if STATE.exists():
            old=json.loads(STATE.read_text())
            assert not (old['stage'] not in ('complete','failed') and alive(old['pid'])),'Supervisor already running'
        with (RUNTIME/'detached.log').open('a') as log:
            child=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'worker'],cwd=ROOT,
                                   stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                                   start_new_session=True,close_fds=True,
                                   env={**os.environ,'PYTHONUNBUFFERED':'1'})
        print(json.dumps({'detached_supervisor_pid':child.pid,'status_file':str(STATE.relative_to(ROOT))}))
        return
    with (RUNTIME/'detached.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        pin=json.loads((ROOT/'reports/followup_v4/browser_pin.json').read_text())
        executable=ROOT/pin['executable_relative_to_repo']
        import hashlib
        import playwright
        assert hashlib.sha256(executable.read_bytes()).hexdigest()==pin['executable_sha256']
        registry=Path(playwright.__file__).parent/'driver/package/lib/coreBundle.js'
        assert hashlib.sha256(registry.read_bytes()).hexdigest()==pin['playwright_registry_patched_sha256']
        os.environ['FOLLOWUP_CHROME_EXECUTABLE']=str(executable)
        def update(stage,**details):
            row={'pid':os.getpid(),'parent_pid':os.getppid(),'utc':dt.datetime.now(dt.timezone.utc).isoformat(),
                 'stage':stage,**details}
            tmp=STATE.with_suffix('.tmp');tmp.write_text(json.dumps(row,indent=2)+'\n');tmp.replace(STATE)
        child=None
        def interrupted(signum,frame):raise KeyboardInterrupt(f'Signal {signum}')
        signal.signal(signal.SIGHUP,signal.SIG_IGN)
        signal.signal(signal.SIGTERM,interrupted)
        keeper=subprocess.Popen(['caffeinate','-i','-w',str(os.getpid())],stdin=subprocess.DEVNULL)
        try:
            for stage,script in [('websites','followup_local.py'),('review_backup_cleanup','finish_followup.py'),
                                 ('reports_tests_commit_push','finalize_followup.py')]:
                update(stage)
                args=[sys.executable,str(ROOT/'scripts'/script)]
                if script=='finalize_followup.py':args+=['run']
                with (RUNTIME/f'detached-{stage}.log').open('a') as log:
                    child=subprocess.Popen(args,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
                    while child.poll() is None:
                        update(stage,child_pid=child.pid)
                        time.sleep(15)
                if child.returncode:raise RuntimeError(f'{stage} exited with code {child.returncode}; see its log')
            update('complete')
        except BaseException as exc:
            update('failed',error=f'{type(exc).__name__}: {exc}')
            raise
        finally:
            if child is not None and child.poll() is None:
                os.killpg(child.pid,signal.SIGTERM)
                child.wait(timeout=45)
            if keeper.poll() is None:keeper.terminate();keeper.wait(timeout=10)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['start','worker'])
    main(parser.parse_args().command)
