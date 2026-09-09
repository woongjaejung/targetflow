import { useEffect, useState } from "react";
import { api } from "./api";
import { useLocale } from "./i18n";

type Snapshot = {
  source: string;
  release: string;
  doi: string;
  license: string;
  retrieved_at: string;
  selected_sha256: string;
  model_count: number;
  models: { ModelID: string; CellLineName?: string; OncotreeCode: string }[];
  records: { gene_id: string; gene_symbol: string; matrix_header: string; effects: (number | null)[] }[];
  meaning: { zero: string; minus_one: string; interpretation: string };
};

export function DepMapEvidence() {
  const { t, formatDate } = useLocale();
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [selected, setSelected] = useState("ENSG00000133703");
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setFailed(false);
    void api<Snapshot>("/api/dependency-evidence")
      .then((data) => active && setSnapshot(data))
      .catch(() => active && setFailed(true));
    return () => { active = false; };
  }, [attempt]);
  if (failed) return <section className="panel empty" data-testid="depmap-evidence" role="alert"><h2>{t("DepMap snapshot unavailable", "DepMap 스냅샷을 사용할 수 없습니다")}</h2><p>{t("The verified local dependency file is unavailable. Open Targets evidence remains available separately.", "검증된 로컬 의존성 파일을 사용할 수 없습니다. Open Targets 근거는 별도로 계속 사용할 수 있습니다.")}</p><button className="secondary" onClick={() => setAttempt(attempt + 1)}>{t("Retry", "다시 시도")}</button></section>;
  if (!snapshot) return <section className="panel empty" data-testid="depmap-evidence" aria-busy="true"><div className="loader" /><p>{t("Reading the verified DepMap snapshot…", "검증된 DepMap 스냅샷을 읽고 있습니다…")}</p></section>;
  const record = snapshot.records.find((item) => item.gene_id === selected) ?? snapshot.records[0];
  const available = record.effects.filter((value) => value !== null).length;
  return <section className="panel depmap-evidence" data-testid="depmap-evidence">
    <div className="panel-heading"><div><span className="eyebrow">{t("Public evidence / Dependency", "공개 근거 / 의존성")}</span><h2>DepMap <span className="release">{snapshot.release}</span></h2><p>{t("Chronos CRISPR gene effect · exact LUAD model metadata", "Chronos CRISPR 유전자 효과 · 정확한 LUAD 모델 메타데이터")}</p></div><span className="tag">{t("Verified local snapshot", "검증된 로컬 스냅샷")}</span></div>
    <p>{t("Choose one of seven fixed genes. Every LUAD model remains visible; an empty matrix cell is shown as missing, not zero.", "고정된 7개 유전자 중 하나를 선택합니다. 모든 LUAD 모델을 표시하며, 빈 행렬 셀은 0이 아닌 누락으로 표시합니다.")}</p>
    <div className="depmap-controls"><label>{t("Gene", "유전자")}<select aria-label={t("Gene", "유전자")} value={record.gene_id} onChange={(event) => setSelected(event.target.value)}>{snapshot.records.map((item) => <option key={item.gene_id} value={item.gene_id}>{item.gene_symbol}</option>)}</select></label><span className="tag muted">{t("Available", "사용 가능")}: {available} · {t("Missing", "누락")}: {snapshot.model_count - available}</span></div>
    <div className="table-scroll depmap-table" tabIndex={0} role="region" aria-label={t("DepMap LUAD model effects", "DepMap LUAD 모델 효과")}> <table><thead><tr><th>{t("Model ID", "모델 ID")}</th><th>{t("Cell line", "세포주")}</th><th>{t("Gene effect", "유전자 효과")}</th></tr></thead><tbody>{snapshot.models.map((model, index) => <tr key={model.ModelID}><td className="mono">{model.ModelID}</td><td>{model.CellLineName || t("Not supplied", "미제공")}</td><td className="mono">{record.effects[index] === null ? t("Missing", "누락") : record.effects[index].toFixed(3)}</td></tr>)}</tbody></table></div>
    <p className="field-hint">{t("0 is the nonessential median reference and −1 is the common-essential median reference. More-negative Chronos gene-effect values indicate a greater loss of cell growth. This is not drug response or normal-tissue selectivity, and the scale is not bounded to −1..0.", "0은 비필수 유전자 중앙값 기준이고 −1은 공통 필수 유전자 중앙값 기준입니다. Chronos 유전자 효과가 더 음수일수록 유전자 제거 후 세포 성장 감소가 크다는 신호입니다. 이는 약물 반응이나 정상 조직 선택성이 아니며, 값의 범위도 −1..0으로 제한되지 않습니다.")}</p>
    <div className="snapshot-meta"><span>{t("Retrieved", "조회 시각")}: {formatDate(snapshot.retrieved_at)}</span><span>Broad DepMap</span><a href={`https://doi.org/${snapshot.doi}`} target="_blank" rel="noreferrer">{t("Release provenance", "릴리스 출처")}</a><span>{snapshot.license}</span><details><summary>{t("Selected-data fingerprint", "선택 데이터 지문")}</summary><code>{snapshot.selected_sha256}</code></details></div>
  </section>;
}
