import copy
import json

import pytest

from targetflow import tcga_expression as evidence


def test_real_snapshot_values_and_complete_tested_scope():
    value = evidence.load_snapshot()
    assert value["tested_gene_count"] == 19830
    assert len(value["records"]) == 7
    met = next(r for r in value["records"] if r["gene_symbol"] == "MET")
    assert met["log2_fold_change"] == 1.3043297415016548
    assert met["padj"] == 7.928631972515362e-09
    alk = next(r for r in value["records"] if r["gene_symbol"] == "ALK")
    assert alk["padj"] > 0.05 and alk["status"] == "available"


@pytest.mark.parametrize(
    "key,value",
    [
        ("contrast", "normal versus tumour"),
        ("source_url", "https://example.com/wrong"),
        ("cohort", {"pairs": 90}),
        ("tested_gene_count", 7),
        ("adjustment", "raw pvalue"),
        ("pairing", "paired model confirmed"),
        ("retrieved_at", "2026-09-09"),
        ("raw_sha256", "0" * 64),
    ],
)
def test_rejects_metadata_changes(tmp_path, key, value):
    data = json.loads(evidence.DEFAULT_SNAPSHOT.read_text())
    data[key] = value
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        evidence.load_snapshot(path)


@pytest.mark.parametrize("mutation", ["numeric", "id", "duplicate", "nan", "stageR"])
def test_rejects_selected_row_and_derived_record_changes(tmp_path, mutation):
    data = json.loads(evidence.DEFAULT_SNAPSHOT.read_text())
    if mutation == "numeric":
        data["records"][0]["log2_fold_change"] = 100
    elif mutation == "id":
        data["records"][0]["gene_symbol"] = "WRONG"
    elif mutation == "duplicate":
        data["records"][1] = copy.deepcopy(data["records"][0])
    elif mutation == "nan":
        data["selected_raw"]["KRAS"]["log2FoldChange"] = "NaN"
    else:
        data["selected_raw"]["KRAS"]["padj"] = data["selected_raw"]["KRAS"]["padj_stageR"]
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        evidence.load_snapshot(path)


@pytest.mark.parametrize("root", [[], None, 1])
def test_bad_root(tmp_path, root):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(root))
    with pytest.raises(ValueError):
        evidence.load_snapshot(path)


def test_full_table_validation_checks_bh_and_all_rows():
    text = (
        ",baseMean,log2FoldChange,lfcSE,stat,pvalue,padj,padj_stageR,DE_confirmed\n"
        "A,10,1,1,1,0.01,0.02,0.1,1\nB,20,2,1,2,0.05,0.05,0.1,1\n"
    )
    assert len(evidence.validate_table(text, expected_rows=2)) == 2
    for bad in [
        text.replace("0.02", "0.03"),
        text.replace("B,20", "A,20"),
        text.replace("B,20,2", "B,20,NaN"),
        text.replace("padj,", "wrong,"),
    ]:
        with pytest.raises(ValueError):
            evidence.validate_table(bad, expected_rows=2)


def cli_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("sync_tcga", "ops/sync_tcga_expression.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cli_preserves_existing_output_before_reading_cache(tmp_path, monkeypatch):
    module = cli_module()
    output = tmp_path / "existing.json"
    output.write_text("preserve me")
    monkeypatch.setattr("sys.argv", ["sync_tcga", "--output", str(output)])
    with pytest.raises(SystemExit, match="Refusing"):
        module.main()
    assert output.read_text() == "preserve me"


def test_bad_cache_never_downloads_or_publishes(tmp_path, monkeypatch):
    module = cli_module()
    cache = tmp_path / "bad.csv"
    cache.write_text("invalid source")
    output = tmp_path / "new.json"
    monkeypatch.setattr("sys.argv", ["sync_tcga", "--output", str(output), "--cache", str(cache)])
    monkeypatch.setattr(module, "urlopen", lambda *a, **k: pytest.fail("unexpected network call"))
    with pytest.raises(ValueError, match="size/hash"):
        module.main()
    assert not output.exists() and cache.read_text() == "invalid source"


def test_download_is_bounded_and_invalid_bytes_not_cached(tmp_path, monkeypatch):
    import io

    module = cli_module()
    requested = []

    class Response(io.BytesIO):
        def read(self, size=-1):
            requested.append(size)
            return super().read(size)

    response = Response(b"invalid downloaded data")
    urls = []

    def fetch(url, timeout):
        urls.append((url, timeout))
        return response

    monkeypatch.setattr(module, "urlopen", fetch)
    cache = tmp_path / "new.csv"
    with pytest.raises(ValueError, match="size/hash"):
        module.obtain(cache)
    assert not cache.exists()
    assert requested == [evidence.RAW_SIZE + 1]
    assert urls == [(evidence.SOURCE_URL, 30)]


def test_publication_failure_removes_temporary_file(tmp_path, monkeypatch):
    module = cli_module()
    selected = json.loads(evidence.DEFAULT_SNAPSHOT.read_text())["selected_raw"]
    monkeypatch.setattr(module, "obtain", lambda path: b"verified fixture")
    monkeypatch.setattr(module, "parse_source", lambda raw: selected)
    monkeypatch.setattr("sys.argv", ["sync_tcga", "--output", str(tmp_path / "out.json")])

    def failed_link(*args):
        raise OSError("test publication failure")

    monkeypatch.setattr(module.os, "link", failed_link)
    with pytest.raises(OSError, match="publication failure"):
        module.main()
    assert list(tmp_path.iterdir()) == []
