"""Download the verified EC2 website metadata and synthetic forum credential.

The remote .env contains only the newly generated forum password. Its contents are
captured in memory and never printed. Local Sail/AWS credentials are never uploaded.
"""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile


def main():
    state_dir=Path('.runtime/aws_followup')
    state=json.loads((state_dir/'instance.json').read_text())
    assert state['name'].startswith('ai-agent-followup-')
    ssh=['-F','/dev/null','-i',str(state_dir/'id_ed25519'),'-o',f'UserKnownHostsFile={state_dir}/known_hosts',
         '-o','StrictHostKeyChecking=yes','-o','IdentitiesOnly=yes','-o','ConnectTimeout=10']
    host='ubuntu@'+state['public_ip']
    remote='/home/ubuntu/final-project-ai-agent'
    files=['.runtime/experiment.log','.runtime/docker-image-digests.jsonl',
           'results/supplement_v3/environment_validation.json','.runtime/site-setup.log',
           '.runtime/followup-sites.log','.runtime/followup-sites-verified.ok']
    subprocess.run(['ssh',*ssh,host,f'cd {remote} && test -f .runtime/followup-sites-verified.ok && '
                    'tar -czf .runtime/followup-environment.tgz '+' '.join(files)],check=True)
    archive=state_dir/'environment.tgz'
    subprocess.run(['scp',*ssh,f'{host}:{remote}/.runtime/followup-environment.tgz',str(archive)],check=True)
    dest=state_dir/'environment';dest.mkdir(exist_ok=True)
    with tarfile.open(archive) as a:
        assert set(a.getnames())==set(files)
        a.extractall(dest,filter='data')
    credential=subprocess.run(['ssh',*ssh,host,f'cat {remote}/.env'],check=True,capture_output=True,text=True).stdout.strip()
    assert re.fullmatch(r'FORUM_TEST_PASSWORD=Ft-[0-9a-f]{40}',credential),'Unexpected remote credential format'
    env=Path('.env')
    old=env.read_text()
    new=re.sub(r'^FORUM_TEST_PASSWORD=.*$',credential,old,flags=re.M)
    if not re.search(r'^FORUM_TEST_PASSWORD=',old,re.M):new=old.rstrip()+'\n'+credential+'\n'
    env.write_text(new);env.chmod(0o600)
    report=json.loads((dest/'results/supplement_v3/environment_validation.json').read_text())
    report['execution_architecture']='Local browser and agent, EC2 sites over SSH forwards; no Sail or AWS key uploaded.'
    report['followup_task_sha256']=hashlib.sha256(Path('data/followup_v4_tasks.jsonl').read_bytes()).hexdigest()
    report['environment_archive_sha256']=hashlib.sha256(archive.read_bytes()).hexdigest()
    out=Path('results/followup_v4');out.mkdir(exist_ok=True,parents=True)
    (out/'environment_validation.json').write_text(json.dumps(report,indent=2)+'\n')
    shutil.copy2(dest/'.runtime/docker-image-digests.jsonl',out/'docker-image-digests.jsonl')
    print('Verified environment downloaded; local forum credential updated without printing; Sail key stayed local.')


if __name__=='__main__':main()
