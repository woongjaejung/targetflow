from __future__ import annotations

import csv
import io
import json
import math
import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from targetflow.depmap_evidence import load_snapshot as load_depmap_snapshot
from targetflow.public_evidence import load_snapshot
from targetflow.study_bundle import build as build_public_bundle

DATASET_VERSION = "synthetic-lung-v1"
DISEASE = "lung_adenocarcinoma"
MAX_CSV_BYTES = 200_000
EXPECTED_COLUMNS = ["gene_id", "gene_symbol", "log2_fold_change", "padj"]

MODELS = {
    "SYN-LUAD-01": {
        "id": "SYN-LUAD-01",
        "name": "Aster-LUAD-01",
        "context": "synthetic lung adenocarcinoma model",
        "note": "Fictional model metadata for local P0 only.",
    },
    "SYN-LUAD-02": {
        "id": "SYN-LUAD-02",
        "name": "Boreal-LUAD-02",
        "context": "synthetic lung adenocarcinoma model",
        "note": "Fictional model metadata for local P0 only.",
    },
    "SYN-LUAD-03": {
        "id": "SYN-LUAD-03",
        "name": "Cinder-LUAD-03",
        "context": "synthetic lung adenocarcinoma model",
        "note": "Fictional model metadata for local P0 only.",
    },
}

FIXTURES: dict[str, dict[str, Any]] = {
    "ENSG00000133703": {
        "symbol": "KRAS",
        "association": 0.82,
        "dependency": -0.71,
        "selective": True,
        "models": ["SYN-LUAD-01", "SYN-LUAD-02"],
    },
    "ENSG00000146648": {
        "symbol": "EGFR",
        "association": 0.77,
        "dependency": -0.66,
        "selective": True,
        "models": ["SYN-LUAD-01"],
    },
    "ENSG00000105976": {
        "symbol": "MET",
        "association": 0.64,
        "dependency": -0.53,
        "selective": True,
        "models": ["SYN-LUAD-02"],
    },
    "ENSG00000141736": {
        "symbol": "ERBB2",
        "association": 0.55,
        "dependency": -0.35,
        "selective": False,
        "models": ["SYN-LUAD-03"],
    },
    "ENSG00000171094": {
        "symbol": "ALK",
        "association": 0.47,
        "dependency": -0.61,
        "selective": True,
        "models": ["SYN-LUAD-03"],
    },
    "ENSG00000141510": {
        "symbol": "TP53",
        "association": 0.69,
        "dependency": -0.82,
        "selective": False,
        "models": ["SYN-LUAD-01", "SYN-LUAD-02", "SYN-LUAD-03"],
    },
    "ENSG00000079999": {
        "symbol": "KEAP1",
        "association": 0.41,
        "dependency": -0.28,
        "selective": False,
        "models": [],
    },
}

DEMO = {
    "name": "Synthetic LUAD expression review",
    "disease": DISEASE,
    "contrast": "synthetic lung adenocarcinoma group versus synthetic reference group",
    "csv_text": "\n".join(
        [
            "gene_id,gene_symbol,log2_fold_change,padj",
            "ENSG00000133703,KRAS,1.8,0.002",
            "ENSG00000146648,EGFR,1.4,0.01",
            "ENSG00000105976,MET,0.9,0.03",
            "ENSG00000141736,ERBB2,1.2,0.04",
            "ENSG00000171094,ALK,0.4,0.03",
            "ENSG00000141510,TP53,-1.1,0.02",
            "ENSG00000079999,KEAP1,0.6,0.20",
            "ENSG00000999999,UNKNOWN1,1.5,0.01",
        ]
    ),
}


class StudyInput(BaseModel):
    name: str
    disease: str
    contrast: str
    csv_text: str


class PublicStudyInput(BaseModel):
    model_config = {"extra": "forbid"}
    name: str


def load_expression_snapshot() -> dict[str, Any]:
    from targetflow.tcga_expression import load_snapshot

    return load_snapshot()


class ProposalInput(BaseModel):
    study_id: str
    gene_id: str
    model_id: str
    rationale: str


class ApprovalInput(BaseModel):
    revision: int
    reviewer: str
    note: str


class RequestInput(BaseModel):
    revision: int
    idempotency_key: str


def now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def fail(code: int, detail: str) -> None:
    raise HTTPException(status_code=code, detail=detail)


def trimmed(value: str, label: str, minimum: int, maximum: int) -> str:
    result = value.strip()
    if not minimum <= len(result) <= maximum:
        fail(422, f"{label} must contain {minimum}..{maximum} trimmed characters")
    return result


def parse_csv(csv_text: str) -> list[dict[str, Any]]:
    if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        fail(422, "csv_text exceeds the 200 KB limit")
    try:
        reader = csv.DictReader(io.StringIO(csv_text))
        if reader.fieldnames != EXPECTED_COLUMNS:
            fail(422, "CSV header must be gene_id,gene_symbol,log2_fold_change,padj")
        rows = list(reader)
    except csv.Error as error:
        fail(422, f"invalid CSV: {error}")
    if not 1 <= len(rows) <= 500:
        fail(422, "CSV must contain 1..500 data rows")
    seen: set[str] = set()
    parsed: list[dict[str, Any]] = []
    for number, row in enumerate(rows, start=2):
        if None in row or any(value is None or not value.strip() for value in row.values()):
            fail(422, f"CSV row {number} contains an empty value")
        gene_id = row["gene_id"].strip()
        symbol = row["gene_symbol"].strip()
        if gene_id in seen:
            fail(422, f"CSV contains duplicate gene_id: {gene_id}")
        seen.add(gene_id)
        try:
            log2fc = float(row["log2_fold_change"])
            padj = float(row["padj"])
        except ValueError:
            fail(422, f"CSV row {number} requires finite numeric log2_fold_change and padj")
        if not math.isfinite(log2fc) or not math.isfinite(padj):
            fail(422, f"CSV row {number} requires finite numeric log2_fold_change and padj")
        if not 0 <= padj <= 1:
            fail(422, f"CSV row {number} padj must be between 0 and 1")
        fixture = FIXTURES.get(gene_id)
        if fixture and fixture["symbol"] != symbol:
            fail(422, f"gene_symbol {symbol} does not match known gene_id {gene_id}")
        parsed.append(
            {"gene_id": gene_id, "gene_symbol": symbol, "log2_fold_change": log2fc, "padj": padj}
        )
    return parsed


def make_candidate(row: dict[str, Any]) -> dict[str, Any]:
    fixture = FIXTURES.get(row["gene_id"])
    expression = row["log2_fold_change"] >= 1 and row["padj"] <= 0.05
    if fixture is None:
        association = dependency = selective = None
        models: list[dict[str, str]] = []
        evidence_status = "missing"
        note = (
            "No synthetic-lung-v1 evidence fixture exists for this gene; "
            "missing is not negative evidence."
        )
        warnings = ["Synthetic evidence is unavailable for this gene."]
        association_signal = dependency_signal = False
    else:
        association = fixture["association"]
        dependency = fixture["dependency"]
        selective = fixture["selective"]
        models = [MODELS[model_id] for model_id in fixture["models"]]
        evidence_status = "synthetic"
        note = (
            "All association, dependency, and model values are synthetic fixture data for local P0."
        )
        warnings = ["Priority signals are educational rules, not therapeutic efficacy."]
        if dependency is not None and dependency <= -0.5 and not selective:
            warnings.append("Dependency without selectivity is not tumour-selective evidence.")
        association_signal = association >= 0.5
        dependency_signal = dependency <= -0.5 and selective is True
    signals = {
        "expression": expression,
        "association": association_signal,
        "dependency": dependency_signal,
    }
    return {
        **row,
        "signal_count": sum(signals.values()),
        "signals": signals,
        "disease_association": association,
        "dependency_effect": dependency,
        "selective": selective,
        "evidence_status": evidence_status,
        "evidence_note": note,
        "warnings": warnings,
        "models": models,
    }


def candidates_for(csv_text: str) -> list[dict[str, Any]]:
    candidates = [make_candidate(row) for row in parse_csv(csv_text)]
    return sorted(candidates, key=lambda item: (-item["signal_count"], item["gene_id"]))


class Store:
    def __init__(self, db_path: str | Path | None) -> None:
        default = os.environ.get("TARGETFLOW_DB_PATH", ".local/targetflow.db")
        self.path = Path(db_path if db_path is not None else default)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS studies (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, disease TEXT NOT NULL,
                    contrast TEXT NOT NULL, created_at TEXT NOT NULL, candidates_json TEXT NOT NULL,
                    dataset_version TEXT
                );
                CREATE TABLE IF NOT EXISTS proposals (
                    id TEXT PRIMARY KEY, study_id TEXT NOT NULL REFERENCES studies(id),
                    gene_id TEXT NOT NULL,
                    gene_symbol TEXT NOT NULL, model_json TEXT NOT NULL, rationale TEXT NOT NULL,
                    status TEXT NOT NULL, revision INTEGER NOT NULL, created_at TEXT NOT NULL,
                    reviewer TEXT, review_note TEXT, snapshot_json TEXT NOT NULL,
                    dataset_version TEXT
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    proposal_id TEXT NOT NULL REFERENCES proposals(id),
                    kind TEXT NOT NULL, created_at TEXT NOT NULL, detail TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS request_records (
                    id TEXT PRIMARY KEY, proposal_id TEXT NOT NULL UNIQUE REFERENCES proposals(id),
                    idempotency_key TEXT NOT NULL UNIQUE, study_name TEXT NOT NULL,
                    gene_symbol TEXT NOT NULL,
                    model_name TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
                    dataset_version TEXT
                );
                """
            )
            self._add_column(conn, "studies", "dataset_version")
            self._add_column(conn, "proposals", "dataset_version")
            self._add_column(conn, "request_records", "dataset_version")
            for table in ("studies", "proposals", "request_records"):
                conn.execute(
                    f"UPDATE {table} SET dataset_version = ? WHERE dataset_version IS NULL",
                    ("synthetic-lung-v1",),
                )

    @staticmethod
    def _add_column(conn: sqlite3.Connection, table: str, column: str) -> None:
        columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")

    def study(self, study_id: str) -> sqlite3.Row:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM studies WHERE id = ?", (study_id,)).fetchone()
        if row is None:
            fail(404, "study not found")
        return row

    def study_output(self, row: sqlite3.Row, detail: bool) -> dict[str, Any]:
        candidates = json.loads(row["candidates_json"])
        output = {key: row[key] for key in ("id", "name", "disease", "contrast", "created_at")}
        output.update(
            {
                "candidate_count": len(candidates),
                "dataset_version": row["dataset_version"],
                "evidence_mode": "public"
                if row["dataset_version"].startswith("public-luad-v1-")
                else "synthetic",
            }
        )
        if detail:
            output["candidates"] = candidates
        return output

    def proposal_output(self, row: sqlite3.Row) -> dict[str, Any]:
        with self.connection() as conn:
            study = conn.execute(
                "SELECT name FROM studies WHERE id = ?", (row["study_id"],)
            ).fetchone()
            events = conn.execute(
                "SELECT kind, created_at, detail FROM events WHERE proposal_id = ? ORDER BY id",
                (row["id"],),
            ).fetchall()
        return {
            "id": row["id"],
            "study_id": row["study_id"],
            "study_name": study["name"],
            "gene_id": row["gene_id"],
            "gene_symbol": row["gene_symbol"],
            "model": json.loads(row["model_json"]),
            "rationale": row["rationale"],
            "status": row["status"],
            "revision": row["revision"],
            "created_at": row["created_at"],
            "reviewer": row["reviewer"],
            "review_note": row["review_note"],
            "snapshot": json.loads(row["snapshot_json"]),
            "dataset_version": row["dataset_version"],
            "evidence_mode": "public"
            if row["dataset_version"].startswith("public-luad-v1-")
            else "synthetic",
            "events": [dict(event) for event in events],
        }

    def proposal(self, proposal_id: str) -> sqlite3.Row:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
        if row is None:
            fail(404, "proposal not found")
        return row


def create_app(db_path: str | Path | None = None, workspace: str | None = None) -> FastAPI:
    workspace = workspace or os.environ.get("TARGETFLOW_WORKSPACE", "local")
    if workspace not in {"local", "demo", "browser-test"}:
        raise ValueError("workspace must be local, demo, or browser-test")
    store = Store(db_path)
    app = FastAPI(title="TargetFlow API", version="0.1.0")
    from targetflow.ai_service import create_router

    app.include_router(create_router(store.path.with_suffix(".ai.db"), workspace))
    allowed_origins = {"http://127.0.0.1:5180", "http://127.0.0.1:8010"}
    if workspace == "browser-test":
        allowed_origins = {"http://127.0.0.1:5181", "http://127.0.0.1:8011"}

    @app.middleware("http")
    async def restrict_mutation_origins(request: Request, call_next: Any) -> Any:
        origin = request.headers.get("origin")
        if request.method == "OPTIONS" and origin in allowed_origins:
            return JSONResponse(
                status_code=200,
                content={},
                headers={
                    "Access-Control-Allow-Origin": origin,
                    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                    "Access-Control-Allow-Headers": "Content-Type",
                },
            )
        if (
            request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and origin
            and origin not in allowed_origins
        ):
            return JSONResponse(status_code=403, content={"detail": "origin is not allowed"})
        response = await call_next(request)
        if origin in allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "mode": "synthetic",
            "dataset_version": DATASET_VERSION,
            "workspace": workspace,
        }

    @app.get("/api/demo")
    def demo() -> dict[str, str]:
        return DEMO

    @app.get("/api/public-evidence")
    def public_evidence() -> dict[str, Any]:
        try:
            return load_snapshot()
        except (OSError, ValueError, KeyError, TypeError):
            fail(503, "Public evidence snapshot is unavailable or failed validation")

    @app.get("/api/expression-evidence")
    def expression_evidence() -> dict[str, Any]:
        try:
            return load_expression_snapshot()
        except (OSError, ValueError, KeyError, TypeError, ModuleNotFoundError):
            fail(503, "Expression evidence snapshot is unavailable or failed validation")

    @app.get("/api/dependency-evidence")
    def dependency_evidence() -> dict[str, Any]:
        try:
            return load_depmap_snapshot()
        except (OSError, ValueError, KeyError, TypeError):
            fail(503, "Dependency evidence snapshot is unavailable or failed validation")

    @app.post("/api/studies", status_code=status.HTTP_201_CREATED)
    def create_study(payload: StudyInput) -> dict[str, Any]:
        name = trimmed(payload.name, "name", 1, 200)
        contrast = trimmed(payload.contrast, "contrast", 1, 1000)
        if payload.disease != DISEASE:
            fail(422, f"disease must be {DISEASE}")
        candidates = candidates_for(payload.csv_text)
        record = {
            "id": str(uuid.uuid4()),
            "name": name,
            "disease": DISEASE,
            "contrast": contrast,
            "created_at": now(),
        }
        with store.connection() as conn:
            conn.execute(
                "INSERT INTO studies "
                "(id, name, disease, contrast, created_at, candidates_json, dataset_version) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (*record.values(), json.dumps(candidates), DATASET_VERSION),
            )
        return {
            **record,
            "candidate_count": len(candidates),
            "dataset_version": DATASET_VERSION,
            "candidates": candidates,
            "evidence_mode": "synthetic",
        }

    @app.post("/api/public-studies", status_code=status.HTTP_201_CREATED)
    def create_public_study(payload: PublicStudyInput) -> dict[str, Any]:
        try:
            bundle = build_public_bundle(
                load_expression_snapshot(), load_snapshot(), load_depmap_snapshot()
            )
        except (OSError, ValueError, KeyError, TypeError, ModuleNotFoundError):
            fail(503, "Public evidence snapshots are unavailable or failed validation")
        record = {
            "id": str(uuid.uuid4()),
            "name": trimmed(payload.name, "name", 1, 200),
            "disease": DISEASE,
            "contrast": bundle["contrast"],
            "created_at": now(),
        }
        with store.connection() as conn:
            conn.execute(
                "INSERT INTO studies "
                "(id, name, disease, contrast, created_at, candidates_json, dataset_version) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (*record.values(), json.dumps(bundle["candidates"]), bundle["dataset_version"]),
            )
        return {
            **record,
            "candidate_count": len(bundle["candidates"]),
            "dataset_version": bundle["dataset_version"],
            "evidence_mode": "public",
            "candidates": bundle["candidates"],
        }

    @app.get("/api/studies")
    def list_studies() -> list[dict[str, Any]]:
        with store.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM studies ORDER BY created_at DESC, id DESC"
            ).fetchall()
        return [store.study_output(row, detail=False) for row in rows]

    @app.get("/api/studies/{study_id}")
    def get_study(study_id: str) -> dict[str, Any]:
        return store.study_output(store.study(study_id), detail=True)

    @app.get("/api/studies/{study_id}/candidates/{gene_id}/brief")
    def candidate_brief(study_id: str, gene_id: str, model_id: str | None = None) -> dict[str, Any]:
        from targetflow.evidence_brief import build_brief

        study = get_study(study_id)
        candidate = next((c for c in study["candidates"] if c["gene_id"] == gene_id), None)
        if candidate is None:
            fail(404, "candidate not found")
        try:
            return build_brief(candidate, study["dataset_version"], study["contrast"], model_id)
        except ValueError:
            fail(422, "brief cannot be built for this candidate or model")

    @app.post("/api/proposals", status_code=status.HTTP_201_CREATED)
    def create_proposal(payload: ProposalInput) -> dict[str, Any]:
        rationale = trimmed(payload.rationale, "rationale", 10, 2000)
        study = store.study(payload.study_id)
        candidate = next(
            (
                item
                for item in json.loads(study["candidates_json"])
                if item["gene_id"] == payload.gene_id
            ),
            None,
        )
        if candidate is None:
            fail(422, "gene_id is not a candidate in this study")
        model = next((item for item in candidate["models"] if item["id"] == payload.model_id), None)
        if model is None:
            fail(422, "model_id is not allowed for this candidate")
        created_at = now()
        proposal_id = str(uuid.uuid4())
        with store.connection() as conn:
            conn.execute(
                "INSERT INTO proposals "
                "(id, study_id, gene_id, gene_symbol, model_json, rationale, status, revision, "
                "created_at, reviewer, review_note, snapshot_json, dataset_version) "
                "VALUES (?, ?, ?, ?, ?, ?, 'DRAFT', 1, ?, NULL, NULL, ?, ?)",
                (
                    proposal_id,
                    payload.study_id,
                    payload.gene_id,
                    candidate["gene_symbol"],
                    json.dumps(model),
                    rationale,
                    created_at,
                    json.dumps(candidate),
                    study["dataset_version"],
                ),
            )
            conn.execute(
                "INSERT INTO events (proposal_id, kind, created_at, detail) "
                "VALUES (?, 'CREATED', ?, ?)",
                (
                    proposal_id,
                    created_at,
                    "Draft proposal created from immutable public candidate snapshot."
                    if study["dataset_version"].startswith("public-luad-v1-")
                    else "Draft proposal created from immutable synthetic candidate snapshot.",
                ),
            )
        return store.proposal_output(store.proposal(proposal_id))

    @app.get("/api/proposals")
    def list_proposals() -> list[dict[str, Any]]:
        with store.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM proposals ORDER BY created_at DESC, id DESC"
            ).fetchall()
        return [store.proposal_output(row) for row in rows]

    @app.get("/api/proposals/{proposal_id}")
    def get_proposal(proposal_id: str) -> dict[str, Any]:
        return store.proposal_output(store.proposal(proposal_id))

    @app.get("/api/proposals/{proposal_id}/brief")
    def proposal_brief(proposal_id: str) -> dict[str, Any]:
        from targetflow.evidence_brief import build_brief

        proposal = get_proposal(proposal_id)
        study = store.study(proposal["study_id"])
        candidate = proposal["snapshot"]
        # Bind the selected effect to the proposal's saved model, never a current source.
        candidate["models"] = [
            proposal["model"] if m["id"] == proposal["model"]["id"] else m
            for m in candidate["models"]
        ]
        try:
            return build_brief(
                candidate, proposal["dataset_version"], study["contrast"], proposal["model"]["id"]
            )
        except ValueError:
            fail(422, "brief cannot be built for this saved proposal")

    @app.post("/api/proposals/{proposal_id}/approve")
    def approve(proposal_id: str, payload: ApprovalInput) -> dict[str, Any]:
        reviewer = trimmed(payload.reviewer, "reviewer", 2, 100)
        note = trimmed(payload.note, "note", 10, 2000)
        timestamp = now()
        with store.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
            if row is None:
                fail(404, "proposal not found")
            if row["status"] != "DRAFT" or row["revision"] != payload.revision:
                fail(409, "proposal state or revision conflict")
            conn.execute(
                "UPDATE proposals SET status = 'APPROVED', revision = revision + 1, "
                "reviewer = ?, review_note = ? WHERE id = ?",
                (reviewer, note, proposal_id),
            )
            conn.execute(
                "INSERT INTO events (proposal_id, kind, created_at, detail) "
                "VALUES (?, 'APPROVED', ?, ?)",
                (proposal_id, timestamp, f"Approved by display name {reviewer}."),
            )
        return store.proposal_output(store.proposal(proposal_id))

    @app.post("/api/proposals/{proposal_id}/request")
    def request_record(proposal_id: str, payload: RequestInput) -> JSONResponse:
        key = trimmed(payload.idempotency_key, "idempotency_key", 1, 200)
        timestamp = now()
        replay = False
        with store.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing_key = conn.execute(
                "SELECT * FROM request_records WHERE idempotency_key = ?", (key,)
            ).fetchone()
            if existing_key is not None:
                if existing_key["proposal_id"] != proposal_id:
                    fail(409, "idempotency_key belongs to a different proposal")
                record = dict(existing_key)
                replay = True
            else:
                row = conn.execute(
                    "SELECT p.*, s.name AS study_name FROM proposals p "
                    "JOIN studies s ON p.study_id = s.id WHERE p.id = ?",
                    (proposal_id,),
                ).fetchone()
                if row is None:
                    fail(404, "proposal not found")
                if row["status"] != "APPROVED" or row["revision"] != payload.revision:
                    fail(409, "proposal state or revision conflict")
                request_id = str(uuid.uuid4())
                record = {
                    "id": request_id,
                    "proposal_id": proposal_id,
                    "study_name": row["study_name"],
                    "gene_symbol": row["gene_symbol"],
                    "model_name": json.loads(row["model_json"])["name"],
                    "status": "RECORDED",
                    "created_at": timestamp,
                    "dataset_version": row["dataset_version"],
                }
                conn.execute(
                    "INSERT INTO request_records "
                    "(id, proposal_id, idempotency_key, study_name, gene_symbol, model_name, "
                    "status, created_at, dataset_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        request_id,
                        proposal_id,
                        key,
                        record["study_name"],
                        record["gene_symbol"],
                        record["model_name"],
                        record["status"],
                        timestamp,
                        row["dataset_version"],
                    ),
                )
                conn.execute(
                    "UPDATE proposals SET status = 'REQUESTED', revision = revision + 1 "
                    "WHERE id = ?",
                    (proposal_id,),
                )
                conn.execute(
                    "INSERT INTO events (proposal_id, kind, created_at, detail) "
                    "VALUES (?, 'REQUESTED', ?, ?)",
                    (
                        proposal_id,
                        timestamp,
                        "Validation request recorded internally; no external experiment "
                        "was executed.",
                    ),
                )
        output = {
            key: record[key]
            for key in (
                "id",
                "proposal_id",
                "study_name",
                "gene_symbol",
                "model_name",
                "status",
                "created_at",
            )
        }
        output["dataset_version"] = record["dataset_version"]
        return JSONResponse(status_code=200 if replay else 201, content=output)

    @app.get("/api/requests")
    def list_requests() -> list[dict[str, Any]]:
        with store.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM request_records ORDER BY created_at DESC, id DESC"
            ).fetchall()
        fields = (
            "id",
            "proposal_id",
            "study_name",
            "gene_symbol",
            "model_name",
            "status",
            "created_at",
        )
        return [
            {**{field: row[field] for field in fields}, "dataset_version": row["dataset_version"]}
            for row in rows
        ]

    return app


app = create_app()
