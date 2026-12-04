"""Offline tests for the critical-path timing, the oracle-merge breakdown, and the offline fork policies."""

from __future__ import annotations

import asyncio

from multitab.agent import BrowserAgent, Orchestrator, Outcome, Trace
from multitab.oracle import merge_breakdown, numbers
from multitab.policy import instance_table, learned_policy, rule_policy

from test_multitab import FakeTabs, make_llm, reply, run


def test_single_agent_critical_path_counts_llm_and_browser_time(tmp_path):
    llm, _ = make_llm(tmp_path, [
        reply(("click", {"ref": "e1"})),
        reply(("submit_answer", {"answer": "{}"})),
    ])
    agent = BrowserAgent(llm, "deepseek-flash", FakeTabs(delay=0.2), "http://localhost:7770/", max_turns=5)
    outcome = run(agent.run("task"))
    t = outcome.trace
    assert t.critical_llm_s == t.llm_seconds
    assert t.critical_s >= t.critical_llm_s + 0.2  # The click sleeps 0.2 s.


def test_orchestrator_critical_path_takes_slowest_subagent_per_dispatch(tmp_path):
    llm, _ = make_llm(tmp_path, [
        reply(("dispatch", {"subtasks": ["a", "b"]})),
        reply(("submit_answer", {"answer": "m"})),
    ])

    async def subagent(text: str, index: int) -> Outcome:
        await asyncio.sleep(0)
        seconds = {"a": 3.0, "b": 5.0}[text]
        return Outcome("submitted", "r", Trace(llm_seconds=seconds, critical_s=seconds + 1, critical_llm_s=seconds), [])

    outcome = run(Orchestrator(llm, "deepseek-flash", subagent).run("task"))
    planner = outcome.trace.llm_seconds - 8.0  # llm_seconds sums planner and both sub-agents.
    assert abs(outcome.trace.critical_llm_s - (planner + 5.0)) < 1e-6
    assert abs(outcome.trace.critical_s - (planner + 6.0)) < 1e-6


def _episode(condition: str, success: bool, reports: list[str], expected: list[float], status="submitted") -> dict:
    return {
        "condition": condition, "status": status, "_success": success,
        "task": {"kind": "read", "template": "price_lookup", "id": "x"},
        "check": {"per_item": [{"expected": e} for e in expected]},
        "children": [{"answer": text} for text in reports],
    }


def test_numbers_handles_prices_and_commas():
    assert numbers("Price: $1,234.50 and 7 left") == [1234.5, 7.0]


def test_merge_breakdown_separates_merge_from_execution_errors():
    merge = merge_breakdown(_episode("orchestrated", False, ["$12.99", "score 4"], [12.99, 4]))
    execution = merge_breakdown(_episode("orchestrated", False, ["$12.99", "not found"], [12.99, 4]))
    ok = merge_breakdown(_episode("orchestrated", True, ["12.99", "4"], [12.99, 4]))
    assert (merge["stage"], execution["stage"], ok["stage"]) == ("merge", "execution", "success")
    assert merge_breakdown(_episode("multitab", False, [], [1.0])) is None


def _record(instance: str, template: str, condition: str, success: bool, cost: float, dependent=False) -> dict:
    return {
        "task": {"id": instance, "template": template, "kind": "read", "n": 2, "extra": {"dependent": dependent}},
        "condition": condition, "_success": success, "trace": {"cost": cost}, "wall_s": 10.0,
    }


def test_rule_policy_parallelizes_unless_dependent():
    conditions = ["sequential", "multitab", "multitab_parallel"]
    assert rule_policy({"extra": {}}, conditions) == "multitab_parallel"
    assert rule_policy({"extra": {"dependent": True}}, conditions) == "multitab"


def test_learned_policy_leaves_the_instance_out():
    conditions = ["sequential", "multitab"]
    records = []
    # Template T: multitab wins on i1-i3, sequential wins on i4.
    for instance, winner in (("i1", "multitab"), ("i2", "multitab"), ("i3", "multitab"), ("i4", "sequential")):
        for c in conditions:
            records.append(_record(instance, "T", c, c == winner, 0.01))
    table = instance_table(records, conditions)
    choice = learned_policy(table, conditions, cost_weight=0.0)
    # i4 is judged only on i1-i3, where multitab won, so its own result does not leak in.
    assert choice == {"i1": "multitab", "i2": "multitab", "i3": "multitab", "i4": "multitab"}
