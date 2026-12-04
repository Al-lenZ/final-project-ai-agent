"""Launch one bounded-duration temporary experiment instance, recording every created resource.

This script uses the existing local AWS profile; credentials are never copied to the VM.
The user authorized AWS $50 and Sail $100 on 2026-11-10.
"""
import datetime as dt
import ipaddress
import json
import os
import ssl
from pathlib import Path
import subprocess
import urllib.request
import certifi

ROOT = Path(__file__).resolve().parents[1]
STATE = (ROOT / os.environ.get('AGENT_AWS_STATE_DIR', '.runtime/aws')).resolve()
if not STATE.is_relative_to(ROOT):
    raise SystemExit('AWS state must remain inside the repo')
REGION = 'us-east-1'
NAME = os.environ.get('AGENT_AWS_NAME', 'ai-agent-supplement-20261110')
WATCHDOG_HOURS = int(os.environ.get('AGENT_AWS_WATCHDOG_HOURS', '72'))
if not 1 <= WATCHDOG_HOURS <= 72:
    raise SystemExit('Watchdog must be between1 and72hours')


def aws(*args):
    p = subprocess.run(['aws', '--profile', 'default', '--region', REGION, *args, '--output', 'json'],
                       capture_output=True, text=True, env={**os.environ, 'AWS_PAGER': ''}, check=False)
    if p.returncode:
        raise RuntimeError(p.stderr.strip())
    return json.loads(p.stdout) if p.stdout.strip() else {}


def main():
    STATE.mkdir(parents=True, exist_ok=True)
    state_path = STATE / 'instance.json'
    state = json.loads(state_path.read_text()) if state_path.exists() else {
             'region': REGION, 'name': NAME, 'aws_budget_usd': 50, 'sail_budget_usd': 100,
             'instance_type': 'm7i.2xlarge', 'hourly_compute_usd': 0.4032, 'watchdog_hours': WATCHDOG_HOURS,
             'root_volume_gib': 120, 'created_at': dt.datetime.now(dt.timezone.utc).isoformat()}
    if state.get('instance_id'):
        raise SystemExit('Instance already recorded; resume that instance rather than launching another.')
    prior_cost = ROOT / 'reports/supplement_v3/costs.json'
    prior = json.loads(prior_cost.read_text())['aws_usd']['subtotal'] if prior_cost.exists() else 0
    if prior + WATCHDOG_HOURS * 0.45 + 3 > 50:
        raise SystemExit('Cumulative AWS estimate plus runtime/storage/IP margin would exceed $50')
    state['cumulative_prior_aws_estimate_usd'] = prior

    def save():
        state_path.write_text(json.dumps(state, indent=2) + '\n')
        state_path.chmod(0o600)

    identity = aws('sts', 'get-caller-identity')
    state['account'] = identity['Account']
    images = aws('ec2', 'describe-images', '--owners', '099720109477', '--filters',
                 'Name=name,Values=ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*',
                 'Name=state,Values=available')['Images']
    image = max(images, key=lambda x: x['CreationDate'])
    state['ami'] = image['ImageId']
    vpc = aws('ec2', 'describe-vpcs', '--filters', 'Name=is-default,Values=true')['Vpcs'][0]['VpcId']
    subnets = aws('ec2', 'describe-subnets', '--filters', f'Name=vpc-id,Values={vpc}')['Subnets']
    offered = {x['Location'] for x in aws('ec2', 'describe-instance-type-offerings', '--location-type',
               'availability-zone', '--filters', 'Name=instance-type,Values=m7i.2xlarge')['InstanceTypeOfferings']}
    subnet = sorted((s for s in subnets if s['MapPublicIpOnLaunch'] and s['AvailabilityZone'] in offered),
                    key=lambda s: s['AvailabilityZone'])[0]
    state['subnet'] = subnet['SubnetId']
    ip = urllib.request.urlopen('https://checkip.amazonaws.com', timeout=15,
                                context=ssl.create_default_context(cafile=certifi.where())).read().decode().strip()
    state['ssh_source_cidr'] = str(ipaddress.ip_address(ip)) + '/32'
    save()
    key = STATE / 'id_ed25519'
    if not key.exists():
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', NAME, '-f', str(key)], check=True)
    if not state.get('key_pair_id'):
        result = aws('ec2', 'import-key-pair', '--key-name', NAME, '--public-key-material',
                     'fileb://' + str(key) + '.pub')
        state['key_pair_id'] = result['KeyPairId']
        state['key_name'] = NAME
        save()
    if not state.get('security_group_id'):
        group = aws('ec2', 'create-security-group', '--group-name', NAME,
                    '--description', 'Temporary AI agent experiment; SSH only from owner IP', '--vpc-id', vpc)
        state['security_group_id'] = group['GroupId']
        save()
    group_id = state['security_group_id']
    permissions = aws('ec2', 'describe-security-groups', '--group-ids', group_id)['SecurityGroups'][0]['IpPermissions']
    has_ssh = any(p.get('FromPort') == 22 and any(i['CidrIp'] == state['ssh_source_cidr']
                 for i in p.get('IpRanges', [])) for p in permissions)
    if not has_ssh:
        aws('ec2', 'authorize-security-group-ingress', '--group-id', group_id, '--ip-permissions',
            json.dumps([{'IpProtocol': 'tcp', 'FromPort': 22, 'ToPort': 22,
                         'IpRanges': [{'CidrIp': state['ssh_source_cidr'], 'Description': NAME}]}]))
    # An absolute systemd timer survives reboots. Shutdown stops the VM, preserving results.
    deadline = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=WATCHDOG_HOURS)
    state['watchdog_deadline_utc'] = deadline.isoformat()
    bootstrap = (ROOT / 'scripts/aws-bootstrap.sh').read_text()
    timer = f'''#!/bin/bash
set -euo pipefail
cat > /etc/systemd/system/agent-budget-stop.service <<'SERVICE'
[Unit]
Description=Stop experiment VM at budget deadline
[Service]
Type=oneshot
ExecStart=/sbin/poweroff
SERVICE
cat > /etc/systemd/system/agent-budget-stop.timer <<'TIMER'
[Unit]
Description=Absolute experiment budget deadline
[Timer]
OnCalendar={deadline.strftime('%Y-%m-%d %H:%M:%S')} UTC
Persistent=true
Unit=agent-budget-stop.service
[Install]
WantedBy=timers.target
TIMER
systemctl daemon-reload
systemctl enable --now agent-budget-stop.timer
'''
    user_data = STATE / 'user-data.sh'
    user_data.write_text(timer + '\n' + bootstrap.removeprefix('#!/bin/bash\n'))
    tags = [{'Key': 'Name', 'Value': NAME}, {'Key': 'Project', 'Value': '11768-final-project'},
            {'Key': 'BudgetUSD', 'Value': '50'}, {'Key': 'Temporary', 'Value': 'true'}]
    result = aws('ec2', 'run-instances', '--image-id', image['ImageId'], '--instance-type', state['instance_type'],
        '--count', '1', '--key-name', NAME,
        '--client-token', NAME, '--instance-initiated-shutdown-behavior', 'stop',
        '--metadata-options', 'HttpTokens=required,HttpEndpoint=enabled',
        '--network-interfaces', json.dumps([{'DeviceIndex': 0, 'SubnetId': subnet['SubnetId'],
                                           'Groups': [group_id], 'AssociatePublicIpAddress': True}]),
        '--block-device-mappings', json.dumps([{'DeviceName': image['RootDeviceName'], 'Ebs': {
            'VolumeSize': 120, 'VolumeType': 'gp3', 'Encrypted': True, 'DeleteOnTermination': True}}]),
        '--tag-specifications', json.dumps([{'ResourceType': 'instance', 'Tags': tags},
                                            {'ResourceType': 'volume', 'Tags': tags}]),
        '--user-data', 'file://' + str(user_data))
    instance = result['Instances'][0]
    state['instance_id'] = instance['InstanceId']
    save()
    print(json.dumps({k: state[k] for k in ('instance_id', 'instance_type', 'region', 'watchdog_deadline_utc')}, indent=2))


if __name__ == '__main__':
    main()
