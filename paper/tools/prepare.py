"""Prepare paper figures, numeric macros and a source-hash audit without model calls."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.ticker import NullLocator

PAPER=Path(__file__).resolve().parents[1]
ROOT=PAPER.parent


def main():
    (PAPER/'generated').mkdir(exist_ok=True)
    (PAPER/'figures').mkdir(exist_ok=True)
    effects=json.loads((ROOT/'reports/followup_v4/effects.json').read_text())
    a=effects['mechanism']['all28']['effects']['success']
    macros=[]
    for label,key in [('Retain','retention_main'),('Exec','parallel_execution_main')]:
        d=a[key]
        macros += [f'\\newcommand{{\\{label}Effect}}{{{100*d["point"]:+.2f}}}',
                   f'\\newcommand{{\\{label}CI}}{{[{100*d["lo"]:+.2f}, {100*d["hi"]:+.2f}]}}']
    (PAPER/'generated/numbers.tex').write_text('\n'.join(macros)+'\n')

    plt.rcParams.update({'font.family':'serif','font.serif':['Times New Roman','DejaVu Serif'],
                         'font.size':9,'axes.labelsize':9,'xtick.labelsize':8,'ytick.labelsize':8,
                         'pdf.fonttype':42,'ps.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
    colors=['#2D607F','#C16A35','#4C8770','#8A719C']
    # Values are the rounded descriptive rates in the archived original report.
    ns=[1,2,4,8]
    fig,ax=plt.subplots(figsize=(3.25,2.08))
    for name,values,marker,color in zip(['Single-tab','Multi-tab','Prompted multi-tab','Planner-workers'],
            [[91,91,77,83],[97,95,93,90],[97,99,97,96],[92,94,91,90]],
            ['o','s','^','D'],colors):
        ax.plot(ns,values,marker=marker,label=name,color=color,lw=1.35,ms=4)
    ax.set(xscale='log',xticks=ns,xticklabels=ns,ylim=(60,102),ylabel='Task success (%)',xlabel='Task size N (items or steps)')
    ax.xaxis.set_minor_locator(NullLocator())
    ax.grid(axis='y',alpha=.2);ax.legend(ncol=2,frameon=False,fontsize=7.5,loc='lower left')
    fig.tight_layout(pad=.35);fig.savefig(PAPER/'figures/fanout.pdf');plt.close(fig)

    fig,ax=plt.subplots(figsize=(3.25,1.82))
    keys=['retention_main','parallel_execution_main','interaction']
    names=['Retain tab snapshots','Concurrent tab actions','Retention × concurrency']
    for i,(key,name) in enumerate(zip(keys,names)):
        d=a[key];x=100*d['point'];lo=100*d['lo'];hi=100*d['hi'];y=2-i
        ax.errorbar(x,y,xerr=[[x-lo],[hi-x]],fmt='o',color=colors[i],capsize=3,lw=1.5,ms=4)
    ax.axvline(0,color='#777777',ls='--',lw=.8)
    ax.set(yticks=[2,1,0],yticklabels=names,xlabel='Paired success effect (percentage points)',xlim=(-19,21),ylim=(-.55,2.55))
    ax.grid(axis='x',alpha=.15);fig.tight_layout(pad=.4)
    fig.savefig(PAPER/'figures/factorial_effects.pdf');plt.close(fig)

    fig,ax=plt.subplots(figsize=(3.25,3.1));ax.set_xlim(0,3.25);ax.set_ylim(0,3.1);ax.axis('off')
    def box(x,y,w,h,text,fc='#EAF0F3',fs=8.5):
        ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.025,rounding_size=0.045',
                                   edgecolor='#507080',facecolor=fc,lw=.8))
        ax.text(x+w/2,y+h/2,text,ha='center',va='center',fontsize=fs)
    def arrow(p,q,**kw):ax.add_patch(FancyArrowPatch(p,q,arrowstyle='-|>',mutation_scale=8,color='#507080',lw=.8,**kw))
    box(.24,2.67,1.9,.33,'Task + model-visible history')
    box(.24,2.04,1.9,.37,'LLM decision / tool-call batch')
    box(2.42,2.02,.7,.85,'Optional\nsubtask\nledger',fc='#F4EEE6',fs=8)
    box(.24,1.39,1.9,.42,'Group actions by tab\nKeep within-tab order')
    for i in range(3):box(.24+i*.71,.81,.6,.3,'Tab '+str(i+1),fc='#EAF2EC')
    arrow((1.19,2.65),(1.19,2.44));arrow((1.19,2.01),(1.19,1.84))
    for i in range(3):arrow((1.19,1.36),(.54+i*.71,1.14))
    arrow((2.41,2.23),(2.17,2.23))
    ax.plot([.22,.08,.08,.19],[.96,.96,2.84,2.84],color='#507080',lw=.8)
    arrow((.08,2.84),(.22,2.84))
    ax.text(.025,1.8,'Observe',ha='center',va='center',rotation=90,fontsize=7.5)
    box(.24,.08,1.9,.42,'Submitted answer +\nfinal website state',fc='#F1F1F1',fs=8)
    arrow((1.19,.78),(1.19,.53),linestyle='--')
    ax.text(1.28,.65,'At termination',ha='left',va='center',fontsize=7.3)
    box(2.43,.025,.68,.53,'Outcome\nchecker',fc='#F1F1F1',fs=8)
    arrow((2.17,.29),(2.4,.29))
    fig.tight_layout(pad=.15);fig.savefig(PAPER/'figures/harness.pdf');plt.close(fig)

    sources=['README.md','docs/method.md','reports/results.md','reports/anchor_webarena.md',
             'reports/supplement_v3/episodes.csv','reports/followup_v4/effects.json',
             'reports/followup_v4/matched_models.json','reports/followup_v4/runtime_sensitivity.json',
             'reports/followup_v4/qwen_diagnostics.json','reports/followup_v4/costs.json',
             'reports/failure_ai_review/summary.md','reports/failure_ai_review_sail/summary.md',
             'reports/failure_ai_review/task_spec_audit.json','data/tasks_v3.jsonl','data/tasks_forum.jsonl',
             'reports/failure_ai_adjudication/summary.json',
             'reports/failure_ai_adjudication/reviews.jsonl',
             'reports/failure_ai_adjudication/judgments.tsv',
             'reports/failure_ai_adjudication/manifest.json']
    gemma_files=sorted((ROOT/'reports/gemma_sft').glob('*.json'))
    sources += [str(p.relative_to(ROOT)) for p in gemma_files]
    sources += ['reports/gemma_sft/README.md']
    gemma=json.loads((ROOT/'reports/gemma_sft/summary.json').read_text())
    outcomes=json.loads((ROOT/'reports/gemma_sft/compact-outcomes.json').read_text())
    plan=json.loads((ROOT/'reports/gemma_sft/plan.json').read_text())
    assert gemma['assigned_pairs']==len(plan['test_ids'])==24
    assert {p['id'] for p in gemma['pairs']}==set(plan['test_ids'])
    for arm in ('base','sft'):
        rows=[r for r in outcomes if r['arm']==arm and r['phase']=='test']
        assert len(rows)==len({r['task_id'] for r in rows})==gemma['arms'][arm]['completed']
        assert all(r['task_id'] in plan['test_ids'] for r in rows)
        assert sum(r['success'] for r in rows)==gemma['arms'][arm]['success']
        assert all(not r['success'] or r['status']=='submitted' for r in rows)
    diagnostics=json.loads((ROOT/'reports/gemma_sft/behavior-diagnostics.json').read_text())
    for arm,expected in [('base',(799,794,1,10,0)),('sft',(91,96,16,24,1))]:
        d=diagnostics[arm]
        assert (d['totals']['llm_calls'],d['totals']['browser_actions'],d['episodes_with_concurrent_browser_actions'],d['submitted'],d['totals']['action_errors'])==expected
    train=json.loads((ROOT/'reports/gemma_sft/training_summary.json').read_text())
    assert (train['steps'],train['qualified_trajectories'],train['retained_decisions'],train['fully_retained_trajectories'])==(257,1984,4097,193)
    failures=json.loads((ROOT/'reports/gemma_sft/sft-failure-checks.json').read_text())
    assert len(failures)==2 and all(f['template']=='cheapest_k_cart' and not f['check']['success'] for f in failures)
    paired=[p for p in gemma['pairs'] if p['valid']]
    assert len(paired)==gemma['valid_pairs']
    assert sum(p['sft_success'] and not p['base_success'] for p in paired)==gemma['sft_only']
    assert sum(p['base_success'] and not p['sft_success'] for p in paired)==gemma['base_only']
    tex=[r'\paragraph{Observed task outcomes.}',r'\begin{center}\small',
         r'\begin{tabular}{lrr}\toprule',r'Task family & Base & SFT\\\midrule']
    labels={'price_lookup':'Price lookup','unit_cost':'Quantity subtotal','price_threshold':'Price threshold',
            'add_to_cart':'Add all to cart','cheapest_k_cart':'Cheapest-$k$ cart','budget_subset_cart':'Budget-filtered cart'}
    for family in sorted(labels):
        ps=[p for p in gemma['pairs'] if p['family']==family]
        assert len(ps)==4
        tex.append(f"{labels[family]} & {sum(p['base_success'] for p in ps)}/4 & {sum(p['sft_success'] for p in ps)}/4"+r'\\')
    a,b=gemma['arms']['base'],gemma['arms']['sft']
    tex += [r'\midrule',f"All assigned & {a['success']}/24 & {b['success']}/24"+r'\\\bottomrule',r'\end{tabular}\end{center}']
    tex += [f"Completed tasks: {a['completed']}/24 base and {b['completed']}/24 SFT; valid terminal outcomes: {a['valid']} and {b['valid']}. Missing or infrastructure outcomes are included as failures only in the all-assigned sensitivity rate."]
    if gemma['valid_pairs']:
        lo,hi=gemma['paired_bootstrap_ci95']
        mantissa,exponent=f"{gemma['mcnemar_exact_p']:.3e}".split('e')
        p_tex=fr"{float(mantissa):g}\times10^{{{int(exponent)}}}"
        tex += [fr"Across {gemma['valid_pairs']} valid pairs, SFT-only/base-only successes are {gemma['sft_only']}/{gemma['base_only']}. The paired difference is {100*gemma['paired_delta']:+.2f} percentage points (10,000 family-stratified bootstrap draws; 95\% interval [{100*lo:+.2f}, {100*hi:+.2f}]); exact McNemar $p={p_tex}$."]
    verify=json.loads((ROOT/'reports/gemma_sft/verification.json').read_text())
    resource=json.loads((ROOT/'reports/gemma_sft/sft-resource.json').read_text())
    assert verify['sft_gpu_released'] and resource['cleanup']['confirmed']
    cost=resource.get('walltime_estimate_usd',0)+resource.get('prior_attempt_estimate_usd',0)
    tex += [fr"Sail calls cost or reserve \${verify['sail_charged_or_reserved_usd']:.2f}, including validation and probes. The conservative SFT inference whole-walltime estimate is \${cost:.2f}, including an aborted deployment attempt; final provider billing can differ. Independent post-job verification confirms GPU release. No Babel GPU was allocated."]
    (PAPER/'generated/gemma_results.tex').write_text('\n'.join(tex)+'\n')
    adjudication=json.loads((ROOT/'reports/failure_ai_adjudication/summary.json').read_text())
    reviewed=[json.loads(line) for line in (ROOT/'reports/failure_ai_adjudication/reviews.jsonl').read_text().splitlines()]
    assert adjudication['cases']==len(reviewed)==100
    assert len({r['sample_id'] for r in reviewed})==100
    assert dict(Counter(r['evidence_status'] for r in reviewed))==adjudication['evidence_status_counts']=={
        'supported_observation':71,'unresolved_cause':10,'spec_confounded':19}
    passed=[r['sample_id'] for r in reviewed if r['all_displayed_item_checks_pass'] and r['final_answer_missing']]
    assert passed==adjudication['all_displayed_item_checks_pass_but_no_answer'] and len(passed)==13
    affected=Counter(r['template'] for r in reviewed if r['evidence_status']=='spec_confounded')
    assert affected=={'search_chain':11,'cheapest_search_to_cart':8}
    review_manifest=json.loads((ROOT/'reports/failure_ai_adjudication/manifest.json').read_text())
    for name,sha in review_manifest['source_sha256'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==sha, name
    for name,sha in review_manifest['protected_files_sha256'].items():
        data=(ROOT/name).read_bytes()
        # The historical adjudication protected the then-current report. Keep
        # that exact prefix immutable while permitting the later SFT appendix.
        # The complete updated report is independently hashed below.
        if name=='reports/results.md':
            data=data.split(b'<!-- GEMMA_SFT_EXTENSION_BEGIN -->',1)[0]
        assert hashlib.sha256(data).hexdigest()==sha, name
    tasks=[json.loads(l) for f in ['data/tasks_v3.jsonl','data/tasks_forum.jsonl'] for l in (ROOT/f).read_text().splitlines()]
    assert len(tasks)==167 and len({t['template'] for t in tasks})==14
    counts=dict(Counter(t['n'] for t in tasks));assert counts=={1:22,2:50,4:50,8:45}
    rows=list(csv.DictReader((ROOT/'reports/followup_v4/episodes.csv').open()))
    assert sum(r['phase']=='mechanism' for r in rows)==336
    assert sum(r['phase']=='qwen' for r in rows)==252
    for c,want in [('mechanism_retain_serial',78),('mechanism_retain_parallel',76),
                   ('mechanism_current_serial',66),('mechanism_current_parallel',69)]:
        xs=[r for r in rows if r['phase']=='mechanism' and r['condition']==c]
        assert len(xs)==84 and sum(r['success']=='True' for r in xs)==want
    for c,want in [('sequential',3),('multitab_parallel',57),('multitab_parallel_ledger',67)]:
        xs=[r for r in rows if r['phase']=='qwen' and r['condition']==c]
        assert len(xs)==84 and sum(r['success']=='True' for r in xs)==want
    text=(ROOT/'reports/results.md').read_text()
    for count in ['423/501','467/501','486/501','460/501','237/285','269/285','268/285']:assert count in text
    manifest={'evidence_release':'da68ee292308b88f00dbcf82d79227ea876f11cf',
              'note':'Paper is a synthesis; experiment grids remain separate. Derived figures are not new experiments.',
              'source_sha256':{s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in sources},
              'numeric_checks':'Task counts, 336/252 grids, cell successes, archived numerators, 100-case adjudication coverage/source hashes, and Gemma paired outcomes/cleanup checked.',
              'later_analysis':'AI evidence adjudication is a separate post-hoc analysis of the unchanged 100-case failure sample, not a new evaluation run.',
              'training_scope':'Separate Gemma behavior-distillation extension with locked cross-provider task evaluation; no SFT-only causal or RL claim.'}
    (PAPER/'evidence_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Paper evidence checks and vector figures prepared.')


if __name__=='__main__':main()
