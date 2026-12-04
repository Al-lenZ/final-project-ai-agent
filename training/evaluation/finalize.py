"""CPU-only post-job evidence packaging and independent resource verification."""
import hashlib,json,time,os
from pathlib import Path
from dotenv import load_dotenv
from training.evaluation.paired import ROOT,OUT,save,summarize
from training.evaluation.controller import api,ACCOUNT,DEPLOYMENT
load_dotenv(ROOT/'.runtime/fireworks-controller/credentials.env')
# This verifier never creates, restarts, or trains a model.
resource=api(DEPLOYMENT)
released=resource is None or resource.get('state')=='DELETED'
summarize()
rows=[]
for arm in ('base','sft'):
 for p in (OUT/arm).glob('*/*/outcome.json'):
  d=json.loads(p.read_text());trace=d.get('trace') or {}
  rows.append({'arm':arm,'phase':p.parent.parent.name,'task_id':d['task']['id'],'template':d['task']['template'],'n':d['task']['n'],'status':d['status'],'success':bool((d.get('check') or {}).get('success')),'state_success':(d.get('check') or {}).get('state_success'),'error':d.get('error'),'exception_type':d.get('exception_type'),'wall_s':d.get('wall_s'),'metrics':{k:trace.get(k) for k in ['llm_calls','input_tokens','cached_tokens','output_tokens','reasoning_tokens','browser_actions','malformed_calls','action_errors','no_call_turns','length_stops','tool_calls','max_parallel_actions','max_concurrent_browser_actions']},'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
save(OUT/'compact-outcomes.json',rows)
diagnostics={}
for arm in ('base','sft'):
    rs=[r for r in rows if r['arm']==arm and r['phase']=='test']
    diagnostics[arm]={'tasks':len(rs),'submitted':sum(r['status']=='submitted' for r in rs),'episodes_with_parallel_calls':sum((r['metrics'].get('max_parallel_actions') or 0)>1 for r in rs),'episodes_with_concurrent_browser_actions':sum((r['metrics'].get('max_concurrent_browser_actions') or 0)>1 for r in rs),'totals':{k:sum(r['metrics'].get(k) or 0 for r in rs) for k in ['llm_calls','input_tokens','cached_tokens','output_tokens','reasoning_tokens','browser_actions','malformed_calls','action_errors','no_call_turns','length_stops']}}
save(OUT/'behavior-diagnostics.json',diagnostics)
costs={}
for arm in ('base','sft'):
 p=OUT/arm/'calls.jsonl'
 costs[arm]=sum(json.loads(l)['cost'] for l in p.read_text().splitlines()) if p.exists() else 0
save(OUT/'verification.json',{'verified_unix':time.time(),'verifier_job':os.environ.get('SLURM_JOB_ID'),'sft_gpu_released':released,'sft_deployment_state':resource.get('state') if resource else 'NOT_FOUND','temporary_sail_env_removed':not (ROOT/'.env').exists(),'sail_charged_or_reserved_usd':costs['base'],'fireworks_token_ledger_is_not_gpu_cost':True,'outcomes':len(rows)})
# Actual accrued billing is separate from conservative GPU walltime estimates.
import datetime
now=datetime.datetime.now(datetime.timezone.utc)
start=now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
end=(now+datetime.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
try:
    bill=api(ACCOUNT+'/billing/summary?startTime='+start.isoformat().replace('+00:00','Z')+'&endTime='+end.isoformat().replace('+00:00','Z'))
    total=sum(float(x['totalCost'].get('units',0))+x['totalCost'].get('nanos',0)/1e9 for x in bill['lineItems'])
    save(OUT/'billing-api.json',{'checked_unix':time.time(),'response':bill,'account_total_usd':total,'note':'Accrued account billing may lag; not a per-job invoice.'})
except Exception as e:
    save(OUT/'billing-refresh-error.json',{'error':str(e),'time':time.time()})
# Hash the unchanged policy/checker code separately from runtime orchestration.
scientific=['training/evaluation/paired.py','training/trajectories.py','training/scaleup/collect.py','training/scaleup/recover_gemma.py','src/multitab/run.py','src/multitab/agent.py','src/multitab/browser.py','src/multitab/tasks.py','src/sameweights/llm.py','src/sameweights/providers.py']
save(OUT/'code-audit.json',{'snapshot':'post-run source hashes; runtime-only recovery is recorded separately','scientific_source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in scientific},'runtime_source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['training/evaluation/controller.py','training/evaluation/watchdog.py','training/evaluation/run.sbatch']}})
# Publish compact evidence and a readable result on Babel without the laptop.
import shutil
report=ROOT/'reports/gemma_sft';report.mkdir(parents=True,exist_ok=True)
for name in ['summary.json','compact-outcomes.json','verification.json','plan.json','split-audit.json','budget-amendment.json','protocol-amendment.json','decoding-amendment.json','sft-resource.json','complete.json','sft-resource-attempt1.json','runtime-amendment.json','cleanup-amendment.json','watchdog-deletion.json','code-audit.json','behavior-diagnostics.json','billing-api.json','billing-refresh-error.json']:
    if (OUT/name).exists():shutil.copyfile(OUT/name,report/name)
summary=json.loads((OUT/'summary.json').read_text())
training=report/'training_summary.json'
if training.exists():
    d=json.loads(training.read_text())
    d['quality_evaluated']=summary['valid_pairs']>0
    d['quality_evaluation_status']='completed_exploratory_cross_provider' if summary['valid_pairs']==24 else 'incomplete_exploratory_cross_provider'
    d['quality_evaluation_summary']='summary.json'
    save(training,d)
lines=['| Model | Completed | Valid terminal outcomes | Success |','|---|---:|---:|---:|']
for arm,label in [('base','Base (Sail)'),('sft','SFT (Fireworks)')]:
    a=summary['arms'][arm]
    lines.append(f"| {label} | {a['completed']}/{summary['assigned_pairs']} | {a['valid']} | {a['success']}/{summary['assigned_pairs']} ({100*a['success']/summary['assigned_pairs']:.1f}%) |")
lines+=['',f"Valid task pairs: **{summary['valid_pairs']}**. SFT-only successes: {summary['sft_only']}; base-only successes: {summary['base_only']}."]
if summary['paired_delta'] is not None:
    lo,hi=summary['paired_bootstrap_ci95']
    lines += [f"Paired difference: **{100*summary['paired_delta']:+.2f} percentage points**, stratified paired-bootstrap 95% CI [{100*lo:+.2f}, {100*hi:+.2f}], exact McNemar p={summary['mcnemar_exact_p']:.6g}."]
lines+=['','| Task family | Base successes / assigned | SFT successes / assigned |','|---|---:|---:|']
for family in sorted({p['family'] for p in summary['pairs'] if p['family']}):
    ps=[p for p in summary['pairs'] if p['family']==family]
    lines.append(f"| {family} | {sum(p['base_success'] for p in ps)}/{len(ps)} | {sum(p['sft_success'] for p in ps)}/{len(ps)} |")
lines+=['',f"Sail comparison calls, including validation, probes and unknown-response reservations: **${costs['base']:.6f}**.",f"Independent post-job GPU-release check: **{released}**. Temporary Sail credential removed: **{not (ROOT/'.env').exists()}**."]
if (OUT/'sft-resource.json').exists():
    rd=json.loads((OUT/'sft-resource.json').read_text())
    lines.append(f"SFT inference whole-resource-walltime estimate: **${rd.get('walltime_estimate_usd',0)+rd.get('prior_attempt_estimate_usd',0):.4f}**; final billing can differ, particularly because on-demand startup is uncharged.")
lines+=['','These are exploratory operational results under different providers. Reused test products weaken independence assumptions for both intervals and p-values. They do not isolate the causal effect of SFT or establish unseen-site generalization.']
md=report/'README.md'
if md.exists():
    body=md.read_text().replace('Pending completion and cleanup verification. No task-success claim is made yet.','\n'.join(lines))
    complete=all(a['completed']==summary['assigned_pairs'] for a in summary['arms'].values())
    body=body.replace('**Status: formal SFT completed; paired task evaluation in progress.**','**Status: formal SFT completed; paired evaluation '+('completed' if complete else 'incomplete')+'.**')
    md.write_text(body)
print('EVIDENCE_PACKAGED_GPU_RELEASED='+str(released),flush=True)
# Allow a bounded window for repository report integration, no GPUs are held.
for _ in range(60):
 if (OUT/'evidence-copied.json').exists():break
 time.sleep(10)
