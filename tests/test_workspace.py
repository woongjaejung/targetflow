import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from targetflow.api import create_app

REPOSITORY_ROOT = Path(__file__).parents[1]


def study_input(client: TestClient, name: str) -> dict[str, str]:
    payload = client.get("/api/demo").json()
    payload["name"] = name
    return payload


def prepare(database: Path, kind: str, cwd: Path) -> tuple[int, dict[str, object]]:
    completed = subprocess.run(
        [
            sys.executable,
            str(REPOSITORY_ROOT / "ops/prepare_workspace.py"),
            "--db",
            str(database),
            "--kind",
            kind,
        ],
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
    )
    return completed.returncode, json.loads(completed.stdout)


def prepare_module():
    spec = importlib.util.spec_from_file_location(
        "targetflow_prepare_workspace", REPOSITORY_ROOT / "ops/prepare_workspace.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_prepare_workspace_seeds_english_demo_and_keeps_default_database_empty(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    database = tmp_path / "isolated" / "demo.db"

    returncode, manifest = prepare(database, "demo", tmp_path)
    assert returncode == 0
    assert manifest["status"] == "seeded"

    with TestClient(create_app(database, workspace="demo")) as client:
        study = client.get("/api/studies").json()
        proposals = client.get("/api/proposals").json()
        requests = client.get("/api/requests").json()
        assert len(study) == 1
        assert study[0]["name"] == "Synthetic LUAD expression review"
        assert [item["status"] for item in proposals].count("DRAFT") == 1
        requested = [item for item in proposals if item["status"] == "REQUESTED"]
        assert len(requested) == 1
        assert requested[0]["reviewer"] == "Synthetic Demo Reviewer"
        assert "synthetic" in requested[0]["rationale"].lower()
        assert "synthetic" in requested[0]["review_note"].lower()
        assert len(requests) == 1

    with TestClient(create_app()) as default_client:
        assert default_client.get("/api/studies").json() == []


def test_prepare_workspace_rerun_preserves_existing_user_records(tmp_path: Path) -> None:
    database = tmp_path / "browser-test.db"
    returncode, _ = prepare(database, "browser-test", REPOSITORY_ROOT)
    assert returncode == 0
    with TestClient(create_app(database, workspace="browser-test")) as client:
        created = client.post("/api/studies", json=study_input(client, "사용자 연구 보존 확인"))
        assert created.status_code == 201

    returncode, manifest = prepare(database, "browser-test", REPOSITORY_ROOT)
    assert returncode == 0
    assert manifest["status"] == "preserved"
    with TestClient(create_app(database, workspace="browser-test")) as client:
        names = [item["name"] for item in client.get("/api/studies").json()]
    assert "사용자 연구 보존 확인" in names
    assert len(names) == 2


def test_prepare_workspace_rejects_default_database_without_changes(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    archive = tmp_path / ".local" / "targetflow.db"
    archive.parent.mkdir()
    with TestClient(create_app(archive)) as client:
        created = client.post("/api/studies", json=study_input(client, "보존 대상 연구"))
        assert created.status_code == 201

    returncode, manifest = prepare(archive, "demo", tmp_path)
    assert returncode == 2
    assert manifest["status"] == "rejected"
    with TestClient(create_app(archive)) as client:
        studies = client.get("/api/studies").json()
    assert [item["name"] for item in studies] == ["보존 대상 연구"]


def test_prepare_workspace_seed_failure_never_creates_final_database(
    tmp_path: Path, monkeypatch
) -> None:
    module = prepare_module()
    database = tmp_path / "failure" / "demo.db"

    def fail_seed(*_args: object, **_kwargs: object) -> dict[str, int]:
        raise RuntimeError("intentional seed failure")

    monkeypatch.setattr(module, "seed", fail_seed)
    try:
        module.prepare(database, "demo")
    except RuntimeError as error:
        assert str(error) == "intentional seed failure"
    else:
        raise AssertionError("prepare should propagate a seed failure")
    assert not database.exists()
