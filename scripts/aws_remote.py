"""Use only this task's EC2 instance; SSH state and transfers stay inside the repo."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
STATE = (ROOT / os.environ.get('AGENT_AWS_STATE_DIR', '.runtime/aws')).resolve()
if not STATE.is_relative_to(ROOT):
    raise SystemExit('AWS state must remain inside the repo')


def aws(state, *args):
    p = subprocess.run(['aws', '--profile', 'default', '--region', state['region'], *args, '--output', 'json'],
                       capture_output=True, text=True, env={**os.environ, 'AWS_PAGER': ''}, check=True)
    return json.loads(p.stdout) if p.stdout.strip() else {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['status', 'exec', 'upload', 'download'])
    parser.add_argument('args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    state_path = STATE / 'instance.json'
    state = json.loads(state_path.read_text())
    instance = aws(state, 'ec2', 'describe-instances', '--instance-ids', state['instance_id'])['Reservations'][0]['Instances'][0]
    state['public_ip'] = instance.get('PublicIpAddress')
    state['state'] = instance['State']['Name']
    state_path.write_text(json.dumps(state, indent=2) + '\n')
    if args.command == 'status':
        print(json.dumps({k: state[k] for k in ('instance_id', 'state', 'public_ip', 'watchdog_deadline_utc')}, indent=2))
        return
    if not state.get('public_ip'):
        raise SystemExit('No public address yet')
    ssh = ['-F', '/dev/null', '-i', str(STATE / 'id_ed25519'), '-o', f'UserKnownHostsFile={STATE}/known_hosts',
           '-o', 'StrictHostKeyChecking=accept-new', '-o', 'IdentitiesOnly=yes',
           '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=3']
    host = 'ubuntu@' + state['public_ip']
    if args.command == 'exec':
        if len(args.args) != 1:
            raise SystemExit('Pass exactly one quoted remote shell command')
        result = subprocess.run(['ssh', *ssh, host, args.args[0]])
    else:
        if len(args.args) != 2:
            raise SystemExit('Pass local and remote paths (upload), or remote and local paths (download)')
        if args.command == 'upload':
            local, remote = args.args
        else:
            remote, local = args.args
        local_path = Path(local).resolve()
        if not local_path.is_relative_to(ROOT):
            raise SystemExit('Local transfer path must be inside repo')
        if args.command == 'download':
            local_path.parent.mkdir(parents=True, exist_ok=True)
        endpoints = [str(local_path), f'{host}:{remote}'] if args.command == 'upload' else [f'{host}:{remote}', str(local_path)]
        result = subprocess.run(['scp', *ssh, *endpoints])
    raise SystemExit(result.returncode)


if __name__ == '__main__':
    main()
