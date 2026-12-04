"""Verify and publish the explicitly authorized follow-up after cloud cleanup.

`prepare` freezes a local publication plan. `run` waits for the experiment finisher,
integrates reports, runs offline tests, scans staged blobs and pushes only this work.
Requires the ignored plan; never loads or uploads cloud credentials.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from dotenv import dotenv_values

RUNTIME=Path('.runtime/followup')
PLAN=RUNTIME/'publication-plan.json'
GENERATED=('reports/followup_v4/','reports/failure_ai_review_sail/')


def git(*args):
    return subprocess.check_output(['git',*args],text=True).strip()


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    assert git('branch','--show-current')=='main'
    assert not git('diff','--cached','--name-only'),'Do not mix another staged change into this publication'
    changed=set(git('diff','--name-only').splitlines())
    changed.update(git('ls-files','--others','--exclude-standard').splitlines())
    changed.update(['docs/next_steps.md','scripts/finalize_followup.py'])
    assert all(p.startswith(('src/','scripts/','tests/','reports/','docs/','data/')) or p=='README.md' for p in changed)
    protected={p:sha(Path(p)) for p in changed if not p.startswith(GENERATED)}
    plan={'base_head':git('rev-parse','HEAD'),'protected_files_sha256':protected,
          'stage_paths':sorted({p for p in changed if not p.startswith(GENERATED)}|set(GENERATED)),
          'authorization':'User explicitly requested completing these experiments, updating reports, committing and pushing; cumulative caps AWS75/Sail200.'}
    assert not PLAN.exists(),'Publication plan already exists; inspect before replacing'
    PLAN.write_text(json.dumps(plan,indent=2)+'\n')
    print('Publication plan saved; credentials and ignored runtime/results excluded.')


def verify_old_tables(base):
    for name in ('README.md','reports/results.md'):
        old=git('show',base+':'+name)
        if name=='reports/results.md':old=old.split('## 6. Progress against the proposal')[0]
        else:old=old.split('## Main result',1)[1].split('## Findings',1)[0]
        current=Path(name).read_text()
        tables=re.findall(r'(?m)^\|.*(?:\n\|.*)+',old)
        assert tables and all(t in current for t in tables),f'An original scientific table changed: {name}'
    original=subprocess.check_output(['git','show',base+':reports/failure_labels/sheet.csv'])
    assert original==Path('reports/failure_labels/sheet.csv').read_bytes(),'Original human sheet changed'


def scan_index(plan):
    staged=git('diff','--cached','--name-only').splitlines()
    assert staged
    def allowed(path):
        return path in plan['stage_paths'] or any(path.startswith(p) for p in GENERATED)
    forbidden=re.compile(r'(^|/)(?:\.env(?:\..*)?|\.venv|\.runtime|\.aws|__pycache__|node_modules|\.pytest_cache)(?:/|$)|^results/|\.(?:pyc|tgz|tar\.gz)$')
    secret_names=('SAIL_API_KEY','FIREWORKS_API_KEY','FORUM_TEST_PASSWORD','AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','AWS_SESSION_TOKEN')
    env={**os.environ,**dotenv_values('.env')}
    secrets=[v.encode() for k,v in env.items() if k in secret_names and v and len(v)>=8]
    pattern=re.compile(rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bsk_[A-Za-z0-9]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----')
    for name in staged:
        assert allowed(name) and not forbidden.search(name),f'Unapproved or ignored path staged: {name}'
        blob=subprocess.check_output(['git','show',':'+name])
        assert not any(value in blob for value in secrets),f'Credential value found in staged file: {name}'
        assert not pattern.search(blob),f'Credential-like content found in staged file: {name}'
    print(f'Scanned {len(staged)} staged files: no actual configured secrets, token/key patterns or environment caches.')
    return len(staged)


def run():
    plan=json.loads(PLAN.read_text())
    def status(stage,**details):
        row={'utc':dt.datetime.now(dt.timezone.utc).isoformat(),'stage':stage,**details}
        (RUNTIME/'publication-status.json').write_text(json.dumps(row,indent=2)+'\n')
        print(json.dumps(row),flush=True)
    def python(*args):subprocess.run([sys.executable,*args],check=True)
    try:
        status('waiting_for_verified_results_and_cleanup')
        while True:
            try:state=json.loads((RUNTIME/'completion-status.json').read_text())
            except (FileNotFoundError,json.JSONDecodeError):time.sleep(15);continue
            if state['stage']=='failed':raise RuntimeError('Experiment finisher failed; inspect before publication')
            if state['stage']=='complete':break
            time.sleep(15)
        assert git('rev-parse','HEAD')==plan['base_head'] and git('branch','--show-current')=='main'
        assert not git('diff','--cached','--name-only'),'Another change was staged during the experiment'
        for name,want in plan['protected_files_sha256'].items():
            assert sha(Path(name))==want,f'File changed since publication preparation: {name}'
        status('integrating_reports')
        python('scripts/record_followup_costs.py')
        python('scripts/integrate_followup.py')
        verify_old_tables(plan['base_head'])
        status('offline_tests')
        test=subprocess.run([sys.executable,'-m','pytest','-q'],capture_output=True,text=True)
        print(test.stdout,flush=True)
        if test.returncode:raise RuntimeError('Offline tests failed; see ignored publication log')
        verification={'utc':dt.datetime.now(dt.timezone.utc).isoformat(),'offline_test_exit_code':test.returncode,
                      'summary':test.stdout.strip().splitlines()[-1],
                      'original_scientific_tables_preserved':True,'human_sheet_unchanged':True,
                      'measured_source_hashes_frozen':True,'human_failure_validation_complete':False}
        # Check measured source hashes again after all phases, before publication.
        for phase in ('smoke_mechanism','smoke_qwen','mechanism','qwen'):
            prov=json.loads((Path('results/followup_v4')/phase/'provenance.json').read_text())
            assert all(sha(Path(p))==h for p,h in prov['sources'].items())
        Path('reports/followup_v4/verification.json').write_text(json.dumps(verification,indent=2)+'\n')
        status('checking_remote_and_staging')
        subprocess.run(['git','fetch','origin','main'],check=True)
        assert git('rev-parse','origin/main')==plan['base_head'],'Remote main advanced; inspect and reconcile before publication'
        subprocess.run(['git','add','--',*plan['stage_paths']],check=True)
        subprocess.run(['git','diff','--cached','--check'],check=True)
        count=scan_index(plan)
        status('committing_and_pushing',files=count)
        subprocess.run(['git','commit','-m','Add failure reviews, mechanism controls and Qwen validation'],check=True)
        commit=git('rev-parse','HEAD')
        subprocess.run(['git','push','origin','HEAD:main'],check=True)
        remote=git('ls-remote','origin','refs/heads/main').split()[0]
        assert remote==commit,'Remote verification did not match the new commit'
        status('complete',commit=commit,remote_verified=True,staged_files_scanned=count)
    except Exception as exc:
        status('failed',error=f'{type(exc).__name__}: {exc}')
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','run']);args=parser.parse_args()
    if args.command=='prepare':prepare()
    else:run()
