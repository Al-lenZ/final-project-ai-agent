"""Validate explicit AI judgments and build a local, self-contained evidence reader.

No model calls, site replay, automatic causal labeling, or human-sheet writes.
Run from the repository root: python3 scripts/build_failure_adjudication.py
"""
import csv
import hashlib
import html
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'reports/failure_ai_adjudication'
SOURCE = ROOT / 'reports/failure_labels'
LABELS = {
    'navigation_loop': '反复检索／核验循环',
    'wrong_destination': '误入外链或图片',
    'task_spec': '任务规则与参考存在歧义',
    'submission_missing': '逐项通过但未最终提交',
    'unresolved_value': '错误值来源无法确定',
    'wrong_subgoal': '引入不必要或错误的子目标',
    'duplicate_write': '重复写入／重复单位',
    'value_record_inconsistent': '记录与最终报告不一致',
    'ownership_misattribution': '误把已有评论当本次成果',
    'counting_error': '列举与合计矛盾',
    'shared_cart_interference': '共享购物车相互干扰',
    'write_omitted': '写入遗漏却宣称完成',
    'threshold_error': '阈值比较错误',
    'wrong_dependency': '错误提取下一步搜索词',
    'premature_submission': '提交使尚未执行的动作被忽略',
    'keyword_mismatch': '所选商品名不符合关键词',
    'answer_corruption': '最终答案与刚记录的结果不一致',
}
GRADES = {
    'supported_observation': '可支持的行为／结果描述',
    'unresolved_cause': '原因证据不足',
    'spec_confounded': '任务规则歧义',
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def main():
    rows = list(csv.DictReader((SOURCE / 'sheet.csv').open()))
    decisions = list(csv.DictReader((DEST / 'judgments.tsv').open(), delimiter='\t'))
    ids = [row['sample_id'] for row in rows]
    assert len(ids) == len(set(ids)) == 100
    assert [row['sample_id'] for row in decisions] == ids
    prior_manifest = json.loads((ROOT / 'reports/failure_ai_review/manifest.json').read_text())
    assert digest(SOURCE / 'sheet.csv') == prior_manifest['human_sheet_sha256']
    protected = [SOURCE / 'sheet.csv', ROOT / 'docs/failure_codebook.md',
                 ROOT / 'data/tasks_v3.jsonl', ROOT / 'data/search_pages.json',
                 ROOT / 'reports/results.md']
    hashes_before = {str(p.relative_to(ROOT)): digest(p) for p in protected}
    source_hashes = {}
    records = []
    prior_agreement = 0
    passed_without_submission = []
    for row, decision in zip(rows, decisions):
        sid = row['sample_id']
        path = SOURCE / row['trajectory']
        text = path.read_text()
        lines = text.splitlines()
        sha = digest(path)
        assert sha == prior_manifest['source_sha256'][sid], sid
        source_hashes[str(path.relative_to(ROOT))] = sha
        prior = []
        evidence = []
        for folder in ('failure_ai_review', 'failure_ai_review_sail'):
            old_path = ROOT / 'reports' / folder / 'cases' / (sid + '.json')
            old = json.loads(old_path.read_text())
            assert old['source_sha256'] == sha
            source_hashes[str(old_path.relative_to(ROOT))] = digest(old_path)
            prior.append({'review': folder, 'primary': old['primary']})
            for e in old['evidence']:
                a, b, quote = e['line_start'], e['line_end'], e['quote']
                assert 1 <= a <= b <= len(lines), (sid, e)
                assert quote in '\n'.join(lines[a-1:b]), (sid, e)
                evidence.append(dict(e, source_review=folder))
        prior_agreement += prior[0]['primary'] == prior[1]['primary']
        before_trajectory = text.split('## Trajectory')[0]
        outcome = before_trajectory.split('## Outcome (from the checker)')[1].strip()
        checks = [line for line in outcome.splitlines() if line.startswith('- item ')]
        all_visible_pass = bool(checks) and all('correct = true' in line for line in checks)
        missing_answer = 'Final answer: `None`' in outcome
        if all_visible_pass and missing_answer:
            passed_without_submission.append(sid)
        code = decision['finding_code']
        assert code in LABELS and decision['finding_zh'] and decision['qualification_zh']
        grade = ('spec_confounded' if code == 'task_spec' else
                 'unresolved_cause' if code == 'unresolved_value' else 'supported_observation')
        records.append({**row, **decision, 'finding_name_zh': LABELS[code],
                        'evidence_status': grade, 'prior_reviews': prior,
                        'evidence': evidence, 'source_sha256': sha,
                        'all_displayed_item_checks_pass': all_visible_pass,
                        'final_answer_missing': missing_answer, 'outcome': outcome})

    # Recompute the two previously reported specification discrepancies from frozen data.
    tasks = [json.loads(line) for line in (ROOT / 'data/tasks_v3.jsonl').read_text().splitlines()]
    chain = next(t for t in tasks if t['id'] == 'search_chain-n8-chain-s0')
    assert chain['products'][1]['name'].split()[1] == '14-Position'
    assert chain['products'][2]['term'] == 'Position'
    pages = json.loads((ROOT / 'data/search_pages.json').read_text())
    winner = min((r for r in pages['deodorant'] if 'perspirant' in r['name'].lower()),
                 key=lambda r: r['price'])
    cart = next(t for t in tasks if t['id'] == 'cheapest_search_to_cart-n4-diverse-s1')
    assert winner['price'] == 4.52 and winner['name'] != cart['products'][1]['name']
    expected_spec = {r['sample_id'] for r in rows
                     if r['episode'].split('__')[0] in (chain['id'], cart['id'])}
    assert expected_spec == {r['sample_id'] for r in records if r['finding_code'] == 'task_spec'}
    source_paths = ['src/multitab/tasks.py', 'src/multitab/agent.py', 'src/multitab/analyze.py',
                    'scripts/build_failure_adjudication.py',
                    'reports/failure_ai_adjudication/judgments.tsv']
    for name in source_paths:
        source_hashes[name] = digest(ROOT / name)
    summary = {
        'cases': len(records), 'review_type': 'AI evidence adjudication; not human validation',
        'prior_primary_agreement': prior_agreement,
        'prior_primary_disagreement': len(records) - prior_agreement,
        'evidence_status_counts': dict(Counter(r['evidence_status'] for r in records)),
        'finding_counts': dict(Counter(r['finding_code'] for r in records)),
        'all_displayed_item_checks_pass_but_no_answer': passed_without_submission,
        'causal_accuracy_measured': False,
        'new_sail_calls': 0, 'website_replays': 0,
    }
    manifest = {
        'reviewer': 'Current Codex assistant; exact model snapshot not exposed',
        'review_type': summary['review_type'], 'previous_labels_hidden': False,
        'review_method': 'Case-by-case adjudication of paired prior explanations, exact quoted evidence, '
                        'task/checker outcomes and targeted surrounding source/code. Not a blind third annotation; '
                        'not a claim that every line or missing page was inspected.',
        'finding_codes': 'Post-hoc descriptive categories, not replacements for the original primary-cause taxonomy.',
        'evidence_limitations': ['Original page observations omitted from compact transcripts; some messages truncated.',
                                 'Model statements about pages are not independent page observations.',
                                 'No historical video/screenshot replay recovered. GitHub release list returned no releases.',
                                 'Matching supplemental episode names are not original-run evidence.',
                                 'Supported observations do not prove a unique root cause; agreement does not establish accuracy.',
                                 'The 100 cases are stratified failures; counts are not overall failure rates.'],
        'protected_files_sha256': hashes_before, 'source_sha256': source_hashes,
        'task_spec_checks': {'chain_literal_word': '14-Position', 'chain_reference_term': 'Position',
                             'substring_winner': winner, 'reference_product': cart['products'][1]['name']},
    }
    # Do not re-export empty human columns or raw full provider replies.
    for r in records:
        for key in ('label_annotator_1', 'label_annotator_2', 'secondary_annotator_1',
                    'secondary_annotator_2', 'notes'):
            r.pop(key, None)
    (DEST / 'reviews.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records))
    dump(DEST / 'summary.json', summary)
    dump(DEST / 'manifest.json', manifest)
    render(records, summary)
    assert all(digest(ROOT / name) == sha for name, sha in hashes_before.items())
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def render(records, summary):
    esc = html.escape
    cards = []
    for r in records:
        sid = r['sample_id']
        trajectory = SOURCE / r['trajectory']
        lines = trajectory.read_text().splitlines()
        task = trajectory.read_text().split('## Task\n', 1)[1].split('## Outcome', 1)[0].strip()
        evidence = []
        for e in r['evidence']:
            a, b = e['line_start'], e['line_end']
            evidence.append(f'<li><b>L{a}–{b}</b> <small>{esc(e["source_review"])}</small>'
                            f'<pre>{esc(e["quote"])}</pre></li>')
        old = ' / '.join(x['primary'] for x in r['prior_reviews'])
        num_pass = r['all_displayed_item_checks_pass'] and r['final_answer_missing']
        badge = '<span class="badge">逐项均通过，但缺最终提交</span>' if num_pass else ''
        full = '\n'.join(f'L{n}: {line}' for n, line in enumerate(lines, 1))
        cards.append(f'''<article id="{sid}" data-grade="{r['evidence_status']}">
<header><a href="#{sid}">{sid}</a><span class="badge">{GRADES[r['evidence_status']]}</span>{badge}</header>
<h2>{esc(r['finding_name_zh'])}</h2><p class="meta">{esc(r['condition'])} · {esc(r['template'])} · N={r['n']}</p>
<p><b>能确认什么：</b>{esc(r['finding_zh'])}</p>
<p class="boundary"><b>结论边界：</b>{esc(r['qualification_zh'])}</p>
<details><summary>任务要求与判分结果</summary><pre>{esc(task)}</pre><pre>{esc(r['outcome'])}</pre></details>
<details><summary>查看证据引文与原始行号</summary><p>以下为既有复核引用的原文；包含代理自述，不等于网页截图。</p><ul>{''.join(evidence)}</ul></details>
<details><summary>两轮旧标签与完整文字轨迹</summary><p>旧标签：{esc(old)}。本轮为知晓旧判断的证据裁决，非独立盲评。</p>
<p><a href="../failure_labels/{esc(r['trajectory'])}">原始 Markdown</a></p><pre>{esc(full)}</pre></details>
</article>''')
    counts = ''.join(f'<li>{esc(LABELS[k])}：{v}</li>' for k, v in summary['finding_counts'].items())
    document = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>100 个失败案例 · AI 证据复核</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;color:#202b3a;font:16px/1.75 system-ui,-apple-system,sans-serif}
main{max-width:980px;margin:auto;padding:32px 22px}h1{font-size:30px;line-height:1.35}h2{font-size:20px;margin:10px 0 0}
.intro,article{background:white;border:1px solid #dfe4ea;border-radius:12px;padding:22px;margin:20px 0}
.stats{display:flex;gap:16px;flex-wrap:wrap}.stats b{font-size:26px;display:block;color:#1f5672}.stats div{flex:1;min-width:140px}
.toolbar{position:sticky;top:0;z-index:2;background:#f5f6f8;padding:12px 0;display:flex;gap:12px;flex-wrap:wrap}
input,select{font:inherit;border:1px solid #aeb9c6;border-radius:6px;padding:9px;max-width:100%}input{flex:1;min-width:200px}
article{scroll-margin-top:100px}article header{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
.badge{font-size:12px;background:#e9f1f6;padding:3px 9px;border-radius:20px}.meta,small{color:#5c6878}
.boundary{border-left:3px solid #b38b34;padding-left:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.65 ui-monospace,monospace;background:#f4f6f8;padding:12px;border-radius:5px}
details{margin-top:12px}summary{cursor:pointer;color:#285d7b}a{color:#1b5d83}li{margin-bottom:8px}[hidden]{display:none!important}
@media print{.toolbar{position:static}article{break-inside:avoid}}@media(max-width:500px){main{padding:12px}article,.intro{padding:16px}}
</style><main><h1>100 个失败案例 · AI 证据复核</h1>
<p>从难读的操作日志，整理为可以核对的中文结论。<b>这是 AI 证据裁决，不是人工标注，也不是网页录像回放。</b></p>
<section class="intro"><div class="stats"><div><b>100</b>案例已逐项整理</div><div><b>71</b>有可支持的行为／结果描述</div><div><b>19</b>受任务规则歧义影响</div><div><b>10</b>错误值来源仍不确定</div></div>
<p>71 不代表 71 个根因已被证明。旧两轮标签仅 48/100 一致；本轮不按多数票定案，也不计算“人工一致性”。</p>
<p><b>13 例</b>列出的逐项检查均通过，却没有最终提交；这包含共享购物车冲突恢复、错误额外目标等不同过程。
<b>19 例</b>来自同两个歧义任务的重复运行，不能解释为 19 个独立规则问题。所有数字均限于这 100 个分层抽样的失败案例。</p>
<p>原记录缺少页面观察，部分文字截断。工具执行后会自动提供观察，所以没有独立“读取”调用并不表示没有看网页；
checker 的 ignored_keyword 是答案数值启发式，不是直接行为证据。访问正确 URL 也不证明如何产生了答案。</p>
<p>新分析未修改原始分数、旧标签或人工表；未调用 Sail、未重跑网站。后续如补齐原始记录，可以再收窄不确定性。</p>
<details><summary>查看描述性分类计数（不是根因比例）</summary><p>为便于浏览，每例指定一个主要描述；个例可能同时有多个问题。</p><ul>COUNTS</ul></details>
<p><a href="reviews.jsonl">结构化结果</a> · <a href="manifest.json">来源与方法</a> · <a href="judgments.tsv">逐案判断表</a></p></section>
<div class="toolbar"><input id="search" aria-label="搜索案例" placeholder="搜索 F032、评论、计数、shared…"><select id="grade" aria-label="筛选证据状态"><option value="">全部状态</option><option value="supported_observation">可支持的行为／结果</option><option value="spec_confounded">任务规则歧义</option><option value="unresolved_cause">原因证据不足</option></select><span id="count" aria-live="polite">100 个案例</span></div>
CARDS
<script>
const cards=[...document.querySelectorAll('article')],search=document.querySelector('#search'),grade=document.querySelector('#grade');
const indexed=cards.map(c=>[c,c.textContent.toLowerCase()]);
function filter(){let n=0;for(const [c,t] of indexed){c.hidden=!(t.includes(search.value.toLowerCase())&&(!grade.value||c.dataset.grade===grade.value));if(!c.hidden)n++}document.querySelector('#count').textContent=n+' 个案例'}
search.addEventListener('input',filter);grade.addEventListener('change',filter);
</script></main></html>'''.replace('COUNTS', counts).replace('CARDS', '\n'.join(cards))
    # Normalize presentation-only trailing whitespace; source files and exact
    # evidence quotes in reviews.jsonl remain unchanged.
    (DEST / 'index.html').write_text('\n'.join(line.rstrip() for line in document.splitlines()) + '\n')


if __name__ == '__main__':
    main()
