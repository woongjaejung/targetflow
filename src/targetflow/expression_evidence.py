"""Pinned published RNA-seq summary; unreported genes are never assigned zero."""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from targetflow.public_evidence import GENES

SOURCE_URL = "https://media.springernature.com/original/springer-static/esm/art%3A10.1007%2Fs13277-015-3576-y/MediaObjects/13277_2015_3576_MOESM2_ESM.xlsx"
WORKBOOK_SHA256 = "2a7705c832e41558a3dd44d811169e501bba50858f1de80432da9d45c9019dd3"
WORKBOOK_SIZE = 661885
DEFAULT_SNAPSHOT = Path(__file__).parent / "data/public/gse40419-li2015-nonsmoker.json"
METADATA = {
    "source": "Li et al., Tumor Biology (2015)",
    "accession": "GSE40419",
    "doi": "10.1007/s13277-015-3576-y",
    "source_url": SOURCE_URL,
    "article_url": "https://link.springer.com/article/10.1007/s13277-015-3576-y",
    "assay": "RNA-seq",
    "disease": "lung_adenocarcinoma",
    "contrast": "Nonsmoker LUAD tumour versus paired normal lung tissue",
    "cohort": {"pairs": 34, "tumour_samples": 34, "normal_samples": 34, "smoking": "nonsmoker"},
    "method": "Published edgeR generalized linear model with paired patient terms",
    "adjustment": "Benjamini-Hochberg FDR as published; not recalculated",
    "tested_gene_count": 17757,
    "reported_gene_count": 2273,
    "selection_scope": "published_significant_only",
    "reporting_filter": "FDR < 0.05 and absolute log2 fold change > 1",
    "worksheet": "sig_non",
    "value_columns": {
        "gene_id": "ID",
        "gene_symbol": "GENE",
        "log2_fold_change": "logFC",
        "padj": "FDR",
    },
    "workbook_sha256": WORKBOOK_SHA256,
    "workbook_bytes": WORKBOOK_SIZE,
    "terms": (
        "Published supplementary data; cite Li et al. and consult publisher terms. "
        "No CC license asserted."
    ),
}


def fingerprint(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def validate_content(content: Any) -> dict[str, Any]:
    if not isinstance(content, dict) or content.get("metadata") != METADATA:
        raise ValueError("Expression metadata does not match the pinned analysis")
    ids = content.get("reported_gene_ids")
    if (
        not isinstance(ids, list)
        or len(ids) != 2273
        or any(not isinstance(g, str) or not re.fullmatch(r"ENSG\d{11}", g) for g in ids)
    ):
        raise ValueError("Expression reported gene identifiers are invalid")
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate reported expression gene")
    # Verified property of this pinned significant-only sheet, not a claim of no expression.
    if set(GENES).intersection(ids):
        raise ValueError("Pinned target reporting membership changed")
    preview = content.get("preview")
    if not isinstance(preview, list) or len(preview) != 10:
        raise ValueError("Expression preview is incomplete")
    seen = set()
    for row in preview:
        if not isinstance(row, dict):
            raise ValueError("Expression preview row is malformed")
        gene = row.get("gene_id")
        if not isinstance(gene, str) or gene not in ids or gene in seen:
            raise ValueError("Expression preview gene identity mismatch")
        seen.add(gene)
        if not isinstance(row.get("gene_symbol"), str) or not row["gene_symbol"]:
            raise ValueError("Expression gene symbol is missing")
        fc, padj = row.get("log2_fold_change"), row.get("padj")
        if any(
            isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
            for v in (fc, padj)
        ):
            raise ValueError("Expression values must be finite numbers")
        if not 0 <= padj < 0.05 or abs(fc) <= 1:
            raise ValueError("Expression preview conflicts with the published reporting filter")
    return content


def load_snapshot(path: Path = DEFAULT_SNAPSHOT) -> dict[str, Any]:
    value = json.loads(path.read_text())
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise ValueError("Unknown expression snapshot schema")
    content = validate_content(value.get("content"))
    if value.get("sha256") != fingerprint(content):
        raise ValueError("Expression snapshot fingerprint mismatch")
    retrieved = value.get("retrieved_at")
    if not isinstance(retrieved, str) or datetime.fromisoformat(retrieved).tzinfo is None:
        raise ValueError("Expression retrieval time is invalid")
    return {
        **content["metadata"],
        "sha256": value["sha256"],
        "retrieved_at": retrieved,
        "reported_records": content["preview"],
        "records": [
            {
                "gene_id": gene,
                "gene_symbol": symbol,
                "log2_fold_change": None,
                "padj": None,
                "status": "not_reported",
            }
            for gene, symbol in GENES.items()
        ],
    }
