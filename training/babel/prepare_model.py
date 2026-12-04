"""CPU-allocation download with an exact revision and recorded file hashes."""
import hashlib
import json
import os
from pathlib import Path


def main():
    assert os.environ.get('SLURM_JOB_ID'), 'Run through a CPU Slurm allocation'
    from huggingface_hub import HfApi, snapshot_download
    root = Path(__file__).resolve().parents[2]
    dest = root / '.runtime/models/Qwen3-4B-Instruct-2507'
    manifest = root / '.runtime/models/qwen4b-manifest.json'
    model = 'Qwen/Qwen3-4B-Instruct-2507'
    revision = json.loads(manifest.read_text())['revision'] if manifest.exists() else HfApi().model_info(model).sha
    manifest.parent.mkdir(parents=True, exist_ok=True)
    if not manifest.exists():
        manifest.write_text(json.dumps({'model': model, 'revision': revision, 'stage': 'downloading'}, indent=2))
    snapshot_download(model, revision=revision, local_dir=dest, max_workers=2,
                      allow_patterns=['*.json', '*.jinja', '*.safetensors', '*.txt', '*.model'])
    index = json.loads((dest / 'model.safetensors.index.json').read_text())
    shards = sorted(set(index['weight_map'].values()))
    hashes = {}
    for name in shards:
        with (dest / name).open('rb') as stream:
            hashes[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(dest, local_files_only=True)
    assert tokenizer.chat_template
    manifest.write_text(json.dumps({'model': model, 'revision': revision, 'stage': 'download_verified',
                                    'shards_sha256': hashes, 'tokenizer_class': type(tokenizer).__name__}, indent=2))
    print('MODEL_DOWNLOAD_AND_TOKENIZER_VERIFIED', flush=True)


if __name__ == '__main__':
    main()
