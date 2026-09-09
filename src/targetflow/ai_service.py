"""Explicit, budgeted model experiments; isolated from study approval storage."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from targetflow.ai_benchmark import (
    CASES,
    PROMPT_VERSION,
    fixture_response,
    parse_response,
    prepare_case,
    request_body,
    validate_output,
)
from targetflow.ai_config import EFFORTS, PRICES, PRICING_VERSION, read_settings
from targetflow.ai_metrics import estimate_cost, summarize
from targetflow.evidence_brief import fingerprint


class RunInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case_id: str
    model: str | None = None
    effort: str | None = None
    max_output_tokens: int | None = Field(default=None, ge=512, le=8000)
    locale: Literal["en", "ko"] = "en"
    request_key: str = Field(min_length=8, max_length=100)


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdict: Literal["pass", "fail"]
    note: str = Field(min_length=10, max_length=1000)


class RunStore:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute(
            "CREATE TABLE IF NOT EXISTS ai_runs (id TEXT PRIMARY KEY, request_key TEXT UNIQUE, "
            "request_hash TEXT NOT NULL, data TEXT NOT NULL)"
        )
        conn.commit()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def list(self) -> list[dict]:
        with self.connect() as conn:
            return [
                json.loads(r[0])
                for r in conn.execute("SELECT data FROM ai_runs ORDER BY rowid DESC")
            ]

    def reserve(self, row: dict, request_hash: str, budget: float) -> tuple[dict, bool]:
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            old = conn.execute(
                "SELECT request_hash,data FROM ai_runs WHERE request_key=?", (row["request_key"],)
            ).fetchone()
            if old:
                if old["request_hash"] != request_hash:
                    raise HTTPException(409, "request_key belongs to different AI settings")
                return json.loads(old["data"]), False
            rows = [json.loads(r[0]) for r in conn.execute("SELECT data FROM ai_runs")]
            spent = budget_used(rows, row["mode"])
            if spent + row["reserved_usd"] > budget:
                raise HTTPException(409, "AI budget would be exceeded")
            conn.execute(
                "INSERT INTO ai_runs VALUES (?,?,?,?)",
                (row["id"], row["request_key"], request_hash, json.dumps(row)),
            )
        return row, True

    def save(self, row: dict) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE ai_runs SET data=? WHERE id=?", (json.dumps(row), row["id"]))

    def review(self, run_id: str, verdict: str, note: str) -> dict:
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            saved = conn.execute("SELECT data FROM ai_runs WHERE id=?", (run_id,)).fetchone()
            if not saved:
                raise HTTPException(404, "AI run not found")
            row = json.loads(saved[0])
            if row["status"] != "completed":
                raise HTTPException(409, "Only completed AI output can be reviewed")
            row.update(
                review_verdict=verdict, review_note=note, reviewed_at=datetime.now(UTC).isoformat()
            )
            conn.execute("UPDATE ai_runs SET data=? WHERE id=?", (json.dumps(row), run_id))
            return row


def budget_used(rows: list[dict], mode: str) -> float:
    return sum(
        (r["estimated_cost_usd"] if r.get("estimated_cost_usd") is not None else r["reserved_usd"])
        for r in rows
        if r["mode"] == mode
    )


def call_provider(body: dict, api_key: str) -> dict:
    # One request only. No SDK retries and no endpoint override that could leak credentials.
    with httpx.Client(timeout=90, follow_redirects=False, trust_env=False) as client:
        response = client.post(
            "https://api.openai.com/v1/responses",
            json=body,
            headers={"Authorization": f"Bearer {api_key}"},
        )
        response.raise_for_status()
        return response.json()


def create_router(path: Path, workspace: str) -> APIRouter:
    router = APIRouter(prefix="/api/ai")
    store = RunStore(path)
    mode = "fixture" if workspace == "browser-test" else "live"

    def settings():
        try:
            return read_settings()
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    @router.get("/dashboard")
    def dashboard() -> dict:
        config = settings()
        rows = store.list()
        groups = summarize(rows)
        for group in groups:
            group["case_id"] = next(
                r["case_id"] for r in rows if r["case_fingerprint"] == group["case_fingerprint"]
            )
        return {
            "config": config.public(mode),
            "cases": CASES,
            "runs": rows,
            "groups": groups,
            "budget_committed_usd": budget_used(rows, mode),
        }

    @router.post("/runs")
    def run(payload: RunInput) -> dict:
        config = settings()
        if mode == "live" and (not config.enabled or not config.api_key):
            raise HTTPException(409, "AI calls are disabled or the API key is missing")
        model = payload.model or config.model
        effort = payload.effort or config.effort
        limit = payload.max_output_tokens or config.max_output_tokens
        if model not in PRICES or effort not in EFFORTS:
            raise HTTPException(422, "Unsupported AI model or reasoning effort")
        try:
            case = prepare_case(payload.case_id)
        except ValueError:
            raise HTTPException(422, "Benchmark case or saved evidence is unavailable") from None
        except OSError:
            raise HTTPException(503, "Saved benchmark evidence is unavailable") from None
        body = request_body(case, model, effort, limit, payload.locale)
        # Conservative byte-based input allowance plus framing, not a measured token count.
        input_allowance = len(json.dumps(body, ensure_ascii=False).encode()) + 4096
        if input_allowance > 32000:
            raise HTTPException(422, "Benchmark input exceeds short-context limit")
        rates = PRICES[model].copy()
        reserved = (
            input_allowance * max(rates["input"], rates["cache_write"]) + limit * rates["output"]
        ) / 1_000_000
        request_hash = fingerprint({"body": body, "case": case["case_fingerprint"], "mode": mode})
        row = {
            "id": str(uuid.uuid4()),
            "request_key": payload.request_key,
            "created_at": datetime.now(UTC).isoformat(),
            "case_id": payload.case_id,
            "case_fingerprint": case["case_fingerprint"],
            "model": model,
            "effort": effort,
            "max_output_tokens": limit,
            "locale": payload.locale,
            "prompt_version": PROMPT_VERSION,
            "pricing_version": PRICING_VERSION,
            "rates": rates,
            "mode": mode,
            "status": "running",
            "latency_ms": None,
            "usage": None,
            "estimated_cost_usd": None,
            "reserved_usd": reserved,
            "input_token_allowance": input_allowance,
            "baseline": case["baseline"],
            "output": None,
            "validation_passed": False,
            "validation_flags": [],
            "review_verdict": "pending",
            "error_code": None,
            "returned_model": None,
            "response_id": None,
        }
        row, created = store.reserve(row, request_hash, config.budget_usd)
        if not created:
            return row
        start = time.perf_counter()
        try:
            response = (
                fixture_response(case, payload.locale)
                if mode == "fixture"
                else call_provider(body, config.api_key)
            )
            json.dumps(response, allow_nan=False)
            row["latency_ms"] = round((time.perf_counter() - start) * 1000, 3)
            row["response_id"] = response.get("id")
            row["returned_model"] = response.get("model")
            row["usage"] = response.get("usage")
            # Unexpected service tiers or model resolution must not get a guessed price.
            expected_model = response.get("model", "")
            price_matches = mode == "fixture" or (
                isinstance(expected_model, str)
                and (expected_model == model or expected_model.startswith(model + "-"))
            )
            if response.get("service_tier") == "default" and price_matches:
                row["estimated_cost_usd"] = estimate_cost(row["usage"], rates)
            output = parse_response(response)
            row["status"] = "completed" if response.get("status") == "completed" else "incomplete"
            row["validation_flags"] = validate_output(output, case)
            malformed = {"invalid_structure", "empty_text", "empty_question", "missing_limitations"}
            row["output"] = None if malformed.intersection(row["validation_flags"]) else output
            row["validation_passed"] = row["status"] == "completed" and not row["validation_flags"]
        except httpx.TimeoutException:
            row.update(status="failed", error_code="timeout_usage_unknown")
        except httpx.HTTPStatusError as error:
            row.update(status="failed", error_code=f"provider_http_{error.response.status_code}")
        except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
            # Do not persist provider exception strings: they may contain request secrets.
            row.update(status="failed", error_code="provider_response_unavailable")
        finally:
            if row["latency_ms"] is None:
                row["latency_ms"] = round((time.perf_counter() - start) * 1000, 3)
            store.save(row)
        return row

    @router.post("/runs/{run_id}/review")
    def review(run_id: str, payload: ReviewInput) -> dict:
        note = payload.note.strip()
        if len(note) < 10:
            raise HTTPException(422, "Review note requires 10 characters")
        return store.review(run_id, payload.verdict, note)

    return router
