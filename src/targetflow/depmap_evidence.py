"""Verified, offline DepMap CRISPR gene-effect evidence; never synthetic workflow input."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from targetflow.public_evidence import GENES

RELEASE = "24Q4"
ARTICLE_ID = 27993248
ARTICLE_VERSION = 1
DOI = "10.25452/figshare.plus.27993248.v1"
OFFICIAL_FILES = {
    "Model.csv": {"id": 51065297, "size": 645696, "md5": "675210d17675f3517b0ce39a3c274f16"},
    "CRISPRGeneEffect.csv": {
        "id": 51064667,
        "size": 428678699,
        "md5": "6edf7ade09b9b34199210b559d4745d3",
    },
}
NCBI_IDS = {
    "KRAS": "3845",
    "EGFR": "1956",
    "MET": "4233",
    "ERBB2": "2064",
    "ALK": "238",
    "TP53": "7157",
    "KEAP1": "9817",
}
DEFAULT_SNAPSHOT = Path(__file__).parent / "data/public/depmap-24q4-luad.json"


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _finite_or_missing(value: str) -> float | None:
    if not isinstance(value, str):
        raise ValueError("Gene-effect cell must be a string")
    if value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError("Gene-effect value must be numeric or empty") from error
    if not math.isfinite(number):
        raise ValueError("Gene-effect value must be finite")
    return number


def expected_header(symbol: str) -> str:
    return f"{symbol} ({NCBI_IDS[symbol]})"


def _mapping(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("DepMap snapshot object is malformed")
    return value


def _sha256(value: Any) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise ValueError("DepMap SHA-256 format mismatch")


def extract_selected(
    models: list[dict[str, str]], headers: list[str], rows: Iterable[list[str]]
) -> dict[str, Any]:
    # This fixed release writes its ModelID dataframe index with an empty header.
    if len(headers) != len(set(headers)) or not headers or headers[0] not in {"", "ModelID"}:
        raise ValueError("DepMap matrix has duplicate or invalid columns")
    required = {expected_header(symbol) for symbol in GENES.values()}
    if not required.issubset(headers):
        raise ValueError("DepMap fixed gene headers are absent")
    model_ids = [model.get("ModelID", "") for model in models]
    if len(model_ids) != len(set(model_ids)) or not all(model_ids):
        raise ValueError("DepMap model IDs are not unique")
    indexes = {header: headers.index(header) for header in required}
    values = {header: {model_id: "" for model_id in model_ids} for header in required}
    seen: set[str] = set()
    for row in rows:
        if len(row) != len(headers):
            raise ValueError("DepMap matrix has irregular row length")
        model_id = row[0]
        if not model_id:
            raise ValueError("DepMap matrix has an empty model ID")
        if model_id in seen:
            raise ValueError("DepMap matrix has duplicate model rows")
        seen.add(model_id)
        if model_id in values[next(iter(required))]:
            for header, index in indexes.items():
                values[header][model_id] = row[index]
    return {"models": models, "values": values}


def load_snapshot(path: Path = DEFAULT_SNAPSHOT) -> dict[str, Any]:
    envelope = _mapping(json.loads(path.read_text()))
    if envelope.get("schema_version") != 1 or envelope.get("source") != "DepMap":
        raise ValueError("Unknown DepMap snapshot schema or source")
    if envelope.get("release") != RELEASE:
        raise ValueError("DepMap release mismatch")
    retrieved_at = envelope.get("retrieved_at")
    if not isinstance(retrieved_at, str) or datetime.fromisoformat(retrieved_at).tzinfo is None:
        raise ValueError("DepMap retrieval time must include a timezone")
    if envelope.get("selected_rule") != "Model.csv rows whose OncotreeCode is exactly LUAD":
        raise ValueError("DepMap model selection rule mismatch")
    manifest = _mapping(envelope.get("source_manifest"))
    if (
        manifest.get("article_id") != ARTICLE_ID
        or manifest.get("version") != ARTICLE_VERSION
        or manifest.get("doi") != DOI
        or manifest.get("license") != "CC BY 4.0"
    ):
        raise ValueError("DepMap source manifest mismatch")
    files = _mapping(manifest.get("files"))
    if set(files) != set(OFFICIAL_FILES):
        raise ValueError("DepMap source files mismatch")
    for name, expected in OFFICIAL_FILES.items():
        item = _mapping(files[name])
        if any(item.get(key) != value for key, value in expected.items()):
            raise ValueError("DepMap source file hash mismatch")
        _sha256(item.get("sha256"))
    selected = envelope.get("selected_raw")
    selected_hash = envelope.get("selected_sha256")
    _sha256(selected_hash)
    if hashlib.sha256(_canonical(selected).encode()).hexdigest() != selected_hash:
        raise ValueError("DepMap selected-data hash mismatch")
    models = selected.get("models") if isinstance(selected, dict) else None
    values = selected.get("values") if isinstance(selected, dict) else None
    if not isinstance(models, list) or not isinstance(values, dict) or not models:
        raise ValueError("DepMap selected data mismatch")
    if set(values) != {expected_header(symbol) for symbol in GENES.values()}:
        raise ValueError("DepMap selected columns mismatch")
    model_ids: list[str] = []
    for model in models:
        if not isinstance(model, dict) or model.get("OncotreeCode") != "LUAD":
            raise ValueError("DepMap model histology mismatch")
        if any(
            not isinstance(model.get(key, ""), str) for key in ("CellLineName", "OncotreeLineage")
        ):
            raise ValueError("DepMap model labels must be strings")
        model_id = model.get("ModelID")
        if not isinstance(model_id, str) or not model_id or model_id in model_ids:
            raise ValueError("DepMap model ID mismatch")
        model_ids.append(model_id)
    genes = envelope.get("genes")
    if not isinstance(genes, list) or len(genes) != len(GENES):
        raise ValueError("DepMap gene selection mismatch")
    seen_genes: set[str] = set()
    records = []
    for gene in genes:
        gene = _mapping(gene)
        gene_id, symbol, header = (
            gene.get("gene_id"),
            gene.get("gene_symbol"),
            gene.get("matrix_header"),
        )
        if (
            not isinstance(gene_id, str)
            or gene_id not in GENES
            or GENES[gene_id] != symbol
            or gene_id in seen_genes
        ):
            raise ValueError("DepMap gene identity mismatch")
        seen_genes.add(gene_id)
        if not isinstance(header, str) or header != expected_header(symbol) or header not in values:
            raise ValueError("DepMap matrix header mismatch")
        raw_effects = values[header]
        if not isinstance(raw_effects, dict) or set(raw_effects) != set(model_ids):
            raise ValueError("DepMap selected matrix rows mismatch")
        effects = [_finite_or_missing(raw_effects[model_id]) for model_id in model_ids]
        records.append(
            {"gene_id": gene_id, "gene_symbol": symbol, "matrix_header": header, "effects": effects}
        )
    if seen_genes != set(GENES):
        raise ValueError("DepMap fixed gene list mismatch")
    return {
        "source": "DepMap",
        "release": RELEASE,
        "doi": DOI,
        "license": "CC BY 4.0",
        "retrieved_at": envelope.get("retrieved_at"),
        "source_manifest": manifest,
        "selected_sha256": envelope["selected_sha256"],
        "model_count": len(models),
        "models": models,
        "records": records,
        "meaning": {
            "zero": "nonessential median reference",
            "minus_one": "common-essential median reference",
            "interpretation": (
                "More-negative Chronos gene-effect values indicate a stronger fitness signal; "
                "they are not drug response or normal-tissue selectivity."
            ),
        },
    }
