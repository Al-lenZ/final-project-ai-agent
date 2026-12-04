"""Preserve the interrupted attempt and exclude proven connection/process failures.

Apply the same infrastructure signatures to every completed outcome, irrespective
of success. Model mistakes and ordinary action errors are never retry criteria.
"""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import re

from followup_local import archive_attempt

BASE=Path('results/followup_v4')
RECEIPT=Path('reports/followup_v4/recovery.json')
SIGNATURE=re.compile(r'ERR_CONNECTION_REFUSED|TargetClosedError|Target page, context or browser has been closed|ECONNREFUSED',re.I)


def infrastructure_hits(record):
    texts=[str(record.get('error') or '')]
    texts += [str(m.get('content') or '') for m in record.get('messages',[]) if m.get('role')=='tool']
    return sorted({x for text in texts for x in SIGNATURE.findall(text)})


def check():
    affected=[]
    for phase in ('smoke_mechanism','smoke_qwen','mechanism','qwen'):
        for p in (BASE/phase/'episodes').glob('*.json'):
            r=json.loads(p.read_text())
            if r['status'] in ('submitted','turn_limit') and infrastructure_hits(r):affected.append(str(p))
    assert not affected,f'Completed outcomes contain proven infrastructure errors; inspect before reporting: {affected}'
    print('No completed outcomes contain connection-refused or browser-closed tool errors.')


def prepare():
    assert not RECEIPT.exists(),'Recovery already prepared; do not overwrite preserved evidence'
    source=BASE/'mechanism/episodes'
    destination=BASE/'mechanism/retry_snapshots/attempt_2'
    archive_attempt(source,destination)
    originals={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.glob('*.json')}
    outcomes=Counter();excluded=[]
    for p in sorted(source.glob('*.json')):
        r=json.loads(p.read_text());outcomes[r['status']]+=1
        hits=infrastructure_hits(r)
        if r['status'] not in ('submitted','turn_limit') or not hits:continue
        excluded.append({'episode':p.name,'original_status':r['status'],
                         'original_success':r.get('check',{}).get('success'),
                         'original_sha256':originals[p.name],'infrastructure_signatures':hits})
        r['status']='infra'
        r['infrastructure_recovery']={'original_sha256':originals[p.name],
                                     'preserved_original':str(destination/p.name),
                                     'reason':'Connection/process failure in actual tool output; not a model-performance retry'}
        p.write_text(json.dumps(r,ensure_ascii=False,indent=1)+'\n')
    receipt={'recorded_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
             'observed_last_reply_utc':'2026-11-12T05:05:55.220943+00:00',
             'observed_last_episode_write_utc':'2026-11-12T05:06:11.203138+00:00',
             'interruption':'Local controller/tunnel and finisher processes were no longer present; remaining jobs had connection-refused errors. Parent-process exit cause is unconfirmed.',
             'archive':str(destination),'archived_episode_sha256':originals,
             'original_status_counts':dict(outcomes),'infrastructure_reclassified':excluded,
             'criterion':'Actual tool/error messages matching '+SIGNATURE.pattern,
             'criterion_applied_to_all_completed_successes_and_failures':True,
             'valid_outcomes_retained':outcomes['submitted']+outcomes['turn_limit']-len(excluded),
             'all_attempt_costs_retained_in_persistent_ledger':True,
             'next_mechanism_attempt':3,'maximum_attempts_unchanged':3,
             'scientific_src_task_prompt_checker_and_phase_caps_unchanged':True,
             'supervision_fix':'Detached supervisor, independent parent, exclusive lock, heartbeat, immutable retry snapshots and graceful child/tunnel cleanup.'}
    RECEIPT.write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({'retained_valid_outcomes':receipt['valid_outcomes_retained'],
                      'reclassified_infrastructure_outcomes':len(excluded),'next_attempt':3}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','check']);a=parser.parse_args()
    if a.command=='prepare':prepare()
    else:check()
