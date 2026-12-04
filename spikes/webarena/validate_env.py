"""WebArena-Verified shopping feasibility check. Local only: no LLM calls.

Prerequisite: the shopping container is running, for example:
  docker run -d --name webarena-verified-shopping -p 7770:80 -p 7771:8877 am1n3e/webarena-verified-shopping

What it measures:
  1. env-ctrl health
  2. page latency and accessibility-tree size for typical pages
  3. concurrent tabs in one browser context (N = 1, 2, 4, 8)
  4. a fresh test customer per run (on this local test site) as a cheap way to isolate carts
  5. concurrent add-to-cart from several tabs in one shared session
  (Reset is measured separately: this image has no data-reset endpoint, so a reset means recreating the container.)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path

from playwright.async_api import BrowserContext, Page, async_playwright

BASE = "http://localhost:7770"
CTRL = "http://localhost:7771"
CONTAINER = "webarena-verified-shopping"


def tokens(text: str) -> int:
    return len(text) // 4


def http(url: str, method: str = "GET", timeout: float = 600) -> tuple[int, str]:
    request = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, response.read().decode("utf-8", "replace")[:300]


def container_memory() -> str:
    out = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{.Name}} {{.MemUsage}} {{.CPUPerc}}", CONTAINER],
        capture_output=True, text=True, timeout=60,
    )
    return out.stdout.strip() or out.stderr.strip()


async def timed_goto(page: Page, url: str) -> tuple[float, int]:
    started = time.monotonic()
    await page.goto(url, wait_until="domcontentloaded", timeout=120_000)
    elapsed = time.monotonic() - started
    return elapsed, tokens(await page.locator("body").aria_snapshot())


async def product_urls(context: BrowserContext, query: str, limit: int) -> list[str]:
    page = await context.new_page()
    await page.goto(f"{BASE}/catalogsearch/result/?q={query}", timeout=120_000)
    hrefs = await page.locator("a.product-item-link").evaluate_all("els => els.map(e => e.href)")
    await page.close()
    return list(dict.fromkeys(hrefs))[:limit]


async def page_profile(context: BrowserContext, urls: list[str]) -> list[dict]:
    page = await context.new_page()
    rows = []
    for name, url in [
        ("home", BASE),
        ("search", f"{BASE}/catalogsearch/result/?q=headphones"),
        ("product", urls[0]),
        ("cart", f"{BASE}/checkout/cart/"),
    ]:
        first, size = await timed_goto(page, url)
        second, _ = await timed_goto(page, url)
        rows.append({"page": name, "first_s": round(first, 2), "warm_s": round(second, 2), "aria_tokens": size})
    await page.close()
    return rows


async def concurrent_tabs(context: BrowserContext, urls: list[str], ns: list[int]) -> list[dict]:
    rows = []
    for n in ns:
        pages = [await context.new_page() for _ in range(n)]
        started = time.monotonic()
        results = await asyncio.gather(*(timed_goto(p, u) for p, u in zip(pages, urls[:n])))
        wall = time.monotonic() - started
        latencies = [r[0] for r in results]
        rows.append({
            "n": n,
            "wall_s": round(wall, 2),
            "per_page_mean_s": round(statistics.mean(latencies), 2),
            "per_page_max_s": round(max(latencies), 2),
            "serial_equivalent_s": round(sum(latencies), 2),
        })
        for page in pages:
            await page.close()
    return rows


async def register_customer(context: BrowserContext) -> dict:
    """Creates a throwaway customer on the local test site and returns timing."""
    page = await context.new_page()
    email = f"multitab-{uuid.uuid4().hex[:10]}@example.test"
    started = time.monotonic()
    await page.goto(f"{BASE}/customer/account/create/", timeout=120_000)
    await page.fill("#firstname", "Multi")
    await page.fill("#lastname", "Tab")
    await page.fill("#email_address", email)
    secret = "Tt-" + uuid.uuid4().hex[:12] + "!9"  # Random throwaway value, never stored.
    await page.fill("#password", secret)
    await page.fill("#password-confirmation", secret)
    await page.locator("form#form-validate button.submit").click()
    await page.wait_for_load_state("domcontentloaded")
    ok = "/customer/account" in page.url and "create" not in page.url
    elapsed = time.monotonic() - started
    await page.close()
    return {"registered": ok, "seconds": round(elapsed, 2)}


async def add_to_cart(page: Page, url: str) -> bool:
    await page.goto(url, timeout=120_000)
    button = page.locator("#product-addtocart-button")
    if await button.count() == 0:
        return False
    await button.click()
    try:
        await page.wait_for_selector(".message-success", timeout=60_000)
        return True
    except Exception:
        return False


async def cart_count(context: BrowserContext) -> int:
    page = await context.new_page()
    await page.goto(f"{BASE}/checkout/cart/", timeout=120_000)
    count = await page.locator("#shopping-cart-table tbody.cart.item").count()
    await page.close()
    return count


async def simple_products(context: BrowserContext, candidates: list[str], want: int) -> list[str]:
    """Products whose page has no required options, so one click adds them to the cart."""
    page = await context.new_page()
    simple = []
    for url in candidates:
        await page.goto(url, timeout=120_000)
        has_options = await page.locator("#product-options-wrapper .required, .swatch-attribute").count()
        if await page.locator("#product-addtocart-button").count() and not has_options:
            simple.append(url)
        if len(simple) >= want:
            break
    await page.close()
    return simple


async def main_async(args: argparse.Namespace) -> None:
    report: dict = {}
    report["health"] = http(f"{CTRL}/status", timeout=30)[0]
    report["memory_idle"] = container_memory()

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        context = await browser.new_context()
        candidates = await product_urls(context, "headphones", 40)
        candidates += await product_urls(context, "coffee", 40)
        report["product_candidates"] = len(candidates)
        report["pages"] = await page_profile(context, candidates)
        report["concurrent_tabs"] = await concurrent_tabs(context, candidates, [1, 2, 4, 8])
        report["memory_after_tabs"] = container_memory()
        await context.close()

        # Shared-session cart writes from several tabs at once, as a fresh test customer.
        shared = await browser.new_context()
        report["register"] = await register_customer(shared)
        simple = await simple_products(shared, candidates, args.cart_items)
        report["simple_products_found"] = len(simple)
        if report["register"]["registered"] and simple:
            tabs = [await shared.new_page() for _ in simple]
            started = time.monotonic()
            added = await asyncio.gather(*(add_to_cart(p, u) for p, u in zip(tabs, simple)))
            report["concurrent_add"] = {
                "requested": len(simple),
                "ui_success": sum(added),
                "in_cart": await cart_count(shared),
                "seconds": round(time.monotonic() - started, 2),
            }
        await shared.close()
        await browser.close()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cart-items", type=int, default=4)
    parser.add_argument("--out", default="results/webarena_env_check.json")
    asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    main()
