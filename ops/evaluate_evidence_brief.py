"""Offline fixture contract evaluation, not an LLM or scientific-validity benchmark."""

from __future__ import annotations

import copy
import json

from targetflow.api import DATASET_VERSION, DEMO, candidates_for
from targetflow.depmap_evidence import load_snapshot as dependency
from targetflow.evidence_brief import build_brief
from targetflow.expression_evidence import load_snapshot as legacy
from targetflow.public_evidence import load_snapshot as association
from targetflow.study_bundle import build
from targetflow.tcga_expression import load_snapshot as expression


def mismatches(brief: dict, candidate: dict, version: str, model_id: str | None) -> list[str]:
    """Compare structured observations with independently selected saved input fields."""
    errors = []
    if (brief.get("gene_id"), brief.get("dataset_version"), brief.get("model_id")) != (
        candidate["gene_id"],
        version,
        model_id,
    ):
        errors.append("identity")
    public = candidate["evidence_status"] == "public"
    model = next((m for m in candidate["models"] if m["id"] == model_id), None)
    effect = (
        (model.get("dependency_effect") if model else None)
        if public
        else candidate["dependency_effect"]
    )
    expected = [
        candidate["log2_fold_change"],
        candidate["padj"],
        candidate["disease_association"],
        effect,
    ]
    expected_ids = ["expression_log2fc", "expression_padj", "association", "dependency"]
    claims = brief.get("claims", [])
    if [c.get("id") for c in claims] != expected_ids:
        errors.append("claim_scope")
    if [c.get("value") for c in claims] != expected:
        errors.append("numeric_or_missing")
    expected_citations = (
        ["expression", "expression", "association", "dependency"]
        if public
        else ["expression", "expression", "auxiliary", "auxiliary"]
    )
    if [c.get("source_id") for c in claims] != expected_citations:
        errors.append("citation_binding")
    for source in brief.get("sources", []):
        if public:
            saved = candidate["evidence_provenance"]["sources"].get(source["id"], {})
            if source.get("fingerprint") != saved.get("sha256", saved.get("selected_sha256")):
                errors.append("source_fingerprint")
        elif source.get("url") is not None:
            errors.append("synthetic_public_citation")
    if {s["id"] for s in brief.get("sources", [])} != set(expected_citations):
        errors.append("source_coverage")
    return sorted(set(errors))


def run() -> dict:
    cases = []
    inputs = []
    for label, loader in (("tcga", expression), ("legacy-gse", legacy)):
        bundle = build(loader(), association(), dependency())
        for candidate in bundle["candidates"]:
            inputs.append((label, candidate, bundle["dataset_version"], bundle["contrast"]))
    for candidate in candidates_for(DEMO["csv_text"]):
        inputs.append(("synthetic", candidate, DATASET_VERSION, DEMO["contrast"]))
    for label, candidate, version, contrast in inputs:
        for model_id in [None] + [m["id"] for m in candidate["models"][:2]]:
            brief = build_brief(candidate, version, contrast, model_id)
            errors = mismatches(brief, candidate, version, model_id)
            cases.append(
                {
                    "case": f"{label}/{candidate['gene_symbol']}/{model_id or 'unselected'}",
                    "errors": errors,
                }
            )
    # Intentional corruptions prove the checker distinguishes correct from wrong output.
    _, candidate, version, contrast = inputs[7]  # legacy expression nulls
    model_id = candidate["models"][0]["id"]
    valid = build_brief(candidate, version, contrast, model_id)
    mutations = {
        "missing_to_zero": lambda b: b["claims"][0].update(value=0),
        "number_changed": lambda b: b["claims"][2].update(value=0.123456),
        "wrong_gene": lambda b: b.update(gene_id="ENSG_WRONG"),
        "wrong_model": lambda b: b.update(model_id="ACH-WRONG"),
        "wrong_citation": lambda b: b["claims"][0].update(source_id="dependency"),
        "wrong_source_hash": lambda b: b["sources"][0].update(fingerprint="0" * 64),
        "extra_unsupported_claim": lambda b: b["claims"].append(
            {"id": "cures_cancer", "value": 1, "source_id": None}
        ),
    }
    probes = []
    for label, mutate in mutations.items():
        changed = copy.deepcopy(valid)
        mutate(changed)
        errors = mismatches(changed, candidate, version, model_id)
        probes.append({"mutation": label, "detected": bool(errors), "errors": errors})
    return {
        "scope": (
            "Structured fixture fidelity only; no free-text hallucination or efficacy benchmark"
        ),
        "generator": "deterministic-template",
        "live_model_calls": 0,
        "cases_passed": sum(not c["errors"] for c in cases),
        "cases_total": len(cases),
        "mutation_probes_detected": sum(p["detected"] for p in probes),
        "mutation_probes_total": len(probes),
        "cases": cases,
        "probes": probes,
    }


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, indent=2))
    if (
        result["cases_passed"] != result["cases_total"]
        or result["mutation_probes_detected"] != result["mutation_probes_total"]
    ):
        raise SystemExit(1)
