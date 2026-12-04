"""Separate, evidence-linked AI review of the fixed 100-case failure sample.

Never writes the human annotation sheet or uses previous labels in review prompts.
Raw provider replies/usage stay in ignored results/; only validated review artifacts
are exported to reports/failure_ai_review/.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re

from multitab.failures import LABELS, CONDITIONS, TAB_LABELS, cohen_kappa
from multitab.supplement import write_once

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('reports/failure_labels')
DEST = Path('reports/failure_ai_review')
RAW = Path('results/failure_ai_review')
PROMPT = """You are a second AI reviewer, not a human annotator. Classify the earliest
observable failure explaining this failed web-agent episode, using the codebook.
You have not been shown previous AI or automatic labels. Do not infer a cause solely
from the agent condition or turn-limit status. Navigation loops can explain a turn limit.
Distinguish cross-item confusion from ordinary misreading; wrong-tab actions need direct
evidence. The provided compact transcript may omit page content and truncate messages:
mark uncertainty and limitations instead of inventing missing evidence.
Return one JSON object with fields:
primary (one codebook label), secondary (list of other codebook labels),
confidence (high/medium/low; subjective, not calibrated), needs_human_review (boolean),
explanation (brief causal explanation), limitations (list of evidence limitations),
evidence (1-3 objects, each with line_start, line_end, quote).
Line numbers refer to the numbered source below. Each quote must copy a short exact
substring from those lines, without the L-number prefix or ellipses you introduce.
At least one citation must support the cause from the trajectory, not just the outcome.
Use other and flag human review when the cause cannot be established. Do not claim certainty
from the agent's own speculation. Return JSON only.
"""


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_review(text: str, source: str) -> dict:
    match = re.search(r'\{.*\}', text or '', re.S)
    obj = json.loads(match.group() if match else '{}')
    if obj.get('primary') not in LABELS:
        raise ValueError('primary must be a codebook label')
    secondary = obj.get('secondary')
    if not isinstance(secondary, list) or any(x not in LABELS or x == obj['primary'] for x in secondary):
        raise ValueError('invalid secondary labels')
    if obj.get('confidence') not in ('high', 'medium', 'low') or not isinstance(obj.get('needs_human_review'), bool):
        raise ValueError('confidence and needs_human_review required')
    if not isinstance(obj.get('explanation'), str) or not obj['explanation'].strip():
        raise ValueError('explanation required')
    if not isinstance(obj.get('limitations'), list) or not all(isinstance(x, str) for x in obj['limitations']):
        raise ValueError('limitations must be a list of strings')
    citations = obj.get('evidence')
    if not isinstance(citations, list) or not 1 <= len(citations) <= 3:
        raise ValueError('one to three evidence citations required')
    lines = source.splitlines()
    trajectory = next(i for i, line in enumerate(lines, 1) if line == '## Trajectory')
    for c in citations:
        a, b, q = c.get('line_start'), c.get('line_end'), c.get('quote')
        if type(a) is not int or type(b) is not int or not 1 <= a <= b <= len(lines):
            raise ValueError('citation line range invalid')
        if not isinstance(q, str) or not 5 <= len(q) <= 700 or q not in '\n'.join(lines[a-1:b]):
            raise ValueError('quote must be an exact substring of the cited source lines')
    if not any(c['line_start'] > trajectory for c in citations):
        raise ValueError('cite causal evidence from the trajectory')
    return {key: obj[key] for key in ('primary', 'secondary', 'confidence', 'needs_human_review',
                                     'explanation', 'limitations', 'evidence')}


def prepare() -> list[dict]:
    rows = list(csv.DictReader((SOURCE / 'sheet.csv').open()))
    assert len(rows) == len({r['sample_id'] for r in rows}) == 100
    if (DEST / 'manifest.json').exists():
        existing = json.loads((DEST / 'manifest.json').read_text())
        assert digest(SOURCE / 'sheet.csv') == existing['human_sheet_sha256']
        assert digest(Path('docs/failure_codebook.md')) == existing['codebook_sha256']
        assert all(digest(SOURCE / r['trajectory']) == existing['source_sha256'][r['sample_id']] for r in rows)
        return rows
    manifest = {
        'review_type': 'AI review, not human validation', 'model': 'codex-local',
        'model_id': 'Current Codex assistant (exact model snapshot not exposed)',
        'budget_usd': 0,
        'human_sheet_sha256': digest(SOURCE / 'sheet.csv'),
        'codebook_sha256': digest(Path('docs/failure_codebook.md')),
        'review_guidance_sha256': hashlib.sha256(PROMPT.encode()).hexdigest(),
        'previous_labels_hidden_from_reviewer': True,
        'source_sha256': {r['sample_id']: digest(SOURCE / r['trajectory']) for r in rows},
        'source_limitation': 'Structured views select excerpts from compact transcripts which omit page observations and truncate messages; targeted source inspection is noted per case.',
        'independence_unit': 'fixed original stratified failure sample; not all episodes',
    }
    write_once(DEST / 'manifest.json', json.dumps(manifest, indent=2) + '\n')
    return rows


def export() -> None:
    sheet = prepare()
    manifest = json.loads((DEST / 'manifest.json').read_text())
    assert digest(SOURCE / 'sheet.csv') == manifest['human_sheet_sha256'], 'Human sheet changed'
    reviews = []
    for row in sheet:
        path = DEST / 'cases' / (row['sample_id'] + '.json')
        if not path.exists():
            continue
        r = json.loads(path.read_text())
        assert r['source_sha256'] == digest(SOURCE / row['trajectory'])
        validate_review(json.dumps(r), (SOURCE / row['trajectory']).read_text())
        reviews.append(r)
    (DEST / 'reviews.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in reviews))
    with (DEST / 'reviews.csv').open('w', newline='') as f:
        fields = ['sample_id', 'condition', 'template', 'n', 'episode', 'trajectory', 'primary',
                  'secondary', 'confidence', 'needs_human_review', 'possible_task_spec_issue',
                  'task_spec_issue', 'explanation', 'evidence']
        w = csv.DictWriter(f, fields, lineterminator='\n'); w.writeheader()
        for r in reviews:
            w.writerow({k: json.dumps(r[k]) if isinstance(r.get(k), list) else r.get(k, '') for k in fields})
    spend = sum(json.loads(x)['cost'] for x in (RAW / 'ledger.jsonl').read_text().splitlines()) if (RAW / 'ledger.jsonl').exists() else 0
    lines = ['# Separate AI review of the original 100 failures', '',
             f'Saved AI reviews with validated citations: {len(reviews)}/100. Reviewer: {manifest["model_id"]}; recorded Sail review cost estimate ${spend:.6f}.', '',
             'This is a second AI review, not human validation. Neither human annotation column was filled or modified. '
             'Prior per-case DeepSeek/automatic labels were not used to assign the review labels. '
             + manifest['source_limitation'] + ' Quotes and line ranges are machine-validated, not proof that the causal label is correct.', '',
             'Confidence is subjective and uncalibrated. The sample is stratified by agent condition among failures; label shares are not overall episode failure rates. '
             'Evidence citation checks cannot substitute for two independent human annotators.', '',
             '| Primary label | ' + ' | '.join(CONDITIONS) + ' |', '|---|' + '---:|'*len(CONDITIONS)]
    for label in LABELS:
        counts = [sum(r['condition'] == c and r['primary'] == label for r in reviews) for c in CONDITIONS]
        if any(counts): lines.append('| ' + label + ' | ' + ' | '.join(map(str, counts)) + ' |')
    lines += ['', f'Subjective confidence: {dict(Counter(r["confidence"] for r in reviews))}.',
              f'Flagged for human review: {sum(r["needs_human_review"] for r in reviews)}.', '',
              f'Possible task-spec issues flagged in {sum(r.get("possible_task_spec_issue",False) for r in reviews)} cases. '
              'The read-only [task-spec audit](task_spec_audit.json) identifies two frozen task instances: '
              'leading-digit stripping in the eight-step chain and whole-token versus substring keyword matching '
              'in the four-item cart task. Original tasks, checker answers and scores are unchanged. '
              'Only the chain appears in the follow-up 28-instance subset, so a 27-instance sensitivity analysis '
              'was declared before follow-up website outcomes. These cases need human adjudication.', '',
              '## Agreement with previous non-human labels', '',
              '| Comparison | Cases | Agreement | Cohen kappa |', '|---|---:|---:|---:|']
    for name, filename in [('Prior DeepSeek AI labels', 'llm_labels.csv'), ('Automatic heuristic labels', 'auto_labels.csv')]:
        old = {r['sample_id']: r['primary'] for r in csv.DictReader((SOURCE / filename).open())}
        pairs = [(r['primary'], old[r['sample_id']]) for r in reviews if r['sample_id'] in old]
        if pairs:
            a,b=map(list,zip(*pairs)); k=cohen_kappa(a,b)
            lines.append(f'| {name} | {len(a)} | {sum(x==y for x,y in pairs)/len(a):.1%} | {k:.3f} |')
    lines += ['', 'Agreement is between AI/heuristic sources and does not establish annotation accuracy or human agreement.', '',
              'Per-case labels and evidence: [reviews.csv](reviews.csv), [reviews.jsonl](reviews.jsonl), and [cases/](cases/). '
              'Source hashes, review guidance and human-sheet hash: [manifest.json](manifest.json).', '']
    (DEST / 'summary.md').write_text('\n'.join(lines).rstrip() + '\n')
    print(f'Exported {len(reviews)}/100 separate AI reviews; human sheet unchanged.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('command', choices=['prepare', 'export']); parser.add_argument('--limit', type=int)
    args = parser.parse_args()
    if Path.cwd().resolve() != ROOT: raise SystemExit('Run from repository root')
    if args.command == 'prepare': prepare()
    else: export()
