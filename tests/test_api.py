import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import targetflow.api as api
from targetflow.api import create_app


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    with TestClient(create_app(tmp_path / "targetflow.db")) as test_client:
        yield test_client


def create_demo_study(client: TestClient) -> dict:
    demo = client.get("/api/demo").json()
    response = client.post("/api/studies", json=demo)
    assert response.status_code == 201, response.text
    return response.json()


def test_demo_creates_deterministically_ranked_study(client: TestClient) -> None:
    study = create_demo_study(client)
    assert study["disease"] == "lung_adenocarcinoma"
    assert study["dataset_version"] == "synthetic-lung-v1"
    assert [item["gene_id"] for item in study["candidates"]] == sorted(
        [item["gene_id"] for item in study["candidates"]],
        key=lambda gene_id: (
            -next(c["signal_count"] for c in study["candidates"] if c["gene_id"] == gene_id),
            gene_id,
        ),
    )
    unknown = next(item for item in study["candidates"] if item["gene_id"] == "ENSG00000999999")
    assert unknown["evidence_status"] == "missing"
    assert unknown["disease_association"] is None
    assert unknown["models"] == []
    expected = {
        "EGFR": (3, {"expression": True, "association": True, "dependency": True}),
        "KRAS": (3, {"expression": True, "association": True, "dependency": True}),
        "ERBB2": (2, {"expression": True, "association": True, "dependency": False}),
        "MET": (2, {"expression": False, "association": True, "dependency": True}),
        "TP53": (1, {"expression": False, "association": True, "dependency": False}),
        "ALK": (1, {"expression": False, "association": False, "dependency": True}),
        "UNKNOWN1": (1, {"expression": True, "association": False, "dependency": False}),
        "KEAP1": (0, {"expression": False, "association": False, "dependency": False}),
    }
    assert {
        item["gene_symbol"]: (item["signal_count"], item["signals"]) for item in study["candidates"]
    } == expected


@pytest.mark.parametrize(
    "csv_text, message",
    [
        ("gene_id,gene_symbol,log2_fold_change,padj\nENSG00000141510,TP53,1,no", "finite"),
        ("gene_id,gene_symbol,log2_fold_change,padj\nENSG00000141510,TP53,1,1.2", "between"),
        (
            "gene_id,gene_symbol,log2_fold_change,padj\nENSG00000141510,TP53,1,0.1\nENSG00000141510,TP53,2,0.1",
            "duplicate",
        ),
        (
            "gene_id,gene_symbol,log2_fold_change,padj\nENSG00000141510,WRONG,1,0.1",
            "does not match",
        ),
        ("gene_id,gene_symbol,fold,padj\nENSG00000141510,TP53,1,0.1", "header"),
        ("gene_id,gene_symbol,log2_fold_change,padj\nENSG00000141510,TP53,nan,0.1", "finite"),
        ("gene_id,gene_symbol,log2_fold_change,padj\nENSG00000141510,TP53,inf,0.1", "finite"),
        ("gene_id,gene_symbol,log2_fold_change,padj\nENSG00000141510,,1,0.1", "empty"),
    ],
)
def test_invalid_csv_is_rejected(client: TestClient, csv_text: str, message: str) -> None:
    response = client.post(
        "/api/studies",
        json={
            "name": "check",
            "disease": "lung_adenocarcinoma",
            "contrast": "case vs control",
            "csv_text": csv_text,
        },
    )
    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_csv_limits_and_parser_errors_are_validation_errors(client: TestClient) -> None:
    base = {"name": "check", "disease": "lung_adenocarcinoma", "contrast": "case vs control"}
    for csv_text in (
        "gene_id,gene_symbol,log2_fold_change,padj\n",
        "gene_id,gene_symbol,log2_fold_change,padj\n" + "x" * 150_000,
        "gene_id,gene_symbol,log2_fold_change,padj\n" + "x" * 200_000,
        "gene_id,gene_symbol,log2_fold_change,padj\n"
        + "\n".join(f"ENSG9{i:08d},U{i},1,0.1" for i in range(501)),
    ):
        response = client.post("/api/studies", json={**base, "csv_text": csv_text})
        assert response.status_code == 422, response.text


def test_proposal_approval_request_idempotency_and_persistence(tmp_path: Path) -> None:
    db_path = tmp_path / "persistent.db"
    with TestClient(create_app(db_path)) as client:
        study = create_demo_study(client)
        candidate = next(item for item in study["candidates"] if item["models"])
        draft_response = client.post(
            "/api/proposals",
            json={
                "study_id": study["id"],
                "gene_id": candidate["gene_id"],
                "model_id": candidate["models"][0]["id"],
                "rationale": "Synthetic evidence warrants a recorded validation planning request.",
            },
        )
        assert draft_response.status_code == 201
        draft = draft_response.json()
        assert draft["snapshot"] == candidate
        assert (
            client.post(
                "/api/proposals",
                json={
                    "study_id": study["id"],
                    "gene_id": candidate["gene_id"],
                    "model_id": "UI-INVENTED-MODEL",
                    "rationale": (
                        "Synthetic evidence warrants a recorded validation planning request."
                    ),
                },
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/proposals/{draft['id']}/request",
                json={"revision": draft["revision"], "idempotency_key": "request-1"},
            ).status_code
            == 409
        )
        assert (
            client.post(
                f"/api/proposals/{draft['id']}/approve",
                json={
                    "revision": draft["revision"] - 1,
                    "reviewer": "Dr Review",
                    "note": "Reviewed synthetic evidence for this educational workflow.",
                },
            ).status_code
            == 409
        )
        approved = client.post(
            f"/api/proposals/{draft['id']}/approve",
            json={
                "revision": draft["revision"],
                "reviewer": "Dr Review",
                "note": "Reviewed synthetic evidence for this educational workflow.",
            },
        ).json()
        assert (
            client.post(
                f"/api/proposals/{draft['id']}/request",
                json={"revision": draft["revision"], "idempotency_key": "stale-request"},
            ).status_code
            == 409
        )
        request_input = {"revision": approved["revision"], "idempotency_key": "request-1"}
        created = client.post(f"/api/proposals/{draft['id']}/request", json=request_input)
        assert created.status_code == 201
        replay = client.post(f"/api/proposals/{draft['id']}/request", json=request_input)
        assert replay.status_code == 200
        assert replay.json()["id"] == created.json()["id"]
        assert (
            client.post(
                f"/api/proposals/{draft['id']}/request",
                json={"revision": approved["revision"], "idempotency_key": "another-key"},
            ).status_code
            == 409
        )
        second_draft = client.post(
            "/api/proposals",
            json={
                "study_id": study["id"],
                "gene_id": candidate["gene_id"],
                "model_id": candidate["models"][0]["id"],
                "rationale": "A second proposal checks cross-proposal idempotency protection.",
            },
        ).json()
        second_approved = client.post(
            f"/api/proposals/{second_draft['id']}/approve",
            json={
                "revision": second_draft["revision"],
                "reviewer": "Dr Review",
                "note": "This independent draft verifies key collision protection.",
            },
        ).json()
        assert (
            client.post(
                f"/api/proposals/{second_draft['id']}/request",
                json={"revision": second_approved["revision"], "idempotency_key": "request-1"},
            ).status_code
            == 409
        )
        assert len(client.get("/api/requests").json()) == 1
    with TestClient(create_app(db_path)) as reconnected:
        assert len(reconnected.get("/api/requests").json()) == 1
        assert reconnected.get(f"/api/proposals/{draft['id']}").json()["status"] == "REQUESTED"


def test_mutation_origins_allow_only_local_vite(client: TestClient) -> None:
    payload = client.get("/api/demo").json()
    denied = client.post("/api/studies", json=payload, headers={"Origin": "http://example.test"})
    assert denied.status_code == 403
    allowed = client.post("/api/studies", json=payload, headers={"Origin": "http://127.0.0.1:5180"})
    assert allowed.status_code == 201
    assert allowed.headers["access-control-allow-origin"] == "http://127.0.0.1:5180"
    same_origin = client.post(
        "/api/studies", json=payload, headers={"Origin": "http://127.0.0.1:8010"}
    )
    assert same_origin.status_code == 201


def test_versions_are_bound_to_study_proposal_and_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "versioned.db"
    with TestClient(create_app(db_path)) as client:
        study = create_demo_study(client)
        candidate = next(item for item in study["candidates"] if item["models"])
        draft = client.post(
            "/api/proposals",
            json={
                "study_id": study["id"],
                "gene_id": candidate["gene_id"],
                "model_id": candidate["models"][0]["id"],
                "rationale": "Version binding is retained through each synthetic workflow record.",
            },
        ).json()
        approved = client.post(
            f"/api/proposals/{draft['id']}/approve",
            json={
                "revision": 1,
                "reviewer": "Dr Review",
                "note": "Synthetic dataset version is explicitly retained for reproducibility.",
            },
        ).json()
        recorded = client.post(
            f"/api/proposals/{draft['id']}/request",
            json={"revision": approved["revision"], "idempotency_key": "versioned-request"},
        ).json()
    monkeypatch.setattr(api, "DATASET_VERSION", "synthetic-lung-v2")
    with TestClient(create_app(db_path)) as reconnected:
        assert (
            reconnected.get(f"/api/studies/{study['id']}").json()["dataset_version"]
            == "synthetic-lung-v1"
        )
        assert (
            reconnected.get(f"/api/proposals/{draft['id']}").json()["dataset_version"]
            == "synthetic-lung-v1"
        )
        assert reconnected.get("/api/requests").json()[0]["dataset_version"] == "synthetic-lung-v1"
        old_study_draft = reconnected.post(
            "/api/proposals",
            json={
                "study_id": study["id"],
                "gene_id": candidate["gene_id"],
                "model_id": candidate["models"][0]["id"],
                "rationale": (
                    "A new proposal must inherit the persisted version from the old study."
                ),
            },
        ).json()
        assert old_study_draft["dataset_version"] == "synthetic-lung-v1"
        approved_old = reconnected.post(
            f"/api/proposals/{old_study_draft['id']}/approve",
            json={
                "revision": 1,
                "reviewer": "Dr Review",
                "note": "The inherited synthetic version remains attached to this review.",
            },
        ).json()
        inherited = reconnected.post(
            f"/api/proposals/{old_study_draft['id']}/request",
            json={"revision": approved_old["revision"], "idempotency_key": "inherited-version"},
        ).json()
        assert inherited["dataset_version"] == "synthetic-lung-v1"
        assert recorded["dataset_version"] == "synthetic-lung-v1"


def test_concurrent_same_request_records_once(tmp_path: Path) -> None:
    db_path = tmp_path / "concurrent.db"
    with TestClient(create_app(db_path)) as client:
        study = create_demo_study(client)
        candidate = next(item for item in study["candidates"] if item["models"])
        draft = client.post(
            "/api/proposals",
            json={
                "study_id": study["id"],
                "gene_id": candidate["gene_id"],
                "model_id": candidate["models"][0]["id"],
                "rationale": "Concurrent sends must record only one synthetic validation request.",
            },
        ).json()
        approved = client.post(
            f"/api/proposals/{draft['id']}/approve",
            json={
                "revision": 1,
                "reviewer": "Dr Review",
                "note": "Concurrency is checked before the request is recorded.",
            },
        ).json()

    def submit() -> int:
        with TestClient(create_app(db_path)) as concurrent_client:
            return concurrent_client.post(
                f"/api/proposals/{draft['id']}/request",
                json={"revision": approved["revision"], "idempotency_key": "concurrent-key"},
            ).status_code

    with ThreadPoolExecutor(max_workers=4) as executor:
        statuses = list(executor.map(lambda _: submit(), range(4)))
    assert sorted(statuses) == [200, 200, 200, 201]
    with TestClient(create_app(db_path)) as client:
        assert len(client.get("/api/requests").json()) == 1
        events = client.get(f"/api/proposals/{draft['id']}").json()["events"]
        assert [event["kind"] for event in events].count("REQUESTED") == 1


def test_additive_migration_backfills_initial_p0_records(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    candidate = {
        "gene_id": "ENSG00000146648",
        "gene_symbol": "EGFR",
        "log2_fold_change": 1.4,
        "padj": 0.01,
        "signal_count": 3,
        "signals": {"expression": True, "association": True, "dependency": True},
        "disease_association": 0.77,
        "dependency_effect": -0.66,
        "selective": True,
        "evidence_status": "synthetic",
        "evidence_note": "legacy synthetic fixture",
        "warnings": [],
        "models": [],
    }
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE studies (
                id TEXT PRIMARY KEY, name TEXT, disease TEXT, contrast TEXT,
                created_at TEXT, candidates_json TEXT
            );
            CREATE TABLE proposals (
                id TEXT PRIMARY KEY, study_id TEXT, gene_id TEXT, gene_symbol TEXT,
                model_json TEXT, rationale TEXT, status TEXT, revision INTEGER,
                created_at TEXT, reviewer TEXT, review_note TEXT, snapshot_json TEXT
            );
            CREATE TABLE events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, proposal_id TEXT,
                kind TEXT, created_at TEXT, detail TEXT
            );
            CREATE TABLE request_records (
                id TEXT PRIMARY KEY, proposal_id TEXT UNIQUE, idempotency_key TEXT UNIQUE,
                study_name TEXT, gene_symbol TEXT, model_name TEXT, status TEXT, created_at TEXT
            );
            """
        )
        conn.execute(
            "INSERT INTO studies VALUES (?, ?, ?, ?, ?, ?)",
            (
                "legacy-study",
                "Legacy",
                "lung_adenocarcinoma",
                "legacy contrast",
                "2026-01-01T00:00:00Z",
                json.dumps([candidate]),
            ),
        )
        conn.execute(
            "INSERT INTO proposals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy-proposal",
                "legacy-study",
                "ENSG00000146648",
                "EGFR",
                json.dumps(
                    {
                        "id": "legacy-model",
                        "name": "Legacy model",
                        "context": "synthetic",
                        "note": "synthetic",
                    }
                ),
                "legacy rationale",
                "REQUESTED",
                3,
                "2026-01-01T00:00:00Z",
                "reviewer",
                "legacy note",
                json.dumps(candidate),
            ),
        )
        conn.execute(
            "INSERT INTO events (proposal_id, kind, created_at, detail) VALUES (?, ?, ?, ?)",
            ("legacy-proposal", "CREATED", "2026-01-01T00:00:00Z", "legacy"),
        )
        conn.execute(
            "INSERT INTO request_records VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy-request",
                "legacy-proposal",
                "legacy-key",
                "Legacy",
                "EGFR",
                "Legacy model",
                "RECORDED",
                "2026-01-01T00:00:00Z",
            ),
        )
    with TestClient(create_app(db_path)) as client:
        assert (
            client.get("/api/studies/legacy-study").json()["dataset_version"] == "synthetic-lung-v1"
        )
        assert (
            client.get("/api/proposals/legacy-proposal").json()["dataset_version"]
            == "synthetic-lung-v1"
        )
        assert client.get("/api/requests").json()[0]["dataset_version"] == "synthetic-lung-v1"
