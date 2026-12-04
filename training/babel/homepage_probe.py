"""Read-only navigation diagnostics; never calls a teacher."""
import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright

async def main():
    from multitab.browser import TabManager
    root = Path(__file__).resolve().parents[2]
    report = {'cases': []}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        for url in ['http://localhost:7770/', 'http://localhost:7770/catalogsearch/result/?q=coffee']:
            context = await browser.new_context()
            pending = {}
            failures = []
            responses = []
            context.on('request', lambda r: pending.__setitem__(id(r), {'url': r.url, 'type': r.resource_type}))
            context.on('requestfinished', lambda r: pending.pop(id(r), None))
            context.on('requestfailed', lambda r: (pending.pop(id(r), None), failures.append({'url': r.url, 'error': r.failure})))
            context.on('response', lambda r: responses.append({'url': r.url, 'status': r.status}) if r.request.resource_type == 'document' else None)
            tabs = TabManager(context, {'localhost:7770'}, max_obs_chars=30000)
            result = {'url': url}
            try:
                tab = await tabs.open_tab(url)
                result['observation'] = (await tabs.observe(tab))[:1500]
                result['ok'] = True
            except Exception as exc:
                result.update(ok=False, error=str(exc))
                if context.pages:
                    page = context.pages[-1]
                    result['ready_state'] = await page.evaluate('document.readyState')
                    result['html_head'] = (await page.content())[:2000]
            result.update(pending=list(pending.values()), failures=failures, responses=responses)
            report['cases'].append(result)
            print(json.dumps(result), flush=True)
            await context.close()
        await browser.close()
    import os
    (root / ('results/training_v1/homepage-diagnostic-' + os.environ['SLURM_JOB_ID'] + '.json')).write_text(json.dumps(report, indent=2))

if __name__ == '__main__':
    asyncio.run(main())
