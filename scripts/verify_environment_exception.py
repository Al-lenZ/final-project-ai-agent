"""Accept exactly one documented, task-irrelevant factory-snapshot difference; fail on anything else.

This does not edit any site data or ground truth. The full original verifier must already have
finished on this VM with exactly the known books-page mismatch and no other mismatches.
"""
import asyncio
import datetime as dt
import hashlib
import json
from pathlib import Path

from playwright.async_api import async_playwright
from multitab import forum


async def main():
    log = Path('.runtime/experiment.log').read_text()
    section = 'Checked ' + log.rsplit('Checked ', 1)[-1]
    if not section.startswith('Checked 32 search pages and 144 products: 1 mismatches\n - forum page \'books\' differs\n'):
        raise SystemExit('Full verifier did not confirm exactly the permitted single mismatch.')
    files = [Path('data/tasks_v3.jsonl'), Path('data/tasks_forum.jsonl'), Path('data/supplement_v3.jsonl'),
             Path('data/supplement_timing_v3.jsonl'), Path('data/supplement_validation_v3.jsonl')]
    for path in files:
        for line in path.read_text().splitlines():
            task = json.loads(line)
            if '/f/books' in line or any(p.get('forum') == 'books' for p in task['products']):
                raise SystemExit(f'{task["id"]} references books; the mismatch is not irrelevant.')
    expected = forum.load_forum_data()['pages']['books']
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel='chrome', headless=True)
        page = await browser.new_page()
        live = await forum.scrape_forum_page(page, 'books')
        await browser.close()
    normalized = json.loads(json.dumps(live))
    changed = []
    for row in normalized:
        if row['path'] == '/f/books/124260/adults-reading-to-each-other-out-loud':
            if row['comments'] != 0:
                raise SystemExit('Unexpected comment count; inspect the environment again.')
            row['comments'] = 3  # Normalize in memory only, to prove this is the sole field difference.
            changed.append(row['path'])
    if normalized != expected or len(changed) != 1:
        raise SystemExit('Books differs in additional fields; do not run.')
    out = Path('results/supplement_v3/environment_validation.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    report = {
        'checked_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'original_full_verifier': 'completed; exactly one mismatch; all other checked pages matched',
        'known_difference': {'forum': 'books', 'path': changed[0], 'field': 'comments', 'committed': 3, 'live': 0},
        'relevance': 'No task in the source or supplemental suites refers to /f/books; no task/checker answer affected.',
        'ground_truth_modified': False, 'site_modified_to_match': False,
        'task_sha256': {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
    }
    out.write_text(json.dumps(report, indent=2) + '\n')
    print('Environment accepted with one documented task-irrelevant books-page difference; no ground truth edited.')


asyncio.run(main())
