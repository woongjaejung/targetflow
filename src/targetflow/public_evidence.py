"""Verified, offline Open Targets association snapshots; never synthetic candidate scores."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ENDPOINT = "https://api.platform.opentargets.org/api/v4/graphql"
DISEASE_ID = "MONDO_0005061"
GENES = {
    "ENSG00000133703": "KRAS",
    "ENSG00000146648": "EGFR",
    "ENSG00000105976": "MET",
    "ENSG00000141736": "ERBB2",
    "ENSG00000171094": "ALK",
    "ENSG00000141510": "TP53",
    "ENSG00000079999": "KEAP1",
}
QUERY = """query TargetFlowLuad($disease: String!, $genes: [String!]!) {
  meta { dataVersion { year month iteration } }
  disease(efoId: $disease) {
    id name
    associatedTargets(Bs: $genes, enableIndirect: false, page: {index: 0, size: 20}) {
      count rows { target { id approvedSymbol } score datasourceScores { id score } }
    }
  }
}"""
DEFAULT_SNAPSHOT = Path(__file__).parent / "data/public/opentargets-26.06-luad.json"


def query_payload() -> dict[str, Any]:
    return {"query": QUERY, "variables": {"disease": DISEASE_ID, "genes": list(GENES)}}


def score(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Association score must be numeric")
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Association score must be finite and between 0 and 1")
    return float(value)


def normalize(raw: str) -> dict[str, Any]:
    payload = json.loads(raw)
    if payload.get("errors"):
        raise ValueError("Open Targets returned GraphQL errors")
    data = payload["data"]
    disease = data["disease"]
    if disease["id"] != DISEASE_ID or disease["name"] != "lung adenocarcinoma":
        raise ValueError("Disease identity mismatch")
    version = data["meta"]["dataVersion"]
    release = f"{version['year']}.{version['month']}"
    if version.get("iteration") is not None:
        release += f".{version['iteration']}"
    association = disease["associatedTargets"]
    rows = association["rows"]
    if association["count"] != len(rows):
        raise ValueError("Incomplete association page")
    found = {}
    for row in rows:
        target = row["target"]
        gene_id = target["id"]
        if gene_id not in GENES or target["approvedSymbol"] != GENES[gene_id]:
            raise ValueError("Target identity mismatch")
        if gene_id in found:
            raise ValueError("Duplicate target")
        sources = []
        seen = set()
        for source in row["datasourceScores"]:
            if not isinstance(source["id"], str) or not source["id"] or source["id"] in seen:
                raise ValueError("Invalid or duplicate evidence source")
            seen.add(source["id"])
            sources.append({"id": source["id"], "score": score(source["score"])})
        found[gene_id] = {"score": score(row["score"]), "sources": sources}
    records = [
        {
            "gene_id": gene_id,
            "gene_symbol": symbol,
            "score": found.get(gene_id, {}).get("score"),
            "sources": found.get(gene_id, {}).get("sources", []),
            "status": "available" if gene_id in found else "not_returned",
            "url": f"https://platform.opentargets.org/evidence/{gene_id}/{DISEASE_ID}",
        }
        for gene_id, symbol in GENES.items()
    ]
    return {
        "release": release,
        "disease": {"id": disease["id"], "name": disease["name"]},
        "records": records,
    }


def make_snapshot(raw: str, expected_release: str) -> dict[str, Any]:
    normalized = normalize(raw)
    if normalized["release"] != expected_release:
        raise ValueError(f"Expected release {expected_release}; received {normalized['release']}")
    return {
        "schema_version": 1,
        "source": "Open Targets",
        "endpoint": ENDPOINT,
        "release": expected_release,
        "retrieved_at": datetime.now(UTC).isoformat(),
        "query": query_payload(),
        "raw_response": raw,
        "raw_sha256": hashlib.sha256(raw.encode()).hexdigest(),
        "license_url": "https://platform-docs.opentargets.org/data-access",
    }


def load_snapshot(path: Path = DEFAULT_SNAPSHOT) -> dict[str, Any]:
    envelope = json.loads(path.read_text())
    if envelope["schema_version"] != 1 or envelope["source"] != "Open Targets":
        raise ValueError("Unknown snapshot schema or source")
    if envelope["endpoint"] != ENDPOINT or envelope["query"] != query_payload():
        raise ValueError("Snapshot query mismatch")
    raw = envelope["raw_response"]
    if hashlib.sha256(raw.encode()).hexdigest() != envelope["raw_sha256"]:
        raise ValueError("Snapshot hash mismatch")
    normalized = normalize(raw)
    if normalized["release"] != envelope["release"]:
        raise ValueError("Snapshot release mismatch")
    datetime.fromisoformat(envelope["retrieved_at"])
    return {
        **normalized,
        "source": "Open Targets",
        "status": "cached_public",
        "retrieved_at": envelope["retrieved_at"],
        "sha256": envelope["raw_sha256"],
        "scope": "direct_only",
        "license_url": "https://platform-docs.opentargets.org/data-access",
        "scoring_url": "https://platform-docs.opentargets.org/associations",
    }
