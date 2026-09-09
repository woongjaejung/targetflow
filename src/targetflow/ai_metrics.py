"""Deterministic local metrics for AI evaluation runs."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def estimate_cost(usage: dict | None, rates: dict) -> float | None:
    if not isinstance(usage, dict) or not isinstance(rates, dict):
        return None
    values = [rates.get(key) for key in ("input", "cached_input", "output")]
    if any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
        for value in values
    ):
        return None
    input_tokens, output_tokens = (
        _count(usage.get("input_tokens")),
        _count(usage.get("output_tokens")),
    )
    details_in, details_out = (
        usage.get("input_tokens_details"),
        usage.get("output_tokens_details"),
    )
    if not isinstance(details_in, dict) or not isinstance(details_out, dict):
        return None
    cached = _count(details_in.get("cached_tokens"))
    write = _count(details_in.get("cache_write_tokens"))
    reasoning = _count(details_out.get("reasoning_tokens"))
    if (
        None in (input_tokens, output_tokens, cached, write, reasoning)
        or cached + write > input_tokens
        or reasoning > output_tokens
    ):
        return None
    write_rate = rates.get("cache_write")
    if write and (
        not isinstance(write_rate, (int, float))
        or isinstance(write_rate, bool)
        or not math.isfinite(write_rate)
        or write_rate < 0
    ):
        return None
    return round(
        (
            (input_tokens - cached - write) * values[0]
            + cached * values[1]
            + (write * write_rate if write else 0)
            + output_tokens * values[2]
        )
        / 1_000_000,
        12,
    )


def summarize(runs: list[dict]) -> list[dict]:
    keys = (
        "model",
        "effort",
        "max_output_tokens",
        "case_fingerprint",
        "locale",
        "prompt_version",
        "pricing_version",
        "mode",
    )
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for run in runs:
        if isinstance(run, dict):
            groups[tuple(run.get(key) for key in keys)].append(run)
    output = []
    for group, items in groups.items():
        costs = [
            item.get("estimated_cost_usd")
            for item in items
            if isinstance(item.get("estimated_cost_usd"), (int, float))
            and not isinstance(item.get("estimated_cost_usd"), bool)
            and math.isfinite(item.get("estimated_cost_usd"))
            and item.get("estimated_cost_usd") >= 0
        ]
        latencies = sorted(
            item["latency_ms"]
            for item in items
            if isinstance(item.get("latency_ms"), (int, float))
            and not isinstance(item.get("latency_ms"), bool)
            and math.isfinite(item["latency_ms"])
            and item["latency_ms"] >= 0
        )
        totals = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_tokens": 0,
            "reasoning_tokens": 0,
            "cache_write_tokens": 0,
        }
        samples = 0
        for item in items:
            usage = item.get("usage")
            if isinstance(usage, dict):
                values = [_count(usage.get(k)) for k in ("input_tokens", "output_tokens")]
                di, do = (
                    usage.get("input_tokens_details"),
                    usage.get("output_tokens_details"),
                )
                cached = (
                    None
                    if isinstance(di, dict) and "cached_tokens" not in di
                    else (_count(di.get("cached_tokens")) if isinstance(di, dict) else None)
                )
                write = (
                    None
                    if isinstance(di, dict) and "cache_write_tokens" not in di
                    else (_count(di.get("cache_write_tokens")) if isinstance(di, dict) else None)
                )
                reasoning = (
                    None
                    if isinstance(do, dict) and "reasoning_tokens" not in do
                    else (_count(do.get("reasoning_tokens")) if isinstance(do, dict) else None)
                )
                if (
                    None not in (*values, cached, write, reasoning)
                    and cached + write <= values[0]
                    and reasoning <= values[1]
                ):
                    samples += 1
                    for key, value in zip(totals, (*values, cached, reasoning, write), strict=True):
                        totals[key] += value
        p50 = latencies[math.ceil(0.5 * len(latencies)) - 1] if latencies else None
        p95 = latencies[math.ceil(0.95 * len(latencies)) - 1] if latencies else None
        row = dict(zip(keys, group, strict=True))
        row.update(
            {
                "attempts": len(items),
                "completed": sum(i.get("status") == "completed" for i in items),
                "structurally_valid": sum(
                    i.get("status") == "completed" and i.get("validation_passed") is True
                    for i in items
                ),
                "cost_known_count": len(costs),
                "estimated_cost_usd": round(sum(costs), 12) if costs else None,
                "latency_samples": len(latencies),
                "p50_latency_ms": p50,
                "p95_latency_ms": p95,
                **totals,
                "token_usage_samples": samples,
            }
        )
        output.append(row)
    return output
