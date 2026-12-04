"""Read-only local watcher for already-submitted Babel jobs; never starts paid work."""
import datetime
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / '.runtime/training/babel-jobs.json'


def main():
    started = time.monotonic()
    while time.monotonic() - started < 48 * 3600:
        state = json.loads(STATE.read_text())
        ids = ','.join(state['jobs'].values())
        result = subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15', 'babel',
            f'sacct -X -n -P -j {ids} --format=JobID,State,ExitCode,Elapsed,NodeList'],
            capture_output=True, text=True, timeout=60)
        status = {'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'ssh_exit': result.returncode, 'jobs': result.stdout.strip().splitlines(),
                  'teacher_calls_started': False, 'gpu_job_submitted': False}
        path = STATE.with_name('babel-status.json')
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(status, indent=2)); temp.replace(path)
        print(json.dumps(status), flush=True)
        rows = [line.split('|') for line in status['jobs'] if line.strip()]
        if result.returncode == 0 and len(rows) == len(state['jobs']):
            pending = any(r[1].split('+')[0] in ('PENDING', 'RUNNING', 'CONFIGURING', 'COMPLETING', 'REQUEUED') for r in rows)
            if not pending:
                print('BABEL_CPU_JOBS_FINISHED_REVIEW_SITE_RUNTIME_NEXT', flush=True)
                return
        time.sleep(180)


if __name__ == '__main__':
    main()
