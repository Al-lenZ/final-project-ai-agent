"""Inspect one synthetic customer cart interaction; never log customer credentials."""
import asyncio
import json
from pathlib import Path
from multitab.browser import _settle
from multitab.run import new_test_customer
from multitab.tasks import read_cart


async def main():
    from playwright.async_api import async_playwright
    root = Path(__file__).resolve().parents[2]
    tasks = [json.loads(line) for line in (root / 'results/training_v1/tasks/tasks.jsonl').read_text().splitlines()]
    task = next(t for t in tasks if '-train-' in t['id'] and t['template'] == 'add_to_cart' and t['n'] == 1)
    report = {'task_id': task['id'], 'page_errors': [], 'failed_requests': []}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            context, _ = await new_test_customer(browser)
            report['cart_before'] = await read_cart(context)
            page = await context.new_page()
            page.on('pageerror', lambda error: report['page_errors'].append(str(error)[:1000]))
            page.on('requestfailed', lambda request: report['failed_requests'].append({'url': request.url, 'error': request.failure}))
            await page.goto(task['products'][0]['url'], wait_until='domcontentloaded')
            await _settle(page)
            report['product_page_url'] = page.url
            report['form_action'] = await page.locator('#product_addtocart_form').get_attribute('action')
            await page.locator('#qty').fill('1')
            async with page.expect_response(lambda response: '/checkout/cart/add/' in response.url, timeout=30000) as pending:
                await page.locator('#product-addtocart-button').click()
            response = await pending.value
            report['add_response'] = {'status': response.status, 'body': (await response.text())[:2500]}
            await _settle(page)
            await page.wait_for_timeout(3000)
            report['messages'] = await page.locator('.message').all_text_contents()
            report['cart_after'] = await read_cart(context)
        except Exception as exc:
            report['error'] = {'type': type(exc).__name__, 'message': str(exc)[:1600]}
        finally:
            await browser.close()
    path = root / 'results/training_v1/cart-debug.json'
    path.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    asyncio.run(main())
