from targetflow.ai_metrics import estimate_cost, summarize


def test_cost_cached_and_reasoning_not_double_counted():
    assert (
        estimate_cost(
            {
                "input_tokens": 100,
                "output_tokens": 20,
                "input_tokens_details": {"cached_tokens": 40, "cache_write_tokens": 0},
                "output_tokens_details": {"reasoning_tokens": 10},
            },
            {"input": 10, "cached_input": 2, "output": 30},
        )
        == 0.00128
    )


def test_invalid_cost_and_summary_nearest_rank():
    assert (
        estimate_cost(
            {"input_tokens": True, "output_tokens": 1}, {"input": 1, "cached_input": 1, "output": 1}
        )
        is None
    )
    base = {
        "model": "m",
        "effort": "low",
        "max_output_tokens": 10,
        "case_fingerprint": "x",
        "locale": "en",
        "prompt_version": "1",
        "pricing_version": "1",
        "mode": "live",
    }
    rows = [
        {
            **base,
            "status": "completed",
            "validation_passed": True,
            "latency_ms": n,
            "usage": {
                "input_tokens": 1,
                "output_tokens": 2,
                "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                "output_tokens_details": {"reasoning_tokens": 0},
            },
            "estimated_cost_usd": 0.1,
        }
        for n in (1, 2, 9)
    ] + [{**base, "status": "failed", "latency_ms": 3}]
    result = summarize(rows)[0]
    assert (
        result["attempts"],
        result["completed"],
        result["structurally_valid"],
        result["p50_latency_ms"],
        result["p95_latency_ms"],
    ) == (4, 3, 3, 2, 9)


def test_cache_writes_and_optional_invalid_unused_write_rate():
    rates = {"input": 2, "cached_input": 0.2, "cache_write": 2.5, "output": 12}
    usage = {
        "input_tokens": 1000,
        "output_tokens": 100,
        "input_tokens_details": {"cached_tokens": 400, "cache_write_tokens": 200},
        "output_tokens_details": {"reasoning_tokens": 50},
    }
    assert estimate_cost(usage, rates) == 0.00258
    assert (
        estimate_cost(
            {
                "input_tokens": 10,
                "output_tokens": 0,
                "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                "output_tokens_details": {"reasoning_tokens": 0},
            },
            {**rates, "cache_write": "unused"},
        )
        == 0.00002
    )
    assert estimate_cost(usage, {k: v for k, v in rates.items() if k != "cache_write"}) is None


def test_bad_usage_never_becomes_free_or_known_tokens():
    rates = {"input": 2, "cached_input": 0.2, "cache_write": 2.5, "output": 12}
    invalid = [
        None,
        {},
        {"input_tokens": -1, "output_tokens": 3},
        {"input_tokens": 1, "output_tokens": 2, "input_tokens_details": None},
        {"input_tokens": 1, "output_tokens": 2, "input_tokens_details": {"cached_tokens": 2}},
        {
            "input_tokens": 1,
            "output_tokens": 2,
            "input_tokens_details": {"cached_tokens": 1, "cache_write_tokens": 1},
        },
        {"input_tokens": 1, "output_tokens": 2, "output_tokens_details": {"reasoning_tokens": 3}},
    ]
    for usage in invalid:
        assert estimate_cost(usage, rates) is None
        group = summarize([{"usage": usage, "estimated_cost_usd": float("nan")}])[0]
        assert group["token_usage_samples"] == 0 and group["estimated_cost_usd"] is None


def test_groups_do_not_mix_different_cases_or_settings():
    base = {"model": "m", "effort": "low", "case_fingerprint": "a", "locale": "en", "mode": "live"}
    runs = [
        base,
        {**base, "effort": "high"},
        {**base, "case_fingerprint": "b"},
        {**base, "locale": "ko"},
        {**base, "mode": "fixture"},
    ]
    assert len(summarize(runs)) == 5


def test_missing_usage_breakdown_stays_unknown():
    rates = {"input": 2, "cached_input": 0.2, "cache_write": 2.5, "output": 12}
    for usage in [
        {"input_tokens": 1000, "output_tokens": 100},
        {
            "input_tokens": 1000,
            "output_tokens": 100,
            "input_tokens_details": {"cached_tokens": 0},
            "output_tokens_details": {"reasoning_tokens": 0},
        },
    ]:
        assert estimate_cost(usage, rates) is None
        assert summarize([{"usage": usage}])[0]["token_usage_samples"] == 0
