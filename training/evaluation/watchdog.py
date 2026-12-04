"""Independent CPU job: never creates resources; deletes only this attempt."""
import json,os,subprocess,time
from dotenv import load_dotenv
from training.evaluation.paired import ROOT,OUT,save
from training.evaluation.controller import api,delete,DEPLOYMENT,ATTEMPT
load_dotenv(ROOT/'.runtime/fireworks-controller/credentials.env')
end=time.time()+3300
while time.time()<end:
    save(OUT/'watchdog-heartbeat.json',{'attempt':ATTEMPT,'job_id':os.environ['SLURM_JOB_ID'],'time':time.time()})
    p=OUT/'sft-resource.json'
    d=json.loads(p.read_text()) if p.exists() else {}
    if d.get('attempt')==ATTEMPT:
        if d.get('cleanup',{}).get('confirmed'):break
        if time.time()>=d['deadline_unix']:
            result=delete(DEPLOYMENT)
            save(OUT/'watchdog-deletion.json',{'time':time.time(),'deployment':DEPLOYMENT,'cleanup':result})
            break
    time.sleep(10)
else:
    # Final bounded safeguard if controller never published a usable record.
    result=delete(DEPLOYMENT)
    save(OUT/'watchdog-deletion.json',{'time':time.time(),'deployment':DEPLOYMENT,'cleanup':result,'reason':'watchdog lifetime'})
print('WATCHDOG_FINISHED',flush=True)
