"""Verify and extract the fixed published XLSX summary, without rerunning statistics."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

from openpyxl import load_workbook

from targetflow.expression_evidence import (
    METADATA,
    SOURCE_URL,
    WORKBOOK_SHA256,
    WORKBOOK_SIZE,
    fingerprint,
    load_snapshot,
    validate_content,
)
from targetflow.public_evidence import GENES

CACHE = Path(".local/expression/GSE40419-published-DE.xlsx")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Refusing to overwrite existing expression snapshot")
    raw = CACHE.read_bytes() if CACHE.exists() else None
    if raw is None:
        with urlopen(SOURCE_URL, timeout=30) as response:
            raw = response.read(WORKBOOK_SIZE + 1)
    if len(raw) != WORKBOOK_SIZE or hashlib.sha256(raw).hexdigest() != WORKBOOK_SHA256:
        raise ValueError("Published expression workbook failed size/hash verification")
    if not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        with CACHE.open("xb") as handle:
            handle.write(raw)
    workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        reader = workbook["sig_non"].iter_rows(values_only=True)
        if tuple(next(reader)) != ("ID", "logFC", "logCPM", "LR", "PValue", "FDR", "GENE"):
            raise ValueError("Published worksheet schema changed")
        rows = []
        for gene, fc, _, _, pvalue, fdr, symbol in reader:
            if any(
                isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                for v in (fc, pvalue, fdr)
            ):
                raise ValueError("Invalid published numerical value")
            if not 0 <= pvalue <= fdr < 0.05 or abs(fc) <= 1:
                raise ValueError("Published significance filter mismatch")
            if symbol in GENES.values() or gene in GENES:
                raise ValueError("Pinned target membership differs from audited source")
            rows.append(
                {"gene_id": gene, "gene_symbol": symbol, "log2_fold_change": fc, "padj": fdr}
            )
    finally:
        workbook.close()
    content = validate_content(
        {
            "metadata": METADATA,
            "reported_gene_ids": [r["gene_id"] for r in rows],
            "preview": rows[:10],
        }
    )
    envelope = {
        "schema_version": 1,
        "retrieved_at": datetime.now(UTC).isoformat(),
        "content": content,
        "sha256": fingerprint(content),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=args.output.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(envelope, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        load_snapshot(temporary)
        os.link(temporary, args.output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print(
        json.dumps(
            {
                "reported_genes": len(rows),
                "target_rows_not_reported": len(GENES),
                "sha256": envelope["sha256"],
            }
        )
    )


if __name__ == "__main__":
    main()
