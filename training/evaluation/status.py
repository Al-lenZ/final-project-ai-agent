"""Read-only compact progress, no credentials or model requests."""
import json,time
from collections import Counter
from training.evaluation.paired import OUT
result={'time':time.time(),'arms':{}}
for arm in ('base','sft'):
    phases={}
    for phase in ('validation','test'):
        rows=[];active=[]
        for p in (OUT/arm/phase).glob('*'):
            if (p/'outcome.json').exists():rows.append(json.loads((p/'outcome.json').read_text()))
            elif p.is_dir():active.append({'task':p.name,'recorded_requests':len(list(p.glob('*.request.json')))})
        phases[phase]={'completed':len(rows),'success':sum(bool((r.get('check') or {}).get('success')) for r in rows),'statuses':dict(Counter(r['status'] for r in rows)),'active':active}
    ledger=OUT/arm/'calls.jsonl'
    phases['charged_or_reserved_usd']=sum(json.loads(x)['cost'] for x in ledger.read_text().splitlines()) if ledger.exists() else 0
    result['arms'][arm]=phases
resource=OUT/'sft-resource.json'
if resource.exists():result['sft_resource']=json.loads(resource.read_text())
print(json.dumps(result,indent=2))
