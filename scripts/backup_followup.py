"""Strictly audit and verify a local archive before allowing EC2 cleanup."""
import hashlib
import json
from pathlib import Path
import tarfile

from multitab.followup import BASE, DEST, PHASES, audit


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    coverage={p:len(audit(p,True)) for p in PHASES}
    # Keep the two reviews separate and validate both against the original sources.
    from review_failures import export as local_export, prepare as source_rows
    from review_failures_sail import export as sail_export
    local_export();sail_export()
    ids={r['sample_id'] for r in source_rows()}
    review_coverage={}
    review_roots=[Path('reports/failure_ai_review'),Path('reports/failure_ai_review_sail')]
    for root in review_roots:
        saved={p.stem for p in (root/'cases').glob('*.json')}
        assert saved==ids,f'Incomplete or unexpected review cases: {root}'
        review_coverage[str(root)]=len(saved)
    roots=[BASE,Path('results/failure_ai_review_sail'),*review_roots]
    files=sorted({p for root in roots for p in root.rglob('*') if p.is_file()})
    hashes={str(p):sha(p) for p in files}
    receipt={'coverage':coverage,'files_sha256':hashes,'full_grid_verified':True,
             'valid_model_failures_retained':True,'raw_data_committed':False,
             'ai_review_coverage':review_coverage,'human_validation_complete':False}
    DEST.mkdir(exist_ok=True,parents=True)
    (DEST/'audit.json').write_text(json.dumps(receipt,indent=2)+'\n')
    runtime=Path('.runtime/followup')
    out=runtime/'results-backup.tgz'
    bundle=files+[p for p in sorted(DEST.rglob('*')) if p.is_file()]
    bundle += [p for p in [runtime/'source.tgz',runtime/'source-manifest.json'] if p.exists()]
    bundle=sorted(set(bundle))
    bundle_hashes={str(p):sha(p) for p in bundle}
    with tarfile.open(out,'w:gz') as a:
        for p in bundle:a.add(p,arcname=str(p),recursive=False)
    verified=0
    with tarfile.open(out) as a:
        for name,want in bundle_hashes.items():
            assert hashlib.sha256(a.extractfile(name).read()).hexdigest()==want,name
            verified+=1
    proof={'full_grid_verified':True,'archive_sha256':sha(out),'files_verified':verified,
           'raw_and_review_files_verified':len(hashes),
           'coverage':coverage,'ai_review_coverage':review_coverage,'archive':str(out)}
    (runtime/'backup-verification.json').write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps({k:v for k,v in proof.items() if k!='archive_sha256'},indent=2))


if __name__=='__main__':main()
