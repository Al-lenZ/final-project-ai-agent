"""Export decision records to Fireworks chat JSONL, preserving completion-only loss."""
import argparse
import hashlib
import json
from pathlib import Path
from training.trajectories import guard_secrets, validate_tools, write_new


def convert(row):
    messages=[]
    for old in row['prompt']:
        m=dict(old)
        if m['role']=='assistant':m['weight']=0
        messages.append(m)
    assert len(row['completion'])==1 and row['completion'][0]['role']=='assistant'
    validate_tools(row['prompt'],row['completion'][0],row['tools'])
    messages.append({**row['completion'][0],'weight':1})
    result={'messages':messages,'tools':row['tools']}
    guard_secrets(result)
    return result


def export(source, dest):
    source=Path(source);dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    count=0;prompt_chars=0;target_chars=0;seen=set()
    with (dest/'train.jsonl').open('x') as out,(dest/'provenance.jsonl').open('x') as meta:
        for line in source.open():
            row=json.loads(line);new=convert(row)
            # Exact duplicate decisions do not increase the training budget.
            key=hashlib.sha256(json.dumps(new,sort_keys=True).encode()).hexdigest()
            if key in seen:continue
            seen.add(key);out.write(json.dumps(new,ensure_ascii=False)+'\n')
            meta.write(json.dumps({k:row[k] for k in ('task_id','group_id','episode_id','turn','source_request_sha256')})+'\n')
            count+=1;prompt_chars+=len(json.dumps(new['messages'][:-1]));target_chars+=len(json.dumps(new['messages'][-1]))
    summary={'examples':count,'prompt_characters':prompt_chars,'target_characters':target_chars,'sha256':hashlib.sha256((dest/'train.jsonl').read_bytes()).hexdigest(),'bytes':(dest/'train.jsonl').stat().st_size,'loss':'Only the final assistant decision is trainable; previous assistant weights=0.','tokenization_and_context_audit':'Required with the actual Gemma renderer before paid training. Character counts are not token counts.','source_sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
    write_new(dest/'manifest.json',summary);return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('dest');a=p.parse_args();print(json.dumps(export(a.source,a.dest)))
