"""Fetch a small, release-checked public association snapshot from the official endpoint."""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

from targetflow.public_evidence import ENDPOINT, make_snapshot, query_payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Snapshot already exists; choose a new path instead of overwriting it.")
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(query_payload()).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "TargetFlow-research-demo/0.1"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise SystemExit("Response exceeds snapshot size limit")
    snapshot = make_snapshot(raw.decode("utf-8"), args.release)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as destination:
        destination.write(json.dumps(snapshot, indent=2) + "\n")
    print(
        json.dumps(
            {"path": str(args.output), "release": args.release, "sha256": snapshot["raw_sha256"]}
        )
    )


if __name__ == "__main__":
    main()
