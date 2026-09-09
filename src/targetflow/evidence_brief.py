"""Deterministic reading aid. All observations come from the supplied saved candidate."""

# ruff: noqa: E501 -- Keep bilingual display sentences together.

from __future__ import annotations

import hashlib
import json
import math
from typing import Any
from urllib.parse import urlsplit

SCHEMA_VERSION = "evidence-brief-v1"


def bilingual(en: str, ko: str) -> dict[str, str]:
    return {"en": en, "ko": ko}


def fingerprint(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    ).hexdigest()


def safe_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme == "https" and parsed.hostname and not parsed.username:
            return value
    except ValueError:
        pass
    return None


def sources_for(candidate: dict, dataset_version: str) -> list[dict]:
    if candidate["evidence_status"] != "public":
        return [
            {"id": "expression", "label": "Study CSV input", "url": None, "fingerprint": None},
            {
                "id": "auxiliary",
                "label": f"Synthetic fixture {dataset_version}",
                "url": None,
                "fingerprint": None,
            },
        ]
    saved = candidate.get("evidence_provenance", {}).get("sources", {})
    result = []
    for key in ("expression", "association", "dependency"):
        source = saved.get(key)
        if not isinstance(source, dict):
            raise ValueError("Saved public source is missing")
        digest = source.get("sha256", source.get("selected_sha256"))
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("Saved source fingerprint is missing")
        url = safe_url(source.get("source_url")) or safe_url(source.get("article_url"))
        if key == "association":
            row = next(
                (r for r in source.get("records", []) if r.get("gene_id") == candidate["gene_id"]),
                {},
            )
            url = safe_url(row.get("url")) or safe_url(source.get("scoring_url"))
        if key == "dependency":
            doi = source.get("doi")
            if isinstance(doi, str) and doi.startswith("10.") and not any(c.isspace() for c in doi):
                url = safe_url(f"https://doi.org/{doi}")
        label = " · ".join(
            dict.fromkeys(
                str(x)
                for x in (source.get("source"), source.get("accession"), source.get("release"))
                if x
            )
        )
        result.append({"id": key, "label": label, "url": url, "fingerprint": digest})
    return result


def build_brief(
    candidate: dict, dataset_version: str, contrast: str, model_id: str | None = None
) -> dict:
    model = next((m for m in candidate["models"] if m["id"] == model_id), None)
    if model_id is not None and model is None:
        raise ValueError("Selected model is not in the saved candidate")
    public = candidate["evidence_status"] == "public"
    symbol = candidate["gene_symbol"]
    fc, padj, association = (
        candidate[k] for k in ("log2_fold_change", "padj", "disease_association")
    )
    dep = (
        (model.get("dependency_effect") if model else None)
        if public
        else candidate["dependency_effect"]
    )
    for value in (fc, padj, association, dep):
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (float, int))
            or not math.isfinite(value)
        ):
            raise ValueError("Evidence must be finite or null")
    sources = sources_for(candidate, dataset_version)
    public_expression = (
        candidate.get("evidence_provenance", {}).get("sources", {}).get("expression", {})
    )
    contrast_ko = {
        "TCGA-LUAD tumour versus matched adjacent normal tissue": "TCGA 폐선암 종양 대비 같은 환자의 인접 정상 조직",
        "Nonsmoker LUAD tumour versus paired normal lung tissue": "비흡연자 폐선암 종양 대비 동일 환자 정상 폐 조직",
    }.get(contrast, contrast)
    expression_text = (
        bilingual(
            f"{symbol}: log2 fold change {fc}; {contrast}.",
            f"{symbol}: log2 발현 변화 {fc}; {contrast_ko}.",
        )
        if fc is not None
        else bilingual(
            f"{symbol}: expression change is not reported; absence is not negative evidence.",
            f"{symbol}: 발현 변화가 보고되지 않았습니다. 근거 부재는 반대 근거가 아닙니다.",
        )
    )
    padj_text = (
        bilingual(
            f"Adjusted p-value {padj}; this is not an efficacy probability.",
            f"조정 p값 {padj}; 효능 확률을 뜻하지 않습니다.",
        )
        if padj is not None
        else bilingual("Adjusted p-value is not reported.", "조정 p값이 보고되지 않았습니다.")
    )
    if association is None:
        association_text = bilingual(
            "Disease association is unavailable, not zero.",
            "질병 연관 근거가 없습니다. 0을 뜻하지 않습니다.",
        )
    elif public:
        association_text = bilingual(
            f"Open Targets disease association score {association}; not therapeutic efficacy.",
            f"Open Targets 질병 연관 점수 {association}; 치료 효능을 뜻하지 않습니다.",
        )
    else:
        association_text = bilingual(
            f"Synthetic disease association score {association}.",
            f"합성 질병 연관 점수 {association}.",
        )
    if public and model and dep is not None:
        dependency_text = bilingual(
            f"{model['name']} ({model['id']}): Chronos gene effect {dep}; specific to this model.",
            f"{model['name']} ({model['id']}): Chronos 유전자 효과 {dep}; 해당 모델의 측정값입니다.",
        )
    elif not public and dep is not None:
        dependency_text = bilingual(
            f"Synthetic gene-level dependency effect {dep}; not a measured effect in the selected model.",
            f"유전자 수준의 합성 의존성 효과 {dep}; 선택한 모델에서 측정한 값이 아닙니다.",
        )
    else:
        dependency_text = bilingual(
            "No model-specific measured effect is selected; this does not mean zero effect."
            if public and not model
            else "Dependency effect is unavailable; this does not mean zero effect.",
            "모델별 측정 효과를 선택하지 않았습니다. 효과가 0이라는 뜻이 아닙니다."
            if public and not model
            else "의존성 효과 근거가 없습니다. 효과가 0이라는 뜻이 아닙니다.",
        )
    claims = [
        {"id": name, "text": text, "value": value, "source_id": source}
        for name, text, value, source in (
            ("expression_log2fc", expression_text, fc, "expression"),
            ("expression_padj", padj_text, padj, "expression"),
            (
                "association",
                association_text,
                association,
                "association" if public else "auxiliary",
            ),
            ("dependency", dependency_text, dep, "dependency" if public else "auxiliary"),
        )
    ]
    limitations = [
        bilingual(
            "These observations do not establish efficacy or normal-tissue selectivity.",
            "이 관측값은 효능이나 정상 조직 대비 선택성을 입증하지 않습니다.",
        ),
        bilingual(
            "The expression cohort and cell model are different contexts; review controls and readouts.",
            "발현 연구군과 세포 모델은 서로 다른 맥락입니다. 대조군과 측정 항목을 검토하세요.",
        ),
    ]
    if public_expression.get("accession") == "TCGA-LUAD":
        limitations.append(
            bilingual(
                "Copy-number effects are not adjusted; patient pairing in the fitted model is not confirmed.",
                "DNA 복제수 영향은 보정하지 않았고, 통계 모델의 환자 짝 반영 여부는 확인되지 않았습니다.",
            )
        )
    if public_expression.get("selection_scope") == "published_significant_only":
        limitations.append(
            bilingual(
                "The published table contains significant results only; omitted genes cannot be called unchanged.",
                "발표 표에는 유의한 결과만 있습니다. 빠진 유전자를 변화 없음으로 해석할 수 없습니다.",
            )
        )
    if not public:
        limitations.append(
            bilingual(
                "Auxiliary evidence and models are synthetic; study CSV values are user-supplied.",
                "부가 근거와 모델은 합성 자료이고, 연구 CSV 값은 사용자가 제공한 값입니다.",
            )
        )
    hypothesis = None
    if model:
        hypothesis = bilingual(
            f"In {model['name']} ({model['id']}), does perturbing {symbol} change a pre-specified readout "
            "versus appropriate controls? The direction and magnitude remain to be tested.",
            f"{model['name']} ({model['id']})에서 {symbol}의 기능을 변화시켰을 때 적절한 대조군과 비교해 "
            "미리 정한 측정값이 달라지는가? 변화 방향과 크기는 검증해야 합니다.",
        )
        if not public:
            hypothesis["en"] += " Synthetic demonstration only."
            hypothesis["ko"] += " 합성 예시용 질문입니다."
    return {
        "schema_version": SCHEMA_VERSION,
        "generator": "deterministic-template",
        "dataset_version": dataset_version,
        "gene_id": candidate["gene_id"],
        "gene_symbol": symbol,
        "model_id": model_id,
        "fingerprint": fingerprint(
            {
                "schema_version": SCHEMA_VERSION,
                "candidate": candidate,
                "dataset_version": dataset_version,
                "contrast": contrast,
                "model_id": model_id,
            }
        ),
        "claims": claims,
        "sources": sources,
        "hypothesis": hypothesis,
        "limitations": limitations,
    }
