"""Synthetic two-turn native-tool compatibility probe; no project trajectories sent."""
import asyncio
import json
from pathlib import Path

from dotenv import load_dotenv
from sameweights.llm import BudgetLedger, make_llm
from sameweights.providers import PROVIDERS


async def main():
    load_dotenv('.env')
    out=Path('results/followup_v4/probe');out.mkdir(parents=True,exist_ok=True)
    if (out/'check.json').exists():
        print((out/'check.json').read_text());return
    llm=make_llm(PROVIDERS['sail'],BudgetLedger(out/'ledger.jsonl',{'sail':1}),concurrency=1)
    tools=[{'type':'function','function':{'name':'report','description':'Report a synthetic test status.',
          'parameters':{'type':'object','properties':{'status':{'type':'string'}},'required':['status']}}}]
    messages=[{'role':'user','content':'Synthetic API compatibility test. Call report with status READY.'}]
    try:
        r=await llm.chat('qwen',messages,tools=tools,max_tokens=4096,tag='probe:r0:first',extra={'tool_choice':'required'})
        assert r.usage_reported and r.tool_calls, 'Missing usage/native tool call'
        c=r.tool_calls[0];assert c['function']['name']=='report'
        assert json.loads(c['function']['arguments'])['status']=='READY'
        messages.append({'role':'assistant','content':r.content,'reasoning_content':r.reasoning,'tool_calls':r.tool_calls})
        messages.append({'role':'tool','tool_call_id':c['id'],'content':'READY was recorded. Respond with exactly OK.'})
        r2=await llm.chat('qwen',messages,max_tokens=4096,tag='probe:r0:second')
        assert r2.usage_reported and 'OK' in r2.content, 'Tool-result roundtrip failed'
        result={'native_tool_call':True,'tool_result_roundtrip':True,'usage_reported':True,
                'served_model':r.served_model,'second_served_model':r2.served_model,
                'completion_window':'flex','api':'background Responses','ledger_usd':llm.ledger.spent['sail']}
        (out/'check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
    finally:await llm.client.close()


if __name__=='__main__':asyncio.run(main())
