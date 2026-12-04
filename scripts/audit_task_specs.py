"""Read-only audit: compare frozen task answers with literal instruction rules.

Does not modify tasks or scores. Run before any follow-up website outcomes.
"""
import hashlib
import json
from pathlib import Path
import re


def audit():
    tasks = [json.loads(x) for x in Path('data/tasks_v3.jsonl').read_text().splitlines()]
    pages = json.loads(Path('data/search_pages.json').read_text())
    issues = []
    for t in tasks:
        for i, p in enumerate(t['products']):
            if t['template'] == 'search_chain' and i:
                prior = t['products'][i-1]['name'].split()[1]
                literal = re.sub(r'^\W+|\W+$', '', prior)
                if literal != p['term']:
                    issues.append(dict(task_id=t['id'], item=i+1, issue='chain_digit_stripping',
                                       literal_term=literal, reference_term=p['term']))
            if t['template'] in ('cheapest_in_search', 'cheapest_search_to_cart'):
                matches = [r for r in pages[p['query']] if p['keyword'].lower() in r['name'].lower()]
                winner = min(matches, key=lambda r:r['price'])
                if winner['name'] != p['name']:
                    issues.append(dict(task_id=t['id'], item=i+1, issue='keyword_token_vs_substring',
                                       keyword=p['keyword'], query=p['query'], literal_winner=winner,
                                       reference_winner=p['name']))
    subset = {json.loads(x)['id'] for x in Path('data/followup_v4_tasks.jsonl').read_text().splitlines()}
    out = dict(method='Offline literal-rule audit; possible instruction/reference inconsistencies, not a corrected scoring oracle.',
               source_sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in map(Path,
                   ['data/tasks_v3.jsonl','data/search_pages.json','src/multitab/tasks.py'])},
               issues=issues, followup_affected_ids=sorted({r['task_id'] for r in issues}&subset))
    dest=Path('reports/failure_ai_review/task_spec_audit.json')
    dest.write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({'issues':len(issues),'task_ids':sorted({r['task_id'] for r in issues}),
                      'followup_affected_ids':out['followup_affected_ids']},indent=2))
    return out


if __name__ == '__main__':audit()
