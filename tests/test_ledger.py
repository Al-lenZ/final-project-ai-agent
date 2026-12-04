"""Offline tests for the subtask ledger: unit behaviour and its use inside the agents."""

from __future__ import annotations

import json

from multitab.agent import BrowserAgent, Orchestrator, Outcome, Trace
from multitab.ledger import Ledger

from test_multitab import FakeTabs, make_llm, reply, run


class LabelledTabs(FakeTabs):
    """FakeTabs whose refs starting with `cart` are Add to Cart buttons."""

    async def element_label(self, tab_id, ref):
        return "Add to Cart" if str(ref).startswith("cart") else "Search"


def test_binding_refuses_actions_in_a_tab_owned_by_another_row():
    ledger = Ledger(["A", "B"])
    assert ledger.check_action(1, "tab-2") is None and ledger.rows[0].tab == "tab-2"
    assert "bound to row 1" in ledger.check_action(2, "tab-2")
    assert "needs `item`" in ledger.check_action(None, "tab-3")
    ledger.update(1, "done", result="$3")
    assert ledger.check_action(2, "tab-2") is None  # A finished row releases its tab.
    assert ledger.stats.bind_blocks == 2


def test_gate_and_guard_and_ablations():
    ledger = Ledger(["A", "B"])
    ledger.update(1, "done", result="x")
    assert "2 (not started)" in ledger.check_submit()
    assert "reason" in ledger.update(2, "impossible")
    ledger.update(2, "impossible", result="out of stock")
    assert ledger.check_submit() is None
    ledger.record_write(1)
    assert "confirm_repeat" in ledger.check_write(1, confirm=False)
    assert ledger.check_write(1, confirm=True) is None
    free = Ledger.from_condition(["A"], "multitab_ledger_nogate")
    assert free.check_submit() is None and free.bind and free.guard
    assert not Ledger.from_condition(["A"], "orchestrated_ledger_noguard").guard
    loose = Ledger.from_condition(["A"], "multitab_ledger_nobind")
    assert loose.check_action(None, "tab-1") is None


def test_agent_with_ledger_blocks_early_submit_and_duplicate_write(tmp_path):
    llm, client = make_llm(tmp_path, [
        reply(("click", {"ref": "cart1", "item": 1})),
        reply(("click", {"ref": "cart1", "item": 1})),  # Duplicate write: refused.
        reply(("submit_answer", {"answer": "[1]"})),  # Row 2 still open: refused.
        reply(("ledger_update", {"item": 1, "status": "done", "result": "added"}),
              ("ledger_update", {"item": 2, "status": "impossible", "result": "not found"})),
        reply(("submit_answer", {"answer": "[1]"})),
    ])
    tabs = LabelledTabs(delay=0)
    ledger = Ledger(["Product A", "Product B"])
    agent = BrowserAgent(llm, "deepseek-flash", tabs, "http://localhost:7770/", max_turns=8, multitab=True, ledger=ledger)
    outcome = run(agent.run("task"))
    assert outcome.status == "submitted"
    assert [entry[1] for entry in tabs.log] == ["click"]  # The repeat never reached the browser.
    assert ledger.stats.guard_blocks == 1 and ledger.stats.gate_blocks == 1 and ledger.rows[0].writes == 1
    names = {t["function"]["name"] for t in agent.tools}
    assert "ledger_update" in names
    assert "Subtask ledger" in client.requests[0][-1]["content"]


def test_orchestrator_ledger_marks_rows_and_guards_redispatch(tmp_path):
    llm, _ = make_llm(tmp_path, [
        reply(("dispatch", {"subtasks": ["add A", "add B"]})),  # Missing items: refused.
        reply(("dispatch", {"subtasks": ["add A", "add B"], "items": [1, 2]})),
        reply(("dispatch", {"subtasks": ["add A again"], "items": [1]})),  # Guarded.
        reply(("submit_answer", {"answer": "[1, 2]"})),
    ])

    async def subagent(text, index):
        return Outcome("submitted", f"done: {text}", Trace(), [])

    ledger = Ledger(["A", "B"])
    orchestrator = Orchestrator(llm, "deepseek-flash", subagent, ledger=ledger, writes=True)
    outcome = run(orchestrator.run("task"))
    assert outcome.status == "submitted"
    assert [c["subtask"] for c in orchestrator.children] == ["add A", "add B"]
    assert [r.status for r in ledger.rows] == ["done", "done"]
    assert ledger.stats.bind_blocks == 1 and ledger.stats.guard_blocks == 1
    assert json.loads(json.dumps(ledger.summary()))["mechanisms"] == {"bind": True, "gate": True, "guard": True}
