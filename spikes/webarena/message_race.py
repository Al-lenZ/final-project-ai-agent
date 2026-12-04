"""Does a concurrent add-to-cart in one session hide the success message from some tabs?

Each trial uses a fresh test customer on the local shopping site. It compares adding the
same 4 products from 4 tabs at once against adding them one after another.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from playwright.async_api import async_playwright

from validate_env import add_to_cart, cart_count, product_urls, register_customer, simple_products

TRIALS = 3


async def trial(browser, simple: list[str], concurrent: bool) -> dict:
    context = await browser.new_context()
    registered = await register_customer(context)
    tabs = [await context.new_page() for _ in simple]
    started = time.monotonic()
    if concurrent:
        shown = await asyncio.gather(*(add_to_cart(p, u) for p, u in zip(tabs, simple)))
    else:
        shown = [await add_to_cart(p, u) for p, u in zip(tabs, simple)]
    seconds = time.monotonic() - started
    cookies = {c["name"]: c["value"] for c in await context.cookies()}
    result = {
        "concurrent": concurrent,
        "registered": registered["registered"],
        "message_shown": sum(shown),
        "in_cart": await cart_count(context),
        "seconds": round(seconds, 1),
        "leftover_message_cookie": cookies.get("mage-messages", "") not in ("", "%5B%5D", "[]"),
    }
    await context.close()
    return result


async def main() -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        context = await browser.new_context()
        candidates = await product_urls(context, "headphones", 40) + await product_urls(context, "coffee", 40)
        simple = await simple_products(context, candidates, 4)
        await context.close()
        rows = []
        for _ in range(TRIALS):
            for concurrent in (False, True):
                row = await trial(browser, simple, concurrent)
                rows.append(row)
                print(row, flush=True)
        await browser.close()
    Path("results").mkdir(exist_ok=True)
    Path("results/message_race.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
