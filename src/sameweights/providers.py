"""Provider endpoints, model ID pairs, and prices.

Prices are USD per 1M tokens, copied on 2026-11-03 from:
  - https://docs.sailresearch.com/pricing (the `balanced` window)
  - https://fireworks.ai/pricing (Standard serverless)
They are only used for budget control; check them against the dashboards.

Existing Sail routes pin the `balanced` window; the Qwen flex-only route overrides it.
Sail defaults to `balanced` when
custom tools are present and `asap` otherwise, so leaving the window unset would
give the native-tool and XML arms different scheduling.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Price:
    input: float
    cached: float
    output: float


@dataclass(frozen=True)
class ModelRoute:
    model_id: str
    price: Price
    confirmed_id: bool = True  # False: the ID is a guess until the probe confirms it.
    completion_window: str | None = None


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    key_env: str
    max_tokens_param: str
    extra_headers: dict[str, str] = field(default_factory=dict)

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.key_env) or None


PROVIDERS: dict[str, Provider] = {
    "sail": Provider(
        name="sail",
        base_url="https://api.sailresearch.com/v1",
        key_env="SAIL_API_KEY",
        # Sail's Chat Completions rejects `max_tokens`.
        max_tokens_param="max_completion_tokens",
        extra_headers={"X-Sail-Completion-Window": "balanced"},
    ),
    "fireworks": Provider(
        name="fireworks",
        base_url="https://api.fireworks.ai/inference/v1",
        key_env="FIREWORKS_API_KEY",
        max_tokens_param="max_tokens",
    ),
}

MODELS: dict[str, dict[str, ModelRoute]] = {
    # Runtime GET /v1/models metadata checked 2026-11-11: flex is its only tier.
    "qwen": {
        "sail": ModelRoute("Qwen/Qwen3.6-35B-A3B", Price(0.05, 0.02, 0.40), completion_window="flex"),
    },
    "deepseek-flash": {
        "sail": ModelRoute("deepseek-ai/DeepSeek-V4.1-Flash-1017", Price(0.07, 0.005, 0.22)),
        "fireworks": ModelRoute(
            "accounts/fireworks/models/deepseek-v4p1-flash-1017", Price(0.30, 0.006, 1.20)
        ),
    },
    "glm-flash": {
        "sail": ModelRoute("zai-org/GLM-5.3-Flash", Price(0.08, 0.02, 0.28)),
        "fireworks": ModelRoute("accounts/fireworks/models/glm-5p3-flash", Price(0.15, 0.03, 0.50)),
    },
    "glm": {
        "sail": ModelRoute("zai-org/GLM-5.3", Price(0.50, 0.12, 2.50)),
        "fireworks": ModelRoute(
            "accounts/fireworks/models/glm-5p3", Price(1.40, 0.26, 4.40), confirmed_id=False
        ),
    },
    # Weaker comparison model for the multi-tab study (Sail only, `balanced` prices).
    "gemma-12b": {
        "sail": ModelRoute("google/gemma-4-12B-it", Price(0.10, 0.07, 2.00)),
    },
    "kimi": {
        "sail": ModelRoute("moonshotai/Kimi-K3", Price(1.20, 0.15, 8.00)),
        "fireworks": ModelRoute(
            "accounts/fireworks/models/kimi-k3", Price(3.00, 0.30, 15.00), confirmed_id=False
        ),
    },
}

# Pinned decoding arm. Temperature 0.6 is a mid-range agent setting, not a tuned value.
PINNED_DECODING = {"temperature": 0.6, "top_p": 1.0}


def cost_usd(price: Price, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    """Cost of a call. `cached_tokens` is a subset of `input_tokens`."""
    cached = min(cached_tokens, input_tokens)
    return (
        (input_tokens - cached) * price.input + cached * price.cached + output_tokens * price.output
    ) / 1_000_000
