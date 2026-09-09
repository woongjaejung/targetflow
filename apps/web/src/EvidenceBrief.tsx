import { useEffect, useState } from "react";
import { useLocale } from "./i18n";

type Bilingual = { en: string; ko: string };
type Brief = {
  schema_version: string;
  generator: string;
  dataset_version: string;
  gene_id: string;
  gene_symbol: string;
  model_id: string | null;
  fingerprint: string;
  claims: { id: string; text: Bilingual; value: number | null; source_id: string | null }[];
  sources: { id: string; label: string; url: string | null; fingerprint: string | null }[];
  hypothesis: Bilingual | null;
  limitations: Bilingual[];
};

// The keyed child drops old results immediately when the candidate or model changes.
export function EvidenceBrief(props: {
  path: string;
  onAdopt?: (text: string) => void;
  disabled?: boolean;
  remainingCharacters?: number;
}) {
  return <BriefContent key={props.path} {...props} />;
}

function BriefContent({ path, onAdopt, disabled, remainingCharacters = 2000 }: {
  path: string;
  onAdopt?: (text: string) => void;
  disabled?: boolean;
  remainingCharacters?: number;
}) {
  const { locale, t } = useLocale();
  const [open, setOpen] = useState(false);
  const [brief, setBrief] = useState<Brief | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setError(false);
    void fetch(path, { signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error("Brief unavailable");
        const result: Brief = await response.json();
        if (result.schema_version !== "evidence-brief-v1") throw new Error("Invalid brief");
        if (!controller.signal.aborted) setBrief(result);
      })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [open, path, attempt]);

  return <details className="evidence-brief" data-testid="evidence-brief"
    onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>{t("Evidence brief & hypothesis", "근거 요약과 검증 가설")}</summary>
    <p className="field-hint">{t(
      "A template-based reading of saved evidence. No language model is called.",
      "저장된 근거를 정해진 문장으로 정리합니다. 언어 모델을 호출하지 않습니다.",
    )}</p>
    {error ? <div role="alert"><p>{t("The brief could not be loaded.", "근거 요약을 불러오지 못했습니다.")}</p>
      <button type="button" className="secondary" onClick={() => setAttempt(x => x + 1)}>{t("Retry", "다시 시도")}</button>
    </div> : !brief ? <p role="status">{t("Reading saved evidence…", "저장된 근거를 읽는 중…")}</p> : <>
      <ol className="brief-claims">
        {brief.claims.map(claim => {
          const index = brief.sources.findIndex(source => source.id === claim.source_id);
          return <li key={claim.id} data-claim={claim.id}>
            {claim.text[locale]} {index >= 0 && <small className="brief-citation">[{index + 1}]</small>}
          </li>;
        })}
      </ol>
      <details className="brief-sources">
        <summary>{t("Cited sources & saved version", "인용 출처와 저장 버전")}</summary>
        {brief.sources.map((source, index) => <p key={source.id}>
          <strong>[{index + 1}] </strong>
          {source.url?.startsWith("https://") ? <a href={source.url} target="_blank" rel="noreferrer">{source.label} ↗</a> : <span>{source.label}</span>}
          {source.fingerprint && <code>{source.fingerprint}</code>}
        </p>)}
        <p>{t("Evidence version", "근거 버전")}<code>{brief.dataset_version}</code></p>
        <p>{t("Brief input fingerprint", "요약 입력 지문")}<code>{brief.fingerprint}</code></p>
      </details>
      <div className="brief-hypothesis">
        <h4>{t("A question to test", "검증할 질문")}</h4>
        <p data-testid="brief-hypothesis">{brief.hypothesis?.[locale] ?? t("Select a validation model to draft a question.", "검증용 모델을 선택하면 질문 초안을 볼 수 있습니다.")}</p>
        {brief.hypothesis && onAdopt && <button type="button" className="secondary" disabled={disabled || brief.hypothesis[locale].length > remainingCharacters}
          onClick={() => onAdopt(brief.hypothesis![locale])}>
          {t("Add question to rationale", "선택 이유에 질문 추가")}
        </button>}
        <small>{t("Review and edit before saving. This does not approve or run an experiment.", "저장 전에 검토하고 수정하세요. 이 동작은 실험 승인이나 실행이 아닙니다.")}</small>
      </div>
      <ul className="brief-limits">{brief.limitations.map((limit, index) => <li key={index}>{limit[locale]}</li>)}</ul>
    </>}
  </details>;
}
