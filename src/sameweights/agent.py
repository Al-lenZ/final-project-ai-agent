"""Single-tool-per-turn agent for TextCraft with two tool-calling protocols.

- `native`: tools go through the provider's `tools` field, so the provider's
  template and tool-call parser are in the path.
- `xml`: tools are plain text and we parse `<tool>...</tool>` ourselves (same format
  as Assignment 3), which takes the provider's parser out of the path.
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import asdict, dataclass, field

from sameweights.llm import LLM, BudgetExceeded, InfraError
from sameweights.textcraft.base import INVALID_ACTION_MSG
from sameweights.textcraft.env import TOOL_DOCS, TextCraftEnv
from sameweights.textcraft.types import Task, ToolCall

TOOL_RE = re.compile(r"<tool>\s*([A-Za-z_][A-Za-z0-9_]*)\s*\((.*?)\)\s*</tool>", re.DOTALL)

XML_SYSTEM = f"""\
You are Scotty, an agent that solves tasks by calling tools.

Rules:
- For tool calling, issue exactly one tool call inside <tool> ... </tool>, written with
  Python-style arguments, e.g. <tool>view_inventory()</tool>.
- Output nothing after the tool call.

Tools available in this environment:
{TOOL_DOCS}
"""

NATIVE_SYSTEM = """\
You are Scotty, an agent that solves tasks by calling tools.

Rules:
- Call exactly one tool per turn, using the provided function tools.
- Ingredient counts must match the recipe scaled by the number of crafts, exactly,
  with no extra items. Raw materials only come from the initial inventory.
- You MUST call finish once the target items are crafted.
"""

NATIVE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "craft",
            "description": (
                "Craft items from your inventory. target_count must be divisible by the recipe's "
                "result_count and ingredients must match the recipe scaled by the number of crafts."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "ingredients": {
                        "type": "object",
                        "description": "Map of item name to count to consume.",
                        "additionalProperties": {"type": "integer"},
                    },
                    "target_item": {"type": "string"},
                    "target_count": {"type": "integer"},
                },
                "required": ["ingredients", "target_item", "target_count"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_info",
            "description": "Get recipes, depth, and inventory count for items.",
            "parameters": {
                "type": "object",
                "properties": {"items": {"type": "array", "items": {"type": "string"}}},
                "required": ["items"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "view_inventory",
            "description": "View your current inventory.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Complete the task once the target items are crafted.",
            "parameters": {
                "type": "object",
                "properties": {"message": {"type": "string"}},
                "required": ["message"],
            },
        },
    },
]


def parse_xml_tool_call(text: str) -> ToolCall | None:
    match = TOOL_RE.search(text)
    if match is None:
        return None
    name, source = match.group(1), match.group(2).strip()
    if not source:
        return ToolCall(name=name, args=(), raw=match.group(0))
    try:
        args = ast.literal_eval(f"({source},)")
    except (ValueError, SyntaxError):
        return None
    return ToolCall(name=name, args=args, raw=match.group(0))


def native_to_tool_call(call: dict) -> tuple[ToolCall | None, str | None]:
    """Map a provider tool call onto the env's call shape. Returns (call, error)."""
    function = call.get("function") or {}
    name = function.get("name") or ""
    raw = function.get("arguments")
    try:
        args = json.loads(raw) if raw else {}
    except (TypeError, json.JSONDecodeError):
        return None, f"Tool arguments for '{name}' were not valid JSON."
    if not isinstance(args, dict):
        return None, f"Tool arguments for '{name}' must be a JSON object."
    if name == "craft":
        missing = {"ingredients", "target_item", "target_count"} - set(args)
        if missing:
            return None, f"craft is missing arguments: {sorted(missing)}."
        converted = (args["ingredients"], (args["target_item"], args["target_count"]))
    elif name == "get_info":
        if "items" not in args:
            return None, "get_info is missing argument: items."
        converted = (args["items"],)
    elif name == "view_inventory":
        converted = ()
    elif name == "finish":
        message = args.get("message", "")
        converted = (message,)
    else:
        return None, f"Unknown tool '{name}'."
    return ToolCall(name=name, args=converted, raw=str(raw)), None


@dataclass
class Cell:
    provider: str
    model: str
    protocol: str  # native | xml
    decoding: str  # default | pinned

    @property
    def key(self) -> str:
        return f"{self.provider}__{self.model}__{self.protocol}__{self.decoding}"


@dataclass
class EpisodeResult:
    provider: str
    model: str
    protocol: str
    decoding: str
    task_id: str
    difficulty: str
    rep: int
    status: str  # success | failed | out_of_steps | infra | budget | env_exception
    reward: float = 0.0
    steps: int = 0
    llm_calls: int = 0
    no_tool_call: int = 0  # A turn with no usable call in either protocol.
    malformed_native: int = 0  # Native call with bad JSON, bad shape, or unknown tool.
    extra_parallel_calls: int = 0
    env_rejected: int = 0  # A well-formed call the env refused (for example a wrong recipe).
    length_stops: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cost: float = 0.0
    latency_s: float = 0.0
    cache_reported: bool = False
    reasoning_returned: bool = False
    served_models: list[str] = field(default_factory=list)
    fingerprints: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _is_env_rejection(text: str) -> bool:
    return text.startswith(("Error", "Invalid call", "Unknown tool", "get_info", "view_inventory"))


async def run_episode(
    llm: LLM, task: Task, cell: Cell, rep: int, max_tokens: int = 4096
) -> tuple[EpisodeResult, list[dict]]:
    env = TextCraftEnv(task)
    result = EpisodeResult(
        provider=cell.provider,
        model=cell.model,
        protocol=cell.protocol,
        decoding=cell.decoding,
        task_id=task.id,
        difficulty=str(task.info.get("difficulty")),
        rep=rep,
        status="failed",
    )
    observation = await env.reset()
    system = NATIVE_SYSTEM if cell.protocol == "native" else XML_SYSTEM
    tools = NATIVE_TOOLS if cell.protocol == "native" else None
    messages: list[dict] = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"Task: {task.goal}\n{observation.text}"},
    ]

    done = False
    while not done:
        try:
            reply = await llm.chat(
                cell.model,
                messages,
                tools=tools,
                decoding=cell.decoding,
                max_tokens=max_tokens,
                tag=cell.key,
            )
        except InfraError as exc:
            result.status, result.error = "infra", str(exc)
            return result, messages
        except BudgetExceeded as exc:
            result.status, result.error = "budget", str(exc)
            return result, messages

        result.llm_calls += 1
        result.input_tokens += reply.input_tokens
        result.cached_tokens += reply.cached_tokens
        result.output_tokens += reply.output_tokens
        result.reasoning_tokens += reply.reasoning_tokens
        result.cost += reply.cost
        result.latency_s += reply.latency_s
        result.cache_reported = result.cache_reported or reply.cache_reported
        result.reasoning_returned = result.reasoning_returned or bool(reply.reasoning)
        if reply.finish_reason == "length":
            result.length_stops += 1
        if reply.served_model and reply.served_model not in result.served_models:
            result.served_models.append(reply.served_model)
        if reply.system_fingerprint and reply.system_fingerprint not in result.fingerprints:
            result.fingerprints.append(reply.system_fingerprint)

        assistant: dict = {"role": "assistant", "content": reply.content}
        if reply.reasoning:
            assistant["reasoning_content"] = reply.reasoning
        if cell.protocol == "native" and reply.tool_calls:
            assistant["tool_calls"] = [
                {"id": c.get("id"), "type": "function", "function": c.get("function")}
                for c in reply.tool_calls
            ]
        messages.append(assistant)

        # Pick the one call to execute this turn.
        call: ToolCall | None = None
        problem: str | None = None
        if cell.protocol == "xml":
            call = parse_xml_tool_call(reply.content)
            if call is None:
                result.no_tool_call += 1
        elif not reply.tool_calls:
            result.no_tool_call += 1
        else:
            call, problem = native_to_tool_call(reply.tool_calls[0])
            if problem:
                result.malformed_native += 1
            result.extra_parallel_calls += len(reply.tool_calls) - 1

        try:
            observation = await env.step(call)
        except (TypeError, ValueError, AttributeError) as exc:
            # A3 hit `unhashable type: 'dict'` on malformed arguments. Count it as a failure.
            result.status, result.error = "env_exception", f"{type(exc).__name__}: {exc}"
            return result, messages
        result.steps += 1
        done = observation.done

        text = observation.text
        if call is None:
            text = (problem or INVALID_ACTION_MSG) + text.removeprefix(INVALID_ACTION_MSG)
        elif _is_env_rejection(text):
            result.env_rejected += 1

        if cell.protocol == "native" and reply.tool_calls:
            for index, tool_call in enumerate(reply.tool_calls):
                content = text if index == 0 else "Ignored: call exactly one tool per turn."
                messages.append({"role": "tool", "tool_call_id": tool_call.get("id"), "content": content})
        else:
            messages.append({"role": "user", "content": text})

    result.reward = observation.reward
    if observation.reward >= 1.0:
        result.status = "success"
    elif observation.text.endswith("(Out of steps.)"):
        result.status = "out_of_steps"
    return result, messages
