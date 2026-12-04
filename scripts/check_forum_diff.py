"""Read-only diagnosis of a forum ground-truth mismatch."""
import asyncio
import json
from playwright.async_api import async_playwright
from multitab import forum


async def main():
    expected = forum.load_forum_data()['pages']['books']
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel='chrome', headless=True)
        page = await browser.new_page()
        for attempt in range(2):
            actual = await forum.scrape_forum_page(page, 'books')
            print('attempt', attempt, 'rows', len(actual), len(expected), 'equal', actual == expected)
            by_path = {r['path']: r for r in expected}
            for i, row in enumerate(actual):
                old = by_path.get(row['path'])
                if row != old:
                    print(json.dumps({'index': i, 'expected': old, 'actual': row}, ensure_ascii=False))
            print('missing', [r['path'] for r in expected if r['path'] not in {x['path'] for x in actual}])
            print('order_equal', [r['path'] for r in expected] == [r['path'] for r in actual])
        await browser.close()


asyncio.run(main())
