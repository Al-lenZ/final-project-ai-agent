"""Integrate complete audited follow-up summaries without rewriting original tables."""
from collections import Counter
import csv
import json
from pathlib import Path
import shutil
from statistics import median

from multitab.agent import MECHANISM_SETTINGS
from multitab.failures import cohen_kappa
from multitab.followup import PHASES, QWEN_CONDITIONS, audit

START='<!-- FOLLOWUP_V4_START -->'
END='<!-- FOLLOWUP_V4_END -->'


def block(path,body,anchor):
    text=path.read_text()
    if START in text:
        before,rest=text.split(START,1);_,after=rest.split(END,1)
        text=before+START+'\n'+body.rstrip()+'\n'+END+after
    else:
        assert text.count(anchor)==1,(str(path),'integration anchor missing/duplicated')
        text=text.replace(anchor,START+'\n'+body.rstrip()+'\n'+END+'\n\n'+anchor)
    path.write_text(text)


def pp(d):
    return f'{d["difference_pp"]:+.2f} [{d["lo_pp"]:+.2f}, {d["hi_pp"]:+.2f}]'


def main():
    records={phase:audit(phase,True) for phase in PHASES}
    base=Path('reports/followup_v4')
    effects=json.loads((base/'effects.json').read_text())
    model_data=json.loads((base/'matched_models.json').read_text())
    models=model_data['matched']
    assert 'Qwen (v4)' in models
    costs=json.loads((base/'costs.json').read_text())
    assert costs['cloud_cleanup_verified']
    provenance=base/'provenance';provenance.mkdir(exist_ok=True)
    for phase in PHASES:
        shutil.copyfile(Path('results/followup_v4')/phase/'provenance.json',provenance/(phase+'.json'))
    for name in ('runtime_environment.json','environment_validation.json','docker-image-digests.jsonl'):
        shutil.copyfile(Path('results/followup_v4')/name,provenance/name)
    local=list(csv.DictReader(Path('reports/failure_ai_review/reviews.csv').open()))
    sail=list(csv.DictReader(Path('reports/failure_ai_review_sail/reviews.csv').open()))
    assert len(local)==len(sail)==100
    assert {r['sample_id'] for r in local}=={r['sample_id'] for r in sail}
    old=list(csv.DictReader(Path('reports/failure_labels/llm_labels.csv').open()))
    def agreement(other):
        labels={r['sample_id']:r['primary'] for r in other}
        a=[r['primary'] for r in sail];b=[labels[r['sample_id']] for r in sail]
        return f'{sum(x==y for x,y in zip(a,b)):.0f}%, κ={cohen_kappa(a,b):.3f}'
    counts=Counter(r['primary'] for r in sail)
    flags=sum(r['needs_human_review'].lower()=='true' for r in sail)
    main_lines=['### 5.15 Additional Sail review of the same 100 failures','',
        'After explicit authorization, Sail GLM-5.3 (Balanced) independently reviewed the full saved compact '
        'transcripts, task/checker text and codebook. All 100 reviews passed exact-quote, line-range, taxonomy '
        'and source-hash checks. The earlier local Codex review remains separate; these are the same 100 '
        'cases, not 200 distinct failures. Neither human annotation column was modified.','',
        '| Sail GLM primary label | Cases |','|---|---:|']
    main_lines += [f'| {k} | {v} |' for k,v in counts.most_common()]
    main_lines += ['',f'GLM flags **{flags}/100** for human adjudication. Agreement with the original DeepSeek '
        f'AI is **{agreement(old)}**, and with the separate local Codex AI is **{agreement(local)}**. '
        'These are AI-agreement measures, not accuracy. GLM received no previous case labels, generator '
        'code or local task-spec audit; the Codex review used selected excerpts and targeted source '
        'references. Their disagreement therefore cannot rank annotation-model quality. Compact sources '
        'omit page observations and truncate messages, and confidence is uncalibrated. Two independent '
        'human annotations and adjudication remain open.','',
        'Evidence, source hashes and full distributions: [Sail review](failure_ai_review_sail/summary.md). '
        'The original labels and local review in sections 5.11 and 5.14 are preserved.','',
        '### 5.16 Mechanism: observation retention × cross-tab execution','',
        'DeepSeek-V4.1-Flash ran **28 instances × 4 cells × 3 repetitions = 336 episodes**, one episode '
        'at a time. The four cells share one neutral batching prompt, multi-tab tools, 30,000-character '
        'page limit, canonical observation order and `8*N+4` turn/action ceilings. The source and '
        'protocol were frozen before paid website runs. Valid failures and turn limits are retained; '
        'smokes are excluded from inference.','',
        '| Cell | Correct / episodes | Success | Median wall s | Episodes with actual browser-action overlap |',
        '|---|---:|---:|---:|---:|']
    recovered=len(list(Path('reports/failure_ai_review_sail/length_recovery').glob('*.json')))
    if recovered:
        index=main_lines.index('### 5.16 Mechanism: observation retention × cross-tab execution')
        main_lines[index:index]=[f'{recovered} cases exhausted the original 16,384-token reply allowance '
            'before producing final JSON and were retried with a 65,536-token allowance. Previously '
            'validated reviews, input sources, prompts and strict citation checks were unchanged; '
            'the persistent review phase cap remained $8. '
            'See [the per-case length-recovery records](failure_ai_review_sail/length_recovery/).','']
    for c in MECHANISM_SETTINGS:
        rows=[r for r in records['mechanism'] if r['condition']==c]
        n=sum(r['_success'] for r in rows)
        overlap=sum(r['trace']['max_concurrent_browser_actions']>1 for r in rows)
        main_lines += [f'| {c} | {n}/{len(rows)} | {n/len(rows):.1%} | '
                       f'{median(r["wall_s"] for r in rows):.1f} | {overlap}/{len(rows)} |']
    main_lines += ['',
        'Retention keeps the latest visible page snapshot per tab, versus snapshots returned only in '
        'the current round. Physical tabs, cookies, tab lists, action history and model-written notes '
        'remain in all cells. Cross-tab execution applies to `goto`, `click`, `type`, `select` and '
        '`back`; tab controls always run serially, including navigation inside `open_tab(URL)`. '
        'Enabling parallel execution does not force model batching. Snapshot exposures and overlap '
        'checks are reported in [the detailed results](followup_v4/results.md). Retention also '
        'changes token volume and replacement-marker text, so its effect includes context-size '
        'and representation differences as well as access to old observations.','',
        '| Analysis / effect | Success difference pp [95% CI] | Wall ratio [95% CI] |',
        '|---|---:|---:|']
    for setting in ('all28','sensitivity27'):
        a=effects['mechanism'][setting]['effects']
        for name in ('retention_main','parallel_execution_main','interaction'):
            s=a['success'][name];w=a['wall_s'][name]
            main_lines += [f'| {setting}: {name} | {s["point"]*100:+.2f} '
                f'[{s["lo"]*100:+.2f}, {s["hi"]*100:+.2f}] | {w["point"]:.3f} '
                f'[{w["lo"]:.3f}, {w["hi"]:.3f}] |']
    primary=effects['mechanism']['all28']['effects']['success']
    retain=primary['retention_main'];execute=primary['parallel_execution_main']
    main_lines += ['',f'On these 28 instances, retaining prior per-tab observations improves success '
        f'by {retain["point"]*100:+.2f} pp [{retain["lo"]*100:+.2f}, {retain["hi"]*100:+.2f}]. '
        f'The direct parallel-execution main effect is {execute["point"]*100:+.2f} pp '
        f'[{execute["lo"]*100:+.2f}, {execute["hi"]*100:+.2f}] and does not establish a directional '
        'success improvement. This supports the tested model-visible observation-retention setting; '
        'it does not isolate physical tab persistence, and the earlier parallel-prompt gains cannot '
        'be attributed solely to concurrent browser execution.','',
        'Effects average the three repetitions per task instance. Retention is retained minus '
        'current-round observations; execution is parallel minus serial; interaction is the execution '
        'effect with retention minus that without retention. Wall effects average log times and '
        'exponentiate; interaction is a ratio of execution ratios. Intervals use 2,000 task-instance '
        'bootstrap draws, 95% pointwise coverage, without multiplicity adjustment. An interval '
        'containing zero (or one for ratios) does not establish a directional effect. Simple effects '
        'and browser-batch seconds are also available in the detailed results.','',
        'Wall time excludes authentication, baseline capture and final checking, and includes '
        'model-service latency and the browser loop. No other Sail generation jobs from this project '
        'overlapped this phase, but provider queue variation remains possible. These are effects of '
        'operational harness settings and induced behavior on this subset, rather than an isolated '
        'physical-tab persistence or hardware-only effect. The 27-instance sensitivity exclusion '
        'was specified before v4 website outcomes because of the chain-task ambiguity (section 5.14); '
        'the primary all-28 results keep all frozen scores. Forum comments persist across episodes; '
        'scoring uses each episode\'s pre-run baseline and phase order is randomized, but this '
        'does not provide a pristine site reset or eliminate all history effects. During recovery, '
        'installed Google Chrome was replaced by repo-contained Chrome for Testing at the exact '
        'same version. Distribution/launcher differences remain a possible timing confound. '
        'See [the post-hoc paired sensitivity restricted to the same browser distribution]'
        '(followup_v4/runtime_sensitivity.md); it supplements the primary estimates and does not '
        'eliminate service-queue or time-of-run effects.','',
        '### 5.17 Qwen validation and contribution scope','',
        '`Qwen/Qwen3.6-35B-A3B` completed **252 episodes** on the same 28 instances, three '
        'conditions and three repetitions. The following matched table preserves v3 DeepSeek/GLM '
        'results and adds Qwen; the studies are not pooled.','',
        '| Model / study | Sequential | Parallel | Parallel + ledger |','|---|---:|---:|---:|']
    model_lines=[]
    for model,analyses in models.items():
        cells=analyses['all28']['conditions']
        model_lines += ['| '+model+' | '+' | '.join(f'{cells[c]["success"]:.1%} '
            f'({cells[c]["correct"]}/{cells[c]["episodes"]})' for c in QWEN_CONDITIONS)+' |']
    main_lines += model_lines+['','| Qwen paired contrast | Difference pp [95% CI] |','|---|---:|']
    for setting in ('all28','sensitivity27'):
        for contrast,d in effects['qwen'][setting]['contrasts'].items():
            main_lines += [f'| {setting}: {contrast} | {pp(d)} |']
    diagnostics=json.loads((base/'qwen_diagnostics.json').read_text())
    sequential=diagnostics['conditions']['sequential']
    malformed=sum(c['trace_totals']['malformed_calls'] for c in diagnostics['conditions'].values())
    main_lines += ['',f'The very weak Qwen sequential baseline is a limitation of this model/harness '
        f'comparison: {sequential["statuses"].get("turn_limit",0)}/84 episodes reach the turn limit, '
        f'with {sequential["mean_llm_calls"]:.1f} model calls on average. Across all three conditions, '
        f'{malformed} malformed tool calls were recorded; sequential records '
        f'{sequential["trace_totals"]["ignored_calls"]} ignored calls. One saved N=4 price-lookup '
        'example repeatedly submits the same search text without reaching final submission. '
        'These checks do not rule out every API/scaffold interaction or establish causes for all '
        'failures. The large parallel gain is conditional on this weak sequential implementation '
        'and model/API stack, not a general model-capability ranking. '
        'See [diagnostics and the illustrative native calls](followup_v4/qwen_diagnostics.json).','',
        'Qwen uses Sail Flex background Responses with full native tool-call history; DeepSeek and '
        'GLM use Balanced Chat Completions. Within-model success contrasts pair the same instances. '
        'Cross-model differences also reflect API protocol/tier, run time, browser placement and '
        'forum history, so they are descriptive. Qwen wall times do not support cross-model speed '
        'claims. A valid Qwen smoke turn-limit failure is retained and is not part of the 252 main '
        'episodes. Model-independent benefit remains unestablished: GLM does not establish the '
        'DeepSeek success gain, and ledger results depend on model and baseline.','',
        'The contribution is a reproducible controlled web-agent harness, a fan-out/dependency task '
        'suite on two fixed working websites, and empirical evidence delimiting when concurrency '
        'and a ledger help. Claims remain limited to these model/API stacks, N=4/8 follow-up '
        'instances and fixed sites. Broader websites and tasks, a full second-model grid, a frontier '
        'model, and human failure adjudication remain open.','',
        'The task-spec audit also motivates a **post-hoc** sensitivity analysis of the existing v3 '
        'main grid excluding both ambiguous tasks. These do not revise the original tables. '
        'The 27-instance analysis is pre-outcome for v4, post-hoc for v3. '
        'See [matched model and sensitivity tables](followup_v4/matched_models.md) and '
        '[the frozen protocol](../docs/followup_v4.md).','']
    posthoc=model_data['posthoc_v3_main_excluding_two_ambiguous_tasks']
    main_lines += [f'Post-hoc v3 sensitivity, {posthoc["instances"]} task instances:','']
    main_lines += [f'- {contrast}: {pp(d)} pp.' for contrast,d in posthoc['contrasts'].items()]
    main_lines += ['']
    cum=costs['cumulative_supplemental_estimates_usd'];caps=costs['cumulative_ceilings_usd']
    cost_text=(f'This v4 round adds recorded-token Sail **${costs["new_sail_recorded_token_cost_usd"]:.4f}** '
        f'and estimated AWS **${costs["new_aws_usd"]["subtotal"]:.4f}**. Cumulative supplemental '
        f'estimates including v3 are Sail **${cum["sail"]:.4f} / ${caps["sail"]}** and '
        f'AWS **${cum["aws"]:.4f} / ${caps["aws"]}**. The original approximately $205 project '
        'allocation is separate. These are not invoice totals. Complete-grid/source checks and '
        'a hash-verified local backup preceded deletion of this round\'s temporary EC2, root '
        'disk, security group and SSH key pair. Sail/AWS keys stayed local.')
    main_lines += ['### 5.18 Follow-up costs and completion','',cost_text+' '
                   '[Cost and cleanup record](followup_v4/costs.md).','']
    recovery=base/'recovery.json'
    if recovery.exists():
        rec=json.loads(recovery.read_text())
        main_lines += [f'An execution interruption stopped the local controller/tunnel after the first '
            f'{sum(rec["original_status_counts"].get(s,0) for s in ("submitted","turn_limit"))} apparent completed outcomes. '
            f'A uniform tool-error screen identified {len(rec["infrastructure_reclassified"])} '
            f'connection/process-contaminated outcome(s); originals were hash-verified and archived, '
            f'and {rec["valid_outcomes_retained"]} valid outcomes were retained without rerunning. '
            'Resume used an independent detached supervisor with a heartbeat. Scientific sources, '
            'tasks, prompts, checkers, phase caps and the three-attempt maximum were unchanged. '
            'All infrastructure-attempt token charges and AWS idle time remain included in costs. '
            'The browser version is pinned locally; the change from installed Chrome to Chrome '
            'for Testing is disclosed with a same-distribution paired sensitivity. '
            'See [the recovery audit](followup_v4/recovery.json).','']
    block(Path('reports/results.md'),'\n'.join(main_lines),'---\n\n## 6. Progress against the proposal')
    readme=['## Mechanism controls and Qwen follow-up','',
        'The next study adds a **336-episode 2 × 2 control** of model-visible page-observation '
        'retention and serial/concurrent cross-tab actions, plus **252 Qwen episodes** on the '
        'same 28 N=4/8 instances. These results remain separate from the earlier grids.','',
        '| Matched model / study | Sequential | Parallel | Parallel + ledger |','|---|---:|---:|---:|',
        *model_lines,'']
    for contrast,d in effects['qwen']['all28']['contrasts'].items():
        readme += [f'- Qwen `{contrast}`: **{pp(d)} pp**, 95% task-instance bootstrap CI.']
    readme += ['',
        'Mechanism estimates, actual-overlap/snapshot checks and the prespecified 27-instance '
        'task-spec sensitivity analysis are in [the total report, sections 5.16–5.17]'
        '(reports/results.md#516-mechanism-observation-retention--cross-tab-execution). '
        'Retention changes visible old page snapshots; physical browser state remains. '
        'Tab controls always execute serially. Qwen uses Flex Responses, so cross-model '
        'wall-time comparisons are not controlled speed evidence. Generalization remains '
        'conditional on model/API stack, task subset and these two fixed sites. Browser '
        'distribution changed on recovery while the version stayed fixed; '
        '[same-distribution paired timing checks](reports/followup_v4/runtime_sensitivity.md) '
        'are reported separately as a post-hoc sensitivity.','',
        'The same 100 failure cases now also have a separate authorized [Sail GLM AI review]'
        '(reports/failure_ai_review_sail/summary.md), alongside the [local Codex review]'
        '(reports/failure_ai_review/summary.md). These are AI judgments; the human sheet remains blank.','',
        cost_text+' [Cost record](reports/followup_v4/costs.md).','']
    block(Path('README.md'),'\n'.join(readme),'## Findings')
    p=Path('README.md');p.write_text(p.read_text().replace('# 74 offline tests, no sites or API key needed',
                                                         '# offline tests, no sites or API key needed'))
    qledger=effects['qwen']['all28']['contrasts']['multitab_parallel_ledger minus multitab_parallel']
    p=Path('README.md');text=p.read_text()
    text=text.replace('The new strong `multitab_parallel` baseline gains no detectable benefit from the ledger or its components. This does not establish that ledger mechanisms generally prevent errors.',
        'The supplemental DeepSeek strong `multitab_parallel` baseline gains no detectable benefit from the ledger or its components. '
        f'The matched Qwen subset does improve with the ledger ({pp(qledger)} pp), with a wide interval. '
        'Ledger benefits therefore remain conditional on model, baseline and task subset.')
    p.write_text(text)
    p=Path('reports/results.md');text=p.read_text()
    text=text.replace('original full grid on DeepSeek; Kimi/GLM pilots and new 28-instance GLM control validation (section 5.13); no full second-model grid or frontier-model run; no Fireworks run',
                      'original full grid on DeepSeek; Kimi/GLM pilots and matched 28-instance GLM/Qwen validation (sections 5.13, 5.17); no full second-model grid or frontier-model run; no Fireworks run')
    text=text.replace('original controlled run plus six-instance batching-control timing (section 5.8); concurrent main/GLM times stay confounded',
                      'original controlled run, six-instance batching-control timing (section 5.8), and single-episode 2×2 mechanism timing (section 5.16); concurrent main/GLM/Qwen times stay confounded')
    text=text.replace('the 100 hand labels are not done yet',
                      'the 100 hand labels are not done yet; separate local Codex and Sail GLM AI reviews are complete (sections 5.14–5.15)')
    text=text.replace('no established extra benefit on the strong parallel baseline (section 5.13)',
                      'no established extra benefit on the DeepSeek strong parallel baseline (section 5.13); positive Qwen matched-subset evidence with a wide interval (section 5.17)')
    text=text.replace('A full second-model main grid remains future work; the 28-instance GLM validation in section 5.13 is complete and does not establish the same success benefit.',
                      'A full second-model main grid remains future work; matched 28-instance GLM and Qwen validations are complete (sections 5.13, 5.17). Their conclusions remain conditional on model/API stack and subset.')
    if '8. ✅ The 336-episode' not in text:
        text += '\n8. ✅ The 336-episode 2×2 mechanism experiment, 252 Qwen episodes, and two separate AI reviews of the same 100 failures are complete (sections 5.14–5.17). These do not replace human adjudication or establish generalization to new sites.\n'
    p.write_text(text)
    p=Path('docs/next_steps.md');text=p.read_text()
    if '336-episode 2×2 mechanism study' not in text:
        text=text.replace('## Open',
            '- Separate local Codex and Sail GLM AI reviews of the same 100 failure cases, with exact evidence citations; the human sheet remains unchanged.\n'
            '- A 336-episode 2×2 mechanism study of observation retention and serial/concurrent cross-tab actions, with actual-overlap checks and a prespecified task-spec sensitivity analysis.\n'
            '- A matched 252-episode Qwen validation on 28 instances, with model/API-stack limitations and separate all-28/27-instance analyses.\n\n## Open')
    text=text.replace('Extend second-model coverage beyond the completed 28-instance GLM control subset if broader claims are needed; no full second-model grid or frontier-model run is complete.',
                      'Extend model coverage beyond the completed 28-instance GLM and Qwen subsets if broader claims are needed; no full second-model grid or frontier-model run is complete.')
    text=text.replace('For causal mechanism claims, design a control with comparable actual batching behavior to separate retained tab state from concurrent execution. Single-tab batching was rarely used in the current control.',
                      'Extend the completed 2×2 mechanism study beyond its 28-instance subset, and control context length/representation and actual batching if more specific memory or hardware claims are needed. The present factors manipulate visible snapshots and execution settings while physical browser state remains.')
    p.write_text(text)
    print('Integrated complete v4 results into total report and README; original tables preserved.')


if __name__=='__main__':main()
