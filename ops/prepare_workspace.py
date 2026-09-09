"""Create an isolated, English-only synthetic TargetFlow workspace database."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from targetflow.api import create_app

DEFAULT_DATABASE = Path(".local/targetflow.db")
OVERSIZE_FIXTURE = Path(__file__).parents[1] / "output/playwright/p0/too-large.csv"


def output(**values: Any) -> None:
    print(json.dumps(values, sort_keys=True))


def default_database() -> Path:
    return (Path.cwd() / DEFAULT_DATABASE).resolve()


def is_default_database(db_path: Path) -> bool:
    return db_path.resolve() == default_database()


def ensure_oversize_fixture() -> None:
    if OVERSIZE_FIXTURE.exists():
        return
    OVERSIZE_FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    try:
        with OVERSIZE_FIXTURE.open("x", encoding="utf-8") as fixture:
            fixture.write("x" * 200_001)
    except FileExistsError:
        pass


def proposal_payload(study_id: str, gene_id: str, model_id: str, rationale: str) -> dict[str, str]:
    return {
        "study_id": study_id,
        "gene_id": gene_id,
        "model_id": model_id,
        "rationale": rationale,
    }


def seed(staging_path: Path, kind: str) -> dict[str, int]:
    with TestClient(create_app(staging_path, workspace=kind)) as client:
        demo = client.get("/api/demo")
        assert demo.status_code == 200, demo.text
        study = client.post("/api/studies", json=demo.json())
        assert study.status_code == 201, study.text
        study_data = study.json()

        draft = client.post(
            "/api/proposals",
            json=proposal_payload(
                study_data["id"],
                "ENSG00000133703",
                "SYN-LUAD-01",
                "Synthetic demonstration draft for a local educational review workflow.",
            ),
        )
        assert draft.status_code == 201, draft.text

        reviewed = client.post(
            "/api/proposals",
            json=proposal_payload(
                study_data["id"],
                "ENSG00000146648",
                "SYN-LUAD-01",
                "Synthetic demonstration proposal for a local educational review workflow.",
            ),
        )
        assert reviewed.status_code == 201, reviewed.text
        reviewed_data = reviewed.json()
        approved = client.post(
            f"/api/proposals/{reviewed_data['id']}/approve",
            json={
                "revision": reviewed_data["revision"],
                "reviewer": "Synthetic Demo Reviewer",
                "note": (
                    "Approved for a synthetic local demonstration; no external experiment occurs."
                ),
            },
        )
        assert approved.status_code == 200, approved.text
        approved_data = approved.json()
        request = client.post(
            f"/api/proposals/{reviewed_data['id']}/request",
            json={
                "revision": approved_data["revision"],
                "idempotency_key": "synthetic-demo-request-egfr",
            },
        )
        assert request.status_code == 201, request.text

        proposals = client.get("/api/proposals")
        requests = client.get("/api/requests")
        assert proposals.status_code == 200, proposals.text
        assert requests.status_code == 200, requests.text
        return {
            "studies": 1,
            "drafts": sum(item["status"] == "DRAFT" for item in proposals.json()),
            "requested": sum(item["status"] == "REQUESTED" for item in proposals.json()),
            "requests": len(requests.json()),
        }


def prepare(db_path: Path, kind: str) -> int:
    target = db_path.resolve()
    if is_default_database(target):
        output(
            status="rejected",
            reason="default database path is never provisioned",
            db=str(target),
        )
        return 2
    if target.exists():
        output(status="preserved", db=str(target), kind=kind)
        return 0

    ensure_oversize_fixture()
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".staging", dir=target.parent
    )
    os.close(descriptor)
    staging = Path(temporary_name)
    try:
        counts = seed(staging, kind)
        try:
            os.link(staging, target)
        except FileExistsError:
            output(status="preserved", db=str(target), kind=kind)
            return 0
        output(status="seeded", db=str(target), kind=kind, workspace=kind, **counts)
        return 0
    finally:
        staging.unlink(missing_ok=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True, help="new isolated SQLite database path")
    parser.add_argument("--kind", choices=("demo", "browser-test"), required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    return prepare(args.db, args.kind)


if __name__ == "__main__":
    raise SystemExit(main())
