"""Pinned author-released TCGA-LUAD summary; no statistical refitting."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

from targetflow.public_evidence import GENES

RAW_SHA256 = "0c92841e230d5efb40da35aab3e4b71b7c796edf0f671b1f232cd76543a7d840"
RAW_SIZE = 2934752
SELECTED_SHA256 = "854efa19b44eb9e74cd511573dfc889972b527f2b21bd8b9d35b57d52df1adf0"
COMMIT = "f0d535a81c9d8b6abcabb2b27790338ed3bbf711"
SOURCE_URL = (
    "https://raw.githubusercontent.com/kdavydzenka/deconveilCaseStudies/"
    + COMMIT
    + "/results_tcga/LUAD/new/res_CNnaive.csv"
)
DEFAULT_SNAPSHOT = Path(__file__).parent / "data/public/tcga-luad-cnnaive.json"
HEADER = [
    "",
    "baseMean",
    "log2FoldChange",
    "lfcSE",
    "stat",
    "pvalue",
    "padj",
    "padj_stageR",
    "DE_confirmed",
]
METADATA = {
    "source": "TCGA-LUAD",
    "accession": "TCGA-LUAD",
    "assay": "RNA-seq",
    "disease": "lung_adenocarcinoma",
    "contrast": "TCGA-LUAD tumour versus matched adjacent normal tissue",
    "cohort": {"pairs": 45, "tumour_samples": 45, "normal_samples": 45},
    "method": "Author-released CN-naive PyDESeq2 results",
    "adjustment": "Benjamini-Hochberg per-model FDR; published padj preserved",
    "selection_scope": "all_tested_genes",
    "tested_gene_count": 19830,
    "reported_gene_count": 19830,
    "reporting_filter": "normal mean >10 then no significance filter",
    "commit": COMMIT,
    "source_url": SOURCE_URL,
    "article_url": "https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1014134",
    "raw_sha256": RAW_SHA256,
    "raw_size": RAW_SIZE,
    "pairing": (
        "45 matched sample pairs reported; patient blocking in the fitted model not confirmed"
    ),
    "estimation_note": (
        "Author-reported estimates preserved; "
        "exact fitting and shrinkage settings not reconstructed"
    ),
    "terms": "Author repository MIT license; cite Davydzenka et al. and retain attribution.",
    "license_url": (
        "https://github.com/kdavydzenka/deconveilCaseStudies/blob/" + COMMIT + "/LICENSE"
    ),
}


def fingerprint(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def validate_table(text: str, *, expected_rows: int = 19830) -> dict[str, dict[str, str]]:
    """Check the entire tested universe, including nonsignificant, unselected genes."""
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames != HEADER:
        raise ValueError("TCGA CSV header mismatch")
    rows = {}
    probabilities = []
    for row in reader:
        symbol = row.get("")
        if not symbol or symbol in rows or set(row) != set(HEADER):
            raise ValueError("TCGA duplicate or malformed gene row")
        try:
            values = {key: float(row[key]) for key in HEADER[1:7]}
        except (TypeError, ValueError) as error:
            raise ValueError("TCGA malformed numerical value") from error
        if any(not math.isfinite(value) for value in values.values()):
            raise ValueError("TCGA nonfinite numerical value")
        if not 0 <= values["pvalue"] <= values["padj"] <= 1:
            raise ValueError("TCGA pvalue/padj range mismatch")
        rows[symbol] = row
        probabilities.append((values["pvalue"], values["padj"]))
    if len(rows) != expected_rows:
        raise ValueError("TCGA full tested-gene count mismatch")
    corrected = 1.0
    ordered = sorted(probabilities)
    for rank in range(expected_rows, 0, -1):
        pvalue, published = ordered[rank - 1]
        corrected = min(corrected, pvalue * expected_rows / rank)
        if abs(corrected - published) > 1e-12:
            raise ValueError("TCGA per-model BH adjustment mismatch")
    return rows


def parse_source(raw: bytes) -> dict[str, dict[str, str]]:
    if len(raw) != RAW_SIZE or hashlib.sha256(raw).hexdigest() != RAW_SHA256:
        raise ValueError("TCGA original file size/hash mismatch")
    rows = validate_table(raw.decode("utf-8"))
    selected = {symbol: rows[symbol] for symbol in GENES.values()}
    if fingerprint(selected) != SELECTED_SHA256:
        raise ValueError("TCGA pinned selected values mismatch")
    return selected


def records_from(selected: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    # The pinned hash binds exact source strings, including symbol and ordinary padj column.
    if fingerprint(selected) != SELECTED_SHA256:
        raise ValueError("TCGA selected evidence hash mismatch")
    return [
        {
            "gene_id": gene,
            "gene_symbol": symbol,
            "log2_fold_change": float(selected[symbol]["log2FoldChange"]),
            "padj": float(selected[symbol]["padj"]),
            "status": "available",
        }
        for gene, symbol in GENES.items()
    ]


def load_snapshot(path: Path = DEFAULT_SNAPSHOT) -> dict[str, Any]:
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError("TCGA snapshot schema mismatch")
    if any(data.get(key) != value for key, value in METADATA.items()):
        raise ValueError("TCGA metadata mismatch")
    retrieved = data.get("retrieved_at")
    if not isinstance(retrieved, str) or datetime.fromisoformat(retrieved).tzinfo is None:
        raise ValueError("TCGA retrieval time mismatch")
    selected = data.get("selected_raw")
    if data.get("selected_sha256") != SELECTED_SHA256:
        raise ValueError("TCGA selected evidence hash mismatch")
    records = records_from(selected)
    if data.get("records") != records or data.get("reported_records") != records:
        raise ValueError("TCGA derived records disagree with verified source rows")
    digest = fingerprint({**METADATA, "selected_raw": selected})
    if data.get("sha256") != digest:
        raise ValueError("TCGA snapshot fingerprint mismatch")
    return {
        **METADATA,
        "sha256": digest,
        "retrieved_at": retrieved,
        "selected_sha256": SELECTED_SHA256,
        "records": records,
        "reported_records": records,
    }
