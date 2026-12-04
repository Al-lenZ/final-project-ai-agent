"""End-to-end smoke test on the real local shop with a scripted fake model (no API cost).

The scripted policy plays the oracle: it opens each product URL (one tab per product in the
multitab condition), reads refs from the real observations, clicks Add to Cart for write
tasks, and submits the ground truth for read tasks. A pass means the browser layer, login
header, observations, refs, and checkers all work together.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys

from playwright.async_api import async_playwright

from multitab import run as runner
from multitab.tasks import TaskInstance
from sameweights.llm import LLM, BudgetLedger
from sameweights.providers import PROVIDERS


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def model_dump(self):
        return self.data


def tool_reply(calls):
    return {
        "model": "scripted",
        "choices": [{"finish_reason": "tool_calls", "message": {"content": "", "tool_calls": [
            {"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
            for i, (n, a) in enumerate(calls)
        ]}}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0},
    }


class ScriptedClient:
    def __init__(self, task: TaskInstance, multitab: bool):
        self.task, self.multitab = task, multitab
        self.chat = self.completions = self
        self.stage = 0
        self.max_prompt_chars = 0

    async def create(self, **kwargs):
        messages = kwargs["messages"]
        self.max_prompt_chars = max(self.max_prompt_chars, len(json.dumps(messages)))
        products = self.task.products
        last = messages[-1]["content"] if messages[-1]["role"] == "user" else ""
        self.stage += 1
        if self.task.kind == "read":
            if self.stage == 1:
                if self.multitab:
                    return FakeResponse(tool_reply([("open_tab", {"url": p["url"]}) for p in products]))
                return FakeResponse(tool_reply([("goto", {"url": products[0]["url"]})]))
            answer = {str(i): p["price"] for i, p in enumerate(products, 1)}
            return FakeResponse(tool_reply([("submit_answer", {"answer": json.dumps(answer)})]))
        # Write: open products, then click every Add to Cart ref seen in the latest observations.
        if self.stage == 1:
            return FakeResponse(tool_reply([("open_tab", {"url": p["url"]}) for p in products]))
        if self.stage == 2:
            calls = []
            for tab_id, block in re.findall(r"\[(tab-\d+)\][^\n]*\n(.*?)(?=\n\[tab-\d+\]|\Z)", last, re.S):
                match = re.search(r'button "Add to Cart" \[ref=([a-z0-9]+)\]', block)
                if match and tab_id != "tab-1":
                    calls.append(("click", {"ref": match.group(1), "tab": tab_id}))
            return FakeResponse(tool_reply(calls))
        return FakeResponse(tool_reply([("submit_answer", {"answer": json.dumps(list(range(1, len(products) + 1)))})]))


async def main(n: int) -> None:
    tasks = [t for t in runner.load_tasks(runner.TASKS_PATH) if t.n == n and t.similarity == "diverse" and t.seed == 0]
    ledger = BudgetLedger(runner.Path("results/smoke_ledger.jsonl"), {"sail": 0.0})
    ok = True
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome", headless=True)
        for task in tasks:
            for condition in (["sequential", "multitab"] if task.kind == "read" else ["multitab"]):
                if task.kind == "read" and condition == "sequential" and n > 1:
                    continue  # The scripted sequential policy only reads one product.
                client = ScriptedClient(task, condition == "multitab")
                # Zero-price ledger entries: the fake responses report zero usage.
                llm = LLM(PROVIDERS["sail"], client, BudgetLedger(runner.Path("results/smoke_ledger.jsonl"), {"sail": 1.0}))
                record = await runner.run_episode(browser, llm, task, condition, "deepseek-flash", 0, 8)
                check = record["check"]
                print(json.dumps({
                    "task": task.id, "condition": condition, "status": record["status"],
                    "success": check["success"], "recall": check["recall"],
                    "duplicates": check.get("duplicate_units"), "wall_s": record["wall_s"],
                    "tabs": record["tabs_opened"], "actions": record["trace"]["browser_actions"],
                    "action_errors": record["trace"]["action_errors"],
                    "max_prompt_tokens_est": client.max_prompt_chars // 4,
                }))
                ok &= check["success"]
        await browser.close()
    print("ALL PASSED" if ok else "SOME FAILED")


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 2))
