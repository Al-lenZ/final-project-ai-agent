"""Create a reproducible allowlisted deployment bundle, including test dependencies."""
import hashlib
import json
from pathlib import Path
import tarfile

from training.trajectories import guard_secrets

ROOT = Path(__file__).resolve().parents[2]


def package(root=ROOT):
    root = Path(root)
    from dotenv import load_dotenv
    load_dotenv(root / '.env')
    files = []
    for pattern in ('src/**/*.py', 'training/**/*.py', 'training/**/*.sh', 'training/**/*.sbatch',
                    'training/**/*.txt', 'training/**/*.md', 'data/*.jsonl'):
        files.extend(root.glob(pattern))
    files.extend([root / 'data/shopping_pool.json', root / 'tests/test_multitab.py'])
    files = sorted(set(files))
    assert (root / 'tests/test_multitab.py').is_file(), 'Recorder integration test dependency missing'
    for path in files:
        guard_secrets(path.read_text())
    dest = root / '.runtime/training'
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / 'source.tgz'
    with tarfile.open(archive, 'w:gz') as bundle:
        for path in files:
            bundle.add(path, arcname=str(path.relative_to(root)), recursive=False)
    manifest = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    (dest / 'source-files.json').write_text(json.dumps(manifest, indent=2))
    (dest / 'source.tgz.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '  source.tgz\n')
    print(json.dumps({'bundle_files': len(files), 'bytes': archive.stat().st_size, 'secret_scan': 'passed'}))


if __name__ == '__main__':
    package()
