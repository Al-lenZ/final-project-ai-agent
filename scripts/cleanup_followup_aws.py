"""Delete only this task's recorded cloud resources, after verified local backup."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import time


def main():
    root=Path('.runtime/aws_followup');p=root/'instance.json';state=json.loads(p.read_text())
    assert state['name'].startswith('ai-agent-followup-')
    proof=json.loads(Path('.runtime/followup/backup-verification.json').read_text())
    assert proof['full_grid_verified'] and proof['coverage']=={'smoke_mechanism':4,'smoke_qwen':3,'mechanism':336,'qwen':252}
    assert proof['ai_review_coverage']=={'reports/failure_ai_review':100,'reports/failure_ai_review_sail':100}
    import hashlib
    assert hashlib.sha256(Path(proof['archive']).read_bytes()).hexdigest()==proof['archive_sha256']
    def aws(*args):
        x=subprocess.run(['aws','--profile','default','--region',state['region'],*args,'--output','json'],
                         capture_output=True,text=True)
        if x.returncode:raise RuntimeError(x.stderr.strip())
        return json.loads(x.stdout) if x.stdout.strip() else {}
    instance=aws('ec2','describe-instances','--instance-ids',state['instance_id'])['Reservations'][0]['Instances'][0]
    assert any(t['Key']=='Name' and t['Value']==state['name'] for t in instance['Tags'])
    before=root/'cleanup-before.json'
    if before.exists():
        saved=json.loads(before.read_text());assert saved['instance_id']==state['instance_id']
        volumes=saved['volumes']
    else:
        volumes=[x['Ebs']['VolumeId'] for x in instance.get('BlockDeviceMappings',[])]
        assert len(volumes)==1,'Expected only this task\'s root disk; inspect unexpected attachments'
        disk=aws('ec2','describe-volumes','--volume-ids',*volumes)['Volumes'][0]
        assert disk['Size']==120 and disk['Encrypted']
        assert any(t['Key']=='Name' and t['Value']==state['name'] for t in disk['Tags'])
        before.write_text(json.dumps({'instance_id':state['instance_id'],'volumes':volumes},indent=2)+'\n')
    aws('ec2','terminate-instances','--instance-ids',state['instance_id'])
    # AWS waiter polls internally; invoke this script asynchronously and monitor from the active task.
    aws('ec2','wait','instance-terminated','--instance-ids',state['instance_id'])
    for key,cmd,flag in [('security_group_id','delete-security-group','--group-id'),('key_pair_id','delete-key-pair','--key-pair-id')]:
        for attempt in range(12):
            try:
                aws('ec2',cmd,flag,state[key]);break
            except RuntimeError as exc:
                if 'InvalidGroup.NotFound' in str(exc) or 'InvalidKeyPair.NotFound' in str(exc):break
                if 'DependencyViolation' not in str(exc) or attempt==11:raise
                time.sleep(5)
    remaining=aws('ec2','describe-volumes','--filters','Name=attachment.instance-id,Values='+state['instance_id'])['Volumes']
    assert not remaining
    if volumes:
        aws('ec2','wait','volume-deleted','--volume-ids',*volumes)
    all_volumes=aws('ec2','describe-volumes','--filters','Name=volume-id,Values='+','.join(volumes))['Volumes']
    assert not all_volumes,'Recorded root volume still exists'
    receipt={'terminated_instance_id':state['instance_id'],'deleted_volume_ids':volumes,
             'security_group_deleted':state['security_group_id'],'key_pair_deleted':state['key_pair_id'],
             'termination_verified_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
             'backup_archive_sha256':proof['archive_sha256'],'only_recorded_task_resources_deleted':True}
    (root/'cleanup-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    state['state']='terminated';p.write_text(json.dumps(state,indent=2)+'\n')
    print('Follow-up EC2, root disk, security group and key pair deleted after verified local backup.')


if __name__=='__main__':main()
