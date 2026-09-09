import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type {
  Candidate,
  Proposal,
  RequestRecord,
  Study,
  StudyInput,
  StudySummary,
} from "./api";
import { ImportStudy, Research } from "./Research";
import { Requests, ReviewBoard } from "./Review";
import { useLocale } from "./i18n";
import { PublicEvidence } from "./PublicEvidence";
import { AIDashboard } from "./AIDashboard";

type Page = "research" | "review" | "requests" | "sources" | "guide" | "ai";
const navigation: { id: Page; en: string; ko: string }[] = [
  { id: "research", en: "Research", ko: "연구 작업대" },
  { id: "review", en: "Review board", ko: "검토 보드" },
  { id: "requests", en: "Requests", ko: "요청 기록" },
  { id: "sources", en: "Sources", ko: "공개 근거" },
  { id: "guide", en: "Data guide", ko: "데이터 안내" },
  { id: "ai", en: "AI lab", ko: "AI 비교실" },
];
type Notice = [string, string] | null;

function Guide() {
  const { t } = useLocale();
  const sections = [
    [
      t("Start with expression results", "발현 분석 결과에서 시작"),
      t(
        "RNA sequencing measures gene expression by reading RNA. Import a CSV of previously calculated differential expression. Raw sequencing files and statistical analysis of count matrices are outside this version.",
        "RNA 시퀀싱은 RNA를 읽어 유전자별 발현량을 측정합니다. 통계 분석이 끝난 발현 차이 CSV 표를 가져오세요. 원시 시퀀싱 파일과 발현량 표의 통계 분석은 아직 지원하지 않습니다.",
      ),
    ],
    [
      t("Supporting signals by study type", "연구 유형별 지원 신호"),
      t(
        "Expression: log₂ fold change ≥ 1 and adjusted p ≤ 0.05. Association: synthetic score ≥ 0.5. Dependency: synthetic effect ≤ −0.5 with selectivity. Synthetic studies count 0–3 signals; public studies count expression and association only (0–2), with model effects shown separately. Neither count is a probability of drug success.",
        "발현: log₂ 변화 ≥ 1, 조정 p값 ≤ 0.05. 질병 연관: 합성 점수 ≥ 0.5. 의존성: 합성 억제 효과 ≤ −0.5이며 선택성 있음. 합성 연구는 0~3개, 공개 연구는 발현과 연관만 0~2개로 세고 모델 효과는 별도로 표시합니다. 어느 쪽도 약물 성공 확률이 아닙니다.",
      ),
    ],
    [
      t("Missing is not negative", "자료 없음은 반대 근거가 아님"),
      t(
        "Unavailable evidence stays missing. CSV imports use synthetic comparison evidence. Public studies use pinned public sources and measured models. General cell survival dependency alone does not establish tumour selectivity.",
        "자료가 없으면 결측으로 유지합니다. CSV 가져오기는 합성 비교 근거를 사용합니다. 공개 연구는 고정된 공개 출처와 실제 측정 모델을 사용합니다. 일반적인 세포 생존 의존성만으로 종양 선택성을 입증할 수 없습니다.",
      ),
    ],
    [
      t("Review before recording", "검토한 뒤 요청 기록"),
      t(
        "Choose a candidate and model, save a draft, and record an explicit review approval. A separate action creates an internal validation request. Reviewer names are local display names; no experiment is sent or executed.",
        "후보와 모델을 선택해 초안을 저장하고 명시적으로 검토 승인합니다. 이후 별도 버튼으로 내부 검증 요청을 생성합니다. 검토자 이름은 로컬 표시 이름이며 실험이 전송되거나 실행되지 않습니다.",
      ),
    ],
  ];
  return (
    <section className="panel guide">
      <div className="guide-intro">
        <span className="eyebrow">
          {t("Evidence framework", "근거 해석 기준")}
        </span>
        <h2>
          {t(
            "Know what the evidence can tell you.",
            "근거로 알 수 있는 범위를 확인하세요.",
          )}
        </h2>
        <p className="lead">
          {t(
            "Create a study from public evidence, or practice with imported expression and synthetic comparison evidence. Biological validity requires separate investigation.",
            "공개 근거로 연구를 만들거나 발현 결과와 합성 비교 근거로 연습합니다. 생물학적 타당성은 별도 연구가 필요합니다.",
          )}
        </p>
      </div>
      <div className="guide-grid">
        {sections.map(([title, body], i) => (
          <article key={i}>
            <span className="step-number">0{i + 1}</span>
            <h3>{title}</h3>
            <p>{body}</p>
            {i === 0 && (
              <code>
                gene_id, gene_symbol,
                <br />
                log2_fold_change, padj
              </code>
            )}
          </article>
        ))}
      </div>
      <div className="source-links">
        <h3>{t("Public evidence sources", "공개 근거 자료")}</h3>
        <a
          href="https://platform-docs.opentargets.org/evidence"
          target="_blank"
          rel="noreferrer"
        >
          Open Targets · {t("Target–disease evidence", "표적–질병 근거")}
        </a>
        <a href="https://depmap.org/portal/" target="_blank" rel="noreferrer">
          DepMap · {t("Cancer dependencies & models", "암세포 의존성·모델")}
        </a>
        <p>
          {t(
            "Sources contains Open Targets 26.06, DepMap 24Q4 and the full TCGA-LUAD tested-gene expression table. New public studies save all three sources; existing studies retain their original evidence.",
            "공개 근거 탭에 Open Targets 26.06, DepMap 24Q4, TCGA-LUAD 전체 검사 유전자 발현 결과표를 연결했습니다. 새 공개 연구는 세 출처를 저장하며 기존 연구는 원래 근거를 유지합니다.",
          )}
        </p>
      </div>
    </section>
  );
}

export default function App() {
  const { locale, setLocale, t, translateError } = useLocale();
  const [page, setPage] = useState<Page>("research");
  const [studies, setStudies] = useState<StudySummary[]>([]);
  const [study, setStudy] = useState<Study | null>(null);
  const [demo, setDemo] = useState<StudyInput | null>(null);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [requests, setRequests] = useState<RequestRecord[]>([]);
  const [focused, setFocused] = useState("");
  const [importing, setImporting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState<Notice>(null);
  const publicView = page === "sources" || (page === "research" && !importing && study?.evidence_mode === "public");
  const expressionAccession = page === "sources" ? "TCGA-LUAD" : study?.candidates[0]?.evidence_provenance?.sources.expression.accession ?? "Public expression";
  const mixedView = importing || page === "review" || page === "requests" || page === "guide" || page === "ai";
  const generation = useRef(0);
  const lock = useRef(false);

  async function refresh() {
    const [nextStudies, nextProposals, nextRequests] = await Promise.all([
      api<StudySummary[]>("/api/studies"),
      api<Proposal[]>("/api/proposals"),
      api<RequestRecord[]>("/api/requests"),
    ]);
    setStudies(nextStudies);
    setProposals(nextProposals);
    setRequests(nextRequests);
    return nextStudies;
  }
  async function boot() {
    const current = ++generation.current;
    setLoading(true);
    setError("");
    try {
      const [, nextDemo, nextStudies, nextProposals, nextRequests] =
        await Promise.all([
          api("/health"),
          api<StudyInput>("/api/demo"),
          api<StudySummary[]>("/api/studies"),
          api<Proposal[]>("/api/proposals"),
          api<RequestRecord[]>("/api/requests"),
        ]);
      if (current !== generation.current) return;
      setDemo(nextDemo);
      setStudies(nextStudies);
      setProposals(nextProposals);
      setRequests(nextRequests);
      setConnected(true);
      const id = nextStudies[0]?.id;
      if (id) {
        const data = await api<Study>(`/api/studies/${id}`);
        if (current === generation.current) setStudy(data);
      }
    } catch (e) {
      if (current === generation.current) {
        setConnected(false);
        setError((e as Error).message);
      }
    } finally {
      if (current === generation.current) setLoading(false);
    }
  }
  useEffect(() => {
    void boot();
    return () => {
      generation.current++;
    };
  }, []);

  async function perform(action: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    setNotice(null);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  async function loadStudy(id: string) {
    await perform(async () => {
      setStudy(await api<Study>(`/api/studies/${id}`));
    });
  }
  async function saveStudy(input: StudyInput) {
    await perform(async () => {
      const created = await api<Study>("/api/studies", input);
      setStudy(created);
      setImporting(false);
      setPage("research");
      setNotice([
        "Study and candidate results saved. Additional evidence is synthetic.",
        "연구와 후보 비교 결과를 저장했습니다. 부가 근거는 합성 예제입니다.",
      ]);
      await refresh();
    });
  }
  async function savePublicStudy(name: string) {
    await perform(async () => {
      const created = await api<Study>("/api/public-studies", { name });
      setStudy(created);
      setImporting(false);
      setPage("research");
      setNotice(["Verified public evidence study saved. Missing published expression results remain missing.", "검증된 공개 근거 연구를 저장했습니다. 발표된 발현 결과의 누락은 누락으로 유지합니다."]);
      await refresh();
    });
  }
  async function createDraft(
    gene: Candidate,
    model: string,
    rationale: string,
  ) {
    if (!study) return;
    await perform(async () => {
      const created = await api<Proposal>("/api/proposals", {
        study_id: study.id,
        gene_id: gene.gene_id,
        model_id: model,
        rationale,
      });
      setFocused(created.id);
      await refresh();
      setPage("review");
      setNotice([
        "Draft saved. Review the evidence and rationale before approving.",
        "초안을 저장했습니다. 근거와 선택 이유를 검토한 뒤 승인해 주세요.",
      ]);
    });
  }
  async function approve(p: Proposal, reviewer: string, note: string) {
    await perform(async () => {
      await api(`/api/proposals/${p.id}/approve`, {
        revision: p.revision,
        reviewer,
        note,
      });
      await refresh();
      setNotice([
        "Approval saved. You can now record a validation request.",
        "승인을 저장했습니다. 다음 단계에서 검증 요청 기록을 생성할 수 있습니다.",
      ]);
    });
  }
  async function request(p: Proposal) {
    await perform(async () => {
      await api(`/api/proposals/${p.id}/request`, {
        revision: p.revision,
        idempotency_key: `targetflow-request-${p.id}`,
      });
      await refresh();
      setNotice([
        "Validation request recorded internally. No external experiment was executed.",
        "검증 요청을 앱 내부에 저장했습니다. 외부 실험은 실행되지 않았습니다.",
      ]);
    });
  }

  const title = {
    ai: t("AI comparisons", "AI 성능 비교"),
    research: t("Target research", "표적 연구"),
    sources: t("Public evidence", "공개 근거"),
    review: t("Review board", "검토 보드"),
    requests: t("Validation requests", "검증 요청"),
    guide: t("Data & interpretation", "데이터와 해석"),
  }[page];
  const subtitle = {
    ai: t("Measure evidence fidelity, response time and estimated cost.", "근거 일치도와 응답 시간, 예상 비용을 측정하세요."),
    sources: t(
      "Trace real target evidence to its source and release.",
      "실제 표적 근거의 출처와 데이터 버전을 확인하세요.",
    ),
    research: t(
      "Explore expression signals. Build your next validation hypothesis.",
      "발현 신호를 비교하고, 다음 검증 가설을 세우세요.",
    ),
    review: t(
      "Evaluate the evidence, document your decision, then approve.",
      "근거를 검토하고 판단의 이유와 승인을 남기세요.",
    ),
    requests: t(
      "A traceable record of reviewed research hypotheses.",
      "검토한 연구 가설과 요청 이력을 확인하세요.",
    ),
    guide: t(
      "The inputs, rules, and boundaries behind each candidate.",
      "후보별 입력 데이터와 계산 기준, 해석의 한계를 확인하세요.",
    ),
  }[page];
  const drafts = proposals.filter((p) => p.status === "DRAFT").length;
  return (
    <div className="app-shell">
      <a href="#main-content" className="skip">
        {t("Skip to content", "본문으로 이동")}
      </a>
      <header className="app-header">
        <a
          href="#"
          className="brand"
          onClick={(e) => {
            e.preventDefault();
            if (!busy) {
              setPage("research");
              setImporting(false);
            }
          }}
          aria-label="TargetFlow"
        >
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 36 36">
              <path d="M6 26V10h12v7H6m12-7h12v16H18V17h12" />
              <circle cx="18" cy="17" r="3" />
            </svg>
          </span>
          <span>
            TargetFlow
            <small>{t("Discovery workspace", "신약 탐색 작업대")}</small>
          </span>
        </a>
        <nav aria-label={t("Main navigation", "주 메뉴")}>
          {navigation.map((item) => (
            <button
              key={item.id}
              disabled={busy || loading}
              className={page === item.id ? "active" : ""}
              onClick={() => {
                setPage(item.id);
                setImporting(false);
                setError("");
                setNotice(null);
              }}
              aria-current={page === item.id ? "page" : undefined}
            >
              {t(item.en, item.ko)}
              {item.id === "review" && drafts > 0 && <b>{drafts}</b>}
            </button>
          ))}
        </nav>
        <div className="header-tools">
          <div
            className="locale-switch"
            role="group"
            aria-label={t("Interface language", "화면 언어")}
          >
            <button
              lang="en"
              aria-pressed={locale === "en"}
              onClick={() => setLocale("en")}
            >
              English
            </button>
            <button
              lang="ko"
              aria-pressed={locale === "ko"}
              onClick={() => setLocale("ko")}
            >
              한국어
            </button>
          </div>
          <span
            className={`connection ${connected ? "online" : ""}`}
            title={
              connected
                ? t("Local server connected", "로컬 서버 연결됨")
                : t("Server not connected", "서버 연결 안 됨")
            }
          >
            <i />
            <span>
              {connected ? t("Local", "로컬") : t("Offline", "연결 끊김")}
            </span>
          </span>
        </div>
      </header>
      <div className="main-shell">
        <main id="main-content">
          <div className="page-heading">
            <div>
              <div className="page-context">
                <span className="context-line" />
                {t("Research workspace", "연구 워크스페이스")}
                <span>/</span>
                {t("Lung adenocarcinoma", "폐선암")}
              </div>
              <h1>
                {title}
                <span className="heading-dot">.</span>
              </h1>
              <p>{subtitle}</p>
            </div>
            {page === "research" && (
              <button
                className="primary new-study"
                disabled={busy || loading || !demo}
                onClick={() => {
                  setImporting(true);
                  setError("");
                  setNotice(null);
                }}
              >
                <span aria-hidden="true">+</span>
                {t("New study", "새 연구")}
              </button>
            )}
          </div>
          <div className="mode-notice">
            <span className="mode-badge">
              <i />
              {mixedView ? t("Study-bound evidence", "연구별 고정 근거") : publicView
                ? t("Public snapshot", "공개 근거 스냅샷")
                : t("Synthetic evidence", "합성 근거")}
            </span>
            <p>
              {mixedView ? t("Each record retains its original public or synthetic evidence. Review its source and scope.", "각 기록은 원래 공개 또는 합성 근거를 유지합니다. 출처와 범위를 확인하세요.") : publicView
                ? t(
                    "Pinned public observations. Missing expression stays missing; target efficacy and selectivity are not established.",
                    "고정된 공개 관측값입니다. 발현 결측은 유지하며 표적 효능과 선택성은 입증되지 않았습니다.",
                  )
                : t(
                    "Evidence values and models are illustrative, even when gene names are real.",
                    "실제 유전자 이름을 사용하더라도 근거 수치와 모델은 예제입니다.",
                  )}
            </p>
            <button
              onClick={() => {
                setPage("guide");
                setImporting(false);
              }}
              disabled={busy}
            >
              {t("View scope", "범위 보기")}
              <span aria-hidden="true"> ↗</span>
            </button>
          </div>
          {error && (
            <div className="message error" role="alert">
              <strong>
                {t("Unable to complete this action.", "처리하지 못했습니다.")}
              </strong>{" "}
              {translateError(error)}
              {!connected && (
                <button
                  className="secondary"
                  disabled={loading}
                  onClick={() => void boot()}
                >
                  {t("Reconnect", "다시 연결")}
                </button>
              )}
            </div>
          )}
          {notice && (
            <div className="message success" role="status">
              {t(...notice)}
            </div>
          )}
          {busy && (
            <p className="working" role="status">
              {t(
                "Saving and checking the record…",
                "저장된 상태를 확인하고 있습니다…",
              )}
            </p>
          )}
          {loading ? (
            <section className="panel empty" aria-busy="true">
              <div className="loader" />
              <p>
                {t(
                  "Loading research records…",
                  "연구 기록을 불러오고 있습니다.",
                )}
              </p>
            </section>
          ) : (
            <>
              {page === "research" &&
                (importing && demo ? (
                  <ImportStudy
                    demo={demo}
                    busy={busy}
                    onSave={saveStudy}
                    onPublicSave={savePublicStudy}
                    onCancel={() => {
                      setImporting(false);
                      setError("");
                    }}
                  />
                ) : (
                  <>
                    {studies.length > 0 && (
                      <label className="study-select">
                        {t("Active study", "연구 선택")}
                        <select
                          value={study?.id ?? ""}
                          disabled={busy}
                          onChange={(e) => void loadStudy(e.target.value)}
                        >
                          {studies.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name}
                            </option>
                          ))}
                        </select>
                        <span>
                          {studies.length}{" "}
                          {t("saved studies", "개의 저장된 연구")}
                        </span>
                      </label>
                    )}
                    {study ? (
                      <Research
                        key={study.id}
                        study={study}
                        busy={busy}
                        onDraft={createDraft}
                      />
                    ) : (
                      <section className="panel empty welcome">
                        <div className="welcome-orbit" aria-hidden="true">
                          <i />
                          <i />
                          <i />
                        </div>
                        <span className="eyebrow">
                          {t("Your first study", "첫 연구")}
                        </span>
                        <h2>
                          {t(
                            "Begin with a research question.",
                            "어떤 표적부터 검증해 볼까요?",
                          )}
                        </h2>
                        <p>
                          {t(
                            "Try a synthetic lung adenocarcinoma study, from expression results to a reviewed validation request.",
                            "폐선암 합성 예제로 발현 결과부터 검토 승인과 검증 요청까지 살펴보세요.",
                          )}
                        </p>
                        <button
                          className="primary"
                          disabled={!demo || busy}
                          onClick={() => {
                            if (demo) void saveStudy(demo);
                          }}
                        >
                          {t("Start example study", "예제로 연구 시작")}
                          <span aria-hidden="true"> →</span>
                        </button>
                        <small>
                          {t(
                            "Saves a local example. No external calls or charges.",
                            "로컬에 예제 연구를 저장합니다. 외부 호출·비용 없음.",
                          )}
                        </small>
                      </section>
                    )}
                  </>
                ))}
              {page === "review" && (
                <ReviewBoard
                  proposals={proposals}
                  focused={focused}
                  busy={busy}
                  onFocus={setFocused}
                  onApprove={approve}
                  onRequest={request}
                />
              )}
              {page === "requests" && <Requests requests={requests} />}
              {page === "sources" && <PublicEvidence />}
              {page === "guide" && <Guide />}
              {page === "ai" && <AIDashboard />}
            </>
          )}
          <footer>
            <span>
              <strong>TargetFlow</strong> /{" "}
              {t("Research, with a trace.", "근거와 판단을 잇는 연구.")}
            </span>
            <span>
              {t("Local research demo", "로컬 연구 데모")} ·{" "}
              {mixedView ? t("Sources retained per record", "기록별 출처 보존") : publicView ? `Open Targets · DepMap · ${expressionAccession}` : "synthetic-lung-v1"}
            </span>
          </footer>
        </main>
      </div>
    </div>
  );
}
