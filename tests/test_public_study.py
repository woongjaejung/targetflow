# ruff: noqa: E501
import copy

import pytest
from fastapi.testclient import TestClient

import targetflow.api as api_module
from targetflow.api import create_app

GENE = "ENSG00000133703"


def expression():
    return {
        "source": "GEO",
        "accession": "GSE1",
        "assay": "RNA-seq",
        "disease": "lung_adenocarcinoma",
        "contrast": "tumour vs normal",
        "method": "provided summary",
        "sha256": "e" * 64,
        "records": [
            {"gene_id": GENE, "gene_symbol": "KRAS", "log2_fold_change": 1.2, "padj": 0.01}
        ],
    }


def association():
    return {
        "source": "Open Targets",
        "release": "26.06",
        "sha256": "a" * 64,
        "records": [{"gene_id": GENE, "gene_symbol": "KRAS", "score": 0.7, "status": "available"}],
    }


def dependency():
    return {
        "source": "DepMap",
        "release": "24Q4",
        "selected_sha256": "d" * 64,
        "models": [{"ModelID": "ACH-REAL", "CellLineName": "Real", "OncotreeCode": "LUAD"}],
        "records": [{"gene_id": GENE, "gene_symbol": "KRAS", "effects": [-0.5]}],
    }


def test_public_study_snapshots_real_values_and_rejects_synthetic_models(tmp_path, monkeypatch):
    monkeypatch.setattr(api_module, "load_expression_snapshot", expression)
    monkeypatch.setattr(api_module, "load_snapshot", association)
    monkeypatch.setattr(api_module, "load_depmap_snapshot", dependency)
    with TestClient(create_app(tmp_path / "public.db")) as client:
        created = client.post("/api/public-studies", json={"name": "Cached public study"})
        assert created.status_code == 201, created.text
        study = created.json()
        candidate = study["candidates"][0]
        assert study["evidence_mode"] == "public"
        assert candidate["signal_count"] == 2
        assert candidate["dependency_effect"] is None and candidate["selective"] is None
        assert candidate["models"][0]["id"] == "ACH-REAL"
        assert (
            client.post(
                "/api/proposals",
                json={
                    "study_id": study["id"],
                    "gene_id": GENE,
                    "model_id": "SYN-LUAD-01",
                    "rationale": "This must be rejected because it is not a measured public model.",
                },
            ).status_code
            == 422
        )
        proposal = client.post(
            "/api/proposals",
            json={
                "study_id": study["id"],
                "gene_id": GENE,
                "model_id": "ACH-REAL",
                "rationale": "Record the measured model-specific effect for internal review.",
            },
        ).json()
        monkeypatch.setattr(
            api_module, "load_expression_snapshot", lambda: (_ for _ in ()).throw(ValueError())
        )
        assert client.get(f"/api/studies/{study['id']}").json()["candidates"] == study["candidates"]
        assert client.get(f"/api/proposals/{proposal['id']}").json()["snapshot"] == candidate


def test_public_study_requires_all_cached_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(
        api_module, "load_expression_snapshot", lambda: (_ for _ in ()).throw(ValueError())
    )
    with TestClient(create_app(tmp_path / "missing.db")) as client:
        assert client.post("/api/public-studies", json={"name": "No fallback"}).status_code == 503


def test_real_public_study_missing_expression_approval_and_restart(tmp_path, monkeypatch):
    from targetflow.expression_evidence import load_snapshot as legacy_expression

    monkeypatch.setattr(api_module, "load_expression_snapshot", legacy_expression)
    db = tmp_path / "public-full.db"
    with TestClient(create_app(db)) as client:
        result = client.post("/api/public-studies", json={"name": "Published evidence review"})
        assert result.status_code == 201, result.text
        study = result.json()
        assert len(study["candidates"]) == 7
        assert all(
            c["log2_fold_change"] is None and c["padj"] is None and not c["signals"]["expression"]
            for c in study["candidates"]
        )
        assert all(c["signal_total"] == 2 and len(c["models"]) == 53 for c in study["candidates"])
        candidate = next(c for c in study["candidates"] if c["gene_symbol"] == "KRAS")
        model = candidate["models"][0]
        body = {
            "study_id": study["id"],
            "gene_id": candidate["gene_id"],
            "model_id": model["id"],
            "rationale": "Review the actual model effect while preserving unreported expression.",
        }
        assert (
            client.post("/api/proposals", json={**body, "model_id": "ACH-000033"}).status_code
            == 422
        )
        proposal = client.post("/api/proposals", json=body).json()
        assert (
            proposal["snapshot"] == candidate
            and proposal["model"]["dependency_effect"] == model["dependency_effect"]
        )
        assert (
            client.post(
                f"/api/proposals/{proposal['id']}/request",
                json={"revision": 1, "idempotency_key": "public-1"},
            ).status_code
            == 409
        )
        for name in ["load_expression_snapshot", "load_snapshot", "load_depmap_snapshot"]:
            monkeypatch.setattr(
                api_module, name, lambda: (_ for _ in ()).throw(ValueError("source disappeared"))
            )
        assert client.get(f"/api/studies/{study['id']}").json()["candidates"] == study["candidates"]
        approved = client.post(
            f"/api/proposals/{proposal['id']}/approve",
            json={
                "revision": 1,
                "reviewer": "Researcher",
                "note": "The published significant-only reporting limits were reviewed.",
            },
        ).json()
        payload = {"revision": approved["revision"], "idempotency_key": "public-1"}
        first = client.post(f"/api/proposals/{proposal['id']}/request", json=payload)
        repeat = client.post(f"/api/proposals/{proposal['id']}/request", json=payload)
        assert first.status_code == 201 and repeat.status_code == 200
        assert first.json()["id"] == repeat.json()["id"]
        assert first.json()["dataset_version"] == study["dataset_version"]
    with TestClient(create_app(db)) as client:
        assert client.get(f"/api/proposals/{proposal['id']}").json()["snapshot"] == candidate
        assert len(client.get("/api/requests").json()) == 1


@pytest.mark.parametrize(
    "mutation", ["duplicate", "nan", "half_null", "wrong_symbol", "wrong_histology", "wrong_source"]
)
def test_public_bundle_rejects_conflicting_sources(tmp_path, monkeypatch, mutation):
    from targetflow.depmap_evidence import load_snapshot as dependency_snapshot
    from targetflow.expression_evidence import load_snapshot as expression_snapshot

    expr = expression_snapshot()
    dep = dependency_snapshot()
    if mutation == "duplicate":
        expr["records"].append(copy.deepcopy(expr["records"][0]))
    elif mutation == "nan":
        expr["records"][0].update(log2_fold_change=float("nan"), padj=0.01, status="available")
    elif mutation == "half_null":
        expr["records"][0]["padj"] = 0.01
    elif mutation == "wrong_symbol":
        expr["records"][0]["gene_symbol"] = "EGFR"
    elif mutation == "wrong_histology":
        dep["models"][0]["OncotreeCode"] = "LUSC"
    else:
        dep["source"] = "Not DepMap"
    monkeypatch.setattr(api_module, "load_expression_snapshot", lambda: expr)
    monkeypatch.setattr(api_module, "load_depmap_snapshot", lambda: dep)
    with TestClient(create_app(tmp_path / "bad.db")) as client:
        assert (
            client.post("/api/public-studies", json={"name": "Invalid source"}).status_code == 503
        )
        assert client.get("/api/studies").json() == []


def test_new_tcga_source_keeps_existing_gse_study_unchanged(tmp_path, monkeypatch):
    from targetflow.expression_evidence import load_snapshot as legacy_expression

    with TestClient(create_app(tmp_path / "source-upgrade.db")) as client:
        with monkeypatch.context() as old:
            old.setattr(api_module, "load_expression_snapshot", legacy_expression)
            legacy = client.post("/api/public-studies", json={"name": "Legacy GSE40419"}).json()
        response = client.post("/api/public-studies", json={"name": "TCGA full results"})
        assert response.status_code == 201, response.text
        current = response.json()
        assert current["dataset_version"] != legacy["dataset_version"]
        assert client.get(f"/api/studies/{legacy['id']}").json() == legacy
        assert all(
            c["log2_fold_change"] is not None and c["padj"] is not None
            for c in current["candidates"]
        )
        assert {c["gene_symbol"] for c in current["candidates"] if c["signals"]["expression"]} == {
            "MET"
        }
        source = current["candidates"][0]["evidence_provenance"]["sources"]["expression"]
        assert source["accession"] == "TCGA-LUAD" and source["tested_gene_count"] == 19830
        assert client.get("/api/expression-evidence").json() == source
        assert (
            client.post(
                "/api/public-studies", json={"name": "Client tamper", "padj": 0}
            ).status_code
            == 422
        )
