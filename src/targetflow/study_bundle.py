"""Immutable public-evidence study bundle construction."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from targetflow.public_evidence import GENES


def build(
    expression: dict[str, Any], association: dict[str, Any], dependency: dict[str, Any]
) -> dict[str, Any]:
    if expression.get("assay") != "RNA-seq" or expression.get("disease") != "lung_adenocarcinoma":
        raise ValueError("Expression snapshot scope mismatch")
    if association.get("source") != "Open Targets" or dependency.get("source") != "DepMap":
        raise ValueError("Public evidence source identity mismatch")
    sources = {"expression": expression, "association": association, "dependency": dependency}
    fingerprints = {
        name: value.get("sha256", value.get("selected_sha256")) for name, value in sources.items()
    }
    if any(
        not isinstance(value, str)
        or len(value) != 64
        or any(c not in "0123456789abcdef" for c in value)
        for value in fingerprints.values()
    ):
        raise ValueError("Public source fingerprint mismatch")

    def indexed(rows: Any) -> dict[str, dict[str, Any]]:
        if not isinstance(rows, list) or not rows:
            raise ValueError("Public gene records are missing")
        result = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Public gene record is malformed")
            gene = row.get("gene_id")
            if (
                not isinstance(gene, str)
                or gene not in GENES
                or row.get("gene_symbol") != GENES[gene]
                or gene in result
            ):
                raise ValueError("Public gene identity is invalid or duplicated")
            result[gene] = row
        return result

    expr = indexed(expression.get("records"))
    assoc = indexed(association.get("records"))
    dep = indexed(dependency.get("records"))
    models = dependency.get("models")
    if not isinstance(models, list):
        raise ValueError("Dependency models are missing")
    seen_models = set()
    for metadata in models:
        if not isinstance(metadata, dict) or metadata.get("OncotreeCode") != "LUAD":
            raise ValueError("Dependency model histology mismatch")
        model_id = metadata.get("ModelID")
        if (
            not isinstance(model_id, str)
            or not model_id.startswith("ACH-")
            or model_id in seen_models
        ):
            raise ValueError("Dependency model identity is invalid or duplicated")
        seen_models.add(model_id)
    candidates = []
    for gene_id, symbol in GENES.items():
        row = expr.get(gene_id)
        if not row or row.get("gene_symbol") != symbol:
            continue
        fc, padj = row.get("log2_fold_change"), row.get("padj")
        missing_expression = fc is None and padj is None and row.get("status") == "not_reported"
        if not missing_expression:
            if any(
                isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                for v in (fc, padj)
            ):
                raise ValueError("Expression values must be finite or paired not_reported nulls")
            if not 0 <= padj <= 1:
                raise ValueError("Expression adjusted p-value is out of range")
        arow = assoc.get(gene_id, {})
        score = arow.get("score")
        if score is not None and (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(score)
            or not 0 <= score <= 1
        ):
            raise ValueError("Association values must be finite")
        effects = dep.get(gene_id, {}).get("effects", [])
        if len(effects) != len(models):
            raise ValueError("Dependency model alignment mismatch")
        measured = []
        for metadata, effect in zip(models, effects, strict=True):
            if effect is None:
                continue
            if (
                isinstance(effect, bool)
                or not isinstance(effect, (int, float))
                or not math.isfinite(effect)
            ):
                raise ValueError("Dependency values must be finite")
            model_id = metadata.get("ModelID")
            if not isinstance(model_id, str) or not model_id:
                raise ValueError("Dependency model identity mismatch")
            measured.append(
                {
                    "id": model_id,
                    "name": metadata.get("CellLineName") or model_id,
                    "context": "DepMap LUAD model",
                    "note": "Chronos gene effect is model-specific.",
                    "dependency_effect": float(effect),
                    "reference_metadata": metadata,
                }
            )
        expression_signal = not missing_expression and fc >= 1 and padj <= 0.05
        association_signal = score is not None and score >= 0.5
        candidates.append(
            {
                "gene_id": gene_id,
                "gene_symbol": symbol,
                "log2_fold_change": None if missing_expression else float(fc),
                "padj": None if missing_expression else float(padj),
                "signal_count": int(expression_signal) + int(association_signal),
                "signal_total": 2,
                "signals": {
                    "expression": expression_signal,
                    "association": association_signal,
                    "dependency": False,
                },
                "disease_association": score,
                "dependency_effect": None,
                "selective": None,
                "evidence_status": "public",
                "evidence_note": (
                    "Published significant-only expression table did not report this gene; "
                    "missing is not negative evidence."
                )
                if missing_expression
                else "Review model-specific effects; selectivity not established.",
                "warnings": (
                    [
                        "Copy-number effects are not adjusted; "
                        "patient pairing in the fitted model is not confirmed."
                    ]
                    if expression.get("accession") == "TCGA-LUAD"
                    else []
                )
                + ["Public evidence is not therapeutic efficacy or normal-tissue selectivity."],
                "models": measured,
                "evidence_provenance": {
                    "sources": sources,
                    "selection_policy": (
                        "fixed7 expression rows; Open Targets score; "
                        "measured finite DepMap LUAD effects"
                    ),
                },
            }
        )
    if not candidates:
        raise ValueError("Public study has no validated candidates")
    policy = "fixed7-expression-association-measured-depmap-v1"
    version = (
        "public-luad-v1-"
        + hashlib.sha256(
            json.dumps({"fingerprints": fingerprints, "policy": policy}, sort_keys=True).encode()
        ).hexdigest()[:16]
    )
    return {
        "contrast": expression["contrast"],
        "candidates": sorted(candidates, key=lambda item: (-item["signal_count"], item["gene_id"])),
        "dataset_version": version,
    }
