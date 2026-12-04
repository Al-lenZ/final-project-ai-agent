"""Check the exact browser observation/action API without any network/model call."""
import asyncio
import importlib.metadata
import json
from pathlib import Path
from playwright.async_api import async_playwright
from multitab.browser import TabManager

async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            context = await browser.new_context()
            tabs = TabManager(context, {'localhost:7770'}, max_obs_chars=30000)
            tab = await tabs.open_tab()
            page = tabs.get(tab).page
            await page.set_content('<title>Agent contract</title><label>Search<input type="text"></label><button onclick="this.textContent=\'Done\'">Run</button>')
            observation = await tabs.observe(tab)
            assert 'Search' in observation and 'Run' in observation
            await page.get_by_role('textbox', name='Search').fill('example')
            await page.get_by_role('button', name='Run').click()
            assert 'Done' in await tabs.observe(tab)
            report = {'stage': 'passed', 'playwright': importlib.metadata.version('playwright'),
                      'browser': browser.version, 'page_aria_snapshot_ai': True,
                      'scope': 'synthetic observation and actions; not a teacher trajectory'}
            Path('results/training_v1/browser-contract.json').write_text(json.dumps(report, indent=2))
            print('AGENT_BROWSER_CONTRACT_PASSED', flush=True)
        finally:
            await browser.close()

if __name__ == '__main__':
    asyncio.run(main())
