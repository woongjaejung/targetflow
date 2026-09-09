#!/usr/bin/env python3
"""Download and derive one fixed, verified DepMap 24Q4 LUAD evidence snapshot."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

from targetflow.depmap_evidence import expected_header, extract_selected, load_snapshot
from targetflow.public_evidence import GENES

ARTICLE_URL = "https://api.figshare.com/v2/articles/27993248/versions/1"
CACHE = Path(".local/depmap-24q4")
FILES = {"Model.csv", "CRISPRGeneEffect.csv"}
EXPECTED = {
    "Model.csv": (51065297, 645696, "675210d17675f3517b0ce39a3c274f16"),
    "CRISPRGeneEffect.csv": (51064667, 428678699, "6edf7ade09b9b34199210b559d4745d3"),
}


def digest(path: Path, algorithm: str) -> str:
    hasher = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def download(file: dict[str, object]) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    destination = CACHE / str(file["name"])
    expected_size, expected_md5 = int(file["size"]), str(file["computed_md5"])
    if (
        destination.exists()
        and destination.stat().st_size == expected_size
        and digest(destination, "md5") == expected_md5
    ):
        return destination
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            with urlopen(
                f"https://ndownloader.figshare.com/files/{file['id']}", timeout=90
            ) as response:
                size = 0
                while block := response.read(1024 * 1024):
                    size += len(block)
                    if size > expected_size:
                        raise ValueError("Download exceeds pinned file size")
                    temporary.write(block)
        if (
            temporary_path.stat().st_size != expected_size
            or digest(temporary_path, "md5") != expected_md5
        ):
            raise ValueError(f"download verification failed for {file['name']}")
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit(f"refusing to overwrite existing output: {args.output}")
    with urlopen(ARTICLE_URL, timeout=30) as response:
        article = json.load(response)
    if (
        article.get("doi") != "10.25452/figshare.plus.27993248.v1"
        or article.get("license", {}).get("name") != "CC BY 4.0"
    ):
        raise SystemExit("fixed DepMap article metadata mismatch")
    files = {entry["name"]: entry for entry in article["files"] if entry["name"] in FILES}
    if set(files) != FILES:
        raise SystemExit("fixed DepMap article files mismatch")
    for name, expected in EXPECTED.items():
        entry = files[name]
        if (entry.get("id"), entry.get("size"), entry.get("computed_md5")) != expected:
            raise SystemExit("fixed DepMap article file manifest mismatch")
    model_path, matrix_path = download(files["Model.csv"]), download(files["CRISPRGeneEffect.csv"])
    with model_path.open(newline="") as handle:
        models = [
            {
                key: row.get(key, "")
                for key in ("ModelID", "CellLineName", "OncotreeCode", "OncotreeLineage")
            }
            for row in csv.DictReader(handle)
            if row.get("OncotreeCode") == "LUAD"
        ]
    model_ids = [row["ModelID"] for row in models]
    if len(model_ids) != 91 or len(set(model_ids)) != len(model_ids):
        raise SystemExit("expected exactly 91 unique LUAD ModelID rows")
    with matrix_path.open(newline="") as handle:
        reader = csv.reader(handle)
        headers = next(reader, None)
        if headers is None:
            raise SystemExit("CRISPR gene-effect matrix is empty")
        selected = extract_selected(models, headers, reader)
    manifest_files = {
        name: {
            "id": entry["id"],
            "size": entry["size"],
            "md5": entry["computed_md5"],
            "sha256": digest(path, "sha256"),
        }
        for name, entry, path in (
            ("Model.csv", files["Model.csv"], model_path),
            ("CRISPRGeneEffect.csv", files["CRISPRGeneEffect.csv"], matrix_path),
        )
    }
    snapshot = {
        "schema_version": 1,
        "source": "DepMap",
        "release": "24Q4",
        "retrieved_at": datetime.now(UTC).isoformat(),
        "source_manifest": {
            "article_id": 27993248,
            "version": 1,
            "doi": article["doi"],
            "license": article["license"]["name"],
            "files": manifest_files,
        },
        "selected_rule": "Model.csv rows whose OncotreeCode is exactly LUAD",
        "selected_raw": selected,
        "selected_sha256": hashlib.sha256(
            json.dumps(selected, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest(),
        "genes": [
            {
                "gene_id": gene_id,
                "gene_symbol": symbol,
                "matrix_header": expected_header(symbol),
            }
            for gene_id, symbol in GENES.items()
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=args.output.parent, mode="w", encoding="utf-8", delete=False
    ) as temporary:
        temporary.write(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n")
        temporary_path = Path(temporary.name)
    try:
        load_snapshot(temporary_path)
        os.link(temporary_path, args.output)
    except FileExistsError as error:
        raise SystemExit(f"refusing to overwrite existing output: {args.output}") from error
    finally:
        temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
