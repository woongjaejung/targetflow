import { useState } from "react";
import type { Candidate, Study, StudyInput } from "./api";
import { useLocale } from "./i18n";
import { EvidenceBrief } from "./EvidenceBrief";

export function Evidence({ candidate: c }: { candidate: Candidate }) {
  const { t, evidenceText } = useLocale();
  return (
    <>
      <div className="evidence-grid">
        <div>
          <span>{t("Expression change", "발현 변화")}</span>
          <strong>
            {c.log2_fold_change === null ? t("Not reported", "보고되지 않음") : <>{c.log2_fold_change > 0 ? "+" : ""}{c.log2_fold_change.toFixed(2)}</>}
          </strong>
          <small>
            {t("log₂ disease group / control", "log₂ 질병군 / 대조군")}
          </small>
        </div>
        <div>
          <span>{t("Adjusted p-value", "조정 p값")}</span>
          <strong>{c.padj === null ? t("Not reported", "보고되지 않음") : c.padj.toExponential(1)}</strong>
          <small>
            {t(
              "Lower values provide stronger statistical evidence",
              "작을수록 통계적 근거 증가",
            )}
          </small>
        </div>
        <div>
          <span>{t("Disease association", "질병 연관 근거")}</span>
          <strong>
            {c.disease_association?.toFixed(2) ?? t("Unavailable", "자료 없음")}
          </strong>
          <small>
            {t(
              c.evidence_status === "public" ? "Open Targets score · not efficacy probability" : "Synthetic association score · not efficacy probability",
              c.evidence_status === "public" ? "Open Targets 점수 · 효능 확률 아님" : "합성 연관 점수 · 효능 확률 아님",
            )}
          </small>
        </div>
        <div>
          <span>{t("Gene inhibition effect", "유전자 억제 효과")}</span>
          <strong>
            {c.dependency_effect?.toFixed(2) ?? t("Unavailable", "자료 없음")}
          </strong>
          <small>
            {t(
              c.evidence_status === "public" ? "Choose a model to inspect its measured Chronos effect" : "More negative means lower synthetic model viability",
              c.evidence_status === "public" ? "모델을 선택해 실제 Chronos 측정값을 확인하세요" : "더 음수일수록 합성 모델 생존 감소",
            )}
          </small>
        </div>
      </div>
      <div className="evidence-note">
        <span className="eyebrow">{t("Evidence context", "근거 맥락")}</span>
        <p>{evidenceText(c.evidence_note)}</p>
      </div>
      {c.evidence_provenance && <details className="evidence-note">
        <summary>{t("Sources saved with this candidate", "이 후보에 고정된 출처")}</summary>
        <p>{evidenceText(c.evidence_provenance.sources.expression.contrast ?? "")}</p>
        {Object.entries(c.evidence_provenance.sources).map(([key, source]) => <p key={key}><strong>{source.source}</strong><br /><code style={{ overflowWrap: "anywhere" }}>{source.sha256 ?? source.selected_sha256}</code></p>)}
      </details>}
      <div className="caution">
        <strong>
          {t("Check before interpretation", "해석 전에 확인하세요")}
        </strong>
        <ul>
          <li>
            {t(
              c.evidence_status === "public" ? "Public observations support a research hypothesis; they do not establish target efficacy or tumour selectivity." : "This is a research-workflow example calculated from synthetic evidence. It does not indicate actual target efficacy.",
              c.evidence_status === "public" ? "공개 관측값은 연구 가설을 뒷받침하지만 표적 효능이나 종양 선택성을 입증하지 않습니다." : "합성 근거로 계산한 연구 흐름 예제입니다. 실제 표적 효능을 의미하지 않습니다.",
            )}
          </li>
          {c.warnings.map((warning, i) => (
            <li key={i}>{evidenceText(warning)}</li>
          ))}
          {c.evidence_status === "missing" && (
            <li>
              {t(
                "Unavailable evidence is different from negative evidence.",
                "근거 미확보는 부정적 근거와 다릅니다.",
              )}
            </li>
          )}
        </ul>
      </div>
    </>
  );
}

function ExpressionPlot({
  candidates,
  selected,
  onSelect,
}: {
  candidates: Candidate[];
  selected: string;
  onSelect: (id: string) => void;
}) {
  const { t } = useLocale();
  const measured = candidates.filter((c): c is Candidate & { log2_fold_change: number; padj: number } => c.log2_fold_change !== null && c.padj !== null);
  if (!measured.length) return <div className="empty-small" data-testid="expression-not-reported"><h3>{t("No reported expression values for these targets", "이 표적의 발현값은 보고되지 않았습니다")}</h3><p>{t("The published significant-only table omits all seven targets. Missing values are excluded from the plot; they do not mean zero change.", "유의한 결과만 담은 발표 표에 7개 표적이 모두 없습니다. 결측값은 그래프에서 제외하며 발현 변화가 0이라는 뜻이 아닙니다.")}</p></div>;
  const maxX = Math.max(
    3,
    ...measured.map((c) => Math.abs(c.log2_fold_change)),
  );
  return (
    <svg
      className="expression-plot"
      viewBox="0 0 600 250"
      role="img"
      aria-label={t(
        "Expression change and adjusted p-value scatter plot. Candidate controls are available in the table below.",
        "발현 변화와 조정 p값 산점도입니다. 후보 선택은 아래 표에서도 할 수 있습니다.",
      )}
    >
      {[0, 5, 10].map((score) => {
        const y = 198 - score * 15;
        return (
          <g key={score}>
            <line
              x1="68"
              x2="568"
              y1={y}
              y2={y}
              stroke="#476a9b"
              strokeDasharray="3 6"
            />
            <text
              x="56"
              y={y + 4}
              fill="#c2d8f5"
              fontSize="11"
              textAnchor="end"
            >
              {score}
            </text>
          </g>
        );
      })}
      <line x1="68" x2="568" y1="198" y2="198" stroke="#b7d5ef" />
      <line x1="318" x2="318" y1="48" y2="198" stroke="#769bc7" />
      <text x="98" y="218" fill="#c2d8f5" fontSize="11" textAnchor="middle">
        {-maxX}
      </text>
      <text x="318" y="218" fill="#c2d8f5" fontSize="11" textAnchor="middle">
        0
      </text>
      <text x="538" y="218" fill="#c2d8f5" fontSize="11" textAnchor="middle">
        +{maxX}
      </text>
      <text className="axis-title" x="290" y="244" fill="#eef7ff" fontSize="12">
        {t("log2 fold change", "log2 발현 변화")}
      </text>
      <text
        className="axis-title"
        x="18"
        y="150"
        fill="#eef7ff"
        fontSize="12"
        transform="rotate(-90 18 150)"
      >
        {t("-log10 adjusted p-value", "-log10 조정 p값")}
      </text>
      {measured.map((c) => {
        const x = 318 + (c.log2_fold_change / maxX) * 220;
        const y = 198 - Math.min(10, -Math.log10(Math.max(c.padj, 1e-10))) * 15;
        const active = selected === c.gene_id;
        return (
          <g
            key={c.gene_id}
            onClick={() => onSelect(c.gene_id)}
            style={{ cursor: "pointer" }}
          >
            <circle
              cx={x}
              cy={y}
              r={active ? 9 : 5.5}
              fill={c.signals.expression ? "#9de6f2" : "#6d8bbc"}
              stroke={active ? "#fff" : "#16364a"}
              strokeWidth={active ? 3 : 1.5}
            >
              <title>{`${c.gene_symbol}: ${t("log2 fold change", "log2 발현 변화")} ${c.log2_fold_change}, ${t("adjusted p-value", "조정 p값")} ${c.padj}`}</title>
            </circle>
            {active && (
              <text
                className="plot-label"
                x={Math.min(x + 14, 526)}
                y={Math.max(y - 10, 24)}
                fill="#fff"
                fontSize="12"
                fontWeight="700"
              >
                {c.gene_symbol}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

export function Research({
  study,
  busy,
  onDraft,
}: {
  study: Study;
  busy: boolean;
  onDraft: (gene: Candidate, model: string, rationale: string) => Promise<void>;
}) {
  const { t, evidenceText } = useLocale();
  const [selected, setSelected] = useState(study.candidates[0]?.gene_id ?? "");
  const [filter, setFilter] = useState("");
  const [model, setModel] = useState("");
  const [rationale, setRationale] = useState("");
  const candidate = study.candidates.find((c) => c.gene_id === selected);
  function select(id: string) {
    setSelected(id);
    setModel("");
    setRationale("");
  }
  const filtered = study.candidates.filter((c) =>
    `${c.gene_symbol} ${c.gene_id}`
      .toLowerCase()
      .includes(filter.toLowerCase()),
  );
  return (
    <>
      <div className="study-strip">
        <div>
          <span className="eyebrow">{t("Active study", "현재 연구")}</span>
          <h2>{study.name}</h2>
          <p>{evidenceText(study.contrast)}</p>
        </div>
        <span className="pill">
          {t("Lung adenocarcinoma · LUAD", "폐선암 · LUAD")}
        </span>
      </div>
      <div className="overview">
        <div className="overview-summary">
          <span className="eyebrow">{t("Research snapshot", "연구 요약")}</span>
          <div className="big-number">
            {study.candidate_count}
            <span>{t("genes", "유전자")}</span>
          </div>
          <p>
            {t("Of the submitted genes,", "입력된 유전자 중")}
            <br />
            <strong>
              {study.candidates.filter((c) => c.signal_count >= 2).length}
              {t(
                " have two or more supporting signals",
                "개에서 지원 신호 2개 이상",
              )}
            </strong>
          </p>
          <small>
            {t(
              "Educational rules · not efficacy prediction",
              "교육용 규칙 · 효능 예측 아님",
            )}
          </small>
        </div>
        <section className="expression expression-plot">
          <div className="section-title">
            <h3>{t("Explore expression changes", "발현 변화 살펴보기")}</h3>
            <span className="legend">
              <i />
              {t("Expression-increase signal", "발현 증가 신호")}
            </span>
          </div>
          <ExpressionPlot
            candidates={study.candidates}
            selected={selected}
            onSelect={select}
          />
          {study.candidates.some(c => c.padj !== null && c.log2_fold_change !== null) && <>
          <small className="mobile-axis-summary">
            {t(
              "x: log₂ fold change · y: −log₁₀(padj)",
              "가로: log₂ 발현 변화 · 세로: −log₁₀(padj)",
            )}
          </small>
          <small>
            {t(
              "Higher points have smaller adjusted p-values. The y-axis is capped at 10.",
              "위로 갈수록 조정 p값이 작습니다. 세로축은 최대 10에서 표시 제한됩니다.",
            )}
          </small>
          </>}
        </section>
      </div>
      <div className="research-grid">
        <section className="panel candidate-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">01 / {t("Explore", "탐색")}</span>
              <h3>{t("Compare target candidates", "표적 후보 비교")}</h3>
            </div>
            <span className="count">{filtered.length}</span>
          </div>
          <label className="search">
            <span>{t("Search genes", "유전자 검색")}</span>
            <input
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder={t(
                "Search gene name or ID",
                "유전자 이름 또는 ID 검색",
              )}
            />
          </label>
          <div
            className="table-scroll"
            tabIndex={0}
            role="region"
            aria-label={t("Candidate comparison table", "후보 비교 표")}
          >
            <table>
              <thead>
                <tr>
                  <th>{t("Gene", "유전자")}</th>
                  <th>{t("log₂ change", "log₂ 변화")}</th>
                  <th>{t("Signals", "지원 신호")}</th>
                  <th>{t("Evidence", "근거")}</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((c) => (
                  <tr
                    key={c.gene_id}
                    className={selected === c.gene_id ? "selected" : ""}
                  >
                    <td>
                      <button
                        className="gene-button"
                        onClick={() => select(c.gene_id)}
                        aria-pressed={selected === c.gene_id}
                      >
                        {c.gene_symbol}
                        <span>{c.gene_id}</span>
                      </button>
                    </td>
                    <td
                      className={
                        (c.log2_fold_change ?? 0) > 0 ? "positive mono" : "mono"
                      }
                    >
                      {c.log2_fold_change === null ? t("Not reported", "보고되지 않음") : <>{c.log2_fold_change > 0 ? "+" : ""}{c.log2_fold_change.toFixed(2)}</>}
                    </td>
                    <td>
                      <span
                        className="signals"
                        aria-label={t(
                          `${c.signal_count} of ${c.signal_total ?? 3} supporting signals`,
                          `지원 신호 ${c.signal_count}개 / ${c.signal_total ?? 3}개`,
                        )}
                      >
                        {Array.from({ length: c.signal_total ?? 3 }, (_, i) => i + 1).map((n) => (
                          <i
                            key={n}
                            className={n <= c.signal_count ? "filled" : ""}
                          />
                        ))}
                        <b>{c.signal_count}/{c.signal_total ?? 3}</b>
                      </span>
                    </td>
                    <td>
                      <span
                        className={`tag ${c.evidence_status === "missing" ? "muted" : ""}`}
                      >
                        {c.evidence_status === "missing"
                          ? t("Unavailable", "미확보")
                          : c.evidence_status === "public" ? t("Public", "공개") : t("Synthetic", "합성")}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!filtered.length && (
            <p className="empty-small">
              {t(
                "No genes matched this search. Try another name.",
                "검색 결과가 없습니다. 다른 이름으로 검색해 주세요.",
              )}
            </p>
          )}
          <p className="table-footnote">
            {t(
              study.evidence_mode === "public" ? "Supporting signals (0–2): expression increase · disease association. Model effects are displayed separately; selectivity is not established." : "Supporting signals: expression increase · disease association · selective dependency",
              study.evidence_mode === "public" ? "지원 신호 수(0~2): 발현 증가 · 질병 연관. 모델 효과는 별도 표시하며 선택성은 입증되지 않았습니다." : "지원 신호 수: 발현 증가 · 질병 연관 · 선택적 의존성",
            )}
            <br />
            {t(
              "Ties are ordered by gene ID.",
              "동률은 유전자 ID 순서로 표시합니다.",
            )}
          </p>
        </section>
        {candidate && (
          <section className="panel detail-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">02 / {t("Understand", "이해")}</span>
                <h3 className="gene-title">{candidate.gene_symbol}</h3>
                <span className="mono subdued">{candidate.gene_id}</span>
              </div>
              <span className="tag">{t("Evidence detail", "근거 상세")}</span>
            </div>
            <Evidence candidate={candidate} />
            <form
              className="proposal-form"
              onSubmit={async (e) => {
                e.preventDefault();
                await onDraft(candidate, model, rationale);
              }}
            >
              <span className="eyebrow">
                03 / {t("Plan the next step", "다음 단계 계획")}
              </span>
              <h4>{t("Draft a validation request", "검증 요청 초안")}</h4>
              <label>
                {t("Validation model", "검증용 모델")}
                <select
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  required
                  disabled={busy || !candidate.models.length}
                >
                  <option value="">
                    {t("Select a model", "모델을 선택하세요")}
                  </option>
                  {candidate.models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} · {evidenceText(m.context)}
                    </option>
                  ))}
                </select>
              </label>
              {model && (
                <p className="field-hint">
                  {evidenceText(
                    candidate.models.find((m) => m.id === model)?.note ?? "",
                  )}
                  {candidate.models.find((m) => m.id === model)?.dependency_effect !== undefined && (
                    <> {t("Model-specific Chronos gene effect", "모델별 Chronos 유전자 효과")}: {candidate.models.find((m) => m.id === model)?.dependency_effect?.toFixed(3)}</>
                  )}
                </p>
              )}
              {!candidate.models.length && (
                <p className="field-hint">
                  {t(
                    "This candidate has no linked model evidence, so a draft cannot be created.",
                    "이 후보는 연결된 모델 근거가 없어 초안을 만들 수 없습니다.",
                  )}
                </p>
              )}
              <EvidenceBrief
                path={`/api/studies/${encodeURIComponent(study.id)}/candidates/${encodeURIComponent(candidate.gene_id)}/brief${model ? `?model_id=${encodeURIComponent(model)}` : ""}`}
                disabled={busy}
                remainingCharacters={2000 - rationale.length - (rationale ? 2 : 0)}
                onAdopt={text => setRationale(current => current ? `${current}\n\n${text}` : text)}
              />
              <label>
                {t("Selection rationale", "선택 이유")}
                <textarea
                  value={rationale}
                  onChange={(e) => setRationale(e.target.value)}
                  minLength={10}
                  maxLength={2000}
                  required
                  placeholder={t(
                    "Describe the hypothesis to validate and what remains unknown. (10 characters minimum)",
                    "검증할 가설과 아직 확인하지 못한 점을 적어 주세요. (10자 이상)",
                  )}
                  rows={3}
                  disabled={busy}
                />
              </label>
              <button
                className="primary full"
                disabled={busy || !model || rationale.trim().length < 10}
              >
                {t("Create review draft", "검토 초안 만들기")}{" "}
                <span aria-hidden="true">↗</span>
              </button>
              <small>
                {t(
                  "A separate review approval is required after saving the draft.",
                  "초안 저장 후 별도의 검토 승인이 필요합니다.",
                )}
              </small>
            </form>
          </section>
        )}
      </div>
    </>
  );
}

export function ImportStudy({
  demo,
  busy,
  onSave,
  onPublicSave,
  onCancel,
}: {
  demo: StudyInput;
  busy: boolean;
  onSave: (input: StudyInput) => Promise<void>;
  onPublicSave: (name: string) => Promise<void>;
  onCancel: () => void;
}) {
  const { t, translateError } = useLocale();
  const [input, setInput] = useState<StudyInput>({
    ...demo,
    name: "",
    csv_text: "",
  });
  const [error, setError] = useState("");
  const [reading, setReading] = useState(false);
  const [publicName, setPublicName] = useState("");
  return (
    <section className="panel import-panel" aria-labelledby="import-title">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">{t("New research", "새 연구")}</span>
          <h2 id="import-title">
            {t("Import a new study", "새 연구 가져오기")}
          </h2>
        </div>
        <button
          className="secondary"
          disabled={busy || reading}
          onClick={onCancel}
        >
          {t("Close", "닫기")}
        </button>
      </div>
      <form className="csv-format-guide" onSubmit={async (e) => { e.preventDefault(); await onPublicSave(publicName); }}>
        <span className="eyebrow">{t("Start from public evidence", "공개 근거에서 시작")}</span>
        <h3>{t("A traceable LUAD study", "출처를 추적할 수 있는 폐선암 연구")}</h3>
        <p>{t("TCGA-LUAD · 45 matched tumour/normal pairs. All seven selected targets have reported expression values in the full tested-gene table. Open Targets 26.06 and measured DepMap 24Q4 LUAD models are attached.", "TCGA-LUAD · 종양·정상 조직 45쌍. 전체 검사 유전자 결과표에서 선정 표적 7개의 발현값을 모두 확인했습니다. Open Targets 26.06과 실제 측정된 DepMap 24Q4 폐선암 모델을 연결합니다.")}</p>
        <p className="field-hint">{t("Author-reported bulk expression. Copy-number effects are not adjusted; patient pairing in the fitted model is not confirmed. Previous studies keep their original sources.", "저자가 배포한 조직 전체의 발현 결과입니다. DNA 복제수 영향은 보정하지 않았으며 분석 모델의 환자 짝 반영 여부는 확인되지 않았습니다. 이전 연구는 원래 출처를 유지합니다.")}</p>
        <p>{t("No upload required. The comparison and source versions are fixed by the server and saved with the study.", "파일 업로드 없이 시작합니다. 비교 조건과 출처 버전은 서버에서 정하고 연구에 함께 저장합니다.")}</p>
        <label>{t("Public study name", "공개 연구 이름")}<input required maxLength={200} value={publicName} onChange={(e) => setPublicName(e.target.value)} disabled={busy} placeholder={t("e.g. LUAD public evidence exploration", "예: 폐선암 공개 근거 탐색")} /></label>
        <button className="primary" disabled={busy || !publicName.trim()}>{t("Create public study", "공개 연구 만들기")}</button>
      </form>
      <h3>{t("Or import expression results with synthetic comparison evidence", "또는 발현 결과를 가져와 합성 비교 근거로 연습")}</h3>
      <p>
        {t(
          "Upload calculated gene-expression differences for a lung adenocarcinoma study, with one row per gene. Use a results CSV, not raw sequencing files or an unprocessed count matrix.",
          "폐선암 연구에서 유전자별 발현 차이를 계산한 결과 CSV를 올려 주세요. 한 행은 유전자 하나이며, 원시 시퀀싱 파일이나 통계 분석 전 발현량 표는 지원하지 않습니다.",
        )}
      </p>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          await onSave(input);
        }}
      >
        <div className="form-columns">
          <label>
            {t("Study name", "연구 이름")}
            <input
              value={input.name}
              onChange={(e) => setInput({ ...input, name: e.target.value })}
              required
              maxLength={200}
              placeholder={t(
                "e.g. Lung adenocarcinoma expression exploration",
                "예: 폐선암 발현 탐색",
              )}
              disabled={busy}
            />
          </label>
          <label>
            {t("Contrast", "비교 조건")}
            <input
              value={input.contrast}
              onChange={(e) => setInput({ ...input, contrast: e.target.value })}
              required
              maxLength={500}
              placeholder={t(
                "Disease group vs control · specify direction",
                "질병군 vs 대조군 · 비교 방향을 명시",
              )}
              disabled={busy}
            />
          </label>
        </div>
        <section
          className="csv-format-guide"
          aria-labelledby="csv-format-title"
        >
          <h3 id="csv-format-title">{t("CSV format", "CSV 파일 형식")}</h3>
          <p id="csv-format-description">
            {t(
              "Use the four column names below exactly. Separate values with commas; gene IDs must be unique and all cells must have a value.",
              "아래 네 열 이름을 그대로 사용하고, 값은 쉼표로 구분하세요. 유전자 ID는 중복될 수 없으며 모든 칸에 값이 있어야 합니다.",
            )}
          </p>
          <dl className="csv-columns">
            <div>
              <dt>
                <code>gene_id</code>
              </dt>
              <dd>
                {t(
                  "Gene identifier, e.g. an Ensembl gene ID",
                  "유전자 식별자 (예: Ensembl 유전자 ID)",
                )}
              </dd>
            </div>
            <div>
              <dt>
                <code>gene_symbol</code>
              </dt>
              <dd>{t("Gene name, e.g. KRAS", "유전자 이름 (예: KRAS)")}</dd>
            </div>
            <div>
              <dt>
                <code>log2_fold_change</code>
              </dt>
              <dd>
                {t(
                  "log₂(disease / control expression); positive means increased expression in the disease group",
                  "log₂(질병군 / 대조군 발현량). 양수이면 질병군에서 발현 증가",
                )}
              </dd>
            </div>
            <div>
              <dt>
                <code>padj</code>
              </dt>
              <dd>
                {t(
                  "Adjusted p-value after multiple-testing correction, from 0 to 1",
                  "여러 유전자를 동시에 검사한 영향을 보정한 p값 (0~1)",
                )}
              </dd>
            </div>
          </dl>
          <span className="csv-example-label">
            {t("Example · synthetic values", "예시 · 합성 수치")}
          </span>
          <pre
            tabIndex={0}
            aria-label={t("Example CSV content", "CSV 내용 예시")}
          >
            <code>
              {demo.csv_text.trim().split(/\r?\n/).slice(0, 3).join("\n")}
            </code>
          </pre>
          <small>
            {t(
              "Use “Fill synthetic example” below to try a complete sample. Comparison evidence and models in this demo are synthetic.",
              "아래 ‘합성 예제 채우기’를 누르면 전체 예제를 입력할 수 있습니다. 이 데모의 비교 근거와 모델은 합성입니다.",
            )}
          </small>
        </section>
        <label className="file-drop">
          {t("Choose a CSV file", "CSV 파일 선택")}{" "}
          <small>
            {t(
              "200 KB or less · up to 500 rows · UTF-8",
              "200 KB 이하 · 최대 500행 · UTF-8",
            )}
          </small>
          <input
            type="file"
            accept=".csv,text/csv"
            aria-describedby="csv-format-description"
            disabled={busy || reading}
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              if (file.size > 200000) {
                setError("Choose a file no larger than 200 KB.");
                e.target.value = "";
                return;
              }
              setReading(true);
              setError("");
              try {
                const csv_text = await file.text();
                setInput((old) => ({ ...old, csv_text }));
              } catch {
                setError("The file could not be read. Select it again.");
              } finally {
                setReading(false);
              }
            }}
          />
        </label>
        <label>
          {t("Differential expression data", "발현 차이 데이터")}
          <textarea
            className="csv-editor"
            aria-describedby="csv-format-description"
            rows={9}
            value={input.csv_text}
            onChange={(e) => setInput({ ...input, csv_text: e.target.value })}
            placeholder="gene_id,gene_symbol,log2_fold_change,padj"
            required
            disabled={busy || reading}
          />
        </label>
        {error && (
          <p role="alert" className="error">
            {translateError(error)}
          </p>
        )}
        <div className="import-actions">
          <button
            type="button"
            className="secondary"
            disabled={busy || reading}
            onClick={() => {
              setInput(demo);
              setError("");
            }}
          >
            {t("Fill synthetic example", "합성 예제 채우기")}
          </button>
          <button className="primary" disabled={busy || reading}>
            {busy
              ? t("Checking…", "확인 중…")
              : t("Validate and save study", "검사하고 연구 저장")}{" "}
            <span aria-hidden="true">→</span>
          </button>
        </div>
      </form>
    </section>
  );
}
