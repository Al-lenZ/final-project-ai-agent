"""Multi-tab feasibility spike. Local only: no LLM calls and no paid APIs.

A scripted oracle plays the agent, with an artificial per-turn delay standing in for
LLM latency. This measures what the infrastructure allows, not what a model can do:
  1. Fan-out: can tabs in one browser context run concurrently, and how do wall-clock
     time and estimated prompt tokens scale for each agent mode?
  2. Shared state: do concurrent tabs corrupt a session, compared with isolated contexts?
  3. Background tabs: do reads, clicks, screenshots, and timers work when not focused?

Modes:
  A  sequential, one tab
  B  multi-tab, one action per LLM turn
  C  multi-tab, one LLM turn issues one action per tab, run concurrently
  D  orchestrator plus one sub-agent per tab, all sharing one browser context
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import statistics
import time
from pathlib import Path

from aiohttp import web
from playwright.async_api import Browser, BrowserContext, Page, async_playwright

PORT = 8765
SYSTEM_TOKENS = 300
ACTION_TOKENS = 30


def tokens(text: str) -> int:
    return len(text) // 4  # A rough estimate, used only for comparing modes.


class Sandbox:
    def __init__(self, page_latency: float, n_shops: int, seed: int):
        rng = random.Random(seed)
        self.latency = page_latency
        self.prices = {f"shop{i}": round(rng.uniform(10, 99), 2) for i in range(n_shops)}
        self.sessions: dict[str, list[str]] = {}
        self.app = web.Application()
        self.app.router.add_get("/", self.home)
        self.app.router.add_get("/search", self.search)
        self.app.router.add_get("/product", self.product)
        self.app.router.add_get("/add_cookie", self.add_cookie)
        self.app.router.add_get("/add_session", self.add_session)
        self.app.router.add_get("/cart", self.cart)
        self.app.router.add_get("/tick", self.tick)
        self.runner: web.AppRunner | None = None

    async def start(self) -> None:
        self.runner = web.AppRunner(self.app, access_log=None)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", PORT).start()

    async def stop(self) -> None:
        if self.runner:
            await self.runner.cleanup()

    def _shop(self, request: web.Request) -> str:
        return request.host.split(".")[0]

    @staticmethod
    def _html(title: str, body: str) -> web.Response:
        filler = "".join(f"<li><a href='#x{i}'>Related item {i}</a></li>" for i in range(30))
        return web.Response(
            text=f"<!doctype html><title>{title}</title><h1>{title}</h1>{body}<ul>{filler}</ul>",
            content_type="text/html",
        )

    async def home(self, request: web.Request) -> web.Response:
        await asyncio.sleep(self.latency)
        return self._html(f"{self._shop(request)} home", "<a href='/search?q=widget'>Search widget</a>")

    async def search(self, request: web.Request) -> web.Response:
        await asyncio.sleep(self.latency)
        return self._html(f"{self._shop(request)} results", "<a href='/product?id=1'>Open widget</a>")

    async def product(self, request: web.Request) -> web.Response:
        await asyncio.sleep(self.latency)
        shop = self._shop(request)
        return self._html(f"{shop} widget", f"<p>Price: <b id='price'>{self.prices[shop]}</b></p>")

    async def add_cookie(self, request: web.Request) -> web.Response:
        # A client-held cart with a read-modify-write gap, as in many real shops.
        current = request.cookies.get("cart", "")
        await asyncio.sleep(self.latency)
        items = [i for i in current.split("-") if i] + [request.query["item"]]
        response = self._html("added", "<p>added</p>")
        response.set_cookie("cart", "-".join(items))
        return response

    async def add_session(self, request: web.Request) -> web.Response:
        sid = request.cookies.get("sid") or request.query.get("sid", "default")
        await asyncio.sleep(self.latency)
        self.sessions.setdefault(sid, []).append(request.query["item"])
        response = self._html("added", "<p>added</p>")
        response.set_cookie("sid", sid)
        return response

    async def cart(self, request: web.Request) -> web.Response:
        return web.json_response({"cookie": request.cookies.get("cart", "")})

    async def tick(self, request: web.Request) -> web.Response:
        return web.Response(
            text="<!doctype html><p id=t>0</p><script>let n=0;setInterval(()=>{"
            "t.textContent=++n},100)</script>",
            content_type="text/html",
        )


class Meter:
    """Tracks simulated LLM turns and the estimated prompt size of one agent context."""

    def __init__(self, llm_latency: float):
        self.llm_latency = llm_latency
        self.turns = 0
        self.prompt_tokens = 0
        self.context = SYSTEM_TOKENS

    async def turn(self) -> None:
        self.turns += 1
        self.prompt_tokens += self.context
        await asyncio.sleep(self.llm_latency)
        self.context += ACTION_TOKENS

    def observe(self, text: str) -> None:
        self.context += tokens(text)


async def snapshot(page: Page) -> str:
    return await page.locator("body").aria_snapshot()


async def read_price(page: Page) -> float:
    return float(await page.locator("#price").inner_text())


def shop_url(shop: str) -> str:
    return f"http://{shop}.localhost:{PORT}/"


async def do_step(page: Page, shop: str, step: int) -> str:
    if step == 0:
        await page.goto(shop_url(shop))
    elif step == 1:
        await page.get_by_role("link", name="Search widget").click()
        await page.wait_for_url("**/search*")
    else:
        await page.get_by_role("link", name="Open widget").click()
        await page.wait_for_url("**/product*")
    return await snapshot(page)


async def mode_a(ctx: BrowserContext, shops: list[str], meter: Meter) -> dict[str, float]:
    page = await ctx.new_page()
    found = {}
    for shop in shops:
        for step in range(3):
            await meter.turn()
            meter.observe(await do_step(page, shop, step))
        found[shop] = await read_price(page)
    return found


async def mode_b(ctx: BrowserContext, shops: list[str], meter: Meter) -> dict[str, float]:
    pages = {}
    for shop in shops:
        await meter.turn()  # Open a tab and load the site: one action per LLM turn.
        pages[shop] = await ctx.new_page()
        meter.observe(await do_step(pages[shop], shop, 0))
    for step in (1, 2):
        for shop in shops:
            await meter.turn()
            meter.observe(await do_step(pages[shop], shop, step))
    return {shop: await read_price(page) for shop, page in pages.items()}


async def mode_c(ctx: BrowserContext, shops: list[str], meter: Meter) -> dict[str, float]:
    pages = {shop: await ctx.new_page() for shop in shops}
    for step in range(3):
        await meter.turn()
        meter.context += ACTION_TOKENS * (len(shops) - 1)
        for text in await asyncio.gather(*(do_step(pages[s], s, step) for s in shops)):
            meter.observe(text)
    return {shop: await read_price(page) for shop, page in pages.items()}


async def mode_d(
    ctx: BrowserContext, shops: list[str], orchestrator: Meter, llm_latency: float
) -> tuple[dict[str, float], list[Meter]]:
    await orchestrator.turn()  # Plan and dispatch.
    workers = [Meter(llm_latency) for _ in shops]

    async def worker(shop: str, meter: Meter) -> float:
        page = await ctx.new_page()
        for step in range(3):
            await meter.turn()
            meter.observe(await do_step(page, shop, step))
        return await read_price(page)

    prices = await asyncio.gather(*(worker(s, m) for s, m in zip(shops, workers)))
    orchestrator.context += 30 * len(shops)
    await orchestrator.turn()  # Merge the results.
    return dict(zip(shops, prices)), workers


async def run_fanout(browser: Browser, args: argparse.Namespace) -> list[dict]:
    rows = []
    for n in args.ns:
        sandbox = Sandbox(args.page_latency, n, seed=n)
        await sandbox.start()
        shops = list(sandbox.prices)
        try:
            for mode in "ABCD":
                ctx = await browser.new_context()
                meter = Meter(args.llm_latency)
                started = time.monotonic()
                workers: list[Meter] = []
                if mode == "A":
                    found = await mode_a(ctx, shops, meter)
                elif mode == "B":
                    found = await mode_b(ctx, shops, meter)
                elif mode == "C":
                    found = await mode_c(ctx, shops, meter)
                else:
                    found, workers = await mode_d(ctx, shops, meter, args.llm_latency)
                wall = time.monotonic() - started
                await ctx.close()
                meters = [meter, *workers]
                row = {
                    "n": n,
                    "mode": mode,
                    "correct": found == sandbox.prices,
                    "wall_s": round(wall, 2),
                    "llm_calls": sum(m.turns for m in meters),
                    "prompt_tokens": sum(m.prompt_tokens for m in meters),
                    "peak_context": max(m.context for m in meters),
                }
                rows.append(row)
                print(row, flush=True)
        finally:
            await sandbox.stop()
    return rows


async def run_shared_state(browser: Browser, args: argparse.Namespace) -> list[dict]:
    sandbox = Sandbox(args.page_latency, 1, seed=0)
    await sandbox.start()
    n, trials, rows = 8, 5, []
    base = f"http://cart.localhost:{PORT}"
    try:
        async def cookie_items(ctx: BrowserContext) -> list[str]:
            cookies = await ctx.cookies(base)
            value = next((c["value"] for c in cookies if c["name"] == "cart"), "")
            return [i for i in value.split("-") if i]

        kept = {"cookie_serial_tabs": [], "cookie_concurrent_tabs": [], "session_concurrent_tabs": []}
        isolated_per_context = []
        for trial in range(trials):
            ctx = await browser.new_context()
            page = await ctx.new_page()
            for i in range(n):
                await page.goto(f"{base}/add_cookie?item={i}")
            kept["cookie_serial_tabs"].append(len(await cookie_items(ctx)))
            await ctx.close()

            ctx = await browser.new_context()
            pages = [await ctx.new_page() for _ in range(n)]
            await asyncio.gather(*(p.goto(f"{base}/add_cookie?item={i}") for i, p in enumerate(pages)))
            kept["cookie_concurrent_tabs"].append(len(await cookie_items(ctx)))
            await ctx.close()

            ctx = await browser.new_context()
            pages = [await ctx.new_page() for _ in range(n)]
            sid = f"t{trial}"
            await asyncio.gather(
                *(p.goto(f"{base}/add_session?item={i}&sid={sid}") for i, p in enumerate(pages))
            )
            kept["session_concurrent_tabs"].append(len(sandbox.sessions.get(sid, [])))
            await ctx.close()

            contexts = [await browser.new_context() for _ in range(n)]
            pages = [await c.new_page() for c in contexts]
            await asyncio.gather(*(p.goto(f"{base}/add_cookie?item={i}") for i, p in enumerate(pages)))
            sizes = [len(await cookie_items(c)) for c in contexts]
            isolated_per_context.append(max(sizes))
            for c in contexts:
                await c.close()

        for name, values in kept.items():
            rows.append({"case": name, "requested": n, "kept_mean": statistics.mean(values), "kept": values})
        rows.append({
            "case": "isolated_contexts_max_cart",
            "requested": n,
            "kept_mean": statistics.mean(isolated_per_context),
            "kept": isolated_per_context,
        })
    finally:
        await sandbox.stop()
    for row in rows:
        print(row, flush=True)
    return rows


async def run_background(browser: Browser, args: argparse.Namespace) -> dict:
    sandbox = Sandbox(args.page_latency, 1, seed=0)
    await sandbox.start()
    try:
        ctx = await browser.new_context()
        pages = [await ctx.new_page() for _ in range(8)]
        await asyncio.gather(*(p.goto(f"http://tick.localhost:{PORT}/tick") for p in pages))
        await pages[0].bring_to_front()
        await asyncio.sleep(3)
        ticks = [int(await p.locator("#t").inner_text()) for p in pages]
        shots = await asyncio.gather(*(p.screenshot() for p in pages))
        result = {
            "headless": True,
            "tabs": len(pages),
            "ticks_front": ticks[0],
            "ticks_background_min": min(ticks[1:]),
            "screenshot_bytes_min": min(len(s) for s in shots),
        }
        await ctx.close()
    finally:
        await sandbox.stop()
    print(result, flush=True)
    return result


async def main_async(args: argparse.Namespace) -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        results = {
            "params": {"llm_latency_s": args.llm_latency, "page_latency_s": args.page_latency},
            "background": await run_background(browser, args),
            "shared_state": await run_shared_state(browser, args),
            "fanout": await run_fanout(browser, args),
        }
        await browser.close()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"wrote {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ns", type=int, nargs="+", default=[2, 4, 8, 16])
    parser.add_argument("--llm-latency", type=float, default=1.0)
    parser.add_argument("--page-latency", type=float, default=0.5)
    parser.add_argument("--out", default="results/multitab_spike.json")
    asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    main()
