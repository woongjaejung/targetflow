import copy
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

import targetflow.ai_config as config_module
import targetflow.ai_service as ai
from targetflow.ai_benchmark import fixture_response, prepare_case, validate_output
from targetflow.ai_config import Settings, read_settings
from targetflow.api import create_app


@pytest.fixture
def setup(tmp_path, monkeypatch):
    settings = Settings(api_key="private-test-key")
    monkeypatch.setattr(ai, "read_settings", lambda: settings)
    calls = []

    def provider(body, key):
        assert key == "private-test-key"
        calls.append(body)
        response = fixture_response(prepare_case("tcga-kras"), "en")
        response["model"] = body["model"]
        return response

    monkeypatch.setattr(ai, "call_provider", provider)
    with TestClient(create_app(tmp_path / "studies.db", workspace="local")) as client:
        yield client, settings, calls


def payload(**changes):
    return {"case_id": "tcga-kras", "request_key": "test-request-0001", **changes}


def test_run_record_cost_idempotence_and_workflow_isolation(setup):
    client, _, calls = setup
    before = client.get("/api/studies").json(), client.get("/api/proposals").json()
    first = client.post("/api/ai/runs", json=payload())
    assert first.status_code == 200, first.text
    row = first.json()
    assert row["status"] == "completed" and row["validation_passed"]
    # 500 ordinary + 100 cached + 200 cache writes, 500 output includes 100 reasoning.
    assert row["estimated_cost_usd"] == 0.000752
    assert row["latency_ms"] >= 0 and row["review_verdict"] == "pending"
    assert row["usage"]["output_tokens_details"]["reasoning_tokens"] == 100
    again = client.post("/api/ai/runs", json=payload()).json()
    assert again == row and len(calls) == 1
    assert client.post("/api/ai/runs", json=payload(effort="high")).status_code == 409
    dash = client.get("/api/ai/dashboard")
    assert "private-test-key" not in dash.text and "api_key" not in dash.text
    assert dash.json()["groups"][0]["case_id"] == "tcga-kras"
    assert dash.json()["groups"][0]["cache_write_tokens"] == 200
    assert dash.json()["budget_committed_usd"] == row["estimated_cost_usd"]
    assert before == (client.get("/api/studies").json(), client.get("/api/proposals").json())
    assert client.get("/api/requests").json() == []
    assert calls[0]["store"] is False and calls[0]["service_tier"] == "default"
    assert calls[0]["reasoning"] == {"effort": "low"}
    assert calls[0]["text"]["format"]["strict"] is True


@pytest.mark.parametrize(
    "override",
    [
        {"model": "invented"},
        {"effort": "ultra"},
        {"max_output_tokens": 10},
        {"max_output_tokens": True},
        {"case_id": "user-injected-url"},
        {"api_key": "bad"},
    ],
)
def test_rejects_invalid_parameters_before_call(setup, override):
    client, _, calls = setup
    assert client.post("/api/ai/runs", json=payload(**override)).status_code == 422
    assert not calls


def test_origin_budget_and_disabled_gates(setup):
    client, settings, calls = setup
    assert (
        client.post(
            "/api/ai/runs", json=payload(), headers={"origin": "https://evil.test"}
        ).status_code
        == 403
    )
    settings.budget_usd = 0.000001
    assert client.post("/api/ai/runs", json=payload()).status_code == 409
    settings.budget_usd = 1
    settings.enabled = False
    assert client.post("/api/ai/runs", json=payload()).status_code == 409
    assert calls == [] and client.get("/api/ai/dashboard").json()["runs"] == []


@pytest.mark.parametrize(
    "kind",
    [
        "timeout",
        "http_error",
        "invalid_json",
        "missing_usage",
        "nonfinite_usage",
        "incomplete",
        "wrong_number",
        "malformed_output",
        "unexpected_tier",
        "unexpected_model",
    ],
)
def test_failure_and_unknown_cost_are_observable(setup, monkeypatch, kind):
    client, _, _ = setup

    def provider(body, key):
        if kind == "timeout":
            raise httpx.ReadTimeout("private-test-key must not leak")
        if kind == "http_error":
            response = httpx.Response(429, request=httpx.Request("POST", "https://api.openai.com"))
            raise httpx.HTTPStatusError(
                "private-test-key", request=response.request, response=response
            )
        if kind == "invalid_json":
            raise ValueError("private-test-key")
        result = fixture_response(prepare_case("tcga-kras"), "en")
        result["model"] = body["model"]
        if kind == "nonfinite_usage":
            result["usage"]["input_tokens"] = float("nan")
        if kind == "missing_usage":
            result.pop("usage")
        if kind == "incomplete":
            result["status"] = "incomplete"
        if kind == "unexpected_tier":
            result["service_tier"] = "priority"
        if kind == "unexpected_model":
            result["model"] = "unpriced-model"
        if kind in {"wrong_number", "malformed_output"}:
            text = json.loads(result["output"][0]["content"][0]["text"])
            if kind == "wrong_number":
                text["observations"][0]["value"] = 999
            else:
                text["observations"][0]["text"] = {"unsafe": "object"}
            result["output"][0]["content"][0]["text"] = json.dumps(text)
        return result

    monkeypatch.setattr(ai, "call_provider", provider)
    response = client.post("/api/ai/runs", json=payload())
    assert response.status_code == 200
    assert "private-test-key" not in response.text
    row = response.json()
    assert row["latency_ms"] >= 0
    if kind in {
        "timeout",
        "http_error",
        "invalid_json",
        "missing_usage",
        "unexpected_tier",
        "unexpected_model",
        "nonfinite_usage",
    }:
        assert row["estimated_cost_usd"] is None
        assert client.get("/api/ai/dashboard").json()["budget_committed_usd"] == row["reserved_usd"]
    if kind in {
        "timeout",
        "http_error",
        "invalid_json",
        "incomplete",
        "wrong_number",
        "malformed_output",
    }:
        assert not row["validation_passed"]
    if kind == "malformed_output":
        assert row["output"] is None
    assert client.get("/api/requests").json() == []


def test_fixture_never_calls_provider_and_review_is_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "read_settings", lambda: Settings(api_key="", enabled=False))
    monkeypatch.setattr(ai, "call_provider", lambda *args: pytest.fail("Unexpected real API call"))
    path = tmp_path / "fixture.db"
    with TestClient(create_app(path, workspace="browser-test")) as client:
        row = client.post("/api/ai/runs", json=payload(locale="ko")).json()
        assert row["mode"] == "fixture" and row["validation_passed"]
        result = client.post(
            f"/api/ai/runs/{row['id']}/review",
            json={"verdict": "fail", "note": "The generated meaning needs further review."},
        )
        assert result.status_code == 200 and result.json()["review_verdict"] == "fail"
        assert client.get("/api/proposals").json() == []
        assert client.get("/api/requests").json() == []
    with TestClient(create_app(path, workspace="browser-test")) as client:
        rows = client.get("/api/ai/dashboard").json()["runs"]
        assert len(rows) == 1 and rows[0]["review_verdict"] == "fail"


def test_concurrent_same_key_calls_provider_once(setup, monkeypatch):
    client, _, _ = setup
    entered, release = threading.Event(), threading.Event()

    def provider(body, key):
        entered.set()
        assert release.wait(5)
        result = fixture_response(prepare_case("tcga-kras"), "en")
        result["model"] = body["model"]
        return result

    monkeypatch.setattr(ai, "call_provider", provider)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(client.post, "/api/ai/runs", json=payload())
        assert entered.wait(5)
        second = client.post("/api/ai/runs", json=payload()).json()
        assert second["status"] == "running"
        release.set()
        assert first.result().json()["id"] == second["id"]
    assert len(client.get("/api/ai/dashboard").json()["runs"]) == 1


def test_env_settings_redaction_and_precedence(tmp_path, monkeypatch):
    envfile = tmp_path / ".env"
    envfile.write_text(
        "OPENAI_API_KEY=env-secret\nOPENAI_MODEL=gpt-5.6-terra\nOPENAI_REASONING_EFFORT=medium\nOPENAI_MAX_OUTPUT_TOKENS=1234\nTARGETFLOW_AI_BUDGET_USD=2\n"
    )
    monkeypatch.setattr(config_module, "ENV_PATH", envfile)
    for key in [
        "OPENAI_API_KEY",
        "OPENAI_MODEL",
        "OPENAI_REASONING_EFFORT",
        "OPENAI_MAX_OUTPUT_TOKENS",
        "TARGETFLOW_AI_BUDGET_USD",
    ]:
        monkeypatch.delenv(key, raising=False)
    settings = read_settings()
    assert settings.api_key == "env-secret" and settings.max_output_tokens == 1234
    assert "env-secret" not in repr(settings) + json.dumps(settings.public("live"))
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.6-luna")
    assert read_settings().model == "gpt-5.6-luna"
    monkeypatch.setenv("OPENAI_MAX_OUTPUT_TOKENS", "broken-secret")
    with pytest.raises(ValueError, match="Invalid numeric"):
        read_settings()


def test_semantic_overclaim_is_not_misrepresented_as_automatically_verified():
    case = prepare_case("legacy-kras")
    response = fixture_response(case, "en")
    output = json.loads(response["output"][0]["content"][0]["text"])
    original = copy.deepcopy(output)
    output["observations"][0]["value"] = 0
    assert "numeric_or_missing_mismatch" in validate_output(output, case)
    original["observations"][0]["text"] = "This drug will cure cancer."
    assert (
        validate_output(original, case) == []
    )  # Explicitly human review, not an LLM meaning grader.
