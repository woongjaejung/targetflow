"""Server-only AI settings and dated standard, short-context price snapshot."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

PRICING_VERSION = "openai-standard-short-2026-09-09"
PRICING_URL = "https://developers.openai.com/api/docs/pricing"
PRICES = {
    "gpt-5.6-luna": {"input": 0.2, "cached_input": 0.02, "cache_write": 0.25, "output": 1.2},
    "gpt-5.6-terra": {"input": 2.0, "cached_input": 0.2, "cache_write": 2.5, "output": 12.0},
    "gpt-5.6-sol": {"input": 4.0, "cached_input": 0.4, "cache_write": 5.0, "output": 20.0},
}
EFFORTS = ["none", "low", "medium", "high", "xhigh", "max"]
ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


@dataclass(repr=False)
class Settings:
    api_key: str
    model: str = "gpt-5.6-luna"
    effort: str = "low"
    max_output_tokens: int = 2000
    budget_usd: float = 1.0
    enabled: bool = True

    def public(self, mode: str) -> dict:
        return {
            "model": self.model,
            "effort": self.effort,
            "max_output_tokens": self.max_output_tokens,
            "budget_usd": self.budget_usd,
            "ready": mode == "fixture" or (self.enabled and bool(self.api_key)),
            "enabled": self.enabled,
            "key_configured": bool(self.api_key) if mode == "live" else False,
            "mode": mode,
            "models": PRICES,
            "efforts": EFFORTS,
            "pricing_version": PRICING_VERSION,
            "pricing_url": PRICING_URL,
        }


def read_settings() -> Settings:
    # Never export secrets into process globals or return them to the browser.
    values = {**dotenv_values(ENV_PATH, interpolate=False), **os.environ}

    def value(key: str, default: str) -> str:
        return str(values.get(key) or default).strip()

    try:
        result = Settings(
            api_key=value("OPENAI_API_KEY", ""),
            model=value("OPENAI_MODEL", "gpt-5.6-luna"),
            effort=value("OPENAI_REASONING_EFFORT", "low"),
            max_output_tokens=int(value("OPENAI_MAX_OUTPUT_TOKENS", "2000")),
            budget_usd=float(value("TARGETFLOW_AI_BUDGET_USD", "1.00")),
            enabled=value("TARGETFLOW_AI_ENABLED", "true").lower() == "true",
        )
    except (TypeError, ValueError):
        raise ValueError("Invalid numeric AI setting in .env") from None
    if (
        result.model not in PRICES
        or result.effort not in EFFORTS
        or not 512 <= result.max_output_tokens <= 8000
        or not math.isfinite(result.budget_usd)
        or not 0 < result.budget_usd <= 100
    ):
        raise ValueError("AI settings are outside supported models, effort, token or budget limits")
    return result
