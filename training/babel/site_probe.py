"""Validate the isolated pilot shop without a teacher API call or test-answer exposure."""
import asyncio
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import quote

from multitab.browser import TabManager, _settle
from multitab.run import new_test_customer
from multitab.tasks import _product_details, read_cart
from training.trajectories import write_new


async def main(output='results/training_v1/site_validation.json', tasks_file='results/training_v1/tasks/tasks.jsonl', fanouts=(1, 2, 4)):
    from playwright.async_api import async_playwright
    root = Path(__file__).resolve().parents[2]
    output_path = (root / output).resolve()
    if not output_path.is_relative_to(root / 'results/training_v1'):
        raise ValueError('Validation report must stay under results/training_v1')
    tasks_path = (root / tasks_file).resolve()
    if not tasks_path.is_relative_to(root / 'results/training_v1'):
        raise ValueError('Tasks must stay under results/training_v1')
    tasks = [json.loads(line) for line in tasks_path.read_text().splitlines()]
    # Validate only training-task references now. Keep held-out task runs for evaluation.
    training = [t for t in tasks if '-train-' in t['id']]
    products = {p['url']: p for t in training for p in t['products']}
    checked, cart_checks, search_checks = [], [], []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            context = await browser.new_context()
            # Match the actual agent entry path before any teacher call. The
            # homepage uses DB temporary tables not exercised by product pages.
            tabs = TabManager(context, {'localhost:7770'}, max_obs_chars=30000)
            home = await tabs.open_tab('http://localhost:7770/')
            home_observation = await tabs.observe(home)
            assert 'search' in home_observation.lower(), 'Homepage lacks its search control'
            homepage_check = {'url': 'http://localhost:7770/', 'agent_navigation_passed': True,
                              'search_control_present': True}
            print('AGENT_HOMEPAGE_NAVIGATION_VERIFIED', flush=True)
            page = await context.new_page()
            for url, product in sorted(products.items()):
                await page.goto(url, wait_until='domcontentloaded')
                await _settle(page)
                actual = await _product_details(page)
                assert actual['name'] == product['name'], 'Product name mismatch'
                assert abs(actual['price'] - product['price']) < .005, 'Product price mismatch'
                assert actual['simple'], 'Unexpected product options'
                checked.append({'url': url, 'name_matches': True, 'price_matches': True})
                if len(checked) % 10 == 0:
                    print(json.dumps({'products_verified': len(checked)}), flush=True)
            for query in sorted({p['query'] for p in products.values()}):
                await page.goto('http://localhost:7770/catalogsearch/result/?q=' + quote(query), wait_until='domcontentloaded')
                await _settle(page)
                names = {' '.join(x.split()) for x in await page.locator('a.product-item-link').all_text_contents()}
                expected = {p['name'] for p in products.values() if p['query'] == query}
                matched = sorted(names & expected)
                assert matched, f'Search index did not return a known training product for {query}'
                search_checks.append({'query': query, 'known_targets_present': len(matched)})
            print(json.dumps({'search_queries_verified': len(search_checks)}), flush=True)
            await context.close()
            for fanout in fanouts:
                task = next(t for t in training if t['template'] == 'add_to_cart' and t['n'] == fanout)
                context, _ = await new_test_customer(browser)
                try:
                    assert await read_cart(context) == [], 'Fresh account already has cart contents'
                    page = await context.new_page()
                    for count, product in enumerate(task['products'], 1):
                        await page.goto(product['url'], wait_until='domcontentloaded')
                        await _settle(page)
                        await page.locator('#qty').fill('1')
                        # Wait for the actual cart mutation, not a previously reached
                        # network-idle state that can precede the new AJAX request.
                        async with page.expect_response(lambda r: '/checkout/cart/add/' in r.url) as pending:
                            await page.locator('#product-addtocart-button').click()
                        response = await pending.value
                        # Reading the body waits for completion without leaving
                        # Playwright 1.56 response.finished() close-waiter tasks.
                        await response.body()
                        assert response.status < 400, 'Add-to-cart HTTP request failed'
                        await _settle(page)
                        expected_names = {p['name'] for p in task['products'][:count]}
                        for attempt in range(5):
                            rows = await read_cart(context)
                            if len(rows) == count and {r['name'] for r in rows} == expected_names:
                                break
                            await page.wait_for_timeout(500)
                        assert len(rows) == count and {r['name'] for r in rows} == expected_names, 'Cart mutation did not complete'
                    rows = await read_cart(context)
                    assert len(rows) == fanout
                    assert {r['name'] for r in rows} == {p['name'] for p in task['products']}
                    assert all(r['qty'] == 1 for r in rows)
                    cart_checks.append({'n': fanout, 'fresh_account': True, 'exact_cart_verified': True})
                    print(json.dumps({'cart_fanout_verified': fanout}), flush=True)
                finally:
                    await context.close()
        finally:
            await browser.close()
    write_new(output_path, {
        'stage': 'passed', 'scope': 'isolated shopping website; training targets and fresh customer carts',
        'tasks_sha256': hashlib.sha256(tasks_path.read_bytes()).hexdigest(),
        'homepage_check': homepage_check, 'products': checked, 'search_checks': search_checks, 'cart_checks': cart_checks, 'teacher_calls': 0,
        'limitations': 'Initial pilot uses two shop templates. This does not validate forum tasks or all benchmark templates.'})
    print('ISOLATED_PILOT_SHOP_VERIFIED', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default='results/training_v1/site_validation.json')
    parser.add_argument('--tasks', default='results/training_v1/tasks/tasks.jsonl')
    parser.add_argument('--fanouts', type=int, nargs='+', default=[1, 2, 4])
    args = parser.parse_args()
    asyncio.run(main(args.out, args.tasks, args.fanouts))
