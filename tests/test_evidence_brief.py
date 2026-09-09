import copy
import re

import pytest

from targetflow.api import DATASET_VERSION, DEMO, candidates_for
from targetflow.depmap_evidence import load_snapshot as dependency
from targetflow.evidence_brief import build_brief
from targetflow.expression_evidence import load_snapshot as legacy_expression
from targetflow.public_evidence import load_snapshot as association
from targetflow.study_bundle import build
from targetflow.tcga_expression import load_snapshot as expression


@pytest.fixture(scope="module", params=[expression, legacy_expression])
def bundle(request):
    return build(request.param(), association(), dependency())


def test_all_public_rows_exact_values_citations_and_locales(bundle):
    before = copy.deepcopy(bundle)
    for candidate in bundle["candidates"]:
        for model in (candidate["models"][0], candidate["models"][-1]):
            brief = build_brief(
                candidate, bundle["dataset_version"], bundle["contrast"], model["id"]
            )
            assert [c["value"] for c in brief["claims"]] == [
                candidate["log2_fold_change"],
                candidate["padj"],
                candidate["disease_association"],
                model["dependency_effect"],
            ]
            assert [c["source_id"] for c in brief["claims"]] == [
                "expression",
                "expression",
                "association",
                "dependency",
            ]
            for source in brief["sources"]:
                saved = candidate["evidence_provenance"]["sources"][source["id"]]
                assert source["fingerprint"] == saved.get("sha256", saved.get("selected_sha256"))
                assert source["url"].startswith("https://")
            for claim in brief["claims"]:
                assert not re.search("[가-힣]", claim["text"]["en"])
                assert re.search("[가-힣]", claim["text"]["ko"])
                assert "None" not in claim["text"]["en"]
                if claim["value"] is not None:
                    assert str(claim["value"]) in claim["text"]["en"]
                    assert str(claim["value"]) in claim["text"]["ko"]
            for text in [brief["hypothesis"], *brief["limitations"]]:
                assert not re.search("[가-힣]", text["en"])
                assert re.search("[가-힣]", text["ko"])
            assert model["id"] in brief["claims"][3]["text"]["en"]
            assert candidate["gene_symbol"] in brief["hypothesis"]["en"]
            assert model["id"] in brief["hypothesis"]["en"]
            assert "remain to be tested" in brief["hypothesis"]["en"]
            if candidate["log2_fold_change"] is None:
                assert "not negative" in brief["claims"][0]["text"]["en"]
                assert any("significant results only" in x["en"] for x in brief["limitations"])
            else:
                assert any("pairing" in x["en"] for x in brief["limitations"])
    assert bundle == before


def test_selection_fingerprint_and_missing_model(bundle):
    candidate = bundle["candidates"][0]
    args = candidate, bundle["dataset_version"], bundle["contrast"]
    first = build_brief(*args)
    assert first["hypothesis"] is None and first["claims"][3]["value"] is None
    assert first == build_brief(*args)
    assert first["fingerprint"] != build_brief(candidate, "new-version", args[2])["fingerprint"]
    assert first["fingerprint"] != build_brief(*args, candidate["models"][0]["id"])["fingerprint"]
    with pytest.raises(ValueError):
        build_brief(*args, "ACH-not-allowed")
    changed = copy.deepcopy(candidate)
    changed["evidence_provenance"]["sources"]["expression"]["sha256"] = "c" * 64
    assert first["fingerprint"] != build_brief(changed, args[1], args[2])["fingerprint"]


def test_synthetic_and_unknown_never_become_public_or_model_measurements():
    for candidate in candidates_for(DEMO["csv_text"]):
        model = candidate["models"][0]["id"] if candidate["models"] else None
        brief = build_brief(candidate, DATASET_VERSION, "User CSV contrast", model)
        assert all(s["url"] is None and s["fingerprint"] is None for s in brief["sources"])
        assert brief["claims"][0]["value"] == candidate["log2_fold_change"]
        assert brief["claims"][3]["value"] == candidate["dependency_effect"]
        if candidate["evidence_status"] == "missing":
            assert brief["claims"][2]["value"] is None
            assert brief["claims"][3]["value"] is None
            assert brief["hypothesis"] is None
        else:
            assert "Synthetic" in brief["claims"][2]["text"]["en"]
            assert "not a measured" in brief["claims"][3]["text"]["en"]
            if model:
                assert "Synthetic demonstration" in brief["hypothesis"]["en"]
            else:
                assert brief["hypothesis"] is None


def test_bad_snapshot_values_and_unsafe_links(bundle):
    candidate = copy.deepcopy(bundle["candidates"][0])
    args = bundle["dataset_version"], bundle["contrast"]
    candidate["log2_fold_change"] = float("nan")
    with pytest.raises(ValueError):
        build_brief(candidate, *args)
    candidate["log2_fold_change"] = 1
    source = candidate["evidence_provenance"]["sources"]["expression"]
    source["source_url"] = "javascript:alert(1)"
    source["article_url"] = "https://[bad"
    assert build_brief(candidate, *args)["sources"][0]["url"] is None
    del candidate["evidence_provenance"]["sources"]["expression"]
    with pytest.raises(ValueError):
        build_brief(candidate, *args)
