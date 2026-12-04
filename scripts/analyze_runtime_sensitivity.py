"""Post-hoc paired checks restricted to the same browser distribution on both sides.

The original full-grid estimands remain primary. Runtime membership comes only
from preserved file hashes, never task success. This cannot remove all time/service
effects and is an additional sensitivity analysis, not a new randomized experiment.
"""
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from multitab.followup import BASE, DEST, MECHANISM_SETTINGS, analysis_sets, audit, interval


def contrasts(rows, old_names):
    cells=defaultdict(dict)
    for r in rows:
        name=f'{r["task"]["id"]}__{r["condition"]}__{r["model"]}__r{r["rep"]}.json'
        cells[(r['task']['id'],r['rep'])][r['condition']]=(r,'installed' if name in old_names else 'fixed_testing')
    out={}
    rs,rp,cs,cp=list(MECHANISM_SETTINGS)
    for name,a,b in [('parallel_with_retention',rp,rs),('parallel_without_retention',cp,cs),
                     ('retention_with_serial',rs,cs),('retention_with_parallel',rp,cp)]:
        for metric in ('success','wall_s'):
            per_task=defaultdict(list);pairs=0
            for (task,rep),group in cells.items():
                if a not in group or b not in group or group[a][1]!=group[b][1]:continue
                x,y=group[a][0],group[b][0]
                d=float(x['_success'])-float(y['_success']) if metric=='success' else math.log(x['wall_s'])-math.log(y['wall_s'])
                per_task[task].append(d);pairs+=1
            values=[mean(v) for v in per_task.values()]
            if not values:continue
            point,lo,hi=interval(values,metric=='wall_s')
            if metric=='success':point,lo,hi=(v*100 for v in (point,lo,hi))
            out[name+' / '+metric]={'point':point,'lo':lo if len(values)>1 else None,
                                    'hi':hi if len(values)>1 else None,'instances':len(values),
                                    'within_distribution_rep_pairs':pairs}
    return out


def main():
    recovery=json.loads((DEST/'recovery.json').read_text())
    snapshot=Path(recovery['archive'])
    excluded={r['episode'] for r in recovery['infrastructure_reclassified']}
    old_names=set()
    for p in snapshot.glob('*.json'):
        r=json.loads(p.read_text())
        if r['status'] not in ('submitted','turn_limit') or p.name in excluded:continue
        assert hashlib.sha256((BASE/'mechanism/episodes'/p.name).read_bytes()).hexdigest()==recovery['archived_episode_sha256'][p.name]
        old_names.add(p.name)
    assert len(old_names)==recovery['valid_outcomes_retained']
    rows=audit('mechanism',True)
    summary={name:contrasts(xs,old_names) for name,xs in analysis_sets(rows).items()}
    output={'posthoc':True,'runtime_membership_source':'recovery.json and immutable attempt_2 snapshot hashes',
            'retained_installed_chrome_episodes':len(old_names),'fixed_testing_chrome_episodes':len(rows)-len(old_names),
            'chrome_version':json.loads((DEST/'browser_pin.json').read_text())['chrome_version'],
            'analysis':summary}
    (DEST/'runtime_sensitivity.json').write_text(json.dumps(output,indent=2)+'\n')
    lines=['# Browser-distribution sensitivity (post-hoc)','',
           f'{len(old_names)} valid outcomes retain installed Google Chrome; {len(rows)-len(old_names)} '
           'use repo-contained Chrome for Testing at the exact same Chrome version. '
           'The installed browser had auto-updated; no different patch version was mixed into the paid mechanism grid. '
           'The distribution/launcher change can still confound timing.','',
           'For each task and repetition, keep a contrast only when both cells use the same distribution. '
           'Average eligible repetition differences within task, then bootstrap task instances '
           '(2,000 draws; 95% pointwise intervals). Wall times use log differences and exponentiated ratios. '
           'Task counts and repetition pairs vary by contrast; these are post-hoc sensitivity estimates, '
           'not replacements for the prespecified all-28/27-instance primary analyses. '
           'They do not eliminate provider queue, time-of-run, or site-history effects.','']
    for setting,effects in summary.items():
        lines += ['## '+setting,'','| Contrast / metric | Point [95% CI] | Task instances | Same-distribution rep pairs |',
                  '|---|---:|---:|---:|']
        for name,r in effects.items():
            ci=f'{r["lo"]:.3f}, {r["hi"]:.3f}' if r['lo'] is not None else 'not estimated'
            lines += [f'| {name} | {r["point"]:.3f} [{ci}] | {r["instances"]} | {r["within_distribution_rep_pairs"]} |']
        lines += ['']
    (DEST/'runtime_sensitivity.md').write_text('\n'.join(lines))
    p=DEST/'results.md';text=p.read_text()
    note=('\n## Browser distribution on recovery\n\nThe Chrome version remained fixed, but installed Google Chrome was replaced on recovery '
         'by repo-contained Chrome for Testing at that same version. This is a possible timing confound. '
         'See the [post-hoc same-distribution paired sensitivity](runtime_sensitivity.md), '
         '[browser pin](browser_pin.json), and [recovery audit](recovery.json).\n')
    if '## Browser distribution on recovery' not in text:p.write_text(text.rstrip()+'\n'+note)
    print('Same-distribution paired sensitivity exported; original primary estimands unchanged.')


if __name__=='__main__':main()
