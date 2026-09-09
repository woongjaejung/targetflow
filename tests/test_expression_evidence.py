import json

import pytest


def test_published_expression_preserves_reporting_scope_and_missing_targets():
    from targetflow.expression_evidence import load_snapshot

    data = load_snapshot()
    assert data["accession"] == "GSE40419"
    assert data["reported_gene_count"] == 2273
    assert data["cohort"]["pairs"] == 34
    assert len(data["records"]) == 7
    assert all(
        r["status"] == "not_reported" and r["padj"] is None and r["log2_fold_change"] is None
        for r in data["records"]
    )
    assert len(data["reported_records"]) == 10
    assert all(
        r["padj"] < 0.05 and abs(r["log2_fold_change"]) > 1 for r in data["reported_records"]
    )


@pytest.mark.parametrize("mutation", ["hash", "contrast", "duplicate", "pvalue", "nan"])
def test_expression_snapshot_rejects_inconsistent_content(tmp_path, mutation):
    from targetflow.expression_evidence import DEFAULT_SNAPSHOT, fingerprint, load_snapshot

    value = json.loads(DEFAULT_SNAPSHOT.read_text())
    if mutation == "hash":
        value["sha256"] = "0" * 64
    elif mutation == "contrast":
        value["content"]["metadata"]["contrast"] = "normal vs tumour"
    elif mutation == "duplicate":
        ids = value["content"]["reported_gene_ids"]
        ids[1] = ids[0]
    elif mutation == "pvalue":
        value["content"]["metadata"]["adjustment"] = "unadjusted PValue"
    elif mutation == "nan":
        value["content"]["preview"][0]["log2_fold_change"] = float("nan")
    if mutation != "hash":
        value["sha256"] = fingerprint(value["content"])
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        load_snapshot(path)
