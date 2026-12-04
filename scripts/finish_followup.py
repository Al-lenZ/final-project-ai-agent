"""Finish the authorized review, audits and cleanup after the website controller.

No new experimental conditions or paid reruns are introduced here. The separate
Sail review has its own persistent $8 cap and cannot overlap the timing study.
"""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import time


def main():
    runtime=Path('.runtime/followup')
    def status(stage,**details):
        row={'utc':dt.datetime.now(dt.timezone.utc).isoformat(),'stage':stage,**details}
        (runtime/'completion-status.json').write_text(json.dumps(row,indent=2)+'\n')
        print(json.dumps(row),flush=True)
    def run(*args):
        subprocess.run([sys.executable,*args],check=True)
    try:
        status('waiting_for_website_controller')
        while True:
            try:state=json.loads((runtime/'status.json').read_text())
            except (FileNotFoundError,json.JSONDecodeError):time.sleep(15);continue
            if state['stage']=='failed':raise RuntimeError('Website controller failed; inspect before continuing')
            if state['stage']=='complete':break
            time.sleep(15)
        status('authorized_sail_review')
        run('scripts/recover_followup.py','check')
        run('scripts/review_failures_sail.py','run')
        status('analysis_and_backup')
        run('-m','multitab.followup','report')
        run('scripts/analyze_followup.py')
        run('scripts/analyze_runtime_sensitivity.py')
        run('scripts/backup_followup.py')
        status('cleaning_recorded_cloud_resources')
        run('scripts/cleanup_followup_aws.py')
        run('scripts/record_followup_costs.py')
        status('complete')
    except Exception as exc:
        status('failed',error=f'{type(exc).__name__}: {exc}')
        raise


if __name__=='__main__':main()
