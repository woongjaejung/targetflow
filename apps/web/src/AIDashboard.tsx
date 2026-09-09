import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { useLocale } from "./i18n";

type Usage = { input_tokens: number; output_tokens: number; input_tokens_details?: { cached_tokens?: number; cache_write_tokens?: number }; output_tokens_details?: { reasoning_tokens?: number } };
type Output = { observations: { id: string; value: number | null; source_id: string; text: string }[]; question: string; limitations: string[] };
type Run = { id: string; created_at: string; case_id: string; case_fingerprint: string; model: string; returned_model: string | null; effort: string; max_output_tokens: number; locale: string; mode: string; status: string; latency_ms: number | null; usage: Usage | null; estimated_cost_usd: number | null; reserved_usd: number; validation_passed: boolean; validation_flags: string[]; review_verdict: string; review_note?: string; error_code: string | null; output: Output | null; prompt_version: string; pricing_version: string };
type Group = { model: string; effort: string; max_output_tokens: number; case_id: string; case_fingerprint: string; locale: string; mode: string; attempts: number; completed: number; structurally_valid: number; cost_known_count: number; estimated_cost_usd: number | null; p50_latency_ms: number | null; p95_latency_ms: number | null; input_tokens: number; output_tokens: number; cached_tokens: number; cache_write_tokens: number; reasoning_tokens: number; token_usage_samples: number };
type Config = { model: string; effort: string; max_output_tokens: number; budget_usd: number; ready: boolean; key_configured: boolean; mode: string; models: Record<string, { input: number; cached_input: number; cache_write: number; output: number }>; efforts: string[]; pricing_version: string; pricing_url: string };
type Dashboard = { config: Config; cases: { id: string; name: string; description: string }[]; runs: Run[]; groups: Group[]; budget_committed_usd: number };
const money = (n: number | null) => n === null ? "—" : `$${n.toFixed(6)}`;
const seconds = (n: number | null) => n === null ? "—" : `${(n / 1000).toFixed(2)} s`;

export function AIDashboard() {
  const { t, formatDate } = useLocale();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [model, setModel] = useState("");
  const [effort, setEffort] = useState("");
  const [limit, setLimit] = useState(2000);
  const [caseId, setCaseId] = useState("tcga-kras");
  const [outputLocale, setOutputLocale] = useState("en");
  const [focused, setFocused] = useState("");
  const [reviewNote, setReviewNote] = useState("");
  const [verdict, setVerdict] = useState("pass");
  const mounted = useRef(true);
  const locked = useRef(false);
  async function refresh(initial = false) {
    const next = await api<Dashboard>("/api/ai/dashboard");
    if (!mounted.current) return;
    setData(next);
    if (initial) { setModel(next.config.model); setEffort(next.config.effort); setLimit(next.config.max_output_tokens); }
  }
  useEffect(() => {
    mounted.current = true;
    void refresh(true).catch(() => { if (mounted.current) setError("load"); });
    return () => { mounted.current = false; };
  }, []);
  const status = (r: Run) => r.status === "completed" ? (r.validation_passed ? t("Contract passed", "구조·수치 검사 통과") : t("Contract failed", "구조·수치 검사 실패")) : r.status === "running" ? t("In progress", "진행 중") : r.status === "incomplete" ? t("Incomplete", "미완료") : t("Call failed", "호출 실패");
  async function execute() {
    if (locked.current) return;
    locked.current = true; setBusy(true); setError("");
    try {
      const run = await api<Run>("/api/ai/runs", { case_id: caseId, model, effort, max_output_tokens: limit, locale: outputLocale, request_key: crypto.randomUUID() });
      if (mounted.current) { setFocused(run.id); setReviewNote(""); }
      await refresh();
    } catch (e) { if (mounted.current) setError((e as Error).message); }
    finally { locked.current = false; if (mounted.current) setBusy(false); }
  }
  async function review() {
    if (locked.current) return;
    locked.current = true; setBusy(true); setError("");
    try { await api(`/api/ai/runs/${focused}/review`, { verdict, note: reviewNote }); await refresh(); }
    catch { if (mounted.current) setError("review"); }
    finally { locked.current = false; if (mounted.current) setBusy(false); }
  }
  if (!data) return <section className="panel" data-testid="ai-dashboard"><h2>{t("AI performance lab", "AI 성능 비교실")}</h2>
    {error ? <div role="alert"><p>{t("Could not load AI settings. Check the server and .env values.", "AI 설정을 불러오지 못했습니다. 서버와 .env 설정을 확인하세요.")}</p><button className="secondary" onClick={() => { setError(""); void refresh(true).catch(() => setError("load")); }}>{t("Retry", "다시 시도")}</button></div> : <p role="status">{t("Loading measurements…", "측정 기록을 불러오는 중…")}</p>}</section>;
  const cfg = data.config;
  const runs = data.runs.filter(r => r.case_id === caseId && r.locale === outputLocale && r.mode === cfg.mode);
  const groups = data.groups.filter(g => g.case_id === caseId && g.locale === outputLocale && g.mode === cfg.mode);
  const selected = data.runs.find(r => r.id === focused);
  const costs = runs.filter(r => r.estimated_cost_usd !== null);
  const measured = runs.filter(r => r.latency_ms !== null);
  const passed = runs.filter(r => r.validation_passed).length;
  const rates = cfg.models[model];
  const errorText = error.includes("budget") ? t("The next call would exceed the configured budget. Check the committed amount and .env budget.", "다음 호출이 설정 예산을 초과합니다. 사용·예약 금액과 .env 예산을 확인하세요.") : error.includes("disabled") ? t("Enable AI and configure the key in .env.", ".env에서 AI 호출과 키를 설정하세요.") : t("The operation could not be completed. Refresh to check whether a run was recorded before trying again.", "작업을 완료하지 못했습니다. 재실행 전에 새로고침으로 실행 기록이 남았는지 확인하세요.");
  return <section className="ai-lab" data-testid="ai-dashboard">
    <div className="ai-lab-heading"><div><span className="eyebrow">{t("MEASURE BEFORE YOU SCALE", "확장 전에 측정하세요")}</span><h2>{t("AI performance lab", "AI 성능 비교실")}</h2><p>{t("Same evidence. Different models. Measured trade-offs.", "같은 근거로 모델별 품질·속도·비용을 비교합니다.")}</p></div>
      <span className="pill">{cfg.mode === "fixture" ? t("Fixture mode · no API calls", "시험 자료 모드 · API 호출 없음") : t("Live API measurements", "실제 API 측정")}</span></div>
    <div className="ai-metrics">
      <article><span>{t("Runs in this case", "선택 사례 실행")}</span><strong>{runs.length}</strong><small>{t(`${measured.length} timed attempts`, `시간 측정 ${measured.length}건`)}</small></article>
      <article><span>{t("Contract pass rate", "구조·수치 검사 통과율")}</span><strong>{runs.length ? `${Math.round(passed / runs.length * 100)}%` : "—"}</strong><small>{t(`${passed} / ${runs.length} attempts · meaning needs review`, `${passed} / ${runs.length}건 · 의미는 별도 검토`)}</small></article>
      <article><span>{t("Estimated case cost", "선택 사례 예상 비용")}</span><strong>{money(costs.length ? costs.reduce((n,r) => n + r.estimated_cost_usd!, 0) : null)}</strong><small>{t(`Usage known for ${costs.length} / ${runs.length}`, `비용 확인 ${costs.length} / ${runs.length}건`)}</small></article>
      <article><span>{t("Workspace budget committed", "작업 공간 사용·예약 금액")}</span><strong>{money(data.budget_committed_usd)}</strong><small>{t(`of $${cfg.budget_usd.toFixed(2)} · includes uncertain charges`, `한도 $${cfg.budget_usd.toFixed(2)} · 비용 미확인 예약 포함`)}</small></article>
    </div>
    {error && <div className="caution" role="alert">{errorText}</div>}
    <div className="panel ai-experiment">
      <div className="panel-heading"><div><span className="eyebrow">01 / {t("Experiment", "비교 실행")}</span><h3>{t("Run one controlled comparison", "조건을 정해 한 번 실행")}</h3></div><button type="button" className="secondary" disabled={busy} onClick={() => { setError(""); void refresh().catch(() => setError("load")); }}>{t("Refresh measurements", "측정 기록 새로고침")}</button></div>
      <form onSubmit={e => {e.preventDefault(); void execute();}}>
        <div className="ai-controls">
          <label>{t("Evidence case", "근거 사례")}<select value={caseId} disabled={busy} onChange={e => {setCaseId(e.target.value);setFocused("");}}>{data.cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label>{t("AI model", "AI 모델")}<select value={model} disabled={busy} onChange={e => setModel(e.target.value)}>{Object.keys(cfg.models).map(m => <option key={m}>{m}</option>)}</select></label>
          <label>{t("Reasoning effort", "추론 강도")}<select value={effort} disabled={busy} onChange={e => setEffort(e.target.value)}>{cfg.efforts.map(e => <option key={e}>{e}</option>)}</select></label>
          <label>{t("Output token limit", "출력 토큰 한도")}<input type="number" min={512} max={8000} value={limit} disabled={busy} onChange={e => setLimit(Number(e.target.value))} /></label>
          <label>{t("Output language", "출력 언어")}<select value={outputLocale} disabled={busy} onChange={e => {setOutputLocale(e.target.value);setFocused("");}}><option value="en">English</option><option value="ko">한국어</option></select></label>
        </div>
        <p className="field-hint">{t("Only fixed published evidence is sent. Study names, researcher notes and uploaded files are excluded. Each click makes one call; no automatic retries.", "고정된 공개 근거만 전송합니다. 연구 이름·연구자 메모·업로드 파일은 제외합니다. 클릭마다 한 번 호출하며 자동 재시도는 없습니다.")}</p>
        <div className="ai-run-action"><button className="primary" disabled={busy || !cfg.ready || limit < 512 || limit > 8000}>{busy ? t("Measuring…", "측정 중…") : cfg.mode === "fixture" ? t("Run fixture check", "시험 자료 실행") : t("Run one API comparison", "API 비교 한 번 실행")}</button><span>{!cfg.ready ? t("Set the API key and enable calls in .env.", ".env에서 키와 호출 활성화를 설정하세요.") : t("Defaults come from .env; these selections apply to this run.", "기본값은 .env에서 읽으며 화면 선택은 이번 실행에 적용됩니다.")}</span></div>
        {rates && <p className="field-hint">{t("USD per 1M tokens — input / cache read / cache write / output:", "100만 토큰당 USD — 입력 / 캐시 읽기 / 캐시 쓰기 / 출력:")} ${rates.input} / ${rates.cached_input} / ${rates.cache_write} / ${rates.output}. <a href={cfg.pricing_url} target="_blank" rel="noreferrer">{t("Pricing source", "가격 출처")}</a> · {cfg.pricing_version}</p>}
      </form>
    </div>
    <div className="panel">
      <div className="panel-heading"><div><span className="eyebrow">02 / {t("Compare", "비교")}</span><h3>{t("Cost, latency & evidence fidelity", "비용·응답 시간·근거 일치도")}</h3></div></div>
      {!groups.length ? <div className="empty-small"><h3>{t("No measurements yet", "아직 측정 기록이 없습니다")}</h3><p>{t("Run the same case with two settings to start comparing. Unmeasured values stay blank.", "같은 사례를 두 가지 설정으로 실행하면 비교할 수 있습니다. 미측정 값은 빈값으로 남깁니다.")}</p></div> : <div className="table-scroll" role="region" aria-label={t("Model comparison", "모델 비교")} tabIndex={0}><table><thead><tr>
        {[t("Model / effort", "모델 / 추론"),t("Attempts / pass", "시도 / 통과"),"p50 / p95",t("Cost / attempt", "시도당 비용"),t("Input / output", "입력 / 출력"),t("Read / write / reasoning", "캐시 읽기 / 쓰기 / 추론")].map(x => <th key={x}>{x}</th>)}
      </tr></thead><tbody>{groups.map((g,i) => <tr key={i}>
        <td><strong>{g.model}</strong><br />{g.effort} · {g.max_output_tokens}<br /><small>{g.case_fingerprint.slice(0,10)}</small></td>
        <td>{g.attempts} / {g.structurally_valid}<br /><small>{t(`${g.completed} completed`, `완료 ${g.completed}건`)}</small></td>
        <td>{seconds(g.p50_latency_ms)} / {seconds(g.p95_latency_ms)}<br /><small>{g.attempts < 20 ? t("Small sample", "표본 부족") : t("All timed attempts", "시간 측정한 전체 시도")}</small></td>
        <td>{g.cost_known_count === g.attempts && g.estimated_cost_usd !== null ? money(g.estimated_cost_usd/g.attempts) : "—"}<br /><small>{t(`${g.cost_known_count}/${g.attempts} costs known`, `비용 확인 ${g.cost_known_count}/${g.attempts}`)}</small></td>
        <td>{g.token_usage_samples ? `${g.input_tokens} / ${g.output_tokens}` : "—"}<br /><small>{t(`usage: ${g.token_usage_samples}/${g.attempts}`, `사용량 확인 ${g.token_usage_samples}/${g.attempts}`)}</small></td>
        <td>{g.token_usage_samples ? `${g.cached_tokens} / ${g.cache_write_tokens} / ${g.reasoning_tokens}` : "—"}</td>
      </tr>)}</tbody></table></div>}
      <p className="field-hint">{t("p50 is the median; p95 is the nearest-rank 95th percentile of full server-to-provider completion time, including failed attempts. This is not time to first token. Tokens are sums; reasoning is already part of output. Cost uses dated Standard short-context rates, not your invoice.", "p50은 중앙값, p95는 정렬한 전체 응답 시간의 95% 위치 값입니다. 실패한 시도도 포함하며 첫 토큰까지의 시간은 아닙니다. 토큰은 합계이고 추론 토큰은 출력에 이미 포함됩니다. 비용은 날짜가 고정된 Standard 짧은 문맥 요금으로 추정하며 실제 청구액은 아닙니다.")}</p>
      <p className="field-hint">{t("Compare matching case fingerprints and output languages. Contract pass rate = structurally valid completions / all attempts. A pass verifies fields, values and source IDs; it does not verify the meaning of the prose.", "입력 지문과 출력 언어가 같은 기록을 비교하세요. 통과율은 구조·수치 검사를 통과한 완료 수 / 전체 시도 수입니다. 통과는 항목·값·출처 ID의 일치이며 문장의 의미가 맞다는 보장은 아닙니다.")}</p>
    </div>
    <div className="panel"><div className="panel-heading"><h3>{t("Run history", "실행 이력")}</h3><span className="count">{runs.length}</span></div>
      <div className="ai-run-list">{runs.map(r => <button className={`ai-run ${focused===r.id?'active':''}`} key={r.id} onClick={() => {setFocused(r.id);setReviewNote(r.review_note ?? "");setVerdict(r.review_verdict==='fail'?'fail':'pass');}} disabled={busy}>
        <span><strong>{r.model} · {r.effort}</strong><small>{formatDate(r.created_at)} · {r.locale} · {r.max_output_tokens}</small></span>
        <span>{seconds(r.latency_ms)} · {money(r.estimated_cost_usd)}<small>{status(r)} · {r.review_verdict === 'pending' ? t("Meaning unreviewed", "의미 미검토") : r.review_verdict==='pass' ? t("Researcher accepted", "연구자 수용") : t("Researcher rejected", "연구자 거절")}</small></span>
      </button>)}</div>
      {selected && <article className="ai-output" data-testid="ai-output"><h3>{t("Inspect the output", "응답 검토")}</h3>
        <p>{status(selected)} · {selected.error_code ?? ""}</p>
        <p className="field-hint">{t("Requested / returned model", "요청 / 응답 모델")}: {selected.model} / {selected.returned_model ?? "—"}</p>
        {selected.validation_flags.length > 0 && <p className="caution">{selected.validation_flags.join(" · ")}</p>}
        {selected.output && <><ol>{selected.output.observations?.map((o,i) => <li key={i}>{o.text} <code>{o.value===null?t("Not reported", "보고되지 않음"):String(o.value)}</code> [{o.source_id}]</li>)}</ol><h4>{t("Proposed question", "제안 질문")}</h4><p>{selected.output.question}</p><ul>{selected.output.limitations?.map((x,i) => <li key={i}>{x}</li>)}</ul></>}
        <details><summary>{t("Measured usage & provenance", "측정 사용량과 출처 정보")}</summary><pre>{JSON.stringify({usage:selected.usage,case_fingerprint:selected.case_fingerprint,prompt_version:selected.prompt_version,pricing_version:selected.pricing_version,reserved_usd:selected.reserved_usd},null,2)}</pre></details>
        {selected.status === 'completed' && <form onSubmit={e => {e.preventDefault();void review();}}><h4>{t("Researcher meaning check", "연구자의 의미 검토")}</h4><p className="field-hint">{t("Check for unsupported claims, missing caveats and incorrect interpretations. This records an output evaluation, not an experiment approval.", "근거 없는 주장·빠진 한계·잘못된 해석을 확인하세요. 응답 평가를 기록하며 실험 승인이 아닙니다.")}</p><label>{t("Evaluation verdict", "평가 판정")}<select value={verdict} onChange={e=>setVerdict(e.target.value)} disabled={busy}><option value="pass">{t("Accept", "수용")}</option><option value="fail">{t("Reject", "거절")}</option></select></label><label>{t("Evaluation note", "평가 의견")}<textarea value={reviewNote} onChange={e=>setReviewNote(e.target.value)} minLength={10} maxLength={1000} required disabled={busy} /></label><button className="secondary" disabled={busy || reviewNote.trim().length<10}>{t("Save output evaluation", "응답 평가 저장")}</button></form>}
      </article>}
    </div>
    <p className="field-hint">{cfg.mode === 'fixture' ? t("Fixture timings and token counts validate the dashboard only. They are not measurements of an OpenAI model.", "시험 자료의 시간과 토큰 수는 대시보드 검증용이며 OpenAI 모델 실측이 아닙니다.") : t("More repeated cases and reviewed outputs are needed before choosing a model. No automatic winner is declared from a single run.", "모델을 고르려면 여러 사례의 반복 측정과 응답 검토가 필요합니다. 한 번의 실행으로 우수 모델을 단정하지 않습니다.")}</p>
  </section>;
}
