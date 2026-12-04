"""Offline tests for the multi-tab harness: fake LLM, fake tabs, no browser, no network."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import pytest

from multitab.agent import BrowserAgent, Orchestrator, Outcome, Trace
from multitab.browser import ActionError, compact_snapshot
from multitab.tasks import (
    Product, SiteData, TaskInstance, add_to_cart, add_with_options, check_read, check_write, chain_next_term,
    cheapest_search_to_cart, count_under_price, generate, highest_rated_in_search, search_chain,
    cheapest_in_search, cheapest_rated_to_cart, price_lookup,
)
from sameweights.llm import LLM, BudgetLedger
from sameweights.providers import PROVIDERS


class FakeResponse:
    def __init__(self, data: dict):
        self.data = data

    def model_dump(self) -> dict:
        return self.data


def reply(*calls: tuple[str, dict | str], content: str = "") -> dict:
    tool_calls = [
        {"id": f"c{i}", "type": "function",
         "function": {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args)}}
        for i, (name, args) in enumerate(calls)
    ]
    return {
        "model": "fake",
        "choices": [{"finish_reason": "tool_calls", "message": {"content": content, "tool_calls": tool_calls or None}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 10},
    }


class FakeClient:
    def __init__(self, script: list[dict]):
        self.script = list(script)
        self.requests: list[dict] = []
        self.chat = self
        self.completions = self

    async def create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs["messages"])))
        return FakeResponse(self.script.pop(0))


class FakeTabs:
    """Implements the TabManager interface the agent uses; each action sleeps 0.2 s."""

    def __init__(self, delay: float = 0.2):
        self.tabs: dict[str, str] = {}
        self.delay = delay
        self.log: list[tuple[str, str, float]] = []
        self._next = 1

    async def open_tab(self, url=None):
        tab_id = f"tab-{self._next}"
        self._next += 1
        self.tabs[tab_id] = url or "about:blank"
        return tab_id

    def get(self, tab_id):
        if tab_id not in self.tabs:
            raise ActionError(f"No open tab {tab_id!r}.")
        return tab_id

    def open_ids(self):
        return list(self.tabs)

    async def close_tab(self, tab_id):
        self.get(tab_id)
        del self.tabs[tab_id]

    async def list_tabs(self):
        return "\n".join(f"{t}: {u}" for t, u in self.tabs.items())

    async def observe(self, tab_id):
        self.get(tab_id)
        return f"[{tab_id}] page at {self.tabs[tab_id]}"

    async def act(self, tab_id, name, args):
        self.get(tab_id)
        self.log.append((tab_id, name, time.monotonic()))
        await asyncio.sleep(self.delay)
        if name == "goto":
            self.tabs[tab_id] = args["url"]
        if args.get("ref") == "bad":
            raise ActionError("stale ref")
        return f"{name} done in {tab_id}"


def make_llm(tmp_path: Path, script: list[dict]) -> tuple[LLM, FakeClient]:
    client = FakeClient(script)
    return LLM(PROVIDERS["sail"], client, BudgetLedger(tmp_path / "l.jsonl", {"sail": 5.0})), client


def run(coro):
    return asyncio.run(coro)


def test_sequential_executes_one_call_per_turn(tmp_path):
    llm, client = make_llm(tmp_path, [
        reply(("click", {"ref": "e1"}), ("click", {"ref": "e2"})),
        reply(("submit_answer", {"answer": "{}"})),
    ])
    tabs = FakeTabs(delay=0)
    agent = BrowserAgent(llm, "deepseek-flash", tabs, "http://localhost:7770/", max_turns=5)
    outcome = run(agent.run("task"))
    assert outcome.status == "submitted" and outcome.answer == "{}"
    assert [entry[1] for entry in tabs.log] == ["click"]
    assert agent.trace.ignored_calls == 1
    tool_messages = [m for m in client.requests[1] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_messages] == ["c0", "c1"]
    assert "one tool per turn" in tool_messages[1]["content"]
    assert not any("open_tab" == t["function"]["name"] for t in agent.tools)


def test_multitab_runs_tabs_concurrently_and_same_tab_in_order(tmp_path):
    llm, _ = make_llm(tmp_path, [
        reply(("open_tab", {"url": "http://localhost:7770/a"}), ("open_tab", {"url": "http://localhost:7770/b"})),
        reply(("click", {"ref": "e1", "tab": "tab-2"}), ("click", {"ref": "e2", "tab": "tab-3"}),
              ("click", {"ref": "e3", "tab": "tab-2"})),
        reply(("submit_answer", {"answer": "ok"})),
    ])
    tabs = FakeTabs(delay=0.2)
    agent = BrowserAgent(llm, "deepseek-flash", tabs, "http://localhost:7770/", max_turns=5, multitab=True)
    started = time.monotonic()
    outcome = run(agent.run("task"))
    elapsed = time.monotonic() - started
    assert outcome.status == "submitted"
    clicks = [entry for entry in tabs.log if entry[1] == "click"]
    tab2 = [e for e in clicks if e[0] == "tab-2"]
    assert len(tab2) == 2 and tab2[1][2] - tab2[0][2] >= 0.19  # Same tab: one after another.
    assert elapsed < 0.6  # Two tabs in parallel: 0.4 s for tab-2, not 0.6 s for all three.
    assert agent.trace.max_parallel_actions == 3


def test_action_without_tab_uses_tab_opened_in_same_turn(tmp_path):
    llm, _ = make_llm(tmp_path, [
        reply(("open_tab", {}), ("goto", {"url": "http://localhost:7770/x"})),
        reply(("submit_answer", {"answer": "ok"})),
    ])
    tabs = FakeTabs(delay=0)
    agent = BrowserAgent(llm, "deepseek-flash", tabs, "http://localhost:7770/", max_turns=5, multitab=True)
    run(agent.run("task"))
    assert tabs.tabs["tab-2"] == "http://localhost:7770/x"


def test_older_observation_of_same_tab_is_superseded(tmp_path):
    llm, client = make_llm(tmp_path, [
        reply(("goto", {"url": "http://localhost:7770/one"})),
        reply(("goto", {"url": "http://localhost:7770/two"})),
        reply(("submit_answer", {"answer": "ok"})),
    ])
    agent = BrowserAgent(llm, "deepseek-flash", FakeTabs(delay=0), "http://localhost:7770/", max_turns=5)
    run(agent.run("task"))
    last_prompt = client.requests[-1]
    observations = [m["content"] for m in last_prompt if m["role"] == "user" and "Observation" in m["content"]]
    assert "page at http://localhost:7770/two" in observations[-1]
    assert all("superseded" in text for text in observations[:-1])
    assert not any("_note" in m for m in last_prompt)


def test_errors_are_recoverable(tmp_path):
    llm, client = make_llm(tmp_path, [
        reply(("click", "{not json")),
        reply(("click", {"ref": "bad"})),
        reply(content="thinking"),
        reply(("submit_answer", {"answer": "x"})),
    ])
    agent = BrowserAgent(llm, "deepseek-flash", FakeTabs(delay=0), "http://localhost:7770/", max_turns=6)
    outcome = run(agent.run("task"))
    assert outcome.status == "submitted"
    assert agent.trace.malformed_calls == 1 and agent.trace.action_errors == 1 and agent.trace.no_call_turns == 1


def test_turn_limit(tmp_path):
    llm, _ = make_llm(tmp_path, [reply(("click", {"ref": "e1"}))] * 3)
    agent = BrowserAgent(llm, "deepseek-flash", FakeTabs(delay=0), "http://localhost:7770/", max_turns=3)
    assert run(agent.run("task")).status == "turn_limit"


def test_orchestrator_dispatches_in_parallel_and_merges_traces(tmp_path):
    llm, client = make_llm(tmp_path, [
        reply(("dispatch", {"subtasks": ["a", "b", "c"]})),
        reply(("submit_answer", {"answer": "merged"})),
    ])

    async def subagent(text: str, index: int) -> Outcome:
        await asyncio.sleep(0.2)
        trace = Trace(llm_calls=2, cost=0.01)
        return Outcome("submitted", f"report {text}", trace, [{"role": "user", "content": text}])

    orchestrator = Orchestrator(llm, "deepseek-flash", subagent)
    started = time.monotonic()
    outcome = run(orchestrator.run("task"))
    assert time.monotonic() - started < 0.5
    assert outcome.answer == "merged" and len(outcome.children) == 3
    assert outcome.trace.llm_calls == 2 + 3 * 2
    reports = json.loads([m for m in client.requests[1] if m["role"] == "tool"][0]["content"])
    assert [r["report"] for r in reports] == ["report a", "report b", "report c"]


def test_oracle_decomposition_dispatches_before_the_first_call(tmp_path):
    llm, client = make_llm(tmp_path, [reply(("submit_answer", {"answer": "m"}))])
    seen = []

    async def subagent(text, index):
        seen.append(text)
        return Outcome("submitted", "r", Trace(), [])

    run(Orchestrator(llm, "deepseek-flash", subagent, oracle_subtasks=["x", "y"]).run("task"))
    assert seen == ["x", "y"] and "already ran" in client.requests[0][-1]["content"]


POOL = [Product(f"Item {i}", f"http://localhost:7770/{i}", 10.0 + i, "q" if i < 6 else "r", True) for i in range(10)]
DATA = SiteData(POOL, {})


def test_read_checker():
    task = price_lookup(DATA, 3, "similar", 0)
    prices = [p["price"] for p in task.products]
    full = check_read(task, json.dumps({"1": prices[0], "2": f"${prices[1]}", "3": prices[2]}))
    assert full["success"] and full["recall"] == 1.0
    partial = check_read(task, 'Here: {"1": %s, "2": 0}' % prices[0])
    assert not partial["success"] and partial["recall"] == pytest.approx(1 / 3) and not partial["answered_all"]
    assert check_read(task, "no json")["parse_ok"] is False


def test_write_checker_counts_duplicates_and_extras():
    task = add_to_cart(DATA, 2, "diverse", 0)
    names = [p["name"] for p in task.products]
    assert check_write(task, [{"name": names[0], "qty": 1}, {"name": names[1], "qty": 1}], "[1, 2]")["success"]
    dup = check_write(task, [{"name": names[0], "qty": 2}, {"name": names[1], "qty": 1}], "[1, 2]")
    assert not dup["success"] and dup["duplicate_units"] == 1 and dup["recall"] == 0.5
    extra = check_write(task, [{"name": names[0], "qty": 1}, {"name": names[1], "qty": 1}, {"name": "Other", "qty": 1}], "[]")
    assert not extra["success"] and extra["extra_items"] == {"Other": 1}


def test_similar_tasks_share_a_query_and_tasks_are_deterministic():
    task = price_lookup(DATA, 4, "similar", 3)
    assert len({p["query"] for p in task.products}) == 1
    assert task.to_dict() == price_lookup(DATA, 4, "similar", 3).to_dict()
    assert TaskInstance.from_dict(task.to_dict()) == task


def test_compact_snapshot_drops_noise():
    raw = '- link "Shop" [ref=e1] [cursor=pointer]:\n  - /url: http://x\n  - img "logo" [ref=e2]\n  - text: '
    assert compact_snapshot(raw) == '- link "Shop" [ref=e1]:'


def test_parallel_condition_only_adds_guidance():
    from multitab.agent import MULTITAB_PARALLEL_SYSTEM, MULTITAB_SYSTEM, PARALLEL_GUIDANCE

    assert MULTITAB_PARALLEL_SYSTEM == MULTITAB_SYSTEM.replace("Rules:\n", PARALLEL_GUIDANCE + "Rules:\n", 1)
    assert PARALLEL_GUIDANCE in MULTITAB_PARALLEL_SYSTEM and MULTITAB_SYSTEM in MULTITAB_PARALLEL_SYSTEM.replace(PARALLEL_GUIDANCE, "")


def test_parallel_condition_has_same_tools_and_budget(tmp_path):
    from multitab.agent import MULTITAB_PARALLEL_SYSTEM

    llm, _ = make_llm(tmp_path, [])
    plain = BrowserAgent(llm, "deepseek-flash", FakeTabs(), "http://localhost:7770/", max_turns=9, multitab=True)
    guided = BrowserAgent(llm, "deepseek-flash", FakeTabs(), "http://localhost:7770/", max_turns=9, multitab=True,
                          system=MULTITAB_PARALLEL_SYSTEM)
    assert plain.tools == guided.tools and plain.max_turns == guided.max_turns
    assert plain.system != guided.system


def test_success_requires_submission():
    from multitab.run import finalize_check

    unfinished = finalize_check({"success": True}, "turn_limit")
    assert unfinished == {"success": False, "state_success": True, "submitted": False}
    assert finalize_check({"success": True}, "submitted")["success"] is True
    assert finalize_check({"success": False}, "submitted")["success"] is False


def _search_data() -> SiteData:
    pages = {}
    for q in ["coffee", "ground coffee", "coffee beans", "decaf coffee"]:
        pages[q] = [
            {"name": "Alpha Roast Blend", "price": 3.0},  # Cheapest overall, no keyword.
            {"name": "Dark Roast Organic", "price": 9.5},
            {"name": "Organic Medium Roast", "price": 7.25},  # Cheapest with "organic".
            {"name": "Bold Organic Beans", "price": 12.0},
            {"name": "House Blend", "price": 6.0},
            {"name": "Morning Blend", "price": 8.0},
        ]
    return SiteData(POOL, pages)


def test_cheapest_in_search_targets_keyword_minimum_not_overall():
    task = cheapest_in_search(_search_data(), 2, "similar", 0)
    for item in task.products:
        assert item["price"] != item["overall_min"]
        page = _search_data().search_pages[item["query"]]
        matches = [r["price"] for r in page if item["keyword"] in r["name"].lower()]
        assert item["price"] == min(matches)
    ignored = check_read(task, json.dumps({str(i + 1): p["overall_min"] for i, p in enumerate(task.products)}))
    assert not ignored["success"] and ignored["ignored_keyword"] == 2
    right = check_read(task, json.dumps({str(i + 1): {"name": "x", "price": p["price"]} for i, p in enumerate(task.products)}))
    assert right["success"]


def test_cheapest_rated_has_a_trap_and_checks_cart():
    products = [
        Product("Cheap Unrated", "u1", 5.0, "q", True, None),
        Product("Cheap Low", "u2", 6.0, "q", True, 60.0),
        Product("Good A", "u3", 9.0, "q", True, 85.0),
        Product("Good B", "u4", 11.0, "q", True, 95.0),
    ]
    task = cheapest_rated_to_cart(SiteData(products, {}), 4, "similar", 0)
    assert task.kind == "read_write" and task.extra["expected_cart"][0]["name"] == "Good A"
    assert task.extra["trap_name"] == "Cheap Unrated"
    assert check_write(task, [{"name": "Good A", "qty": 1, "options": {}}], "[3]")["success"]
    trapped = check_write(task, [{"name": "Cheap Unrated", "qty": 1, "options": {}}], "[1]")
    assert not trapped["success"] and trapped["took_trap"]


def test_add_with_options_checks_chosen_options():
    products = [
        Product(f"Opt {i}", f"o{i}", 10.0, "q", False, None, {"Size": ["S", "M"]}, {"Size": "M"}) for i in range(3)
    ]
    task = add_with_options(SiteData(products, {}), 2, "similar", 0)
    names = [p["name"] for p in task.products]
    assert "Size: M" in task.instruction
    good = [{"name": n, "qty": 1, "options": {"Size": "m "}} for n in names]
    assert check_write(task, good, "[1, 2]")["success"]
    wrong = [{"name": names[0], "qty": 1, "options": {"Size": "S"}}, good[1]]
    result = check_write(task, wrong, "[1, 2]")
    assert not result["success"] and result["wrong_options"] == 1


def test_n16_diverse_fills_beyond_query_count():
    many = [Product(f"P{i}", f"u{i}", 1.0 + i, f"q{i % 5}", True) for i in range(30)]
    task = price_lookup(SiteData(many, {}), 16, "diverse", 0)
    assert len({p["name"] for p in task.products}) == 16


def test_invalid_tool_arguments_are_sanitized_in_history(tmp_path):
    llm, client = make_llm(tmp_path, [
        reply(("click", '{"ref": "e1", "tab": "tab-')),  # Cut off mid-JSON.
        reply(("submit_answer", {"answer": "ok"})),
    ])
    agent = BrowserAgent(llm, "deepseek-flash", FakeTabs(delay=0), "http://localhost:7770/", max_turns=3)
    assert run(agent.run("task")).status == "submitted"
    sent = [m for m in client.requests[1] if m["role"] == "assistant"][0]
    assert sent["tool_calls"][0]["function"]["arguments"] == "{}"
    assert agent.trace.malformed_calls == 1


def test_only_latest_reasoning_is_replayed():
    from multitab.agent import _api_messages

    messages = [
        {"role": "assistant", "content": "", "reasoning_content": "old"},
        {"role": "tool", "content": "x", "tool_call_id": "a"},
        {"role": "assistant", "content": "", "reasoning_content": "new", "_note": "private"},
        {"role": "tool", "content": "y", "tool_call_id": "b"},
    ]
    sent = _api_messages(messages)
    assert "reasoning_content" not in sent[0] and sent[2]["reasoning_content"] == "new" and "_note" not in sent[2]


def test_api_endpoints_are_blocked_but_pages_are_not():
    from multitab.browser import TabManager

    class Ctx:
        def on(self, *_):
            pass

    tabs = TabManager(Ctx(), {"localhost:7770"})
    tabs.check_url("http://localhost:7770/catalogsearch/result/?q=graphql")
    tabs.check_url("http://localhost:7770/restaurant-gift.html")
    for url in ["http://localhost:7770/graphql?query={products}", "http://localhost:7770/rest/V1/products",
                "http://localhost:7770/index.php/rest/V1/x", "http://localhost:7770/GRAPHQL"]:
        with pytest.raises(ActionError, match="API endpoints"):
            tabs.check_url(url)
    with pytest.raises(ActionError, match="outside"):
        tabs.check_url("http://example.com/")
    assert tabs.api_attempts == 4


def _detailed_data() -> SiteData:
    data = _search_data()
    ratings = [None, 80.0, 95.0, 60.0, None, 70.0]  # Highest rating is the third result.
    simple = [True, True, True, False, True, True]
    data.details = {
        q: [dict(r, url=f"http://x/{i}", rating=ratings[i], simple=simple[i]) for i, r in enumerate(rows)]
        for q, rows in data.search_pages.items()
    }
    return data


def test_count_under_price_avoids_borderline_limits():
    task = count_under_price(_search_data(), 2, "similar", 0)
    for item in task.products:
        prices = [r["price"] for r in _search_data().search_pages[item["query"]]]
        assert item["answer"] == sum(p < item["limit"] for p in prices)
        assert all(abs(p - item["limit"]) >= 0.5 for p in prices)
    assert check_read(task, json.dumps({str(i + 1): p["answer"] for i, p in enumerate(task.products)}))["success"]


def test_highest_rated_reports_price_of_unique_top_rating():
    task = highest_rated_in_search(_detailed_data(), 2, "similar", 0)
    assert all(item["answer"] == 7.25 and item["rating"] == 95.0 for item in task.products)


def test_cheapest_search_to_cart_expects_distinct_simple_products():
    task = cheapest_search_to_cart(_detailed_data(), 1, "similar", 0)
    assert task.kind == "read_write" and task.extra["expected_cart"][0]["name"] == task.products[0]["name"]
    with pytest.raises(ValueError):  # Every query has the same pages, so N=2 cannot have distinct products.
        cheapest_search_to_cart(_detailed_data(), 2, "similar", 0)


def test_search_chain_is_dependent_and_scored_per_step():
    steps = [{"term": t, "results": [], "name": f"Brand {nxt} Thing", "price": p}
             for t, nxt, p in [("coffee", "Vanilla", 4.0), ("Vanilla", "Mint", 2.5), ("Mint", "Cocoa", 6.0)]]
    data = SiteData(POOL, {}, chains=[steps])
    task = search_chain(data, 3, "chain", 0)
    assert task.extra["dependent"] and task.similarity == "chain" and '"coffee"' in task.instruction
    half = check_read(task, json.dumps({"1": 4.0, "2": 2.5, "3": 1.0}))
    assert not half["success"] and abs(half["recall"] - 2 / 3) < 1e-9
    with pytest.raises(ValueError):
        search_chain(data, 3, "chain", 1)  # Only one chain exists.
    assert [t.similarity for t in generate(data, ["search_chain"], [2, 3], ["similar", "diverse"], [0])] == ["chain", "chain"]


def test_chain_next_term_rule():
    assert chain_next_term("Folgers Classic Roast") == "Classic"
    assert chain_next_term("Dr. Pepper, 12 Pack") == "Pepper"
    assert chain_next_term("Solo") is None
    assert chain_next_term("Brand 12oz Thing") is None
