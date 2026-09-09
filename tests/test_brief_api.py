import json
import sqlite3

from fastapi.testclient import TestClient

import targetflow.api as api_module
from targetflow.api import create_app


def test_brief_read_only_and_saved_proposal_binding(tmp_path, monkeypatch):
    db = tmp_path / "brief.db"
    with TestClient(create_app(db)) as client:
        study = client.post("/api/public-studies", json={"name": "Brief test"}).json()
        candidate = study["candidates"][0]
        model = candidate["models"][0]
        path = f"/api/studies/{study['id']}/candidates/{candidate['gene_id']}/brief"
        response = client.get(path)
        assert response.status_code == 200, response.text
        assert response.json()["hypothesis"] is None
        brief = client.get(path, params={"model_id": model["id"]}).json()
        assert brief["model_id"] == model["id"]
        assert brief["hypothesis"]["en"]
        assert client.get("/api/proposals").json() == []
        assert client.get("/api/requests").json() == []
        assert client.get(path, params={"model_id": "invented"}).status_code == 422
        assert client.get(path.replace(candidate["gene_id"], "invented")).status_code == 404
        assert client.get(path.replace(study["id"], "invented")).status_code == 404
        proposal = client.post(
            "/api/proposals",
            json={
                "study_id": study["id"],
                "gene_id": candidate["gene_id"],
                "model_id": model["id"],
                "rationale": brief["hypothesis"]["en"],
            },
        ).json()
        proposal_path = f"/api/proposals/{proposal['id']}/brief"
        assert client.get(proposal_path).json() == brief
        # Neither a replaced source file nor a later study candidate can alter the draft brief.
        for name in ("load_expression_snapshot", "load_snapshot", "load_depmap_snapshot"):
            monkeypatch.setattr(api_module, name, lambda: (_ for _ in ()).throw(ValueError()))
        with sqlite3.connect(db) as conn:
            conn.execute("UPDATE studies SET candidates_json = ?", (json.dumps([]),))
        assert client.get(proposal_path).json() == brief
        assert client.get(f"/api/proposals/{proposal['id']}").json() == proposal
        assert client.get("/api/requests").json() == []
        assert client.get("/api/proposals/invented/brief").status_code == 404
    with TestClient(create_app(db)) as client:
        assert client.get(proposal_path).json() == brief
