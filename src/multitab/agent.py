"""Agents for the three conditions.

- `sequential`: one tab, one tool call per turn.
- `multitab`: one agent, one context window, many tabs. It may issue several tool calls in
  one turn; calls on different tabs run concurrently and calls on one tab run in order.
- `orchestrated`: a planner LLM dispatches self-contained subtasks to sequential sub-agents,
  each with its own tab and its own context window, then merges their reports.

Held constant across conditions: model, observation format, browser action set (apart from
the tab tools), per-subtask turn budget, and decoding. Only the latest observation of each
tab is kept in the prompt; older ones are replaced with a short marker in every condition.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Awaitable, Callable

from sameweights.llm import LLM, BudgetExceeded, InfraError
from multitab.browser import ActionError, TabManager
from multitab.ledger import WRITE_CONTROL, Ledger

MAX_ACTIONS_PER_TURN = 8

SEQUENTIAL_SYSTEM = """\
You are a web agent operating a web browser on a local test shopping website.
Each observation shows a page's accessibility tree. Interactive elements carry refs such as
[ref=e97]. A ref is only valid in the latest observation of its own page.
Rules:
- Call exactly one tool per turn.
- Use the site's own search and pages to find information. Do not guess values.
- When you are done, call submit_answer once, in exactly the format the task asks for.
"""

SEQUENTIAL_BATCH_SYSTEM = SEQUENTIAL_SYSTEM.replace(
    "- Call exactly one tool per turn.",
    "- You may call up to 8 tools per turn. All actions run in order in your ONE tab.\n"
    "- Batch actions when their arguments are already known. You receive a new observation only after\n"
    "  the batch finishes; do not use an old element ref after navigating to another page.",
)

MULTITAB_SYSTEM = """\
You are a web agent operating a web browser on a local test shopping website.
Each observation shows a page's accessibility tree. Interactive elements carry refs such as
[ref=e97]. A ref is only valid in the latest observation of the same tab.
You can work in several browser tabs at once:
- open_tab opens a new tab; every browser action takes a `tab` argument (default: current tab).
- You may call several tools in one turn. Calls on different tabs run at the same time;
  calls on the same tab run in the order given. At most 8 calls per turn.
- After each turn you see fresh observations of the tabs you acted on, plus the tab list.
Rules:
- Use the site's own search and pages to find information. Do not guess values.
- When you are done, call submit_answer once, in exactly the format the task asks for.
"""

# Encouraged-parallel variant: identical tools and limits, one extra paragraph of guidance.
PARALLEL_GUIDANCE = """\
Work in parallel whenever parts of the task are independent of each other:
- Open one tab per independent item early, in a single turn (several open_tab calls).
- In each later turn, issue the next action for every tab that is waiting, in the same turn,
  instead of finishing one item before starting the next.
- Keep track of which tab holds which item.
"""
MULTITAB_PARALLEL_SYSTEM = MULTITAB_SYSTEM.replace("Rules:\n", PARALLEL_GUIDANCE + "Rules:\n", 1)

# Identical prompt in all four mechanism cells; execution order is a harness toggle.
MECHANISM_SYSTEM = MULTITAB_PARALLEL_SYSTEM.replace(
    "- You may call several tools in one turn. Calls on different tabs run at the same time;\n"
    "  calls on the same tab run in the order given. At most 8 calls per turn.",
    "- You may call several tools in one turn. Calls on the same tab run in order;\n"
    "  cross-tab execution order is unspecified. At most 8 calls per turn.",
).replace('Work in parallel whenever', 'Batch actions whenever')
MECHANISM_SETTINGS = {
    'mechanism_retain_serial': (True, False),
    'mechanism_retain_parallel': (True, True),
    'mechanism_current_serial': (False, False),
    'mechanism_current_parallel': (False, True),
}

ORCHESTRATOR_SYSTEM = """\
You coordinate browser sub-agents that work on a local test shopping website.
You cannot browse yourself. Use dispatch to run sub-agents in parallel: give one
instruction per subtask. Each sub-agent gets its own browser tab, sees only its own
instruction, and reports back a short answer, so each instruction must be self-contained
(include product names, quantities, and the exact information to report).
After you have the reports, combine them and call submit_answer once, in exactly the
format the task asks for. You may dispatch again to retry failed subtasks.
"""

LEDGER_GUIDANCE = """A subtask ledger kept by the harness is shown at the top of every observation, one row per subtask.
- Every browser action must include `item`: the number of the ledger row it works on. A row is bound
  to the tab of its first action; an action in a tab bound to another unfinished row is refused.
- Record progress with ledger_update: mark a row done with its result, or impossible with a reason.
- submit_answer is refused until every row is done or impossible.
- A second state-changing action (for example Add to Cart or Post) for a row that already has one is
  refused unless you set confirm_repeat=true.
"""

ORCHESTRATOR_LEDGER_GUIDANCE = """
A subtask ledger kept by the harness has one row per subtask of the task and is shown after every dispatch.
- dispatch takes `items`: the ledger row of each subtask, in the same order as `subtasks`.
- A row is marked done with its sub-agent's report when that sub-agent finishes; fix it with ledger_update if the
  report is wrong, or mark the row impossible with a reason.
- submit_answer is refused until every row is done or impossible.
- Dispatching a row again after its sub-agent already made changes on the site (for example added to the cart) is
  refused unless you set confirm_repeat=true.
"""

SUBAGENT_SUFFIX = "\nYou are a sub-agent. When done, call submit_answer with a short plain-text report of the result."


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


def browser_tools(with_tab: bool) -> list[dict]:
    tab = {"tab": {"type": "string", "description": "Tab ID such as tab-2. Defaults to the current tab."}} if with_tab else {}
    return [
        _fn("click", "Click an element by its ref.", {"ref": {"type": "string"}, **tab}, ["ref"]),
        _fn(
            "type_text",
            "Type text into an input by ref, replacing its content. Set submit=true to press Enter afterwards.",
            {"ref": {"type": "string"}, "text": {"type": "string"}, "submit": {"type": "boolean"}, **tab},
            ["ref", "text"],
        ),
        _fn(
            "select_option",
            "Choose an option in a dropdown by ref.",
            {"ref": {"type": "string"}, "option": {"type": "string"}, **tab},
            ["ref", "option"],
        ),
        _fn("goto", "Open a URL on the test site.", {"url": {"type": "string"}, **tab}, ["url"]),
        _fn("go_back", "Go back to the previous page.", {**tab}, []),
    ]


TAB_TOOLS = [
    _fn("open_tab", "Open a new tab, optionally at a URL, and make it current.", {"url": {"type": "string"}}, []),
    _fn("switch_tab", "Make another open tab current.", {"tab": {"type": "string"}}, ["tab"]),
    _fn("close_tab", "Close a tab.", {"tab": {"type": "string"}}, ["tab"]),
    _fn("list_tabs", "List open tabs with their titles and URLs.", {}, []),
]

SUBMIT_TOOL = _fn(
    "submit_answer",
    "Finish the task and give the final answer.",
    {"answer": {"type": "string", "description": "The final answer in the format the task asks for."}},
    ["answer"],
)

DISPATCH_TOOL = _fn(
    "dispatch",
    "Run one sub-agent per subtask, all in parallel, and return their reports.",
    {"subtasks": {"type": "array", "items": {"type": "string"}, "description": "Self-contained instructions."}},
    ["subtasks"],
)

BROWSER_ACTIONS = {"click", "type_text", "select_option", "goto", "go_back"}

LEDGER_DISPATCH_TOOL = _fn(
    "dispatch",
    "Run one sub-agent per subtask, all in parallel, and return their reports.",
    {
        "subtasks": {"type": "array", "items": {"type": "string"}, "description": "Self-contained instructions."},
        "items": {"type": "array", "items": {"type": "integer"}, "description": "Ledger row of each subtask."},
        "confirm_repeat": {"type": "boolean", "description": "Allow re-running rows that already changed the site."},
    },
    ["subtasks", "items"],
)

LEDGER_TOOL = _fn(
    "ledger_update",
    "Update a row of the subtask ledger.",
    {
        "item": {"type": "integer", "description": "Ledger row number."},
        "status": {"type": "string", "enum": ["in progress", "done", "impossible"]},
        "result": {"type": "string", "description": "The row's result, or the reason it is impossible."},
    },
    ["item"],
)


def ledger_browser_tools(tools: list[dict]) -> list[dict]:
    """Same browser tools plus `item` (and `confirm_repeat` on click)."""
    out = []
    for tool in tools:
        tool = json.loads(json.dumps(tool))
        props = tool["function"]["parameters"]["properties"]
        props["item"] = {"type": "integer", "description": "Ledger row this action works on."}
        if tool["function"]["name"] == "click":
            props["confirm_repeat"] = {"type": "boolean", "description": "Allow a repeated write for this row."}
        out.append(tool)
    return out


@dataclass
class Trace:
    """Counters and an event log for one agent, summed over sub-agents by the runner."""

    llm_calls: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cost: float = 0.0
    llm_seconds: float = 0.0
    tool_calls: int = 0
    browser_actions: int = 0
    ignored_calls: int = 0
    action_errors: int = 0
    malformed_calls: int = 0
    no_call_turns: int = 0
    length_stops: int = 0  # Replies cut off at the output-token limit.
    max_parallel_actions: int = 0
    # Critical path: the time the episode would take if nothing waited on other episodes (queueing for the
    # shared LLM semaphore is excluded). Single agent: sum over turns of LLM latency + browser time.
    # Orchestrator: planner LLM latency + for each dispatch the slowest sub-agent's critical path.
    critical_s: float = 0.0
    critical_llm_s: float = 0.0  # The same path counting LLM latency only.
    browser_batch_s: float = 0.0
    observation_s: float = 0.0
    prior_tab_observations_dropped: int = 0
    prior_tab_observations_retained: int = 0
    max_concurrent_browser_actions: int = 0
    events: list[dict] = field(default_factory=list)

    def add_reply(self, reply) -> None:
        self.llm_calls += 1
        self.input_tokens += reply.input_tokens
        self.cached_tokens += reply.cached_tokens
        self.output_tokens += reply.output_tokens
        self.reasoning_tokens += reply.reasoning_tokens
        self.cost += reply.cost
        self.llm_seconds += reply.latency_s
        self.critical_s += reply.latency_s
        self.critical_llm_s += reply.latency_s
        if reply.finish_reason == "length":
            self.length_stops += 1

    def merge(self, other: "Trace", agent: str) -> None:
        """Sum counters. The critical path is not summed: the orchestrator adds the slowest sub-agent per dispatch."""
        for name in (
            "llm_calls", "input_tokens", "cached_tokens", "output_tokens", "reasoning_tokens", "cost",
            "llm_seconds", "tool_calls", "browser_actions", "ignored_calls", "action_errors",
            "malformed_calls", "no_call_turns", "length_stops", "browser_batch_s", "observation_s",
            "prior_tab_observations_dropped", "prior_tab_observations_retained",
        ):
            setattr(self, name, getattr(self, name) + getattr(other, name))
        self.max_parallel_actions = max(self.max_parallel_actions, other.max_parallel_actions)
        self.max_concurrent_browser_actions = max(self.max_concurrent_browser_actions, other.max_concurrent_browser_actions)
        self.events.extend({**event, "agent": agent} for event in other.events)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Outcome:
    status: str  # submitted | turn_limit | infra | budget
    answer: str | None
    trace: Trace
    messages: list[dict]
    error: str | None = None
    children: list[dict] = field(default_factory=list)


def _parse_args(call: dict) -> tuple[str, dict | None, str | None]:
    function = call.get("function") or {}
    name = function.get("name") or ""
    raw = function.get("arguments") or "{}"
    try:
        args = json.loads(raw)
    except json.JSONDecodeError:
        return name, None, f"Arguments for {name} were not valid JSON."
    if not isinstance(args, dict):
        return name, None, f"Arguments for {name} must be a JSON object."
    return name, args, None


def _safe_function(function: dict | None) -> dict:
    """Providers reject history whose tool-call arguments are not valid JSON (for example when
    the output was cut off at the token limit). The model still gets an error observation for
    that call; the history keeps `{}` so the next request is accepted."""
    function = dict(function or {})
    try:
        json.loads(function.get("arguments") or "{}")
    except json.JSONDecodeError:
        function["arguments"] = "{}"
    return function


def _assistant_message(reply) -> dict:
    message: dict = {"role": "assistant", "content": reply.content or ""}
    if reply.reasoning:
        message["reasoning_content"] = reply.reasoning
    if reply.tool_calls:
        message["tool_calls"] = [
            {"id": c.get("id"), "type": "function", "function": _safe_function(c.get("function"))}
            for c in reply.tool_calls
        ]
    return message


class BrowserAgent:
    """A single ReAct agent. `multitab=False` gives the sequential condition."""

    def __init__(
        self,
        llm: LLM,
        model: str,
        tabs: TabManager,
        start_url: str,
        max_turns: int,
        multitab: bool = False,
        system: str | None = None,
        max_tokens: int = 8192,
        tag: str = "",
        ledger: Ledger | None = None,
        max_actions_per_turn: int | None = None,
        max_browser_actions: int | None = None,
        retain_tab_observations: bool = True,
        parallel_tabs: bool = True,
        canonical_observation_order: bool = False,
    ):
        self.llm = llm
        self.model = model
        self.tabs = tabs
        self.ledger = ledger
        self.start_url = start_url
        self.max_turns = max_turns
        self.multitab = multitab
        self.max_actions_per_turn = max_actions_per_turn if max_actions_per_turn is not None else (
            MAX_ACTIONS_PER_TURN if multitab else 1
        )
        if not 1 <= self.max_actions_per_turn <= MAX_ACTIONS_PER_TURN:
            raise ValueError(f"max_actions_per_turn must be between 1 and {MAX_ACTIONS_PER_TURN}")
        self.max_browser_actions = max_browser_actions
        self.retain_tab_observations = retain_tab_observations
        self.parallel_tabs = parallel_tabs
        self.canonical_observation_order = canonical_observation_order
        if max_browser_actions is not None and max_browser_actions < 1:
            raise ValueError("max_browser_actions must be positive")
        self.system = system or (MULTITAB_SYSTEM if multitab else SEQUENTIAL_SYSTEM)
        self.max_tokens = max_tokens
        self.tag = tag
        self.tools = browser_tools(multitab) + (TAB_TOOLS if multitab else []) + [SUBMIT_TOOL]
        if ledger is not None:
            self.system = self.system.replace("Rules:\n", LEDGER_GUIDANCE + "Rules:\n", 1)
            self.tools = ledger_browser_tools(browser_tools(multitab)) + (TAB_TOOLS if multitab else []) + [
                LEDGER_TOOL, SUBMIT_TOOL,
            ]
        self.trace = Trace()
        self.current: str | None = None
        self.own_tabs: list[str] = []
        # Latest observation per tab: (message index, tab) -> rebuilt when superseded.
        self._obs_sections: list[dict[str, str]] = []
        self._obs_message_index: list[int] = []
        self._turn = 0
        self._active_browser_actions = 0

    # ----------------------------------------------------------------- observations --
    async def _observation_message(self, messages: list[dict], tab_ids: list[str], note: str = "") -> None:
        started = time.monotonic()
        sections: dict[str, str] = {}
        for tab_id in tab_ids:
            try:
                sections[tab_id] = await self.tabs.observe(tab_id)
            except ActionError as exc:
                sections[tab_id] = f"[{tab_id}] {exc}"
        # Supersede older observations of the same tabs.
        for index, old in zip(self._obs_message_index, self._obs_sections):
            changed = False
            unaffected = sum(tab not in sections and not text.startswith('(superseded') for tab, text in old.items())
            if self.retain_tab_observations:
                self.trace.prior_tab_observations_retained += unaffected
            else:
                self.trace.prior_tab_observations_dropped += unaffected
            for tab_id in (sections if self.retain_tab_observations else list(old)):
                if tab_id in old and not old[tab_id].startswith("(superseded"):
                    old[tab_id] = (f"(superseded: see the newer observation of {tab_id})"
                                   if self.retain_tab_observations else
                                   "(superseded: prior-round observation is not retained)")
                    changed = True
            if changed:
                messages[index]["content"] = self._render(old, messages[index].get("_note", ""))
        header = note
        if self.max_browser_actions is not None:
            header += f"\nBrowser actions remaining: {self.max_browser_actions - self.trace.browser_actions}"
        if self.ledger is not None:
            header = f"{self.ledger.render()}\n{header}"
        if self.multitab:
            header += f"\nCurrent tab: {self.current}\nOpen tabs:\n{await self.tabs.list_tabs()}"
        message = {"role": "user", "content": self._render(sections, header.strip()), "_note": header.strip()}
        messages.append(message)
        self._obs_sections.append(sections)
        self._obs_message_index.append(len(messages) - 1)
        self.trace.observation_s += time.monotonic() - started

    @staticmethod
    def _render(sections: dict[str, str], header: str) -> str:
        body = "\n\n".join(sections.values())
        return f"{header}\n\nObservation:\n{body}" if header else f"Observation:\n{body}"

    # ---------------------------------------------------------------------- actions --
    async def _run_call(self, name: str, args: dict) -> tuple[str, str | None]:
        """Execute one non-submit tool call. Returns (result text, tab touched)."""
        if name in BROWSER_ACTIONS:
            tab_id = str(args.get("tab") or self.current) if self.multitab else self.current
            is_write = False
            if self.ledger is not None:
                refusal = self.ledger.check_action(args.get("item"), tab_id)
                if refusal is None and name == "click":
                    is_write = bool(WRITE_CONTROL.search(await self.tabs.element_label(tab_id, str(args.get("ref", "")))))
                    if is_write:
                        refusal = self.ledger.check_write(args.get("item"), bool(args.get("confirm_repeat")))
                if refusal:
                    raise ActionError(refusal)
            if self.max_browser_actions is not None and self.trace.browser_actions >= self.max_browser_actions:
                raise ActionError(f"Browser action budget exhausted ({self.max_browser_actions}); submit your result.")
            self.trace.browser_actions += 1
            self._active_browser_actions += 1
            self.trace.max_concurrent_browser_actions = max(self.trace.max_concurrent_browser_actions, self._active_browser_actions)
            try:
                text = await self.tabs.act(tab_id, name, args)
            finally:
                self._active_browser_actions -= 1
            if is_write:
                self.ledger.record_write(args.get("item"))
            return text, tab_id
        if name == "ledger_update" and self.ledger is not None:
            return self.ledger.update(args.get("item"), args.get("status"), result=args.get("result")), None
        if not self.multitab:
            raise ActionError(f"Unknown tool {name!r}.")
        if name == "open_tab":
            tab_id = await self.tabs.open_tab(args.get("url"))
            self.own_tabs.append(tab_id)
            self.current = tab_id
            return f"Opened {tab_id}" + (f" at {args['url']}" if args.get("url") else ""), tab_id
        if name == "switch_tab":
            self.tabs.get(str(args.get("tab")))
            self.current = str(args["tab"])
            return f"Current tab is now {self.current}", self.current
        if name == "close_tab":
            tab_id = str(args.get("tab"))
            await self.tabs.close_tab(tab_id)
            if self.current == tab_id:
                remaining = self.tabs.open_ids()
                self.current = remaining[0] if remaining else None
            return f"Closed {tab_id}", None
        if name == "list_tabs":
            return await self.tabs.list_tabs(), None
        raise ActionError(f"Unknown tool {name!r}.")

    async def _execute(self, calls: list[tuple[str, str, dict]]) -> tuple[dict[str, str], list[str]]:
        """Run calls grouped by tab: tabs concurrently, each tab's calls in order."""
        started = time.monotonic()
        results: dict[str, str] = {}
        touched: list[str] = []

        async def run_group(items: list[tuple[str, str, dict]]) -> None:
            for call_id, name, args in items:
                started = time.monotonic()
                try:
                    text, tab_id = await self._run_call(name, args)
                    ok = True
                except ActionError as exc:
                    text, tab_id, ok = f"Error: {exc}", None, False
                    self.trace.action_errors += 1
                results[call_id] = text
                if tab_id and tab_id not in touched:
                    touched.append(tab_id)
                self.trace.events.append({
                    "turn": self._turn, "tool": name, "args": args, "tab": tab_id or args.get("tab"),
                    "ok": ok, "result": text[:300], "seconds": round(time.monotonic() - started, 3),
                })

        # Tab-control calls (open/switch/close/list) run first so later actions can use them.
        await run_group([c for c in calls if c[1] not in BROWSER_ACTIONS])
        # Then group browser actions by their resolved tab: tabs in parallel, each tab in order.
        groups: dict[str, list[tuple[str, str, dict]]] = defaultdict(list)
        for call_id, name, args in calls:
            if name in BROWSER_ACTIONS:
                tab_id = str(args.get("tab") or self.current) if self.multitab else str(self.current)
                groups[tab_id].append((call_id, name, {**args, "tab": tab_id}))
        if self.parallel_tabs:
            await asyncio.gather(*(run_group(items) for items in groups.values()))
        else:
            for items in groups.values():
                await run_group(items)
        if self.canonical_observation_order:
            order = {t: i for i, t in enumerate(self.tabs.open_ids())}
            touched.sort(key=lambda t: order.get(t, len(order)))
        self.trace.browser_batch_s += time.monotonic() - started
        return results, touched

    # ------------------------------------------------------------------------- loop --
    def _browser_time(self, started: float) -> None:
        """Add browser time (actions and observations, measured locally) to the critical path."""
        self.trace.critical_s += time.monotonic() - started

    async def run(self, task_text: str) -> Outcome:
        started = time.monotonic()
        self.current = await self.tabs.open_tab(self.start_url)
        self.own_tabs.append(self.current)
        messages: list[dict] = [{"role": "system", "content": self.system}]
        messages.append({"role": "user", "content": f"Task:\n{task_text}"})
        await self._observation_message(messages, [self.current])
        self._browser_time(started)

        for turn in range(1, self.max_turns + 1):
            self._turn = turn
            try:
                reply = await self.llm.chat(
                    self.model, _api_messages(messages), tools=self.tools, max_tokens=self.max_tokens, tag=self.tag
                )
            except InfraError as exc:
                return Outcome("infra", None, self.trace, messages, str(exc))
            except BudgetExceeded as exc:
                return Outcome("budget", None, self.trace, messages, str(exc))
            self.trace.add_reply(reply)
            messages.append(_assistant_message(reply))

            if not reply.tool_calls:
                self.trace.no_call_turns += 1
                messages.append({"role": "user", "content": "You must respond with a tool call."})
                continue

            parsed = []
            for call in reply.tool_calls:
                name, args, problem = _parse_args(call)
                parsed.append((call.get("id"), name, args, problem))
            self.trace.tool_calls += len(parsed)

            submit = next((p for p in parsed if p[1] == "submit_answer" and p[2] is not None), None)
            gate_refusal = None
            if submit is not None and self.ledger is not None:
                gate_refusal = self.ledger.check_submit()
                if gate_refusal:
                    parsed = [p if p is not submit else (p[0], p[1], None, gate_refusal) for p in parsed]
                    submit = None
            if submit is not None:
                for call_id, name, _, _ in parsed:
                    content = "Answer submitted." if call_id == submit[0] else "Ignored: the task ended with submit_answer."
                    messages.append({"role": "tool", "tool_call_id": call_id, "content": content})
                self.trace.ignored_calls += len(parsed) - 1
                answer = str(submit[2].get("answer", ""))
                self.trace.events.append({"turn": turn, "tool": "submit_answer", "args": {"answer": answer[:500]}})
                return Outcome("submitted", answer, self.trace, messages)

            limit = self.max_actions_per_turn
            runnable, responses = [], {}
            for index, (call_id, name, args, problem) in enumerate(parsed):
                if problem and problem == gate_refusal:
                    responses[call_id] = problem
                elif problem:
                    self.trace.malformed_calls += 1
                    responses[call_id] = f"Error: {problem}"
                elif index >= limit:
                    self.trace.ignored_calls += 1
                    responses[call_id] = (
                        "Ignored: call exactly one tool per turn." if limit == 1
                        else f"Ignored: at most {limit} calls per turn."
                    )
                else:
                    runnable.append((call_id, name, args))
            browser_started = time.monotonic()
            results, touched = await self._execute(runnable)
            self.trace.max_parallel_actions = max(
                self.trace.max_parallel_actions, sum(1 for _, n, _ in runnable if n in BROWSER_ACTIONS)
            )
            responses.update(results)
            for call_id, _, _, _ in parsed:
                messages.append({"role": "tool", "tool_call_id": call_id, "content": responses[call_id]})
            if not touched and self.current:
                touched = [self.current]
            remaining = self.max_turns - turn
            await self._observation_message(messages, touched, note=f"Turns left: {remaining}.")
            self._browser_time(browser_started)

        return Outcome("turn_limit", None, self.trace, messages)


def _api_messages(messages: list[dict]) -> list[dict]:
    """Strip private keys (prefixed with _), and reasoning from all but the latest assistant turn.

    Replaying every turn's reasoning made prompts grow by thousands of tokens per turn. The latest
    turn's reasoning is kept for providers that expect it next to pending tool results. The same
    rule applies in every condition.
    """
    last_assistant = max((i for i, m in enumerate(messages) if m.get("role") == "assistant"), default=-1)
    out = []
    for index, message in enumerate(messages):
        clean = {k: v for k, v in message.items() if not k.startswith("_")}
        if index != last_assistant:
            clean.pop("reasoning_content", None)
        out.append(clean)
    return out


SubagentFactory = Callable[[str, int], Awaitable[Outcome]]


class Orchestrator:
    """Planner that dispatches self-contained subtasks to parallel sequential sub-agents."""

    def __init__(
        self,
        llm: LLM,
        model: str,
        run_subagent: SubagentFactory,
        max_turns: int = 6,
        max_tokens: int = 8192,
        oracle_subtasks: list[str] | None = None,
        tag: str = "",
        ledger: Ledger | None = None,
        writes: bool = False,
        system: str | None = None,
    ):
        self.llm = llm
        self.model = model
        self.run_subagent = run_subagent
        self.ledger = ledger
        self.writes = writes  # Whether sub-agents change site state (write guard applies).
        self.system = system or ORCHESTRATOR_SYSTEM
        self.max_turns = max_turns
        self.max_tokens = max_tokens
        self.oracle_subtasks = oracle_subtasks
        self.tag = tag
        self.trace = Trace()
        self.children: list[dict] = []

    async def _ledger_dispatch(self, subtasks: list[str], items, confirm: bool) -> str:
        """Dispatch with ledger checks: row binding, write guard, and automatic row updates."""
        ledger = self.ledger
        if not isinstance(items, list) or len(items) != len(subtasks) or any(ledger.row(i) is None for i in items):
            if ledger.bind:
                ledger.stats.bind_blocks += 1
                return (f"Refused: `items` must list one ledger row (1 to {len(ledger.rows)}) per subtask, "
                        "in the same order.") + "\n\n" + ledger.render()
            items = [None] * len(subtasks)
        run, refused = [], []
        for text, item in zip(subtasks, items):
            refusal = ledger.check_write(item, confirm) if self.writes else None
            (refused if refusal else run).append((text, item, refusal))
        reports = json.loads(await self._dispatch([t for t, _, _ in run])) if run else []
        for (text, item, _), report in zip(run, reports):
            row = ledger.row(item)
            if row is None:
                continue
            row.tab = report.get("agent")
            if self.writes:
                ledger.record_write(item)
            if report["status"] == "submitted":
                ledger.update(item, "done", result=str(report["report"] or ""))
            else:
                ledger.update(item, "in progress", result=f"sub-agent ended with status {report['status']}")
        reports += [{"subtask": t, "status": "refused", "report": r} for t, _, r in refused]
        return json.dumps(reports, ensure_ascii=False) + "\n\n" + ledger.render()

    async def _dispatch(self, subtasks: list[str]) -> str:
        start = len(self.children)
        outcomes = await asyncio.gather(
            *(self.run_subagent(text, start + i) for i, text in enumerate(subtasks)), return_exceptions=True
        )
        finished = [o for o in outcomes if not isinstance(o, BaseException)]
        if finished:  # Sub-agents run concurrently: the dispatch takes as long as the slowest one.
            self.trace.critical_s += max(o.trace.critical_s for o in finished)
            self.trace.critical_llm_s += max(o.trace.critical_llm_s for o in finished)
        reports = []
        for i, (text, outcome) in enumerate(zip(subtasks, outcomes)):
            agent_name = f"sub-{start + i + 1}"
            if isinstance(outcome, BaseException):
                self.children.append({"agent": agent_name, "subtask": text, "status": "crashed", "error": repr(outcome)})
                reports.append({"subtask": text, "status": "crashed", "report": None})
                continue
            self.trace.merge(outcome.trace, agent_name)
            self.children.append({
                "agent": agent_name, "subtask": text, "status": outcome.status, "answer": outcome.answer,
                "error": outcome.error, "messages": outcome.messages,
            })
            reports.append({"subtask": text, "status": outcome.status, "report": outcome.answer, "agent": agent_name})
        self.trace.events.append({"tool": "dispatch", "subtasks": subtasks, "statuses": [r["status"] for r in reports]})
        return json.dumps(reports, ensure_ascii=False)

    async def run(self, task_text: str) -> Outcome:
        system = self.system + (ORCHESTRATOR_LEDGER_GUIDANCE if self.ledger is not None else "")
        intro = f"Task:\n{task_text}" + (f"\n\n{self.ledger.render()}" if self.ledger is not None else "")
        messages: list[dict] = [
            {"role": "system", "content": system},
            {"role": "user", "content": intro},
        ]
        if self.oracle_subtasks is not None:
            # Oracle decomposition: the split is given, the model only merges.
            reports = await self._dispatch(self.oracle_subtasks)
            messages.append({"role": "user", "content": f"Sub-agents already ran these subtasks:\n{reports}"})
        tools = [DISPATCH_TOOL, SUBMIT_TOOL] if self.ledger is None else [LEDGER_DISPATCH_TOOL, LEDGER_TOOL, SUBMIT_TOOL]
        for turn in range(1, self.max_turns + 1):
            try:
                reply = await self.llm.chat(
                    self.model, _api_messages(messages), tools=tools, max_tokens=self.max_tokens, tag=self.tag
                )
            except InfraError as exc:
                return Outcome("infra", None, self.trace, messages, str(exc), self.children)
            except BudgetExceeded as exc:
                return Outcome("budget", None, self.trace, messages, str(exc), self.children)
            self.trace.add_reply(reply)
            messages.append(_assistant_message(reply))
            if not reply.tool_calls:
                self.trace.no_call_turns += 1
                messages.append({"role": "user", "content": "You must respond with a tool call."})
                continue
            done_answer = None
            for call in reply.tool_calls:
                name, args, problem = _parse_args(call)
                self.trace.tool_calls += 1
                if problem:
                    self.trace.malformed_calls += 1
                    content = f"Error: {problem}"
                elif name == "submit_answer" and done_answer is None:
                    refusal = self.ledger.check_submit() if self.ledger is not None else None
                    if refusal:
                        content = refusal + "\n\n" + self.ledger.render()
                    else:
                        done_answer = str(args.get("answer", ""))
                        content = "Answer submitted."
                elif name == "ledger_update" and self.ledger is not None and done_answer is None:
                    content = self.ledger.update(args.get("item"), args.get("status"), result=args.get("result"))
                elif name == "dispatch" and done_answer is None:
                    subtasks = [str(s) for s in args.get("subtasks") or []][:16]
                    if not subtasks:
                        content = "Error: subtasks must be a non-empty list."
                    elif self.ledger is not None:
                        content = await self._ledger_dispatch(subtasks, args.get("items"), bool(args.get("confirm_repeat")))
                    else:
                        content = await self._dispatch(subtasks)
                else:
                    self.trace.ignored_calls += 1
                    content = "Ignored."
                messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": content})
            if done_answer is not None:
                return Outcome("submitted", done_answer, self.trace, messages, children=self.children)
        return Outcome("turn_limit", None, self.trace, messages, children=self.children)
