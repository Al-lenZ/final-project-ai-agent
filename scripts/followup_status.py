"""Print compact follow-up coverage, recorded cumulative spend and queue state."""
from collections import Counter
import datetime as dt
import json
from pathlib import Path

from multitab.followup import BASE, PHASES


def main():
    state=Path('.runtime/followup/status.json')
    output={'utc':dt.datetime.now(dt.timezone.utc).isoformat(),
            'controller':json.loads(state.read_text()) if state.exists() else None,'phases':{}}
    heartbeat=Path('.runtime/followup/detached-status.json')
    if heartbeat.exists():
        live=json.loads(heartbeat.read_text())
        age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(live['utc'])).total_seconds()
        output['supervisor']={**live,'heartbeat_age_s':round(age,1),
                              'fresh':age<90 and live['stage'] not in ('failed','complete')}
    else:output['supervisor']={'fresh':False,'note':'No detached supervisor heartbeat; controller state alone is not liveness proof'}
    total=27.73672259
    amendment=Path('data/followup_v4_budget_amendment.json')
    output['current_cumulative_ceilings_usd']=(json.loads(amendment.read_text())['current_cumulative_ceilings_usd']
                                               if amendment.exists() else {'aws':50,'sail':100})
    probe=BASE/'probe/ledger.jsonl'
    if probe.exists():total+=sum(json.loads(l)['cost'] for l in probe.read_text().splitlines() if l.strip())
    for name,(_,tasks,conditions,reps,_,_) in PHASES.items():
        folder=BASE/name;rows=[]
        for p in (folder/'episodes').glob('*.json'):
            try:rows.append(json.loads(p.read_text()))
            except json.JSONDecodeError:pass
        ledger=folder/'ledger.jsonl'
        spend=sum(json.loads(l)['cost'] for l in ledger.read_text().splitlines() if l.strip()) if ledger.exists() else 0
        pending=Counter()
        for p in (folder/'background').glob('*.json'):
            try:
                r=json.loads(p.read_text())['response'];status=r.get('status','unknown')
                if status not in ('completed','incomplete','failed','cancelled'):pending[status]+=1
            except (json.JSONDecodeError,KeyError):pass
        total+=spend
        output['phases'][name]={'finished':sum(r['status'] in ('submitted','turn_limit') for r in rows),
                               'expected':len(tasks.read_text().splitlines())*len(conditions)*reps,
                               'statuses':dict(Counter(r['status'] for r in rows)),
                               'sail_recorded_usd':round(spend,6),'background_pending':dict(pending)}
    output['cumulative_recorded_sail_usd']=round(total,6)
    review=Path('results/failure_ai_review_sail/ledger.jsonl')
    review_spend=sum(json.loads(l)['cost'] for l in review.read_text().splitlines() if l.strip()) if review.exists() else 0
    output['additional_sail_review']={'saved':len(list(Path('reports/failure_ai_review_sail/cases').glob('*.json'))),
                                      'expected':100,'recorded_sail_usd':round(review_spend,6)}
    output['cumulative_recorded_sail_usd']=round(total+review_spend,6)
    cloud=Path('.runtime/aws_followup/instance.json')
    if cloud.exists():
        s=json.loads(cloud.read_text())
        receipt=cloud.with_name('cleanup-receipt.json')
        end=(dt.datetime.fromisoformat(json.loads(receipt.read_text())['termination_verified_utc'])
             if receipt.exists() else dt.datetime.now(dt.timezone.utc))
        hours=(end-dt.datetime.fromisoformat(s['created_at'])).total_seconds()/3600
        output['cumulative_aws_estimate_usd']=round(7.7148965238+hours*.4215333333,4)
        output['aws_estimate_lifetime_final']=receipt.exists()
    print(json.dumps(output,indent=2))


if __name__=='__main__':main()
