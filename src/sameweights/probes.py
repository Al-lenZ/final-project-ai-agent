"""Low-cost API probes for each provider and model pair. Writes results/spike/probes.json."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import openai
from dotenv import load_dotenv

from sameweights.agent import NATIVE_TOOLS, native_to_tool_call
from sameweights.llm import LLM, BudgetExceeded, BudgetLedger, InfraError, make_llm
from sameweights.providers import MODELS, PROVIDERS

SPIKE_DIR = Path("results/spike")
PING = [{"role": "user", "content": "Reply with the single word: ok"}]
TOOL_PROMPT = [
    {"role": "system", "content": "Call exactly one tool per turn."},
    {
        "role": "user",
        "content": (
            "Use the craft tool to make 2 of item m2_i2, consuming 2 m0_i1 and 1 m1_i1. "
            "Do not call any other tool."
        ),
    },
]
# Long enough to clear typical minimum sizes for prefix caching.
LONG_PREFIX = "Reference notes for the crafting domain. " + " ".join(
    f"Item a{i} needs {i % 7 + 1} of base b{i % 13}." for i in range(1500)
)

PARAMETER_CASES = {
    "temperature_top_p": {"temperature": 0.6, "top_p": 1.0},
    "seed": {"seed": 7},
    "stop": {"stop": ["END"]},
    "reasoning_effort_low": {"reasoning_effort": "low"},
    "logprobs": {"logprobs": True, "top_logprobs": 5},
}


async def attempt(coro) -> dict:
    try:
        reply = await coro
    except InfraError as exc:
        return {"ok": False, "status": exc.status, "error": str(exc)[:300]}
    return {
        "ok": True,
        "finish_reason": reply.finish_reason,
        "content": reply.content[:120],
        "reasoning_returned": bool(reply.reasoning),
        "input": reply.input_tokens,
        "cached": reply.cached_tokens,
        "output": reply.output_tokens,
        "reasoning_tokens": reply.reasoning_tokens,
        "cache_field_present": reply.cache_reported,
        "served_model": reply.served_model,
        "cost": reply.cost,
        "latency_s": round(reply.latency_s, 2),
        "logprobs_returned": bool((reply.raw.get("choices") or [{}])[0].get("logprobs")),
    }


async def list_models(llm: LLM) -> dict:
    try:
        page = await llm.client.models.list()
        return {"ok": True, "ids": sorted(model.id for model in page.data)}
    except openai.APIError as exc:
        return {"ok": False, "error": llm._clean(exc)}


async def probe_tool_calls(llm: LLM, model: str, trials: int) -> dict:
    outcomes = {"valid": 0, "malformed": 0, "no_call": 0, "wrong_values": 0, "infra": 0}
    examples: list[dict] = []
    for _ in range(trials):
        try:
            reply = await llm.chat(model, TOOL_PROMPT, tools=NATIVE_TOOLS, max_tokens=1500, tag="probe")
        except InfraError as exc:
            outcomes["infra"] += 1
            examples.append({"infra": str(exc)[:200]})
            continue
        if not reply.tool_calls:
            outcomes["no_call"] += 1
            examples.append({"content": reply.content[:200], "finish": reply.finish_reason})
            continue
        call, problem = native_to_tool_call(reply.tool_calls[0])
        if problem:
            outcomes["malformed"] += 1
            examples.append({"problem": problem, "raw": str(reply.tool_calls[0])[:300]})
        elif call.name == "craft" and call.args == ({"m0_i1": 2, "m1_i1": 1}, ("m2_i2", 2)):
            outcomes["valid"] += 1
        else:
            outcomes["wrong_values"] += 1
            examples.append({"raw": str(reply.tool_calls[0])[:300]})
    return {"trials": trials, **outcomes, "examples": examples[:3]}


async def probe_reasoning_roundtrip(llm: LLM, model: str) -> dict:
    """Does the provider accept reasoning_content in replayed assistant history?"""
    history = [
        {"role": "user", "content": "What is 2+2? Answer briefly."},
        {"role": "assistant", "content": "4", "reasoning_content": "2+2 equals 4."},
        {"role": "user", "content": "Add 1 to that. Answer with just the number."},
    ]
    return await attempt(llm.chat(model, history, max_tokens=800, tag="probe"))


async def probe_cache(llm: LLM, model: str, rounds: int = 3) -> list[dict]:
    messages = [
        {"role": "system", "content": LONG_PREFIX},
        {"role": "user", "content": "Reply with the single word: ok"},
    ]
    return [await attempt(llm.chat(model, messages, max_tokens=300, tag="probe")) for _ in range(rounds)]


async def probe_sail_responses_logprobs(llm: LLM, model: str) -> dict:
    """Sail documents logprobs on Responses only, so this bypasses the chat wrapper."""
    route = MODELS[model]["sail"]
    llm.ledger.reserve("sail", 0.02)
    row = None
    try:
        response = await llm.client.responses.create(
            model=route.model_id,
            input="Reply with the single word: ok",
            max_output_tokens=300,
            top_logprobs=5,
            include=["message.output_text.logprobs"],
            extra_headers=dict(llm.provider.extra_headers),
        )
        data = response.model_dump()
        usage = data.get("usage") or {}
        input_tokens, output_tokens = usage.get("input_tokens") or 0, usage.get("output_tokens") or 0
        cost = (input_tokens * route.price.input + output_tokens * route.price.output) / 1e6
        row = {"model": model, "tag": "probe-responses", "input": input_tokens, "cached": 0,
               "output": output_tokens, "cost": cost, "latency_s": 0, "usage_reported": True}
        has_logprobs = '"logprobs": [{' in json.dumps(data)
        return {"ok": True, "logprobs_returned": has_logprobs}
    except openai.APIError as exc:
        return {"ok": False, "error": llm._clean(exc)[:300]}
    finally:
        llm.ledger.settle("sail", 0.02, row)


async def probe_model(llm: LLM, model: str, tool_trials: int) -> dict:
    route = MODELS[model][llm.provider.name]
    out: dict = {"model_id": route.model_id}
    out["ping"] = await attempt(llm.chat(model, PING, max_tokens=300, tag="probe"))
    if not out["ping"]["ok"]:
        return out  # The model is unreachable, so skip spending on the rest.
    out["parameters"] = {
        name: await attempt(llm.chat(model, PING, max_tokens=300, extra=extra, tag="probe"))
        for name, extra in PARAMETER_CASES.items()
    }
    other = "max_tokens" if llm.provider.max_tokens_param != "max_tokens" else "max_completion_tokens"
    out["parameters"][f"token_param_{other}"] = await attempt(
        llm.chat(model, PING, max_tokens=300, token_param=other, tag="probe")
    )
    out["tool_calls"] = await probe_tool_calls(llm, model, tool_trials)
    out["reasoning_roundtrip"] = await probe_reasoning_roundtrip(llm, model)
    out["cache"] = await probe_cache(llm, model)
    if llm.provider.name == "sail":
        out["responses_logprobs"] = await probe_sail_responses_logprobs(llm, model)
    return out


async def main_async(args: argparse.Namespace) -> None:
    SPIKE_DIR.mkdir(parents=True, exist_ok=True)
    ledger = BudgetLedger(
        SPIKE_DIR / "ledger.jsonl", {"sail": args.budget_sail, "fireworks": args.budget_fireworks}
    )
    report: dict = {}
    for name in args.providers:
        provider = PROVIDERS[name]
        if not provider.api_key:
            report[name] = {"skipped": f"{provider.key_env} is not set"}
            print(f"[{name}] skipped: {provider.key_env} is not set")
            continue
        llm = make_llm(provider, ledger)
        section: dict = {"list_models": await list_models(llm), "models": {}}
        listed = section["list_models"].get("ids")
        print(f"[{name}] list_models ok={section['list_models']['ok']} count={len(listed or [])}")
        for model in args.models:
            print(f"[{name}] probing {model}")
            try:
                section["models"][model] = await probe_model(llm, model, args.tool_trials)
            except BudgetExceeded as exc:
                section["models"][model] = {"budget": str(exc)}
        report[name] = section
    report["spent"] = ledger.spent
    (SPIKE_DIR / "probes.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("spent:", {k: round(v, 4) for k, v in ledger.spent.items()})


def main() -> None:
    load_dotenv(".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--providers", nargs="+", default=list(PROVIDERS))
    parser.add_argument("--models", nargs="+", default=list(MODELS))
    parser.add_argument("--tool-trials", type=int, default=5)
    parser.add_argument("--budget-sail", type=float, default=3.0)
    parser.add_argument("--budget-fireworks", type=float, default=3.0)
    asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    main()
