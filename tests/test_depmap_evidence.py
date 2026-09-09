import copy
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from targetflow.public_evidence import GENES

FILES = {
    "Model.csv": {"id": 51065297, "size": 645696, "md5": "675210d17675f3517b0ce39a3c274f16"},
    "CRISPRGeneEffect.csv": {
        "id": 51064667,
        "size": 428678699,
        "md5": "6edf7ade09b9b34199210b559d4745d3",
    },
}


def payload():
    rows = [
        {"ModelID": "ACH-001", "OncotreeCode": "LUAD", "CellLineName": "A"},
        {"ModelID": "ACH-002", "OncotreeCode": "LUAD", "CellLineName": "B"},
    ]
    ids = {
        "KRAS": "3845",
        "EGFR": "1956",
        "MET": "4233",
        "ERBB2": "2064",
        "ALK": "238",
        "TP53": "7157",
        "KEAP1": "9817",
    }
    values = {
        f"{symbol} ({ids[symbol]})": {"ACH-001": "-0.4", "ACH-002": ""} for symbol in GENES.values()
    }
    selected = json.dumps({"models": rows, "values": values}, sort_keys=True, separators=(",", ":"))
    return {
        "schema_version": 1,
        "source": "DepMap",
        "release": "24Q4",
        "retrieved_at": "2026-09-09T00:00:00+00:00",
        "source_manifest": {
            "article_id": 27993248,
            "version": 1,
            "doi": "10.25452/figshare.plus.27993248.v1",
            "license": "CC BY 4.0",
            "files": {name: {**value, "sha256": "a" * 64} for name, value in FILES.items()},
        },
        "selected_rule": "Model.csv rows whose OncotreeCode is exactly LUAD",
        "selected_raw": {"models": rows, "values": values},
        "selected_sha256": hashlib.sha256(selected.encode()).hexdigest(),
        "genes": [
            {
                "gene_id": gene_id,
                "gene_symbol": symbol,
                "matrix_header": f"{symbol} ({ids[symbol]})",
            }
            for gene_id, symbol in GENES.items()
        ],
    }


def test_load_snapshot_keeps_missing_cells_null_and_rejects_corruption(tmp_path):
    from targetflow.depmap_evidence import load_snapshot

    path = tmp_path / "depmap.json"
    path.write_text(json.dumps(payload()))
    result = load_snapshot(path)
    assert result["records"][0]["effects"] == [-0.4, None]
    assert result["model_count"] == 2
    bad = payload()
    bad["selected_raw"]["values"]["KRAS (3845)"]["ACH-001"] = "0"
    path.write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="hash mismatch"):
        load_snapshot(path)


@pytest.mark.parametrize(
    "mutation",
    [
        "duplicate_model",
        "wrong_header",
        "cross_mapped_header",
        "wrong_histology",
        "missing_row",
        "nan",
        "infinity",
        "release",
        "source_hash",
    ],
)
def test_snapshot_rejects_invalid_selected_data(tmp_path, mutation):
    from targetflow.depmap_evidence import load_snapshot

    value = payload()
    if mutation == "duplicate_model":
        value["selected_raw"]["models"].append(copy.deepcopy(value["selected_raw"]["models"][0]))
    elif mutation == "wrong_header":
        value["genes"][0]["matrix_header"] = "KRAS (wrong)"
    elif mutation == "cross_mapped_header":
        value["genes"][0]["matrix_header"] = "EGFR (1956)"
    elif mutation == "wrong_histology":
        value["selected_raw"]["models"][0]["OncotreeCode"] = "LUNG"
    elif mutation == "missing_row":
        del value["selected_raw"]["values"]["KRAS (3845)"]["ACH-002"]
    elif mutation == "nan":
        value["selected_raw"]["values"]["KRAS (3845)"]["ACH-001"] = "NaN"
    elif mutation == "infinity":
        value["selected_raw"]["values"]["KRAS (3845)"]["ACH-001"] = "inf"
    elif mutation == "release":
        value["release"] = "25Q1"
    elif mutation == "source_hash":
        value["source_manifest"]["files"]["Model.csv"]["md5"] = "0" * 32
    selected = json.dumps(value["selected_raw"], sort_keys=True, separators=(",", ":"))
    value["selected_sha256"] = hashlib.sha256(selected.encode()).hexdigest()
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        load_snapshot(path)


def test_dependency_endpoint_is_offline_and_explicit_when_snapshot_fails(tmp_path, monkeypatch):
    import targetflow.api as api_module
    from targetflow.api import create_app

    monkeypatch.setattr(
        api_module, "load_depmap_snapshot", lambda: (_ for _ in ()).throw(ValueError("bad"))
    )
    with TestClient(create_app(tmp_path / "demo.db")) as client:
        response = client.get("/api/dependency-evidence")
    assert response.status_code == 503
    assert "failed validation" in response.json()["detail"]


def test_extract_selected_retains_missing_matrix_model_rows_and_rejects_duplicates():
    from targetflow.depmap_evidence import extract_selected

    models = [
        {"ModelID": "ACH-1", "OncotreeCode": "LUAD", "CellLineName": "A"},
        {"ModelID": "ACH-2", "OncotreeCode": "LUAD", "CellLineName": "B"},
    ]
    headers = [
        "ModelID",
        "KRAS (3845)",
        "EGFR (1956)",
        "MET (4233)",
        "ERBB2 (2064)",
        "ALK (238)",
        "TP53 (7157)",
        "KEAP1 (9817)",
    ]
    row = ["ACH-1", "-0.4", "-0.3", "-0.2", "-0.1", "", "0.2", "0.3"]
    selected = extract_selected(models, headers, [row])
    assert selected["values"]["KRAS (3845)"] == {"ACH-1": "-0.4", "ACH-2": ""}
    with pytest.raises(ValueError, match="duplicate"):
        extract_selected(models, headers + ["KRAS (3845)"], [row + ["-0.4"]])
    # This pinned official CSV serializes its ModelID index with an empty header.
    assert extract_selected(models, [""] + headers[1:], [row]) == selected
    with pytest.raises(ValueError, match="duplicate"):
        extract_selected(models, headers, [row, row])
    with pytest.raises(ValueError, match="irregular"):
        extract_selected(models, headers, [row[:-1]])


@pytest.mark.parametrize("mutation", ["root", "manifest", "file", "gene", "time", "sha", "name"])
def test_malformed_snapshot_fails_as_503(tmp_path, monkeypatch, mutation):
    import targetflow.api as api_module
    from targetflow.depmap_evidence import load_snapshot

    value = payload()
    if mutation == "root":
        value = []
    elif mutation == "manifest":
        value["source_manifest"] = []
    elif mutation == "file":
        value["source_manifest"]["files"]["Model.csv"] = []
    elif mutation == "gene":
        value["genes"][0] = []
    elif mutation == "time":
        value["retrieved_at"] = "invalid"
    elif mutation == "sha":
        value["source_manifest"]["files"]["Model.csv"]["sha256"] = "invalid"
    elif mutation == "name":
        value["selected_raw"]["models"][0]["CellLineName"] = {}
        value["selected_sha256"] = hashlib.sha256(
            json.dumps(value["selected_raw"], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(value))
    monkeypatch.setattr(api_module, "load_depmap_snapshot", lambda: load_snapshot(path))
    with TestClient(
        api_module.create_app(tmp_path / "test.db"), raise_server_exceptions=False
    ) as client:
        assert client.get("/api/dependency-evidence").status_code == 503


def test_download_failure_cleans_partial_and_preserves_existing_cache(tmp_path, monkeypatch):
    import importlib.util
    import io
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "sync_depmap", Path(__file__).parents[1] / "ops/sync_depmap.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "CACHE", tmp_path)
    cache = tmp_path / "Model.csv"
    cache.write_bytes(b"old-cache")

    class Interrupted(io.BytesIO):
        def read(self, size=-1):
            raise TimeoutError("interrupted transfer")

    monkeypatch.setattr(module, "urlopen", lambda *a, **k: Interrupted())
    with pytest.raises(TimeoutError):
        module.download({"name": "Model.csv", "id": 51065297, "size": 3, "computed_md5": "0" * 32})
    assert list(tmp_path.iterdir()) == [cache]
    monkeypatch.setattr(module, "urlopen", lambda *a, **k: io.BytesIO(b"oversized"))
    with pytest.raises(ValueError, match="exceeds"):
        module.download({"name": "Model.csv", "id": 51065297, "size": 3, "computed_md5": "0" * 32})
    assert list(tmp_path.iterdir()) == [cache]
    assert cache.read_bytes() == b"old-cache"


def test_packaged_depmap_is_offline_and_preserves_synthetic_workflow(tmp_path, monkeypatch):
    import urllib.request

    from targetflow.api import create_app

    monkeypatch.setattr(
        urllib.request, "urlopen", lambda *a, **k: pytest.fail("unexpected network")
    )
    with TestClient(create_app(tmp_path / "offline.db")) as client:
        response = client.get("/api/dependency-evidence")
        assert response.status_code == 200
        data = response.json()
        assert data["release"] == "24Q4" and data["model_count"] == 91
        assert len(data["records"]) == 7
        assert all(len(r["effects"]) == 91 for r in data["records"])
        demo = client.get("/api/demo").json()
        study = client.post("/api/studies", json=demo).json()
        assert study["dataset_version"] == "synthetic-lung-v1"
        kras = next(c for c in study["candidates"] if c["gene_symbol"] == "KRAS")
        assert kras["disease_association"] == 0.82
