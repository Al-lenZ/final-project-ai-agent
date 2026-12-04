"""Offline tests for the failure taxonomy (no LLM)."""

from __future__ import annotations

from multitab.failures import LABELS, auto_labels, cohen_kappa, parse_label, reached, render_trajectory


def record(per_item, kind="read", template="price_lookup", status="submitted", n=None, **check):
    products = [{"name": f"Product number {i} deluxe edition"} for i in range(len(per_item))]
    return {
        "task": {"id": "t", "template": template, "kind": kind, "n": n or len(per_item), "products": products,
                 "subtasks": [], "instruction": "do it"},
        "condition": "multitab", "model": "m", "rep": 0, "status": status, "answer": "{}",
        "check": {"per_item": per_item, **check}, "_success": False, "messages": [], "children": [],
        "trace": {"events": [{"tool": "goto", "args": {"url": "http://x/product-number-0.html"}, "ok": True,
                              "result": ""}]},
    }


def test_swap_is_cross_item_confusion():
    r = record([{"item": 1, "expected": 12.99, "got": 12.99, "correct": True},
                {"item": 2, "expected": 30.50, "got": 12.99, "correct": False}])
    assert auto_labels(r)["primary"] == "cross_item_confusion"


def test_small_integer_match_is_not_confusion():
    r = record([{"item": 1, "expected": 6, "got": 6, "correct": True},
                {"item": 2, "expected": 9, "got": 6, "correct": False}], template="count_under_price")
    assert auto_labels(r)["primary"] == "misread_value"


def test_null_answer_is_dropped_and_turn_limit_wins():
    r = record([{"item": 1, "expected": 1.5, "got": None, "correct": False}])
    assert auto_labels(r)["primary"] == "item_dropped"
    r = record([{"item": 1, "expected": 1.5, "got": None, "correct": False}], status="max_turns")
    assert auto_labels(r)["primary"] == "budget_exhausted"


def test_write_never_reached_is_dropped():
    r = record([{"item": 1, "correct": True}, {"item": 2, "correct": False}], kind="write", template="add_to_cart")
    lab = auto_labels(r)
    assert lab["primary"] == "item_dropped" and lab["items"][0]["reached"] is False


def test_reached_uses_names_and_normalizes():
    task = {"template": "price_lookup", "products": [{"name": "Downtown A&amp;P Supermarket, 1970s"}], "subtasks": []}
    assert reached(task, 0, ["Looking at downtown a&p supermarket 1970s now"])
    assert reached(task, 0, ["nothing relevant"]) is False


def test_parse_label_and_kappa():
    assert parse_label('ok {"primary": "merge_error", "secondary": ["bogus"], "evidence": "x"}')["primary"] == "merge_error"
    assert parse_label("garbage")["primary"] == "other"
    assert cohen_kappa(["a", "b", "a"], ["a", "b", "a"]) == 1.0
    assert abs(cohen_kappa(["a", "a", "b", "b"], ["a", "b", "a", "b"])) < 1e-9
    assert len(LABELS) == 11


def test_render_trajectory_has_outcome():
    r = record([{"item": 1, "expected": 1.5, "got": 2.5, "correct": False}])
    r["messages"] = [{"role": "assistant", "content": "searching", "tool_calls": [
        {"function": {"name": "goto", "arguments": '{"url": "http://x"}'}}]}]
    text = render_trajectory(r)
    assert "## Outcome" in text and "expected = 1.5" in text and "call `goto`" in text
