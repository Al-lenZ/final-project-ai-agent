#!/usr/bin/env bash
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_cpu_qos
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=01:00:00
#SBATCH --job-name=multitab-model-prepare
set -euo pipefail
source /data/user_data/yutengz/multitab-distill-rl-20261111/training/babel/env.sh
INCOMING=/home/yutengz/multitab-bootstrap-20261111
.runtime/environments/train/bin/python - "$INCOMING" <<'PY'
import hashlib,json,pathlib,sys
incoming=pathlib.Path(sys.argv[1]);manifest=json.loads((incoming/'lora-update.json').read_text())
dest=pathlib.Path('training/lora_smoke.py');new=(incoming/'lora_smoke.py').read_bytes()
assert hashlib.sha256(new).hexdigest()==manifest['new_sha256']
assert hashlib.sha256(dest.read_bytes()).hexdigest() in (manifest['old_sha256'],manifest['new_sha256'])
dest.write_bytes(new)
PY
cp "$INCOMING/model_prepare.sbatch" training/babel/model_prepare.sbatch
.runtime/environments/train/bin/python -m training.babel.prepare_model
.runtime/environments/train/bin/python - <<'PY'
import json,pathlib
from transformers import AutoTokenizer
from training.sft_data import tokenize_row
tokenizer=AutoTokenizer.from_pretrained('.runtime/models/Qwen3-4B-Instruct-2507',local_files_only=True)
tools=[{'type':'function','function':{'name':'submit_answer','description':'Submit the answer.',
        'parameters':{'type':'object','properties':{'answer':{'type':'string'}},'required':['answer']}}}]
row={'prompt':[{'role':'system','content':'Use tools to answer the task.'},{'role':'user','content':'Report ready.'}],
     'completion':[{'role':'assistant','content':'','tool_calls':[{'id':'probe','type':'function',
       'function':{'name':'submit_answer','arguments':{'answer':'ready'}}}]}],'tools':tools}
sample=tokenize_row(row,tokenizer)
target=tokenizer.decode([t for t in sample['labels'] if t!=-100])
assert 'submit_answer' in target and 'ready' in target
pathlib.Path('results/training_v1/tokenizer-smoke.json').write_text(json.dumps({
    'stage':'passed','scope':'Synthetic tool-call template and loss-mask mechanics only',
    'tokens':len(sample['input_ids']),'supervised_tokens':sum(t!=-100 for t in sample['labels']),
    'teacher_data_validated':False,'gpu_training_started':False},indent=2))
print('PINNED_MODEL_AND_TOOL_TEMPLATE_READY_NO_GPU_USED',flush=True)
PY
