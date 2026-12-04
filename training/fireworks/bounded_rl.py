"""Single bounded Gemma GRPO diagnostic using the official synchronous recipe."""
import argparse
import asyncio
from dataclasses import asdict
import fcntl
import json
import logging
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

from babel_controller import ROOT, MODEL, REVISION, api_get, load_official, sha, write
from bounded_b200 import stop_worker, delete_confirmed
from prepare_rl_snapshot import reward_check

TRAIN_SHAPE='accounts/fireworks/trainingShapes/gemma-4-31b-256k-b200-lora/versions/k1latkq7'
DEPLOY_SHAPE='accounts/fireworks/deploymentShapes/rft-gemma-4-31b-it/versions/wocy12fz'
TRAINER='mt-gemma-rl-smoke-20261115-v1'
DEPLOYMENT='mt-gemma-rl-sampler-20261115-v1'
MAX_SECONDS=600
RESERVE_USD=110


def reserve(path):
    entries=json.loads(path.read_text()) if path.exists() else []
    if any(r['run']=='rl-smoke-v1' for r in entries):raise ValueError('Paid RL attempt already reserved')
    if sum(r['reserved_usd'] for r in entries)+RESERVE_USD>180:raise ValueError('Total budget with $20 margin would be exceeded')
    entries.append({'run':'rl-smoke-v1','reserved_usd':RESERVE_USD,'max_seconds':MAX_SECONDS,
        'created_unix':time.time(),'note':'Conservative one-hour bundle reservation; retain until invoice reconciliation'})
    write(path,entries)


def validate_bundle(trainer, deployment):
    for v in (trainer,deployment):
        if v.get('validated') is not True:raise ValueError('Requires validated version')
        s=v['snapshot']
        if s['baseModel']!=MODEL or s['acceleratorType']!='NVIDIA_B200_180GB' or s['acceleratorCount']!=4:
            raise ValueError('Hardware/model differs from the authorized four-B200 resource')
        if s.get('nodeCount',1)!=1:raise ValueError('Unexpected node count')
    if trainer['snapshot']['deploymentShapeVersion']!=DEPLOY_SHAPE:raise ValueError('Sampler not linked to trainer shape')
    return 104


def cleanup_deployment(manager, run, *, attempts=12, interval=10):
    observations=[]
    for _ in range(attempts):
        try:
            info=manager.get(DEPLOYMENT)
            state=info.state if info else 'NOT_FOUND'
            observations.append({'time':time.time(),'state':state})
            if state in ('NOT_FOUND','DELETED'):
                write(run/'deployment-cleanup.json',{'deleted_confirmed':True,'observations':observations});return True
            manager.scale_to_zero(DEPLOYMENT)
            manager.delete(DEPLOYMENT)
        except Exception as e:observations.append({'error_type':type(e).__name__})
        write(run/'deployment-cleanup.json',{'deleted_confirmed':False,'observations':observations})
        time.sleep(interval)
    return False


def worker(run):
    load_official(ROOT);sys.path.insert(0,str(ROOT/'src'))
    from training.recipes import rl_loop
    from training.utils import TrainerConfig,DeployConfig,WandBConfig,build_renderer
    from training.renderer import get_text_content
    from training.utils.rl.rollout import single_turn_renderer_rollout
    from training.utils.rl.losses import has_reward_variance
    data=ROOT/'.runtime/fireworks-controller/rl-input-v1/prompts.jsonl'
    rows=[json.loads(s) for s in data.read_text().splitlines()]
    audit=json.loads(data.with_name('manifest.json').read_text())
    if sha(data)!=audit['dataset_sha256'] or sha(ROOT/'src/multitab/tasks.py')!=audit['checker_sha256']:
        raise ValueError('Dataset/checker changed after CPU preflight')
    (run/'rollouts').mkdir(exist_ok=True)
    def factory(setup):
        renderer=build_renderer(setup.tokenizer,setup.tokenizer_id,'gemma4',base_model=setup.base_model)
        async def rollout(row,*,evaluation=False,**context):
            def grade(r,message,parsed):
                return reward_check(r['task'],get_text_content(message)) if parsed else 0.0
            result=await single_turn_renderer_rollout(row,renderer=renderer,
                sample_with_prompt_tokens=setup.sampler.sample_with_prompt_tokens,
                message_builder=lambda r:r['messages'],reward_fn=grade,
                sample_kwargs=setup.sample_kwargs,tokenizer=setup.tokenizer)
            if result is None:raise RuntimeError('Sampling failed; do not turn infrastructure failure into reward zero')
            for seg in result.segments:
                if not (len(seg.tokens)==len(seg.logprobs)==len(seg.loss_mask)):raise ValueError('Token/logprob/mask misalignment')
                if not any(seg.loss_mask) or not all(math.isfinite(x) for x in seg.logprobs):raise ValueError('Invalid policy data')
            result.metadata={'task_id':row['task_id'],'evaluation':evaluation}
            write(run/'rollouts'/f'{uuid.uuid4().hex}.json',{'task_id':row['task_id'],
                'evaluation':evaluation,'rollout':asdict(result)})
            return result
        return rollout
    def accept(group):
        accepted=has_reward_variance(group)
        with (run/'reward-groups.jsonl').open('a') as f:
            f.write(json.dumps({'rewards':group.rewards,'accepted':accepted})+'\n')
        return accepted
    async def evaluate(step,rollout):
        if step==0:return {}  # No extra initial sampling; training already supplies it.
        sample=await rollout(rows[0])
        write(run/'post-update-sample.json',{'step':step,'reward':sample.segments[0].reward})
        return {'diagnostic/post_update_reward':sample.segments[0].reward}
    cfg=rl_loop.Config(log_path=str(run/'recipe'),base_model=MODEL,learning_rate=1e-6,
        completions_per_prompt=4,prompt_groups_per_step=4,max_completion_tokens=512,
        max_rows=4,epochs=1,shuffle=False,seed=42,temperature=1.0,lora_rank=32,lora_alpha=32,
        max_seq_len=8192,renderer_name='gemma4',grad_clip_norm=1.0,
        trainer=TrainerConfig(job_id=TRAINER,training_shape_id=TRAIN_SHAPE,
            inactivity_timeout='300s',timeout_s=300,pending_timeout_s=180),
        deployment=DeployConfig(deployment_id=DEPLOYMENT,deployment_shape=DEPLOY_SHAPE,
            tokenizer_model='google/gemma-4-31B-it',tokenizer_revision=REVISION,
            replica_count=1,hot_load_transition_type='SYNC',reset_prompt_cache='all',
            deployment_timeout_s=300,reattach_settle_timeout_s=180,sample_timeout=90),
        init_from_checkpoint='mt-gemma-smoke-20261115-v1:step-4',
        dcp_save_interval=0,weight_sync_timeout=120,cleanup_on_exit=True,
        save_final_checkpoint=True,output_model_id=None,wandb=WandBConfig(project=None))
    os.environ['COOKBOOK_METRICS_FILE']=str(run/'metrics.jsonl')
    result=rl_loop.main(cfg,rows=rows,rollout_fn_factory=factory,dynamic_filter_fn=accept,evaluation_fn=evaluate)
    # The official with_signals wrapper drives the async main in normal CLI use.
    if hasattr(result,'__await__'):result=asyncio.run(result)
    write(run/'result.json',result)


def main():
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');a=p.parse_args()
    if not os.environ.get('SLURM_JOB_ID'):raise RuntimeError('Babel Slurm allocation required')
    state=ROOT/'.runtime/fireworks-controller';run=state/'rl-smoke-v1'
    from dotenv import load_dotenv
    load_dotenv(state/'credentials.env')
    if a.worker:worker(run);return
    load_official(ROOT)
    from fireworks.training.sdk import TrainerJobManager,TrainerJobConfig,DeploymentManager,DeploymentConfig
    run.mkdir(exist_ok=True)
    with (state/'paid.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (run/'plan.json').exists():raise ValueError('No automatic paid retry')
        manifest=json.loads((state/'rl-input-v1/manifest.json').read_text())
        if manifest['rows']!=4 or manifest['split']!='train':raise ValueError('CPU preflight missing')
        if sha(state/'rl-input-v1/prompts.jsonl')!=manifest['dataset_sha256']:raise ValueError('Dataset changed')
        trainer_shape=api_get(TRAIN_SHAPE);deploy_shape=api_get(DEPLOY_SHAPE)
        rate=validate_bundle(trainer_shape,deploy_shape)
        tm=TrainerJobManager(api_key=os.environ['FIREWORKS_API_KEY'])
        dm=DeploymentManager(api_key=os.environ['FIREWORKS_API_KEY'])
        for resource in ('rlorTrainerJobs','deployments'):
            listing=api_get(f'accounts/{tm.account_id}/{resource}')
            active=[r for r in listing.get(resource,[]) if r.get('state') not in ('JOB_STATE_DELETED','DELETED')]
            if active or listing.get('nextPageToken'):raise ValueError('Existing resources require reconciliation')
        reserve(state/'paid-reservations.json')
        write(run/'plan.json',{'trainer_id':TRAINER,'deployment_id':DEPLOYMENT,'hourly_usd':rate,
            'max_seconds':MAX_SECONDS,'reserved_usd':RESERVE_USD,'total_cap_usd':200,
            'dataset_audit':manifest,'max_training_samples':16,'max_post_update_samples':1,
            'max_optimizer_steps':1,'loss':'GRPO, original checker binary reward, zero-variance groups skipped',
            'scope':'Single terminal answer from frozen real browser observations, not live multi-step browser RL'})
        start=time.time();deadline=start+MAX_SECONDS;process=None
        write(run/'watchdog.json',{'started_unix':start,'deadline_unix':deadline,'pid':os.getpid()})
        def interrupted(*_):raise SystemExit('Bounded RL shutdown')
        for s in (signal.SIGTERM,signal.SIGINT,signal.SIGALRM):signal.signal(s,interrupted)
        signal.alarm(MAX_SECONDS)
        try:
            created=tm.create(TrainerJobConfig(base_model=MODEL,lora_rank=32,learning_rate=1e-6,
                training_shape_ref=TRAIN_SHAPE,requested_job_id=TRAINER,inactivity_timeout='300s',
                display_name='10-minute one-step GRPO diagnostic'))
            write(run/'created-trainer.json',{'name':created.job_name})
            dep=dm.create_or_get(DeploymentConfig(deployment_id=DEPLOYMENT,base_model=MODEL,
                deployment_shape=DEPLOY_SHAPE,expected_deployment_shape=DEPLOY_SHAPE,
                min_replica_count=1,max_replica_count=1,hot_load_trainer_job=created.job_name,
                hot_load_transition_type='SYNC',for_training=True))
            write(run/'created-deployment.json',{'deployment_id':DEPLOYMENT})
            with (run/'worker.log').open('a') as log:
                process=subprocess.Popen([sys.executable,__file__,'--worker'],stdout=log,
                    stderr=subprocess.STDOUT,start_new_session=True)
                while process.poll() is None:
                    if time.time()>=deadline:raise TimeoutError('10-minute deadline')
                    write(run/'watchdog-status.json',{'remaining_seconds':deadline-time.time(),'time':time.time()})
                    time.sleep(5)
                if process.returncode:raise RuntimeError('RL worker failed; inspect worker.log')
        except BaseException as e:
            write(run/'failure.json',{'type':type(e).__name__,'time':time.time()});raise
        finally:
            signal.alarm(0)
            try:stop_worker(process)
            finally:
                # Stop inference immediately; confirm both resources separately.
                dm.scale_to_zero(DEPLOYMENT);dm.delete(DEPLOYMENT)
                trainer_gone=delete_confirmed(tm,TRAINER,run)
                deployment_gone=cleanup_deployment(dm,run)
            write(run/'finished.json',{'elapsed_seconds':time.time()-start,'result_saved':(run/'result.json').exists(),
                'trainer_deleted':trainer_gone,'deployment_deleted':deployment_gone,'time':time.time()})
            if not (trainer_gone and deployment_gone):raise RuntimeError('Unconfirmed cleanup: do not create new resources')


if __name__=='__main__':
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    main()
