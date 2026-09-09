import { useState } from "react";
import type { Proposal, RequestRecord } from "./api";
import { Evidence } from "./Research";
import { useLocale } from "./i18n";
import { EvidenceBrief } from "./EvidenceBrief";

function statusLabel(
  status: Proposal["status"],
  t: (en: string, ko: string) => string,
) {
  return {
    DRAFT: t("Awaiting review", "검토 대기"),
    APPROVED: t("Approved", "승인 완료"),
    REQUESTED: t("Request recorded", "요청 기록 완료"),
  }[status];
}
function eventLabel(kind: string, t: (en: string, ko: string) => string) {
  return (
    {
      CREATED: t("Draft created", "초안 생성"),
      APPROVED: t("Review approved", "검토 승인"),
      REQUESTED: t("Request recorded", "요청 기록"),
    }[kind] ?? kind
  );
}

function ReviewDetail({
  proposal: p,
  busy,
  onApprove,
  onRequest,
}: {
  proposal: Proposal;
  busy: boolean;
  onApprove: (p: Proposal, reviewer: string, note: string) => Promise<void>;
  onRequest: (p: Proposal) => Promise<void>;
}) {
  const { t, formatDate, evidenceText } = useLocale();
  const [reviewer, setReviewer] = useState("");
  const [note, setNote] = useState("");
  const [checked, setChecked] = useState(false);
  return (
    <section className="panel detail-panel review-detail">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">{t("Research review", "연구 검토")}</span>
          <h2>
            {p.gene_symbol} <span className="arrow">→</span> {p.model.name}
          </h2>
          <p>{p.study_name}</p>
        </div>
        <span className="tag">{statusLabel(p.status, t)}</span>
      </div>
      <div className="rationale">
        <span className="eyebrow">
          {t("Researcher's rationale", "연구자 선택 이유")}
        </span>
        <p>{p.rationale}</p>
      </div>
      <p className="field-hint">{p.evidence_mode === "public" ? t("Public evidence · saved at study creation", "공개 근거 · 연구 생성 시점에 고정") : t("Synthetic evidence", "합성 근거")}
      {p.model.dependency_effect !== undefined && <> · {p.model.id} · {t("Model-specific Chronos effect", "모델별 Chronos 효과")}: {p.model.dependency_effect.toFixed(3)}</>}</p>
      <Evidence candidate={p.snapshot} />
      <EvidenceBrief path={`/api/proposals/${encodeURIComponent(p.id)}/brief`} />
      {p.status === "DRAFT" ? (
        <form
          className="proposal-form"
          onSubmit={async (e) => {
            e.preventDefault();
            if (checked) await onApprove(p, reviewer, note);
          }}
        >
          <h3>{t("Review note and approval", "검토 의견과 승인")}</h3>
          <p className="field-hint">
            {t(
              "This is a display name for the local demo. It is not a real login or reviewer identity check.",
              "로컬 데모의 표시 이름입니다. 실제 로그인이나 검토자 신원 확인 기능은 아닙니다.",
            )}
          </p>
          <label>
            {t("Reviewer name", "검토자 이름")}
            <input
              required
              minLength={2}
              maxLength={100}
              value={reviewer}
              onChange={(e) => setReviewer(e.target.value)}
              disabled={busy}
              placeholder={t("Reviewer display name", "검토자 표시 이름")}
            />
          </label>
          <label>
            {t("Review note", "검토 의견")}
            <textarea
              required
              minLength={10}
              maxLength={2000}
              rows={3}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              disabled={busy}
              placeholder={t(
                "Record the evidence checked and any further validation conditions. (10 characters minimum)",
                "확인한 근거와 추가 검증 조건을 남겨 주세요. (10자 이상)",
              )}
            />
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={checked}
              onChange={(e) => setChecked(e.target.checked)}
              disabled={busy}
            />
            {p.evidence_mode === "public" ? t("I have reviewed the public-source limits and approve this draft.", "공개 출처 근거의 한계를 확인했고, 이 초안을 승인합니다.") : t("I have reviewed the limits of synthetic evidence and approve this draft.", "합성 근거의 한계를 확인했고, 이 초안을 승인합니다.")}
          </label>
          <button
            className="primary full"
            disabled={
              busy ||
              !checked ||
              reviewer.trim().length < 2 ||
              note.trim().length < 10
            }
          >
            {t("Save review approval", "검토 승인 저장")}{" "}
            <span aria-hidden="true">✓</span>
          </button>
        </form>
      ) : (
        <div className="approved-box">
          <span className="eyebrow">{t("Review decision", "검토 결정")}</span>
          <h3>
            {p.reviewer} · {t("Review approved", "검토 승인")}
          </h3>
          <p>{p.review_note}</p>
          {p.status === "APPROVED" ? (
            <>
              <button
                className="primary full"
                onClick={() => void onRequest(p)}
                disabled={busy}
              >
                {t("Create validation request record", "검증 요청 기록 생성")}{" "}
                <span aria-hidden="true">↗</span>
              </button>
              <small>
                {t(
                  "It is recorded inside the app. No external experiment is executed.",
                  "앱 내부에 기록합니다. 외부 실험이 실행되지는 않습니다.",
                )}
              </small>
            </>
          ) : (
            <p className="success-note">
              {t(
                "The validation request is saved. You can view it in Request records.",
                "검증 요청이 저장되었습니다. 요청 기록 메뉴에서 확인할 수 있습니다.",
              )}
            </p>
          )}
        </div>
      )}
      <div className="timeline">
        <h4>{t("Review history", "검토 이력")}</h4>
        {p.events.map((event, i) => (
          <div key={`${i}-${event.created_at}`}>
            <i />
            <p>
              <strong>{eventLabel(event.kind, t)}</strong>
              <span>{evidenceText(event.detail)}</span>
              <small>{formatDate(event.created_at)}</small>
            </p>
          </div>
        ))}
      </div>
      <p className="field-hint mono">
        {p.dataset_version} · {t("revision", "수정")} {p.revision}
      </p>
    </section>
  );
}

export function ReviewBoard({
  proposals,
  focused,
  busy,
  onFocus,
  onApprove,
  onRequest,
}: {
  proposals: Proposal[];
  focused: string;
  busy: boolean;
  onFocus: (id: string) => void;
  onApprove: (p: Proposal, reviewer: string, note: string) => Promise<void>;
  onRequest: (p: Proposal) => Promise<void>;
}) {
  const { t, formatDate } = useLocale();
  const selected = proposals.find((p) => p.id === focused) ?? proposals[0];
  if (!selected)
    return (
      <section className="panel empty">
        <span className="eyebrow">{t("Review board", "검토 보드")}</span>
        <h2>
          {t("Waiting for the first review.", "첫 검토를 기다리고 있습니다.")}
        </h2>
        <p>
          {t(
            "Choose a candidate and model in the research workspace, then create a validation-request draft.",
            "연구 작업대에서 후보와 모델을 선택하고 검증 요청 초안을 만들어 주세요.",
          )}
        </p>
      </section>
    );
  return (
    <div className="review-grid">
      <div className="proposal-list">
        {proposals.map((p) => (
          <button
            className={`proposal-card ${selected.id === p.id ? "active" : ""}`}
            onClick={() => onFocus(p.id)}
            key={p.id}
            disabled={busy}
            aria-pressed={selected.id === p.id}
          >
            <span className="eyebrow">{statusLabel(p.status, t)}</span>
            <strong>{p.gene_symbol}</strong>
            <span>{p.model.name}</span>
            <small>{p.study_name}</small>
            <time>{formatDate(p.created_at)}</time>
          </button>
        ))}
      </div>
      <ReviewDetail
        key={selected.id}
        proposal={selected}
        busy={busy}
        onApprove={onApprove}
        onRequest={onRequest}
      />
    </div>
  );
}

export function Requests({ requests }: { requests: RequestRecord[] }) {
  const { t, formatDate } = useLocale();
  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">
            {t("Validation requests", "검증 요청")}
          </span>
          <h2>
            {t(
              "Records that carry research forward",
              "다음 연구로 이어지는 기록",
            )}
          </h2>
          <p>
            {t(
              "These requests were saved after review approval. They do not send work to an external experiment team or run an experiment.",
              "검토 승인을 거쳐 저장한 요청입니다. 외부 실험팀 전달·실험 실행은 포함하지 않습니다.",
            )}
          </p>
        </div>
        <span className="count">{requests.length}</span>
      </div>
      {!requests.length ? (
        <div className="empty">
          <h3>
            {t(
              "No validation requests are saved yet.",
              "아직 저장된 검증 요청이 없습니다.",
            )}
          </h3>
          <p>
            {t(
              "Approve a draft on the review board, then create a request record.",
              "검토 보드에서 초안을 승인한 뒤 요청 기록을 생성하세요.",
            )}
          </p>
        </div>
      ) : (
        <div className="request-grid">
          {requests.map((r) => (
            <article className="request-card" key={r.id}>
              <div className="section-title">
                <span className="tag">
                  {t("Internal record complete", "내부 기록 완료")}
                </span>
                <time>{formatDate(r.created_at)}</time>
              </div>
              <h3>{r.gene_symbol}</h3>
              <p>{r.model_name}</p>
              <p className="subdued">{r.study_name}</p>
              <div className="receipt">
                <span>{t("Request number", "요청 번호")}</span>
                <code>{r.id}</code>
                <span>{t("Evidence version", "근거 버전")}</span>
                <code>{r.dataset_version}</code>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
