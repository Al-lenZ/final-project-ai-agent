"""Run as a script in the isolated Fireworks environment, not as a local training module.

Uses the pinned official cookbook renderer. No trainer, GPU, or paid API is created.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cookbook',required=True);p.add_argument('--dataset',required=True);p.add_argument('--out',required=True)
    p.add_argument('--max-seq-len',type=int,default=16384);p.add_argument('--limit',type=int,default=0)
    a=p.parse_args();vendor=Path(a.cookbook).resolve();sys.path.insert(0,str(vendor))
    import training
    assert Path(training.__file__).resolve().is_relative_to(vendor),'Local project shadows official cookbook training package'
    from training.utils.tokenizers import load_tokenizer
    from training.renderer import get_renderer
    from training.utils.supervised import render_messages_to_datums
    revision='842da3794eaa0b77d5f08bae87a17459d91ff475'
    tokenizer=load_tokenizer('google/gemma-4-31B-it',tokenizer_revision=revision,trust_remote_code=False)
    renderer=get_renderer('gemma4',tokenizer)
    rows=0;lengths=[];targets=[];retained=0;full_tokens=0;retained_tokens=0;target_tokens=0
    for line in Path(a.dataset).open():
        if a.limit and rows>=a.limit:break
        row=json.loads(line)
        assert row['messages'][-1]['role']=='assistant' and row['messages'][-1]['weight']==1
        assert all(m.get('weight')==0 for m in row['messages'][:-1] if m['role']=='assistant')
        datums=render_messages_to_datums(row['messages'],renderer=renderer,tools=row['tools'],train_on_what='all_assistant_messages',include_loss_mask=True)
        assert len(datums)==1,'A decision row must produce exactly one supervised target'
        d=datums[0];n=len(d.token_ids);nt=sum(w>0 for w in d.token_weights)
        assert 0<nt<n and len(d.token_ids)==len(d.token_weights)
        rows+=1;lengths.append(n);targets.append(nt);full_tokens+=n
        if n<=a.max_seq_len:retained+=1;retained_tokens+=n;target_tokens+=nt
    report={'examples':rows,'renderer':'official_fireworks_gemma4','tokenizer_revision':revision,'max_seq_len':a.max_seq_len,'retained_examples':retained,'excluded_overlength':rows-retained,'all_input_tokens':full_tokens,'retained_input_tokens':retained_tokens,'retained_supervised_tokens':target_tokens,'min_length':min(lengths),'max_length':max(lengths),'mean_length':full_tokens/rows,'completion_only_mask_verified':True,'dataset_sha256':hashlib.sha256(Path(a.dataset).read_bytes()).hexdigest(),'paid_training_started':False,'gpu_resources_created':False}
    Path(a.out).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))

if __name__=='__main__':main()
