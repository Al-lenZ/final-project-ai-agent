"""Browser layer: tabs with stable IDs, compact accessibility observations, and actions.

Observations use Playwright's `aria_snapshot(mode="ai")`, which tags elements with refs
such as `[ref=e97]`. A ref is only valid for the latest snapshot of its own tab, so the
agent must act on refs from that tab's most recent observation.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from playwright.async_api import BrowserContext, Error as PlaywrightError, Page

SETTLE_TIMEOUT_MS = 5_000
BLOCKED_PATH_PREFIXES = ("/graphql", "/rest/", "/api/", "/soap/", "/index.php/rest/", "/index.php/graphql")
ACTION_TIMEOUT_MS = 15_000
NAV_TIMEOUT_MS = 60_000

# Snapshot lines that cost tokens without helping the agent act.
_DROP_LINE = re.compile(r"^\s*- (/url: .*|img( \"[^\"]*\")?( \[ref=[^\]]+\])?:?|text: [-\s]*)$")
_ICON_CHARS = re.compile(r"[-]")


def compact_snapshot(snapshot: str) -> str:
    """Drop URL, image, and icon-font lines, and the `[cursor=pointer]` noise."""
    lines = []
    for line in snapshot.splitlines():
        if _DROP_LINE.match(line):
            continue
        line = line.replace(" [cursor=pointer]", "")
        line = _ICON_CHARS.sub("", line)
        lines.append(line.rstrip())
    return "\n".join(lines)


class ActionError(Exception):
    """An action the agent can recover from, for example a stale ref."""


@dataclass
class TabState:
    tab_id: str
    page: Page
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class TabManager:
    """Owns the tabs of one agent run inside one browser context.

    Several agents can share one context (shared session) by sharing a TabManager.
    Tab IDs are deterministic (`tab-1`, `tab-2`, ...) so trajectories are comparable.
    """

    def __init__(self, context: BrowserContext, allowed_hosts: set[str], max_obs_chars: int = 12_000):
        self.context = context
        self.allowed_hosts = allowed_hosts
        self.max_obs_chars = max_obs_chars
        self.tabs: dict[str, TabState] = {}
        self._next_id = 1
        self.api_attempts = 0
        context.on("page", self._on_new_page)

    def _register(self, page: Page) -> str:
        for tab_id, state in self.tabs.items():
            if state.page is page:
                return tab_id  # Already registered by the context's "page" event.
        tab_id = f"tab-{self._next_id}"
        self._next_id += 1
        self.tabs[tab_id] = TabState(tab_id, page)
        return tab_id

    def _on_new_page(self, page: Page) -> None:
        # Pages opened by the site itself (target=_blank) become tabs too. Pages that
        # open_tab creates also fire this event, and _register deduplicates them.
        self._register(page)

    def check_url(self, url: str) -> None:
        parsed = urlparse(url)
        if parsed.netloc not in self.allowed_hosts:
            raise ActionError(f"URL {url!r} is outside the allowed sites: {sorted(self.allowed_hosts)}.")
        path = parsed.path.lower()
        if any(path.startswith(prefix) for prefix in BLOCKED_PATH_PREFIXES):
            # The study is about browsing pages in tabs. Pilot 2 agents queried the site's GraphQL
            # API directly, whose ordering differs from the search page, so APIs are off limits.
            self.api_attempts += 1
            raise ActionError("Only regular web pages may be opened; the site's API endpoints are not allowed.")

    def get(self, tab_id: str) -> TabState:
        state = self.tabs.get(tab_id)
        if state is None or state.page.is_closed():
            raise ActionError(f"No open tab {tab_id!r}. Open tabs: {self.open_ids()}.")
        return state

    def open_ids(self) -> list[str]:
        return [t for t, s in self.tabs.items() if not s.page.is_closed()]

    async def open_tab(self, url: str | None = None) -> str:
        if url:
            self.check_url(url)
        page = await self.context.new_page()
        tab_id = self._register(page)
        if url:
            await self._goto(page, url)
        return tab_id

    async def close_tab(self, tab_id: str) -> None:
        await self.get(tab_id).page.close()

    async def list_tabs(self) -> str:
        rows = []
        for tab_id in self.open_ids():
            page = self.tabs[tab_id].page
            try:
                title = await page.title()
            except PlaywrightError:
                title = "?"
            rows.append(f"{tab_id}: {title} | {page.url}")
        return "\n".join(rows) or "(no open tabs)"

    async def observe(self, tab_id: str) -> str:
        state = self.get(tab_id)
        async with state.lock:
            page = state.page
            await _settle(page)
            try:
                snapshot = compact_snapshot(await page.aria_snapshot(mode="ai"))
            except PlaywrightError as exc:
                snapshot = f"(snapshot failed: {exc.message.splitlines()[0]})"
            title = await page.title()
        if len(snapshot) > self.max_obs_chars:
            snapshot = snapshot[: self.max_obs_chars] + "\n... (truncated)"
        return f"[{tab_id}] {title}\nURL: {page.url}\n{snapshot}"

    async def act(self, tab_id: str, name: str, args: dict) -> str:
        """Run one browser action and return a short result line (no observation)."""
        state = self.get(tab_id)
        async with state.lock:
            page = state.page
            try:
                if name == "goto":
                    url = str(args["url"])
                    self.check_url(url)
                    await self._goto(page, url)
                    return f"Navigated {tab_id} to {page.url}"
                if name == "go_back":
                    await page.go_back(timeout=NAV_TIMEOUT_MS)
                    return f"Went back in {tab_id}; now at {page.url}"
                if name == "click":
                    await self._ref(page, args).click(timeout=ACTION_TIMEOUT_MS)
                    await _settle(page)
                    return f"Clicked {args['ref']} in {tab_id}"
                if name == "type_text":
                    locator = self._ref(page, args)
                    await locator.fill(str(args.get("text", "")), timeout=ACTION_TIMEOUT_MS)
                    if args.get("submit"):
                        await locator.press("Enter", timeout=ACTION_TIMEOUT_MS)
                        await _settle(page)
                    return f"Typed into {args['ref']} in {tab_id}"
                if name == "select_option":
                    await self._ref(page, args).select_option(str(args["option"]), timeout=ACTION_TIMEOUT_MS)
                    await _settle(page)
                    return f"Selected {args['option']!r} in {args['ref']} in {tab_id}"
            except KeyError as exc:
                raise ActionError(f"Missing argument {exc} for {name}.") from exc
            except PlaywrightError as exc:
                raise ActionError(f"{name} failed in {tab_id}: {exc.message.splitlines()[0]}") from exc
        raise ActionError(f"Unknown browser action {name!r}.")

    async def element_label(self, tab_id: str, ref: str) -> str:
        """Accessible text of an element (title, aria-label, value, or text), for the write guard."""
        state = self.get(tab_id)
        try:
            return await self._ref(state.page, {"ref": ref}).evaluate(
                "e => [e.getAttribute('title'), e.getAttribute('aria-label'), e.value, e.innerText]"
                ".filter(Boolean).join(' ').slice(0, 200)",
                timeout=ACTION_TIMEOUT_MS,
            )
        except (PlaywrightError, ActionError):
            return ""

    @staticmethod
    def _ref(page: Page, args: dict):
        ref = str(args["ref"]).strip().removeprefix("ref=")
        if not re.fullmatch(r"[a-z0-9]+", ref):
            raise ActionError(f"Malformed ref {args['ref']!r}; use a ref like e97 from the latest observation.")
        return page.locator(f"aria-ref={ref}")

    async def _goto(self, page: Page, url: str) -> None:
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
        except PlaywrightError as exc:
            raise ActionError(f"Navigation failed: {exc.message.splitlines()[0]}") from exc
        await _settle(page)


async def _settle(page: Page) -> None:
    """Wait for scripts and XHRs so buttons are enabled and messages are rendered."""
    for state in ("load", "networkidle"):
        try:
            await page.wait_for_load_state(state, timeout=SETTLE_TIMEOUT_MS)
        except PlaywrightError:
            pass
