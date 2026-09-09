"""Fetch/verify one fixed author summary and publish a new immutable snapshot."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

from targetflow.tcga_expression import (
    METADATA,
    RAW_SIZE,
    SELECTED_SHA256,
    SOURCE_URL,
    fingerprint,
    load_snapshot,
    parse_source,
    records_from,
)


def obtain(cache: Path) -> bytes:
    if cache.exists():
        raw = cache.read_bytes()
        parse_source(raw)
        return raw
    with urlopen(SOURCE_URL, timeout=30) as response:
        raw = response.read(RAW_SIZE + 1)
    parse_source(raw)
    cache.parent.mkdir(parents=True, exist_ok=True)
    with cache.open("xb") as handle:
        handle.write(raw)
    return raw


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--cache",
        type=Path,
        default=Path(".local/expression-candidates/deconveil-LUAD-CNnaive.csv"),
    )
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Refusing to overwrite existing TCGA snapshot")
    selected = parse_source(obtain(args.cache))
    records = records_from(selected)
    out = {
        **METADATA,
        "schema_version": 1,
        "selected_raw": selected,
        "selected_sha256": SELECTED_SHA256,
        "sha256": fingerprint({**METADATA, "selected_raw": selected}),
        "retrieved_at": datetime.now(UTC).isoformat(),
        "records": records,
        "reported_records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=args.output.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(out, handle, indent=2, allow_nan=False)
            handle.write("\n")
        load_snapshot(temporary)
        os.link(temporary, args.output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print(
        json.dumps({"tested_genes": 19830, "selected_genes": len(records), "sha256": out["sha256"]})
    )


if __name__ == "__main__":
    main()
