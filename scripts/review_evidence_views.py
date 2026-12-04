"""Local-only evidence views for the current assistant's case-by-case AI review.

Print selected source lines with original line numbers, task/outcome, recurring actions,
errors, and subagent reports. These are aids, not replacements for the source transcripts.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re

SOURCE=Path('reports/failure_labels')
DEST=Path('reports/failure_ai_review')


def view(row):
    lines=(SOURCE/row['trajectory']).read_text().splitlines()
    start=lines.index('## Trajectory')
    selected={i for i in range(start) if lines[i].strip()}
    turns=[i for i,s in enumerate(lines) if s.startswith('**Turn ') or s.startswith('### Sub-agent')]
    for i in turns[:2]+turns[-2:]:
        selected.update(range(i,min(i+5,len(lines))))
    errors=[]; thoughts=[]; reports=[]
    for i,s in enumerate(lines):
        if 'Error:' in s or 'Refused:' in s: errors.append(i)
        if s.startswith(('### Sub-agent','Report:')):reports.append(i)
        if s.startswith(('- thinking:','- says:')) and re.search(r'forget|supersed|lost|wrong|guess|confus|already|missing|revisit|loop|hallucinat|not found|could not|unable|cannot',s,re.I):
            thoughts.append(i)
    for i in errors[:3]+errors[-2:]:selected.update(range(max(start,i-1),min(i+2,len(lines))))
    for i in reports:selected.update(range(i,min(i+2,len(lines))))
    selected.update(thoughts[:2]+thoughts[-3:])
    calls=[(i+1,s) for i,s in enumerate(lines) if s.startswith('- call')]
    semantic=Counter(re.sub(r'"ref":"[^"]+"','"ref":"..."',s) for _,s in calls)
    def short(s,n=340):return s if len(s)<=n else s[:n-80]+' ...[view excerpt]... '+s[-60:]
    return {'sample_id':row['sample_id'],'episode':row['episode'],'source_lines':len(lines),
            'selected_lines':[[i+1,short(lines[i])] for i in sorted(selected) if lines[i].strip()],
            'repeated_calls':[[short(s,220),n] for s,n in semantic.most_common(5)],'call_count':len(calls),'error_count':len(errors)}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('start',type=int);p.add_argument('end',type=int);a=p.parse_args()
    sheet=list(csv.DictReader((SOURCE/'sheet.csv').open()))
    for r in sheet[a.start-1:a.end]:
        v=view(r);print('\nCASE',v['sample_id'],v['episode'],'lines',v['source_lines'],'calls',v['call_count'],'errors',v['error_count'])
        for n,s in v['selected_lines']:print(f'L{n}: {s}')
        print('REPEATS',json.dumps(v['repeated_calls'],ensure_ascii=False))
