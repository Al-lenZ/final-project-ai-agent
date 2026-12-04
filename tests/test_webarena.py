"""Offline tests for the WebArena-Verified anchor run (no browser, no LLM)."""

from __future__ import annotations

import json
from pathlib import Path

from multitab.webarena import instruction, load_tasks, parse_response, render, task_type


def test_parse_response_accepts_fences_and_surrounding_text():
    obj = {"task_type": "RETRIEVE", "status": "SUCCESS", "retrieved_data": [3]}
    assert parse_response(json.dumps(obj)) == obj
    assert parse_response("```json\n" + json.dumps(obj) + "\n```") == obj
    assert parse_response("Final answer: " + json.dumps(obj) + " done") == obj
    assert parse_response("no json here") is None
    assert parse_response(None) is None


def test_load_tasks_keeps_shopping_retrieve_and_navigate(tmp_path: Path):
    def task(i, sites, kind):
        return {"task_id": i, "sites": sites, "intent": "x", "start_urls": ["__SHOPPING__"], "intent_template_id": 1,
                "eval": [{"evaluator": "AgentResponseEvaluator", "expected": {"task_type": kind, "status": "SUCCESS"}}]}

    data = [task(1, ["shopping"], "retrieve"), task(2, ["shopping"], "mutate"), task(3, ["shopping_admin"], "retrieve"),
            task(4, ["shopping"], "navigate"), task(5, ["shopping", "reddit"], "retrieve")]
    path = tmp_path / "d.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    tasks = load_tasks(path)
    assert [t["task_id"] for t in tasks] == [1, 4]
    assert [task_type(t) for t in tasks] == ["retrieve", "navigate"]


def test_render_and_instruction():
    assert render("__SHOPPING__/a.html") == "http://localhost:7770/a.html"
    text = instruction({"intent": "Find the price"})
    assert text.startswith("Task: Find the price") and "NOT_FOUND_ERROR" in text
    assert "never the task's object on its own" in text  # Tasks that name their own object keys.
