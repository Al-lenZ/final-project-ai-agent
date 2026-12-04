"""Offline tests: no network and no API keys."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import openai
import pytest

from sameweights import agent as agent_module
from sameweights.agent import Cell, native_to_tool_call, parse_xml_tool_call, run_episode
from sameweights.llm import LLM, BudgetExceeded, BudgetLedger, redact
from sameweights.providers import MODELS, PINNED_DECODING, PROVIDERS, Price, cost_usd
from sameweights.report import checks, summarize
from sameweights.run_spike import build_jobs
from sameweights.textcraft.recipe_book import RecipeBook
from sameweights.textcraft.types import Task

TASK = Task(
    goal="Craft the following items: 1x plank",
    id="t1",
    max_steps=4,
    info={
        "target_items": {"plank": 1},
        "initial_inventory": {"wood": 2},
        "difficulty": "medium",
        "max_depth": 1,
        "num_craft_steps": 1,
    },
)
BOOK = RecipeBook({"wood"}, {"plank": [{"ingredients": {"wood": 1}, "result_count": 1}]})


class FakeResponse:
    def __init__(self, data: dict):
        self.data = data

    def model_dump(self) -> dict:
        return self.data


def reply(content="", tool_calls=None, reasoning=None, cached=0, finish="stop") -> dict:
    return {
        "model": "served-model",
        "system_fingerprint": "fp1",
        "choices": [
            {
                "finish_reason": finish,
                "message": {"content": content, "tool_calls": tool_calls, "reasoning_content": reasoning},
            }
        ],
        "usage": {
            "prompt_tokens": 1000,
            "completion_tokens": 100,
            "prompt_tokens_details": {"cached_tokens": cached},
            "completion_tokens_details": {"reasoning_tokens": 40},
        },
    }


def native_call(name: str, arguments: str, call_id: str = "call_0") -> dict:
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}


class FakeClient:
    def __init__(self, script: list):
        self.script = list(script)
        self.requests: list[dict] = []
        self.chat = self
        self.completions = self

    async def create(self, **kwargs):
        # Snapshot now: the agent keeps mutating the message list afterwards.
        self.requests.append(json.loads(json.dumps({k: v for k, v in kwargs.items()})))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return FakeResponse(item)


@pytest.fixture(autouse=True)
def small_recipe_book(monkeypatch):
    monkeypatch.setattr("sameweights.textcraft.env.default_recipe_book", lambda: BOOK)


def make(tmp_path: Path, script: list, provider: str = "sail", limit: float = 1.0):
    ledger = BudgetLedger(tmp_path / "ledger.jsonl", {"sail": limit, "fireworks": limit})
    client = FakeClient(script)
    return LLM(PROVIDERS[provider], client, ledger), client, ledger


def run(llm, protocol="native", decoding="default", provider="sail"):
    cell = Cell(provider, "deepseek-flash", protocol, decoding)
    return asyncio.run(run_episode(llm, TASK, cell, 0))


def test_native_success_records_tokens_and_cost(tmp_path):
    script = [
        reply(tool_calls=[native_call("craft", json.dumps(
            {"ingredients": {"wood": 1}, "target_item": "plank", "target_count": 1}))], reasoning="plan", cached=500),
        reply(tool_calls=[native_call("finish", '{"message": "done"}')]),
    ]
    llm, client, ledger = make(tmp_path, script)
    result, messages = run(llm)
    assert result.status == "success" and result.reward == 1.0
    assert result.llm_calls == 2 and result.input_tokens == 2000 and result.cached_tokens == 500
    assert result.reasoning_returned and result.served_models == ["served-model"]
    assert messages[2]["reasoning_content"] == "plan"
    assert messages[3] == {"role": "tool", "tool_call_id": "call_0", "content": "Successfully crafted 1 plank(s)"}
    price = MODELS["deepseek-flash"]["sail"].price
    expected = cost_usd(price, 1000, 500, 100) + cost_usd(price, 1000, 0, 100)
    assert result.cost == pytest.approx(expected) and ledger.spent["sail"] == pytest.approx(expected)
    assert client.requests[0]["tools"]
    assert client.requests[0]["extra_headers"]["X-Sail-Completion-Window"] == "balanced"
    assert "max_completion_tokens" in client.requests[0] and "max_tokens" not in client.requests[0]


def test_xml_success_sends_no_tools(tmp_path):
    script = [
        reply('<tool>craft({"wood": 1}, ("plank", 1))</tool>'),
        reply('<tool>finish("done")</tool>'),
    ]
    llm, client, _ = make(tmp_path, script)
    result, _ = run(llm, protocol="xml")
    assert result.status == "success"
    assert "tools" not in client.requests[0]


def test_pinned_decoding_only_in_pinned_arm(tmp_path):
    finish = [reply('<tool>finish("x")</tool>')]
    llm, client, _ = make(tmp_path, list(finish))
    run(llm, protocol="xml", decoding="default")
    assert "temperature" not in client.requests[0] and "top_p" not in client.requests[0]
    llm, client, _ = make(tmp_path, list(finish))
    run(llm, protocol="xml", decoding="pinned")
    assert client.requests[0]["temperature"] == PINNED_DECODING["temperature"]


def test_malformed_native_call_is_recoverable_and_consumes_a_step(tmp_path):
    script = [
        reply(tool_calls=[native_call("craft", "{not json")]),
        reply(tool_calls=[native_call("nonsense", "{}")]),
        reply("plain text, no call"),
        reply(tool_calls=[native_call("finish", '{"message": "x"}')]),
    ]
    llm, _, _ = make(tmp_path, script)
    result, messages = run(llm)
    assert result.malformed_native == 2 and result.no_tool_call == 1
    assert result.steps == 4 and result.status == "failed"  # Finished without crafting.
    assert "not valid JSON" in messages[3]["content"]
    assert "Unknown tool" in messages[5]["content"]


def test_parallel_calls_get_one_observation_each(tmp_path):
    script = [
        reply(tool_calls=[native_call("view_inventory", "{}", "a"), native_call("finish", '{"message": "x"}', "b")]),
        reply(tool_calls=[native_call("finish", '{"message": "x"}')]),
    ]
    llm, client, _ = make(tmp_path, script)
    result, messages = run(llm)
    assert result.extra_parallel_calls == 1
    assert [m["tool_call_id"] for m in messages if m["role"] == "tool"][:2] == ["a", "b"]
    assert "Ignored" in messages[4]["content"]
    assert result.steps == 2  # The ignored call did not run or consume a step.


def test_out_of_steps(tmp_path):
    llm, _, _ = make(tmp_path, [reply("<tool>view_inventory()</tool>")] * 4)
    result, _ = run(llm, protocol="xml")
    assert result.status == "out_of_steps" and result.steps == 4


def test_env_rejection_is_counted(tmp_path):
    script = [
        reply('<tool>craft({"wood": 9}, ("plank", 1))</tool>'),
        reply('<tool>finish("x")</tool>'),
    ]
    llm, _, _ = make(tmp_path, script)
    result, _ = run(llm, protocol="xml")
    assert result.env_rejected == 1 and result.status == "failed"


def test_provider_error_is_infra_not_model_failure(tmp_path):
    request = httpx.Request("POST", "https://x")
    error = openai.APIStatusError(
        "overloaded", response=httpx.Response(503, request=request), body=None
    )
    llm, _, ledger = make(tmp_path, [error])
    result, _ = run(llm)
    assert result.status == "infra" and "overloaded" in result.error
    assert ledger.reserved["sail"] == 0.0 and ledger.spent["sail"] == 0.0


def test_budget_ceiling_stops_before_the_call(tmp_path):
    llm, client, _ = make(tmp_path, [reply("x")], limit=0.0001)
    result, _ = run(llm)
    assert result.status == "budget" and client.requests == []


def test_concurrent_reservations_respect_the_ceiling(tmp_path):
    ledger = BudgetLedger(tmp_path / "l.jsonl", {"sail": 1.0})
    ledger.reserve("sail", 0.6)
    with pytest.raises(BudgetExceeded):
        ledger.reserve("sail", 0.6)
    ledger.settle("sail", 0.6, None)
    ledger.reserve("sail", 0.6)


def test_ledger_spend_survives_restart(tmp_path):
    path = tmp_path / "l.jsonl"
    first = BudgetLedger(path, {"sail": 1.0})
    first.reserve("sail", 0.1)
    first.settle("sail", 0.1, {"cost": 0.05})
    assert BudgetLedger(path, {"sail": 1.0}).spent["sail"] == pytest.approx(0.05)


def test_missing_usage_charges_the_reservation(tmp_path):
    response = reply('<tool>finish("x")</tool>')
    response["usage"] = None
    llm, _, ledger = make(tmp_path, [response])
    result, _ = run(llm, protocol="xml")
    assert result.cost > 0 and ledger.spent["sail"] == pytest.approx(result.cost)


def test_parsers():
    assert parse_xml_tool_call("<tool>view_inventory()</tool>").args == ()
    assert parse_xml_tool_call('<tool>get_info(["a"])</tool>').args == (["a"],)
    assert parse_xml_tool_call("<tool>craft(os.system('x'))</tool>") is None
    assert parse_xml_tool_call("no call") is None
    call, problem = native_to_tool_call(native_call("craft", '{"ingredients": {}}'))
    assert call is None and "missing" in problem
    call, problem = native_to_tool_call(native_call("finish", "[1]"))
    assert call is None and "JSON object" in problem


def test_cost_treats_cached_as_subset():
    assert cost_usd(Price(1.0, 0.1, 2.0), 1000, 400, 100) == pytest.approx((600 + 40 + 200) / 1e6)


def test_redact_removes_key():
    assert "secret" not in redact("bad key secret123", ["secret123"])


def test_jobs_are_paired_and_full_factorial():
    tasks = [TASK, Task(goal="g", id="t2", max_steps=1)]
    jobs = build_jobs(["sail", "fireworks"], ["deepseek-flash"], tasks, 1, seed=1)
    assert len(jobs) == 2 * 1 * 2 * 2 * 2
    assert len({(c.key, t.id, r) for c, t, r in jobs}) == len(jobs)
    order = [c.key for c, _, _ in jobs]
    assert order != sorted(order)


def test_report_excludes_infra_from_success_rate():
    base = {"llm_calls": 2, "steps": 2, "no_tool_call": 0, "malformed_native": 0, "env_rejected": 0,
            "cached_tokens": 0, "input_tokens": 10, "cost": 0.1, "latency_s": 2.0}
    summary = summarize([{**base, "status": "success"}, {**base, "status": "infra"}])
    assert summary["success"] == 1.0 and summary["infra"] == 1


def test_report_checks_pending_without_data():
    assert all(verdict == "PENDING" for _, verdict, _ in checks({}, []))


def test_vendored_data_loads_and_keeps_expected_sizes():
    from sameweights.textcraft.types import load_tasks

    assert len(load_tasks("data/textcraft_val.jsonl")) == 213
    assert len(load_tasks("data/textcraft_val_hard.jsonl")) == 136
    assert agent_module.TOOL_DOCS
