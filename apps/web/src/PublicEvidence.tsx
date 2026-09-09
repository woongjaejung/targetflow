import { useEffect, useState } from "react";
import { api } from "./api";
import { useLocale } from "./i18n";
import { DepMapEvidence } from "./DepMapEvidence";
import { ExpressionEvidence } from "./ExpressionEvidence";

type PublicRecord = {
  gene_id: string;
  gene_symbol: string;
  score: number | null;
  status: "available" | "not_returned";
  sources: { id: string; score: number }[];
  url: string;
};
type Snapshot = {
  source: string;
  release: string;
  retrieved_at: string;
  sha256: string;
  disease: { id: string; name: string };
  scope: string;
  records: PublicRecord[];
  scoring_url: string;
  license_url: string;
};

export function PublicEvidence() {
  const { t, formatDate } = useLocale();
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [selected, setSelected] = useState("ENSG00000133703");
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setFailed(false);
    void api<Snapshot>("/api/public-evidence")
      .then((data) => {
        if (active) setSnapshot(data);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, [attempt]);
  if (failed)
    return (
      <section className="panel empty" role="alert">
        <h2>
          {t(
            "Public snapshot unavailable",
            "공개 근거 파일을 사용할 수 없습니다",
          )}
        </h2>
        <p>
          {t(
            "The stored snapshot is missing or could not be verified. Synthetic values will not be substituted.",
            "저장된 파일이 없거나 검증에 실패했습니다. 합성 수치로 대체하지 않습니다.",
          )}
        </p>
        <button className="secondary" onClick={() => setAttempt(attempt + 1)}>
          {t("Retry", "다시 시도")}
        </button>
      </section>
    );
  if (!snapshot)
    return (
      <section className="panel empty" aria-busy="true">
        <div className="loader" />
        <p>
          {t(
            "Reading the verified public snapshot…",
            "검증된 공개 근거 파일을 읽고 있습니다…",
          )}
        </p>
      </section>
    );
  const record =
    snapshot.records.find((r) => r.gene_id === selected) ?? snapshot.records[0];
  return (
    <>
      <section className="panel public-summary">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">
              {t("Public evidence / First connection", "공개 근거 / 첫 연결")}
            </span>
            <h2>
              Open Targets <span className="release">{snapshot.release}</span>
            </h2>
            <p>
              {t(
                "Lung adenocarcinoma · Direct associations only",
                "폐선암 · 직접 연관 근거만 포함",
              )}{" "}
              · <code>{snapshot.disease.id}</code>
            </p>
          </div>
          <span className="tag">
            {t("Verified local snapshot", "검증된 로컬 스냅샷")}
          </span>
        </div>
        <p>
          {t(
            "Inspect the public sources used for new public studies. Previously saved studies and approvals retain their original evidence.",
            "새 공개 연구에 쓰이는 출처를 확인하세요. 이미 저장된 연구와 승인은 원래 근거를 유지합니다.",
          )}
        </p>
        <div className="snapshot-meta">
          <span>
            {t("Retrieved", "조회 시각")}: {formatDate(snapshot.retrieved_at)}
          </span>
          <a href={snapshot.license_url} target="_blank" rel="noreferrer">
            {t("Source & terms", "출처·이용 조건")}
          </a>
          <details>
            <summary>{t("File fingerprint", "파일 지문")}</summary>
            <code>{snapshot.sha256}</code>
          </details>
        </div>
      </section>
      <div className="research-grid public-grid">
        <section className="panel candidate-panel">
          <div className="panel-heading">
            <h3>{t("Target–disease associations", "표적–질병 연관 근거")}</h3>
            <span className="count">{snapshot.records.length}</span>
          </div>
          <div
            className="table-scroll"
            tabIndex={0}
            role="region"
            aria-label={t("Public association table", "공개 연관 근거 표")}
          >
            <table>
              <thead>
                <tr>
                  <th>{t("Gene", "유전자")}</th>
                  <th>{t("Association score", "연관 점수")}</th>
                  <th>{t("Sources", "출처 수")}</th>
                </tr>
              </thead>
              <tbody>
                {snapshot.records.map((row) => (
                  <tr
                    key={row.gene_id}
                    className={record.gene_id === row.gene_id ? "selected" : ""}
                  >
                    <td>
                      <button
                        className="gene-button"
                        aria-pressed={record.gene_id === row.gene_id}
                        onClick={() => setSelected(row.gene_id)}
                      >
                        {row.gene_symbol}
                        <span>{row.gene_id}</span>
                      </button>
                    </td>
                    <td>
                      <div className="association-score">
                        <span className="mono">
                          {row.score === null
                            ? t("Not returned", "조회 결과 없음")
                            : row.score.toFixed(3)}
                        </span>
                        {row.score !== null && (
                          <span
                            className="association-track"
                            aria-hidden="true"
                          >
                            <i style={{ width: `${row.score * 100}%` }} />
                          </span>
                        )}
                      </div>
                    </td>
                    <td>{row.sources.length}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="table-footnote">
            {t(
              "Seven selected genes; this is not a comprehensive target ranking. Missing results do not mean negative evidence.",
              "선정한 유전자 7개이며 전체 표적 순위가 아닙니다. 조회 결과가 없다는 사실은 부정적 근거가 아닙니다.",
            )}
          </p>
        </section>
        <section className="panel detail-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">
                {t("Evidence sources", "근거 출처")}
              </span>
              <h3 className="gene-title">{record.gene_symbol}</h3>
            </div>
            <a
              className="secondary"
              href={record.url}
              target="_blank"
              rel="noreferrer"
            >
              {t("Open source", "원문 보기")} ↗
            </a>
          </div>
          <p className="field-hint">
            {t(
              "The provider combines weighted source evidence into a score from 0 to 1. Higher scores reflect more support under that method; they are not confidence, causality, or drug-success probabilities.",
              "자료 제공자가 출처별 근거에 가중치를 적용해 0~1 점수로 종합합니다. 높을수록 해당 방식에서 지원 근거가 크지만, 신뢰 확률·인과관계·약물 성공 확률은 아닙니다.",
            )}
          </p>
          <ul className="public-source-list">
            {record.sources.map((source) => (
              <li key={source.id}>
                <span>{source.id.replaceAll("_", " ")}</span>
                <code>{source.score.toFixed(3)}</code>
              </li>
            ))}
          </ul>
          {!record.sources.length && (
            <p className="empty-small">
              {t(
                "No direct association was returned in this snapshot.",
                "이 스냅샷에서 직접 연관 근거가 반환되지 않았습니다.",
              )}
            </p>
          )}
          <a href={snapshot.scoring_url} target="_blank" rel="noreferrer">
            {t(
              "How Open Targets calculates scores",
              "Open Targets 점수 계산 방법",
            )}
          </a>
          <p className="source-scope-note">
            {t(
              "External evidence pages can include indirect associations and newer releases. This snapshot includes direct evidence at the recorded release only.",
              "외부 원문에는 간접 연관 근거나 이후 버전도 포함될 수 있습니다. 이 스냅샷은 기록된 버전의 직접 근거만 포함합니다.",
            )}
          </p>
        </section>
      </div>
      <DepMapEvidence />
      <ExpressionEvidence />
    </>
  );
}
