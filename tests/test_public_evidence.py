import copy
import json

import pytest
from fastapi.testclient import TestClient

from targetflow.api import create_app
from targetflow.public_evidence import DISEASE_ID, load_snapshot, make_snapshot, normalize


def raw_payload():
    return {
        "data": {
            "meta": {"dataVersion": {"year": "26", "month": "06", "iteration": None}},
            "disease": {
                "id": DISEASE_ID,
                "name": "lung adenocarcinoma",
                "associatedTargets": {
                    "count": 1,
                    "rows": [
                        {
                            "target": {"id": "ENSG00000133703", "approvedSymbol": "KRAS"},
                            "score": 0.7,
                            "datasourceScores": [{"id": "test_source", "score": 0.5}],
                        }
                    ],
                },
            },
        }
    }


def test_snapshot_roundtrip_missing_and_tamper(tmp_path):
    raw = json.dumps(raw_payload())
    envelope = make_snapshot(raw, "26.06")
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(envelope))
    result = load_snapshot(path)
    assert result["records"][0]["score"] == 0.7
    assert result["records"][1]["score"] is None
    assert result["records"][1]["status"] == "not_returned"
    envelope["raw_response"] = raw.replace("0.7", "0.9")
    path.write_text(json.dumps(envelope))
    with pytest.raises(ValueError, match="hash mismatch"):
        load_snapshot(path)


@pytest.mark.parametrize("bad", [-0.1, 1.1, float("nan"), float("inf"), True, "0.7"])
def test_invalid_score_rejected(bad):
    data = raw_payload()
    data["data"]["disease"]["associatedTargets"]["rows"][0]["score"] = bad
    with pytest.raises(ValueError):
        normalize(json.dumps(data))


def test_identity_pagination_and_errors():
    for mutation in ("gene", "disease", "duplicate", "page", "errors", "source"):
        data = raw_payload()
        disease = data["data"]["disease"]
        association = disease["associatedTargets"]
        row = association["rows"][0]
        if mutation == "gene":
            row["target"]["approvedSymbol"] = "WRONG"
        if mutation == "disease":
            disease["id"] = "OTHER"
        if mutation == "duplicate":
            association["rows"].append(copy.deepcopy(row))
            association["count"] = 2
        if mutation == "page":
            association["count"] = 2
        if mutation == "errors":
            data["errors"] = [{"message": "upstream error"}]
        if mutation == "source":
            row["datasourceScores"].append(row["datasourceScores"][0])
        with pytest.raises(ValueError):
            normalize(json.dumps(data))
    with pytest.raises(ValueError, match="Expected release"):
        make_snapshot(json.dumps(raw_payload()), "25.12")


def test_packaged_public_data_is_offline_and_does_not_replace_synthetic(tmp_path, monkeypatch):
    import urllib.request

    monkeypatch.setattr(
        urllib.request, "urlopen", lambda *a, **k: pytest.fail("unexpected network")
    )
    with TestClient(create_app(tmp_path / "demo.db")) as client:
        result = client.get("/api/public-evidence")
        assert result.status_code == 200
        assert result.json()["release"] == "26.06"
        assert result.json()["scope"] == "direct_only"
        assert len(result.json()["records"]) == 7
        demo = client.get("/api/demo").json()
        study = client.post("/api/studies", json=demo).json()
        assert study["dataset_version"] == "synthetic-lung-v1"
        kras = next(c for c in study["candidates"] if c["gene_symbol"] == "KRAS")
        assert kras["disease_association"] == 0.82


def test_public_snapshot_failure_is_explicit(tmp_path, monkeypatch):
    import targetflow.api as api_module

    def broken_snapshot():
        raise ValueError("corrupt snapshot")

    monkeypatch.setattr(api_module, "load_snapshot", broken_snapshot)
    with TestClient(create_app(tmp_path / "error.db")) as client:
        response = client.get("/api/public-evidence")
        assert response.status_code == 503
        assert "failed validation" in response.json()["detail"]


def test_snapshot_rejects_changed_query_and_version(tmp_path):
    original = make_snapshot(json.dumps(raw_payload()), "26.06")
    for key, value in [("query", {"query": "changed"}), ("release", "25.12")]:
        envelope = {**original, key: value}
        path = tmp_path / "mismatch.json"
        path.write_text(json.dumps(envelope))
        with pytest.raises(ValueError, match="mismatch"):
            load_snapshot(path)


def test_test_workspace_rejects_demo_origin_and_invalid_mode(tmp_path):
    with pytest.raises(ValueError, match="workspace"):
        create_app(tmp_path / "invalid.db", workspace="other")
    with TestClient(create_app(tmp_path / "test.db", workspace="browser-test")) as client:
        assert client.get("/health").json()["workspace"] == "browser-test"
        demo = client.get("/api/demo").json()
        assert (
            client.post(
                "/api/studies", json=demo, headers={"Origin": "http://127.0.0.1:5180"}
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/studies", json=demo, headers={"Origin": "http://127.0.0.1:5181"}
            ).status_code
            == 201
        )
