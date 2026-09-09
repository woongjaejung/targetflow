import { useEffect, useState } from "react";
import { api } from "./api";
import { useLocale } from "./i18n";

type Expression = {
  accession: string;
  sha256: string;
  article_url: string;
  reported_gene_count: number;
  selection_scope: string;
  cohort: { pairs: number };
  source_url: string;
  commit?: string;
  reported_records: { gene_id: string; gene_symbol: string; log2_fold_change: number; padj: number }[];
};

export function ExpressionEvidence() {
  const { t } = useLocale();
  const [data, setData] = useState<Expression | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setFailed(false);
    void api<Expression>("/api/expression-evidence")
      .then(value => { if (active) setData(value); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [attempt]);
  return (
    <section className="panel source-roadmap" data-testid="expression-evidence">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">{t("Public evidence / Expression", "공개 근거 / 발현")}</span>
          <h2>RNA-seq <span className="release">{data?.accession ?? "TCGA-LUAD"}</span></h2>
        </div>
        <span className="tag">{t("Author-reported results · 2026", "저자 배포 결과 · 2026")}</span>
      </div>
      {failed ? (
        <div role="alert">
          <p>{t("Expression snapshot unavailable. Public study creation requires all verified sources.", "발현 스냅샷을 사용할 수 없습니다. 공개 연구를 만들려면 모든 출처 검증이 필요합니다.")}</p>
          <button className="secondary" onClick={() => setAttempt(attempt + 1)}>{t("Retry", "다시 시도")}</button>
        </div>
      ) : !data ? <p aria-busy="true">{t("Reading published results…", "발표된 결과를 읽고 있습니다…")}</p> : (
        <>
          <p>{t("45 matched lung adenocarcinoma tumour/adjacent-normal pairs. Author-reported CN-naive PyDESeq2 results, with Benjamini–Hochberg adjusted p-values across 19,830 tested genes.", "폐선암 종양·인접 정상 조직 45쌍. 저자가 배포한 CN-naive PyDESeq2 결과이며 검사한 유전자 19,830개에 대한 Benjamini–Hochberg 보정 p값을 보존합니다.")}</p>
          <p className="mode-notice">{t("All seven targets have reported values. The source includes every tested gene after a normal-expression filter (>10 mean reads), with no significance filter. A reported value is not necessarily statistically significant.", "표적 7개 모두 보고된 값이 있습니다. 정상 평균 읽기 수 >10 조건을 통과한 전체 검사 유전자가 포함되며 유의성으로 걸러낸 표가 아닙니다. 값이 있다는 것과 통계적으로 유의하다는 것은 다릅니다.")}</p>
          <h3>{t("Selected targets · published values", "선정 표적 · 발표된 실제 수치")}</h3>
          <p className="field-hint">{t("These seven targets were selected before inspecting expression values. Positive log₂ fold change means higher tumour expression. We preserve the per-model padj column, not the separate stageR classification values.", "발현값을 보기 전에 선정한 7개 표적입니다. log₂ 발현 변화가 양수이면 종양에서 증가한 것입니다. 별도의 stageR 분류값이 아닌 단일 모델 padj 열의 원문 값을 보존합니다.")}</p>
          <div className="table-scroll" tabIndex={0} role="region" aria-label={t("Published expression preview", "공개 발현 결과 미리보기")}>
            <table>
              <thead><tr><th>{t("Gene", "유전자")}</th><th>log₂ FC</th><th>FDR</th></tr></thead>
              <tbody>{data.reported_records.map(row => (
                <tr key={row.gene_id}><td>{row.gene_symbol}</td><td className="mono">{row.log2_fold_change.toFixed(3)}</td><td className="mono">{row.padj.toExponential(2)}</td></tr>
              ))}</tbody>
            </table>
          </div>
          <div className="caution"><strong>{t("Interpretation limits", "해석 범위")}</strong><p>{t("CN-naive means DNA copy-number changes are not adjusted. Patient pairing in the statistical fit and exact fitting/shrinkage settings were not reconstructed. These are author-reported bulk-tissue estimates, not causal or drug-efficacy evidence.", "CN-naive는 DNA 복제수 변화의 영향을 따로 보정하지 않았다는 뜻입니다. 통계 모델의 환자 짝 반영과 정확한 추정·효과크기 조정 설정은 재구성하지 못했습니다. 저자가 배포한 조직 전체의 추정값이며 인과관계나 약물 효능을 입증하지 않습니다.")}</p></div>
          <div className="snapshot-meta">
            <a href={data.article_url} target="_blank" rel="noreferrer">{t("Davydzenka et al. · paper", "Davydzenka 등 · 논문")}</a>
            <a href={data.source_url} target="_blank" rel="noreferrer">{t("Pinned author data", "버전이 고정된 저자 자료")}</a>
            <details><summary>{t("Summary fingerprint", "통계표 지문")}</summary><code>{data.sha256}</code></details>
          </div>
        </>
      )}
    </section>
  );
}
