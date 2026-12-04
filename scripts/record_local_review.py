"""Record the current assistant's explicit case judgments, validating source citations."""
import csv
import json
from pathlib import Path
import sys

from review_failures import SOURCE, DEST, digest, prepare, validate_review


def record(judgments):
    sheet={r['sample_id']:r for r in prepare()}
    manifest=json.loads((DEST/'manifest.json').read_text())
    assert manifest['model']=='codex-local'
    (DEST/'cases').mkdir(parents=True,exist_ok=True)
    for j in judgments:
        sid=j['sample_id']; row=sheet[sid]; source=(SOURCE/row['trajectory']).read_text();lines=source.splitlines()
        out={k:row[k] for k in ('sample_id','condition','template','n','episode','trajectory')}
        out.update({k:j[k] for k in ('primary','secondary','confidence','needs_human_review','explanation')})
        out['limitations']=j.get('limitations',[
            'Compact transcript omits original page observations and truncates some model messages.',
            'Review uses structured excerpts; targeted full-source inspection is stated when performed.'])
        out['evidence']=[{'line_start':n,'line_end':n,'quote':lines[n-1].strip()[:600]} for n in j['evidence_lines']]
        out.update(model=manifest['model_id'],source_sha256=digest(SOURCE/row['trajectory']),
                   source_inspection=j.get('source_inspection','Structured task/outcome, selected turns/errors/subagent reports and repeated-call summary.'),
                   review_type='Current-assistant AI review; not human validation')
        validate_review(json.dumps(out),source)
        path=DEST/'cases'/(sid+'.json')
        if path.exists() and json.loads(path.read_text())!=out:
            raise ValueError(f'{sid} already recorded; explicitly inspect and edit rather than silently replacing')
        path.write_text(json.dumps(out,indent=2)+'\n')
        print(sid,out['primary'],out['confidence'])


if __name__=='__main__':record(json.load(sys.stdin))
