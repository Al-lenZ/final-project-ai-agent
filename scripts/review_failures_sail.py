"""Additional, explicitly authorized Sail AI review; never modifies human/local labels.

Paid runs are gated until the website experiment pipeline has completed, preserving
the exclusive Sail timing phase. Inputs are only the authorized compact transcripts,
task/checker text already in those transcripts, and annotation guidance/codebook.
"""
import argparse
import asyncio
from collections import Counter
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re

from dotenv import load_dotenv
from multitab.failures import CONDITIONS, LABELS, cohen_kappa
from multitab.followup import audit
from multitab.supplement import write_once
from review_failures import SOURCE, ROOT, PROMPT, digest, prepare as source_rows, validate_review
from sameweights.llm import BudgetLedger, make_llm
from sameweights.providers import PROVIDERS

DEST=Path('reports/failure_ai_review_sail')
RAW=Path('results/failure_ai_review_sail')
GUIDANCE=PROMPT.replace('a second AI reviewer','an independent AI reviewer')
CAP=8.0


def reply_limit(previous):
    return 65536 if previous and previous.get('finish_reason')=='length' else 16384


def prepare():
    rows=source_rows()
    manifest_path=DEST/'manifest.json'
    if manifest_path.exists():
        manifest=json.loads(manifest_path.read_text())
        assert manifest['human_sheet_sha256']==digest(SOURCE/'sheet.csv')
        assert manifest['codebook_sha256']==digest(Path('docs/failure_codebook.md'))
        assert manifest['guidance_sha256']==hashlib.sha256(GUIDANCE.encode()).hexdigest()
        assert manifest['phase_budget_usd']==CAP and manifest['model_id']=='zai-org/GLM-5.3'
        assert manifest['max_tokens']==16384 and manifest['completion_window']=='balanced'
        assert all(manifest['source_sha256'][r['sample_id']]==digest(SOURCE/r['trajectory']) for r in rows)
    else:
        manifest={'prepared_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
                  'authorization':'User explicitly allowed sending the100 task descriptions, checker results, saved compact trajectories and annotation rules to Sail for AI review in this task.',
                  'review_type':'Additional AI review; not human validation',
                  'model':'glm','model_id':'zai-org/GLM-5.3','completion_window':'balanced',
                  'max_tokens':16384,'phase_budget_usd':CAP,'concurrency':4,
                  'pricing_per_million_usd':{'input':0.50,'cached':0.12,'output':2.50},
                  'pricing_source':'https://docs.sailresearch.com/pricing (checked2026-11-11)',
                  'human_sheet_sha256':digest(SOURCE/'sheet.csv'),
                  'codebook_sha256':digest(Path('docs/failure_codebook.md')),
                  'guidance_sha256':hashlib.sha256(GUIDANCE.encode()).hexdigest(),
                  'source_sha256':{r['sample_id']:digest(SOURCE/r['trajectory']) for r in rows},
                  'previous_per_case_labels_sent':False,
                  'generator_code_or_local_task_spec_audit_sent':False,
                  'inputs':'Full saved compact trajectory with line numbers, task/checker text in that file, codebook and generic review guidance; no further excerpt selection.',
                  'limitations':'Saved sources omit page observations and truncate some messages. Confidence is subjective and evidence validation checks exact quotes, not causal truth.',
                  'run_gate':'After all four website phases pass complete-grid audits; no overlap with controlled mechanism timing.',
                  'cumulative_budget_amendment':'data/followup_v4_budget_amendment.json'}
        write_once(manifest_path,json.dumps(manifest,indent=2)+'\n')
    (DEST/'cases').mkdir(exist_ok=True,parents=True)
    return rows


def check_payload(payload):
    for name in ('SAIL_API_KEY','FIREWORKS_API_KEY','FORUM_TEST_PASSWORD','AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','AWS_SESSION_TOKEN'):
        value=os.environ.get(name)
        if value and len(value)>=8 and value in payload:
            raise ValueError(f'Credential-like content detected for {name}; input was not sent')
    if re.search(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bsk_[A-Za-z0-9]{16,}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----',payload):
        raise ValueError('Credential-like content detected; input was not sent')


async def run():
    rows=prepare()
    for phase in ('smoke_mechanism','smoke_qwen','mechanism','qwen'):audit(phase,True)
    load_dotenv('.env')
    llm=make_llm(PROVIDERS['sail'],BudgetLedger(RAW/'ledger.jsonl',{'sail':CAP}),concurrency=4)
    (RAW/'replies').mkdir(exist_ok=True,parents=True)
    gate=asyncio.Semaphore(4)
    async def one(row):
        sid=row['sample_id'];destination=DEST/'cases'/(sid+'.json')
        if destination.exists():return
        async with gate:
            source=(SOURCE/row['trajectory']).read_text()
            numbered='\n'.join(f'L{i:04d}: {line}' for i,line in enumerate(source.splitlines(),1))
            payload=Path('docs/failure_codebook.md').read_text()+'\n\nNumbered transcript:\n'+numbered
            check_payload(payload)
            messages=[{'role':'system','content':GUIDANCE},{'role':'user','content':payload}]
            first=1+max([int(p.stem.rsplit('attempt',1)[1]) for p in (RAW/'replies').glob(sid+'_attempt*.json')],default=0)
            previous=RAW/'replies'/f'{sid}_attempt{first-1}.json'
            limit=reply_limit(json.loads(previous.read_text()) if previous.exists() else None)
            recovery=DEST/'length_recovery'/f'{sid}.json'
            if recovery.exists():
                recorded=json.loads(recovery.read_text())
                assert recorded['sample_id']==sid and recorded['recovery_max_tokens']==65536
                limit=65536
            if limit>16384:
                if not recovery.exists():write_once(recovery,json.dumps({
                    'sample_id':sid,'reason':'Previous generation reached the reply limit before producing final JSON',
                    'previous_attempt':first-1,'previous_reply_max_tokens':16384,'recovery_max_tokens':limit,
                    'same_model_prompt_inputs_source_hash_and_validation':True,'phase_cap_usd_unchanged':CAP,
                    'previous_reply_sha256':digest(previous)},indent=2)+'\n')
            errors=[]
            for attempt in range(first,first+3):
                reply=await llm.chat('glm',messages,max_tokens=limit,
                                     extra={'response_format':{'type':'json_object'}},
                                     tag=f'sail-failure-review:{sid}:attempt{attempt}')
                write_once(RAW/'replies'/f'{sid}_attempt{attempt}.json',json.dumps({
                    'content':reply.content,'reasoning':reply.reasoning,'finish_reason':reply.finish_reason,
                    'served_model':reply.served_model,'cost':reply.cost,'usage_reported':reply.usage_reported,
                    'max_tokens':limit},indent=2)+'\n')
                try:
                    if not reply.usage_reported:raise ValueError('Provider usage missing')
                    review=validate_review(reply.content,source)
                    if 'merge_error' in [review['primary'],*review['secondary']] and row['condition']!='orchestrated':
                        raise ValueError('Codebook restricts merge_error to orchestrators; use another appropriate label')
                    if len(set(review['secondary']))!=len(review['secondary']):raise ValueError('Secondary labels must be unique')
                    result={k:row[k] for k in ('sample_id','condition','template','n','episode','trajectory')}
                    result.update(review,model='zai-org/GLM-5.3',served_model=reply.served_model,
                                  source_sha256=digest(SOURCE/row['trajectory']),attempt=attempt,
                                  generation_max_tokens=limit,
                                  validation_retry_errors=errors,review_type='Sail AI review; not human validation')
                    write_once(destination,json.dumps(result,indent=2)+'\n')
                    print(f'{sid} saved; cost so far ${llm.ledger.spent["sail"]:.5f}',flush=True)
                    return
                except (ValueError,KeyError,TypeError) as exc:
                    errors.append(str(exc))
                    messages.extend([{'role':'assistant','content':reply.content or '{}'},
                                     {'role':'user','content':'Correct the JSON/citation/codebook-format issue: '+str(exc)}])
            raise RuntimeError(f'{sid}: no valid review after three attempts')
    try:
        results=await asyncio.gather(*(one(r) for r in rows),return_exceptions=True)
    finally:await llm.client.close()
    export()
    failures=[llm._clean(r) for r in results if isinstance(r,BaseException)]
    if failures:raise SystemExit('Review incomplete: '+'; '.join(failures))


def export():
    rows=prepare();reviews=[]
    for row in rows:
        p=DEST/'cases'/(row['sample_id']+'.json')
        if not p.exists():continue
        r=json.loads(p.read_text());assert r['source_sha256']==digest(SOURCE/row['trajectory'])
        validate_review(json.dumps(r),(SOURCE/row['trajectory']).read_text());reviews.append(r)
    (DEST/'reviews.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in reviews))
    fields=['sample_id','condition','template','n','primary','secondary','confidence','needs_human_review','explanation','evidence']
    with (DEST/'reviews.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fields,lineterminator='\n');w.writeheader()
        for r in reviews:w.writerow({k:json.dumps(r[k]) if isinstance(r[k],list) else r[k] for k in fields})
    ledger=RAW/'ledger.jsonl';spend=sum(json.loads(l)['cost'] for l in ledger.read_text().splitlines()) if ledger.exists() else 0
    lines=['# Additional Sail AI review','',f'Saved AI reviews with validated citations: {len(reviews)}/100. '
           f'Model: GLM-5.3, Balanced; recorded Sail token-cost estimate ${spend:.6f}.','',
           'These are AI judgments, not human validation. The original human sheet, previous DeepSeek labels '
           'and completed local Codex review remain separate. No prior case labels or local task-spec audit '
           'were sent in prompts. Compact source limitations and uncalibrated confidence remain.','',
           'Primary counts: '+str(dict(Counter(r['primary'] for r in reviews)))+'.',
           'Confidence: '+str(dict(Counter(r['confidence'] for r in reviews)))+'.',
           f'Flagged for human review: {sum(r["needs_human_review"] for r in reviews)}.','',
           '| Primary label | '+' | '.join(CONDITIONS)+' |','|---|'+'---:|'*len(CONDITIONS)]
    for label in LABELS:
        counts=[sum(r['primary']==label and r['condition']==c for r in reviews) for c in CONDITIONS]
        if any(counts):lines.append('| '+label+' | '+' | '.join(map(str,counts))+' |')
    lines += ['','| Non-human comparison | Cases | Agreement | Cohen kappa |','|---|---:|---:|---:|']
    sources=[('Original DeepSeek AI',SOURCE/'llm_labels.csv'),('Automatic heuristic',SOURCE/'auto_labels.csv'),
             ('Separate local Codex AI',Path('reports/failure_ai_review/reviews.csv'))]
    for name,p in sources:
        other={r['sample_id']:r['primary'] for r in csv.DictReader(p.open())}
        pairs=[(r['primary'],other[r['sample_id']]) for r in reviews if r['sample_id'] in other]
        if pairs:
            a,b=map(list,zip(*pairs));lines.append(f'| {name} | {len(a)} | {sum(x==y for x,y in pairs)/len(a):.1%} | {cohen_kappa(a,b):.3f} |')
    lines += ['','Agreement is not accuracy or human agreement. The sample is stratified among failures, '
              'so label shares are not overall episode error rates. The local Codex review also used targeted '
              'generator references and selected excerpts, so reviewer disagreement is not a controlled model-quality benchmark. '
              'See [reviews.csv](reviews.csv), '
              '[case evidence](cases/), and [protocol/source hashes](manifest.json).','']
    recovery=list((DEST/'length_recovery').glob('*.json'))
    if recovery:
        lines += [f'{len(recovery)} cases exhausted the original 16,384-token reply allowance before '
                  'producing final JSON. Their subsequent attempts allow 65,536 tokens, with the same '
                  'model, prompt, inputs, strict evidence checks and persistent $8 phase cap. '
                  'Previously validated cases are unchanged. These mixed reply caps are disclosed in '
                  '[per-case recovery records](length_recovery/); this is not a controlled annotation-model benchmark.','']
    (DEST/'summary.md').write_text('\n'.join(lines))
    print(f'Sail review exported: {len(reviews)}/100; ${spend:.6f}',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','run','export']);a=parser.parse_args()
    if Path.cwd().resolve()!=ROOT:raise SystemExit('Run from repository root')
    if a.command=='prepare':prepare()
    elif a.command=='run':asyncio.run(run())
    else:export()
