import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from targetflow.api import create_app


def test_failed_event_insert_rolls_back_request_and_status(tmp_path: Path) -> None:
    """A partial request commit must not survive failure of its audit event."""
    db = tmp_path / "rollback.db"
    with TestClient(create_app(db), raise_server_exceptions=False) as client:
        study = client.post("/api/studies", json=client.get("/api/demo").json()).json()
        candidate = study["candidates"][0]
        draft = client.post(
            "/api/proposals",
            json={
                "study_id": study["id"],
                "gene_id": candidate["gene_id"],
                "model_id": candidate["models"][0]["id"],
                "rationale": "Test atomic persistence of the synthetic request and its event.",
            },
        ).json()
        approved = client.post(
            f"/api/proposals/{draft['id']}/approve",
            json={"revision": 1, "reviewer": "Reviewer", "note": "Reviewed for transaction test."},
        )
        assert approved.status_code == 200
        with sqlite3.connect(db) as conn:
            conn.executescript(
                """
                CREATE TRIGGER reject_request_event BEFORE INSERT ON events
                WHEN NEW.kind = 'REQUESTED'
                BEGIN SELECT RAISE(ABORT, 'test event storage failure'); END;
                """
            )
        payload = {"revision": 2, "idempotency_key": "rollback-same-request"}
        endpoint = f"/api/proposals/{draft['id']}/request"
        assert client.post(endpoint, json=payload).status_code == 500
        assert client.get("/api/requests").json() == []
        after_failure = client.get(f"/api/proposals/{draft['id']}").json()
        assert after_failure["status"] == "APPROVED"
        assert after_failure["revision"] == 2
        assert [event["kind"] for event in after_failure["events"]] == ["CREATED", "APPROVED"]
        with sqlite3.connect(db) as conn:
            conn.execute("DROP TRIGGER reject_request_event")
        assert client.post(endpoint, json=payload).status_code == 201
        assert len(client.get("/api/requests").json()) == 1
        assert [
            event["kind"] for event in client.get(f"/api/proposals/{draft['id']}").json()["events"]
        ] == ["CREATED", "APPROVED", "REQUESTED"]
