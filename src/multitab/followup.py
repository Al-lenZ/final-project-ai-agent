"""Frozen v4 follow-up: 2x2 mechanism study and matched Qwen validation."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import random
from statistics import mean, median
import subprocess
import sys
import urllib.request

from multitab.agent import MECHANISM_SETTINGS, MECHANISM_SYSTEM
from multitab.analyze import load
from multitab.stats import instance_scores, paired_diff, percentile
from multitab.supplement import write_once

ROOT = Path(__file__).resolve().parents[2]
BASE = Path('results/followup_v4')
DEST = Path('reports/followup_v4')
TASKS = Path('data/followup_v4_tasks.jsonl')
SMOKE = Path('data/followup_v4_smoke.jsonl')
MANIFEST = Path('data/followup_v4.manifest.json')
SEED = 20261111
QWEN_CONDITIONS = ['sequential', 'multitab_parallel', 'multitab_parallel_ledger']
PHASES = {
    'smoke_mechanism': ('deepseek-flash', SMOKE, list(MECHANISM_SETTINGS), 1, 1, 1.0),
    'smoke_qwen': ('qwen', SMOKE, QWEN_CONDITIONS, 1, 1, 1.0),
    'mechanism': ('deepseek-flash', TASKS, list(MECHANISM_SETTINGS), 3, 1, 14.0),
    'qwen': ('qwen', TASKS, QWEN_CONDITIONS, 3, 8, 15.0),
}


def prepare() -> None:
    write_once(TASKS, Path('data/supplement_validation_v3.jsonl').read_text())
    write_once(SMOKE, Path('data/supplement_smoke_v3.jsonl').read_text())
    m = json.loads(MANIFEST.read_text())
    assert hashlib.sha256(TASKS.read_bytes()).hexdigest() == m['tasks_sha256']
    assert m['legacy_sail_reserved_usd'] + sum(m['new_phase_caps_usd'].values()) <= 100
    write_once(Path('data/followup_v4_controls.json'), json.dumps({
        'mechanism_settings': MECHANISM_SETTINGS, 'shared_system_prompt': MECHANISM_SYSTEM,
        'shared_system_sha256': hashlib.sha256(MECHANISM_SYSTEM.encode()).hexdigest(),
        'phase_definitions': {p: {'model': x[0], 'tasks': str(x[1]), 'conditions': x[2],
                                  'reps': x[3], 'concurrency': x[4], 'cap_usd': x[5]} for p,x in PHASES.items()},
    }, indent=2) + '\n')


def audit(phase: str, require_complete: bool = False) -> list[dict]:
    model, taskfile, conditions, reps, _, _ = PHASES[phase]
    tasks = {t['id']: t for t in map(json.loads, taskfile.read_text().splitlines())}
    records, excluded = load([str(BASE / phase)])
    keys = Counter((r['task']['id'], r['condition'], r['rep']) for r in records)
    expected = {(t,c,k) for t in tasks for c in conditions for k in range(reps)}
    assert set(keys) <= expected and all(n==1 for n in keys.values()), (phase, 'unexpected/duplicate records')
    for r in records:
        assert r['task'] == tasks[r['task']['id']] and r['model']==model
        assert r['status'] in ('submitted','turn_limit')
        assert r['max_obs_chars']==30000 and r['max_browser_actions']==8*r['task']['n']+4
        assert r['trace']['browser_actions'] <= r['max_browser_actions']
        if r['condition'] in MECHANISM_SETTINGS:
            retain, parallel = MECHANISM_SETTINGS[r['condition']]
            assert r['retain_tab_observations']==retain and r['parallel_tabs']==parallel
            assert r['canonical_observation_order']
            if not parallel: assert r['trace']['max_concurrent_browser_actions']<=1
    if require_complete and (set(keys)!=expected or excluded):
        raise SystemExit(f'{phase}: {len(records)}/{len(expected)}, excluded={dict(excluded)}')
    return records


def require_review() -> None:
    manifest=json.loads(Path('reports/failure_ai_review/manifest.json').read_text())
    assert hashlib.sha256(Path('reports/failure_labels/sheet.csv').read_bytes()).hexdigest()==manifest['human_sheet_sha256']
    cases=list(Path('reports/failure_ai_review/cases').glob('*.json'))
    assert len(cases)==100, 'Finish all100 separate AI reviews before website experiments'


def run_phase(phase: str) -> None:
    prepare(); require_review()
    model, tasks, conditions, reps, concurrency, cap = PHASES[phase]
    previous = {'smoke_qwen':'smoke_mechanism','mechanism':'smoke_qwen','qwen':'mechanism'}.get(phase)
    if previous: audit(previous, True)
    if phase=='mechanism': audit('smoke_mechanism', True)
    for url in ('http://localhost:7770/','http://127.0.0.1:9999/'):
        with urllib.request.urlopen(url,timeout=15) as response: assert response.status==200
    folder=BASE/phase; folder.mkdir(parents=True,exist_ok=True)
    provenance={'git_head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                'python':sys.version,'platform':sys.platform,
                'manifest_sha256':hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
                'sources':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path('src').rglob('*.py'))},
                'local_browser_remote_sites':True,'episode_concurrency':concurrency,
                'timing_control':phase=='mechanism','model_api':'background Responses flex' if model=='qwen' else 'Chat Completions balanced'}
    write_once(folder/'provenance.json',json.dumps(provenance,indent=2)+'\n')
    command=[sys.executable,'-m','multitab.run','run','--model',model,'--tasks-file',str(tasks),'--condition',*conditions,
             '--reps',str(reps),'--concurrency',str(concurrency),'--llm-concurrency','8','--budget',str(cap),
             '--out',str(folder),'--max-obs-chars','30000','--turns-per-subtask','8','--actions-per-subtask','8',
             '--shuffle-seed',str(SEED)]
    print('Launching:', ' '.join(command),flush=True);subprocess.run(command,check=True)
    audit(phase,True);report()


def interval(values: list[float], log: bool = False) -> tuple[float,float,float]:
    rng=random.Random(SEED); samples=[mean(rng.choices(values,k=len(values))) for _ in range(2000)]
    result=(mean(values),percentile(samples,.025),percentile(samples,.975))
    return tuple(math.exp(x) for x in result) if log else result


def factorial(records: list[dict], metric: str, log: bool = False) -> dict:
    values=defaultdict(lambda:defaultdict(list))
    for r in records:
        if metric=='success': v=float(r['_success'])
        elif metric=='wall_s': v=r['wall_s']
        else:v=r['trace'][metric]
        values[r['task']['id']][r['condition']].append(math.log(v) if log else v)
    effects=defaultdict(list)
    for tid,cell in values.items():
        if not all(len(cell[c])==3 for c in MECHANISM_SETTINGS):continue
        rs,rp,cs,cp=(mean(cell[c]) for c in MECHANISM_SETTINGS)
        effects['retention_main'].append(((rs-cs)+(rp-cp))/2)
        effects['parallel_execution_main'].append(((rp-rs)+(cp-cs))/2)
        effects['interaction'].append((rp-rs)-(cp-cs))
        effects['parallel_with_retention'].append(rp-rs)
        effects['parallel_without_retention'].append(cp-cs)
        effects['retention_with_serial'].append(rs-cs)
        effects['retention_with_parallel'].append(rp-cp)
    return {k:{'point':point,'lo':lo,'hi':hi,'instances':len(v)}
            for k,v in effects.items() for point,lo,hi in [interval(v,log)]}


def analysis_sets(records: list[dict]) -> dict[str,list[dict]]:
    excluded=set(json.loads(MANIFEST.read_text())['prespecified_sensitivity']['excluded_task_ids'])
    return {'all28':records,'sensitivity27':[r for r in records if r['task']['id'] not in excluded]}


def infer(records: list[dict], phase: str) -> dict:
    """Both primary and pre-outcome task-spec sensitivity analyses, with identical estimands."""
    result={}
    for name,xs in analysis_sets(records).items():
        result[name]={'success_by_condition':{c:mean(r['_success'] for r in xs if r['condition']==c)
                      for c in sorted({r['condition'] for r in xs})},
                      'instances':len({r['task']['id'] for r in xs})}
        if phase=='mechanism':
            result[name]['effects']={metric:factorial(xs,metric,log) for metric,log in
                                    [('success',False),('wall_s',True),('browser_batch_s',False)]}
        else:
            scores=instance_scores(xs);contrasts={}
            for a,b in [('multitab_parallel','sequential'),('multitab_parallel_ledger','multitab_parallel')]:
                d,lo,hi,n=paired_diff(scores,a,b,2000,random.Random(SEED))
                contrasts[a+' minus '+b]={'difference_pp':100*d,'lo_pp':100*lo,'hi_pp':100*hi,'instances':n}
            result[name]['contrasts']=contrasts
    return result


def report() -> None:
    prepare(); DEST.mkdir(parents=True,exist_ok=True)
    lines=['# Follow-up v4: mechanism controls and Qwen validation','',
           'These runs are separate from the original and v3 studies. All four mechanism cells share one prompt, '
           'multi-tab browser, action/turn limits and post-batch observation delivery. '
           'The retention factor changes old page observations, not the physical browser state, tab lists, action history or model-written notes. '
           'The parallel factor changes execution of the same per-tab groups; it does not force the model to batch.', '',
           'Browser and agent run locally; sites run on EC2 via encrypted SSH forwards. '
           'Only the single-episode mechanism phase supports controlled timing. '
           'Qwen uses Sail Flex background Responses; other models use Balanced Chat Completions. '
           'Qwen wall times are not cross-model speed evidence.', '']
    output_rows=[]; summary={}
    for phase,(_,taskfile,conditions,reps,_,_) in PHASES.items():
        records=audit(phase); expected=len(taskfile.read_text().splitlines())*len(conditions)*reps
        _, excluded=load([str(BASE/phase)])
        lines += [f'## {phase}','',f'Finished {len(records)}/{expected}; excluded: {dict(excluded)}.','',
                  '| Condition | Correct / episodes | Success | Median wall s | Calls mean | Browser batch s mean | Observing s mean | Actual overlap episodes | Prior snapshot exposures dropped | Prior snapshot exposures retained |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        for c in conditions:
            xs=[r for r in records if r['condition']==c]
            if not xs:continue
            lines.append(f'| {c} | {sum(r["_success"] for r in xs)}/{len(xs)} | {mean(r["_success"] for r in xs):.1%} | '
                         f'{median(r["wall_s"] for r in xs):.1f} | {mean(r["trace"]["llm_calls"] for r in xs):.1f} | '
                         f'{mean(r["trace"]["browser_batch_s"] for r in xs):.2f} | {mean(r["trace"]["observation_s"] for r in xs):.2f} | '
                         f'{sum(r["trace"]["max_concurrent_browser_actions"]>1 for r in xs)}/{len(xs)} | '
                         f'{sum(r["trace"]["prior_tab_observations_dropped"] for r in xs)} | '
                         f'{sum(r["trace"]["prior_tab_observations_retained"] for r in xs)} |')
        if phase in ('mechanism','qwen') and len(records)==expected and not excluded:
            summary[phase]=infer(records,phase)
            for name,analysis in summary[phase].items():
                lines += ['',f'### {name}: paired inference','',
                          f'{analysis["instances"]} task instances. The sensitivity set omits the pre-identified '
                          '`search_chain-n8-chain-s0` instruction/normalizer ambiguity; all original scores remain in the primary set.','',
                          'Success by condition: '+', '.join(f'{c}={v:.1%}' for c,v in analysis['success_by_condition'].items())+'.','']
                if phase=='qwen':
                    for contrast,d in analysis['contrasts'].items():
                        lines += [f'- {contrast}: {d["difference_pp"]:+.2f} pp [{d["lo_pp"]:+.2f}, {d["hi_pp"]:+.2f}], n={d["instances"]}.']
                    continue
                for metric,effects in analysis['effects'].items():
                    log=metric=='wall_s'
                    lines += ['',f'#### Paired factorial effects: {metric}','',
                          'Averages three repetitions per instance (log wall times for ratios). 2,000 task-instance bootstrap draws; '
                          '95% pointwise intervals, no multiplicity adjustment. Positive success difference favors retention/parallel execution. '
                          'Wall ratios below1 favor retention/parallel execution; interaction is the ratio of execution ratios.','']
                    for effect,d in effects.items():
                        scale=100 if metric=='success' else 1;unit='pp' if metric=='success' else ('ratio' if log else 's')
                        lines.append(f'- {effect}: {d["point"]*scale:+.3f} [{d["lo"]*scale:+.3f}, {d["hi"]*scale:+.3f}] {unit}; n={d["instances"]}.')
        for r in records:
            output_rows.append({'phase':phase,'task':r['task']['id'],'condition':r['condition'],'rep':r['rep'],
                                'success':r['_success'],'wall_s':r['wall_s'],**{k:r['trace'][k] for k in
                                ('llm_calls','input_tokens','output_tokens','cost','browser_batch_s','observation_s',
                                 'prior_tab_observations_dropped','prior_tab_observations_retained','max_concurrent_browser_actions')}})
        ledger=BASE/phase/'ledger.jsonl'; spend=sum(json.loads(x)['cost'] for x in ledger.read_text().splitlines()) if ledger.exists() else 0
        lines += ['',f'Recorded token-cost estimate for {phase}: ${spend:.6f}.','']
    (DEST/'results.md').write_text('\n'.join(lines).rstrip()+'\n')
    (DEST/'effects.json').write_text(json.dumps(summary,indent=2)+'\n')
    if output_rows:
        with (DEST/'episodes.csv').open('w',newline='') as f:
            writer=csv.DictWriter(f,list(output_rows[0]),lineterminator='\n');writer.writeheader();writer.writerows(output_rows)
    print(f'Summary written to {DEST}',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['prepare','report',*PHASES]);args=parser.parse_args()
    if Path.cwd().resolve()!=ROOT:raise SystemExit('Run from repo root')
    if args.command=='prepare':prepare()
    elif args.command=='report':report()
    else:run_phase(args.command)
