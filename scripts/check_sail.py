"""Check credentials, model availability and a real tool call without printing secrets."""
import asyncio
import json
from pathlib import Path

from dotenv import load_dotenv

from sameweights.llm import BudgetLedger, make_llm
from sameweights.providers import MODELS, PROVIDERS


async def main():
    load_dotenv('.env')
    provider = PROVIDERS['sail']
    if not provider.api_key:
        raise SystemExit('SAIL_API_KEY missing')
    llm = make_llm(provider, BudgetLedger(Path('results/supplement_probe/ledger.jsonl'), {'sail': 0.05}), 1)
    try:
        models = await llm.client.models.list()
        available = {m.id for m in models.data}
        availability = {name: routes['sail'].model_id in available for name, routes in MODELS.items()}
        print('Configured models available:', json.dumps(availability))
        result = await llm.chat(
            'deepseek-flash',
            [{'role': 'user', 'content': 'Call report with status READY. Do not browse or explain.'}],
            tools=[{'type': 'function', 'function': {
                'name': 'report', 'description': 'Report connectivity status.',
                'parameters': {'type': 'object', 'properties': {'status': {'type': 'string'}},
                               'required': ['status']},
            }}], max_tokens=2048, tag='supplement-connectivity',
        )
        summary = {'model_availability': availability, 'served_model': result.served_model,
                   'tool_calls': [c.get('function', {}).get('name') for c in result.tool_calls],
                   'usage_reported': result.usage_reported, 'cost_usd': result.cost,
                   'finish_reason': result.finish_reason}
        Path('results/supplement_probe/check.json').write_text(json.dumps(summary, indent=2) + '\n')
        print(json.dumps(summary, indent=2))
        if not result.tool_calls or not result.usage_reported:
            raise SystemExit('Probe did not confirm both tool calling and usage; do not start experiments.')
    except Exception as exc:
        print(llm._clean(exc))
        raise SystemExit(1) from None
    finally:
        await llm.client.close()


if __name__ == '__main__':
    asyncio.run(main())
