"""Budget-guarded chat client shared by the probes and the agent."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openai

from sameweights.providers import MODELS, PINNED_DECODING, Provider, cost_usd


class BudgetExceeded(RuntimeError):
    """A call could push a provider past its spending ceiling."""


class InfraError(RuntimeError):
    """The provider failed after retries. Not a model failure."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def redact(text: str, secrets: list[str | None]) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "<redacted>")
    return text


class BudgetLedger:
    """Per-provider spending ceiling that persists across runs.

    Before each call the worst-case cost is reserved, so concurrent calls cannot
    overshoot the ceiling. The reservation is swapped for the actual cost afterwards.
    """

    def __init__(self, path: Path, limits: dict[str, float]):
        self.path = Path(path)
        self.limits = dict(limits)
        self.spent = {name: 0.0 for name in limits}
        self.reserved = {name: 0.0 for name in limits}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self.spent[row["provider"]] = self.spent.get(row["provider"], 0.0) + row["cost"]

    def reserve(self, provider: str, amount: float) -> None:
        committed = self.spent.get(provider, 0.0) + self.reserved.get(provider, 0.0)
        limit = self.limits.get(provider, 0.0)
        if committed + amount > limit:
            raise BudgetExceeded(
                f"{provider}: spent+reserved ${committed:.4f} + ${amount:.4f} > limit ${limit:.2f}"
            )
        self.reserved[provider] = self.reserved.get(provider, 0.0) + amount

    def settle(self, provider: str, reserved: float, row: dict | None) -> None:
        self.reserved[provider] = max(0.0, self.reserved.get(provider, 0.0) - reserved)
        if row is None:
            return
        self.spent[provider] = self.spent.get(provider, 0.0) + row["cost"]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"provider": provider, **row}) + "\n")


@dataclass
class LLMResult:
    content: str
    tool_calls: list[dict]
    reasoning: str | None
    finish_reason: str | None
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    reasoning_tokens: int
    cost: float
    latency_s: float
    usage_reported: bool
    cache_reported: bool
    served_model: str | None = None
    system_fingerprint: str | None = None
    raw: dict = field(default_factory=dict)


def _message_field(message: dict, *names: str) -> Any:
    for name in names:
        value = message.get(name)
        if value:
            return value
    return None


class LLM:
    def __init__(self, provider: Provider, client: Any, ledger: BudgetLedger, concurrency: int = 8):
        self.provider = provider
        self.client = client
        self.ledger = ledger
        self.semaphore = asyncio.Semaphore(concurrency)

    async def chat(
        self,
        model_key: str,
        messages: list[dict],
        tools: list[dict] | None = None,
        decoding: str = "default",
        max_tokens: int = 4096,
        extra: dict | None = None,
        token_param: str | None = None,
        tag: str = "",
    ) -> LLMResult:
        route = MODELS[model_key][self.provider.name]
        kwargs: dict[str, Any] = {"model": route.model_id, "messages": messages}
        if max_tokens is not None:
            kwargs[token_param or self.provider.max_tokens_param] = max_tokens
        if tools:
            kwargs["tools"] = tools
        if decoding == "pinned":
            kwargs.update(PINNED_DECODING)
        if self.provider.extra_headers:
            kwargs["extra_headers"] = dict(self.provider.extra_headers)
        if route.completion_window:
            kwargs.setdefault("extra_headers", {})["X-Sail-Completion-Window"] = route.completion_window
        if extra:
            kwargs.update(extra)

        # Worst case: about 2.5 chars per token, no cache hits, every output token used.
        est_input = len(json.dumps(messages, ensure_ascii=False)) // 2 + 500
        reserve = cost_usd(route.price, est_input, 0, max_tokens or 4096)
        self.ledger.reserve(self.provider.name, reserve)
        row = None
        try:
            async with self.semaphore:
                started = time.monotonic()
                try:
                    if route.completion_window == 'flex':
                        from sameweights.background import background_completion
                        data = await background_completion(self.client, kwargs, self.ledger.path.parent / 'background', tag)
                    else:
                        response = await self.client.chat.completions.create(**kwargs)
                        data = response.model_dump()
                except openai.APIStatusError as exc:
                    raise InfraError(self._clean(exc), exc.status_code) from exc
                except openai.APIError as exc:
                    raise InfraError(self._clean(exc)) from exc
                latency = time.monotonic() - started

            usage = data.get("usage") or {}
            details = usage.get("prompt_tokens_details") or {}
            out_details = usage.get("completion_tokens_details") or {}
            usage_reported = bool(usage)
            prompt_tokens = usage.get("prompt_tokens") or 0
            cached = details.get("cached_tokens") or 0
            completion = usage.get("completion_tokens") or 0
            # Without usage data, charge the reservation so that the ceiling stays safe.
            cost = (
                cost_usd(route.price, prompt_tokens, cached, completion)
                if usage_reported
                else reserve
            )
            choice = (data.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            row = {
                "model": model_key,
                "tag": tag,
                "input": prompt_tokens,
                "cached": cached,
                "output": completion,
                "cost": cost,
                "latency_s": round(latency, 3),
                "usage_reported": usage_reported,
                "time": time.time(),
            }
            if data.get('_background_status') in ('failed', 'cancelled'):
                raise InfraError(str(data.get('_background_error') or data['_background_status'])[:600])
            return LLMResult(
                content=message.get("content") or "",
                tool_calls=message.get("tool_calls") or [],
                reasoning=_message_field(message, "reasoning_content", "reasoning"),
                finish_reason=choice.get("finish_reason"),
                input_tokens=prompt_tokens,
                cached_tokens=cached,
                output_tokens=completion,
                reasoning_tokens=out_details.get("reasoning_tokens") or 0,
                cost=cost,
                latency_s=latency,
                usage_reported=usage_reported,
                cache_reported="cached_tokens" in details,
                served_model=data.get("model"),
                system_fingerprint=data.get("system_fingerprint"),
                raw=data,
            )
        finally:
            self.ledger.settle(self.provider.name, reserve, row)

    def _clean(self, exc: Exception) -> str:
        return redact(f"{type(exc).__name__}: {exc}", [self.provider.api_key])[:600]


def make_llm(provider: Provider, ledger: BudgetLedger, concurrency: int = 8) -> LLM:
    client = openai.AsyncOpenAI(
        api_key=provider.api_key,
        base_url=provider.base_url,
        max_retries=4,
        timeout=600.0,  # `balanced` may queue, and a slow reply should not look like a failure.
    )
    return LLM(provider, client, ledger, concurrency)
