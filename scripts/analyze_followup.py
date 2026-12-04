"""Matched model contrasts and post-hoc legacy task-spec sensitivity; no API calls."""
import csv
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
from statistics import mean

from multitab.followup import DEST, QWEN_CONDITIONS, SEED, audit
from multitab.stats import instance_scores, paired_diff


def summarize(rows):
    out={'instances':len({r['task']['id'] for r in rows}),'conditions':{},'contrasts':{}}
    for c in QWEN_CONDITIONS:
        xs=[r['_success'] for r in rows if r['condition']==c]
        out['conditions'][c]={'correct':sum(xs),'episodes':len(xs),'success':mean(xs)}
    for a,b in [('multitab_parallel','sequential'),('multitab_parallel_ledger','multitab_parallel')]:
        d,lo,hi,n=paired_diff(instance_scores(rows),a,b,2000,random.Random(SEED))
        out['contrasts'][a+' minus '+b]={'difference_pp':100*d,'lo_pp':100*lo,'hi_pp':100*hi,'instances':n}
    return out


def main():
    source=Path('reports/supplement_v3/episodes.csv')
    legacy=[{'task':{'id':x['task']},'condition':x['condition'],'_success':x['success']=='True','phase':x['phase']}
            for x in csv.DictReader(source.open())]
    assert sum(r['phase']=='run' for r in legacy)==1995
    assert sum(r['phase']=='validation' for r in legacy)==252
    ids={json.loads(l)['id'] for l in Path('data/followup_v4_tasks.jsonl').read_text().splitlines()}
    bad={r['task_id'] for r in json.loads(Path('reports/failure_ai_review/task_spec_audit.json').read_text())['issues']}
    models={'DeepSeek (v3)': [r for r in legacy if r['phase']=='run' and r['task']['id'] in ids and r['condition'] in QWEN_CONDITIONS],
            'GLM (v3)': [r for r in legacy if r['phase']=='validation']}
    qwen=audit('qwen')
    if len(qwen)==252:models['Qwen (v4)']=audit('qwen',True)
    assert all(len(r)==252 for r in models.values())
    output={'legacy_csv_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'inference':'2000 task-instance bootstrap draws, seed20261111; repeats averaged per instance; pointwise intervals.',
            'matched':{},'posthoc_v3_main_excluding_two_ambiguous_tasks':None}
    for name,rs in models.items():
        output['matched'][name]={'all28':summarize(rs),
                                'sensitivity27':summarize([r for r in rs if r['task']['id'] not in bad])}
    output['posthoc_v3_main_excluding_two_ambiguous_tasks']=summarize(
        [r for r in legacy if r['phase']=='run' and r['task']['id'] not in bad and r['condition'] in QWEN_CONDITIONS])
    lines=['# Matched models and task-spec sensitivity','',
           'Legacy values use the committed v3 episode CSV; Qwen appears only after its complete 252-episode audit passes. '
           'All original tables remain unchanged. Cross-model differences are descriptive: API tiers/protocols, hardware placement, '
           'run time and visible prior forum comments differ. Within-model contrasts pair the same task instances.', '',
           'The 27-instance exclusion was specified before v4 website outcomes. For legacy v3 data, this and the 93-instance '
           'main-grid exclusion are post-hoc sensitivity analyses triggered by the task-spec audit, not a revised primary score.', '']
    for setting in ('all28','sensitivity27'):
        lines += [f'## {setting}','', '| Model | Sequential | Parallel | Parallel + ledger |','|---|---:|---:|---:|']
        for model,analyses in output['matched'].items():
            a=analyses[setting];cells=a['conditions']
            lines.append('| '+model+' | '+' | '.join(f'{cells[c]["success"]:.1%} ({cells[c]["correct"]}/{cells[c]["episodes"]})' for c in QWEN_CONDITIONS)+' |')
        lines += ['','| Model / paired contrast | Difference pp [95% CI] |','|---|---:|']
        for model,analyses in output['matched'].items():
            for contrast,d in analyses[setting]['contrasts'].items():
                lines.append(f'| {model}: {contrast} | {d["difference_pp"]:+.2f} [{d["lo_pp"]:+.2f}, {d["hi_pp"]:+.2f}] |')
        lines.append('')
    a=output['posthoc_v3_main_excluding_two_ambiguous_tasks']
    lines += ['## Post-hoc v3 main sensitivity (93 instances)','',
              'Excludes both task-spec cases from the existing 95-instance main grid, with no rescoring or new API calls.','']
    for contrast,d in a['contrasts'].items():
        lines.append(f'- {contrast}: {d["difference_pp"]:+.2f} pp [{d["lo_pp"]:+.2f}, {d["hi_pp"]:+.2f}], n={d["instances"]}.')
    DEST.mkdir(parents=True,exist_ok=True)
    if len(qwen)==252:
        diagnostics={'scope':'Descriptive harness diagnostics, not an exhaustive causal failure review','conditions':{}}
        for c in QWEN_CONDITIONS:
            rs=[r for r in qwen if r['condition']==c]
            diagnostics['conditions'][c]={'episodes':len(rs),'statuses':dict(Counter(r['status'] for r in rs)),
                'trace_totals':{k:sum(r['trace'][k] for r in rs) for k in
                    ('malformed_calls','ignored_calls','no_call_turns','length_stops','action_errors')},
                'mean_llm_calls':mean(r['trace']['llm_calls'] for r in rs)}
        examples=sorted([r for r in qwen if r['condition']=='sequential' and r['task']['template']=='price_lookup'
                         and r['task']['n']==4 and r['status']=='turn_limit'],key=lambda r:(r['task']['id'],r['rep']))
        if examples:
            r=examples[0];calls=[call for m in r['messages'] if m['role']=='assistant' for call in m.get('tool_calls',[])]
            diagnostics['illustrative_case']={'selection':'First by task/rep among N4 sequential price_lookup turn limits',
                'task':r['task']['id'],'rep':r['rep'],'status':r['status'],
                'last_six_function_calls':[c['function'] for c in calls[-6:]],
                'limitation':'One example of repeated search inputs; does not establish causes for all sequential failures.'}
        (DEST/'qwen_diagnostics.json').write_text(json.dumps(diagnostics,indent=2)+'\n')
    (DEST/'matched_models.json').write_text(json.dumps(output,indent=2)+'\n')
    (DEST/'matched_models.md').write_text('\n'.join(lines)+'\n')
    print('Matched models exported:',', '.join(models))


if __name__=='__main__':main()
