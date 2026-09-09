import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

export type Locale = "en" | "ko";
type LocaleContextValue = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (en: string, ko: string) => string;
  formatDate: (value: string) => string;
  evidenceText: (raw: string) => string;
  translateError: (raw: string) => string;
};
const storageKey = "targetflow.locale";
const LocaleContext = createContext<LocaleContextValue | null>(null);
const evidenceTranslations: Record<string, string> = {
  "TCGA-LUAD tumour versus matched adjacent normal tissue": "TCGA 폐선암 종양 대비 같은 환자의 인접 정상 조직",
  "Copy-number effects are not adjusted; patient pairing in the fitted model is not confirmed.": "DNA 복제수 영향은 보정하지 않았으며 통계 모델의 환자 짝 반영 여부는 확인되지 않았습니다.",
  "Nonsmoker LUAD tumour versus paired normal lung tissue": "비흡연자 폐선암 종양 대비 동일 환자 정상 폐 조직",
  "Published significant-only expression table did not report this gene; missing is not negative evidence.": "유의한 발현 결과만 담은 발표 표에 이 유전자가 없습니다. 결측은 반대 근거가 아닙니다.",
  "Review model-specific effects; selectivity not established.": "모델별 효과를 확인하세요. 선택성은 입증되지 않았습니다.",
  "Public evidence is not therapeutic efficacy or normal-tissue selectivity.": "공개 근거는 치료 효능이나 정상 조직 대비 선택성을 뜻하지 않습니다.",
  "DepMap LUAD model": "DepMap 폐선암 모델",
  "Chronos gene effect is model-specific.": "Chronos 유전자 효과는 각 모델에서 측정된 값입니다.",
  "Draft proposal created from immutable public candidate snapshot.": "연구 생성 시 고정된 공개 후보 근거에서 검토 초안을 만들었습니다.",
  "No synthetic-lung-v1 evidence fixture exists for this gene; missing is not negative evidence.":
    "이 유전자에는 synthetic-lung-v1 합성 근거 예제가 없습니다. 근거 미확보는 부정적 근거가 아닙니다.",
  "Synthetic evidence is unavailable for this gene.":
    "이 유전자에는 합성 근거를 사용할 수 없습니다.",
  "All association, dependency, and model values are synthetic fixture data for local P0.":
    "모든 연관성, 의존성, 모델 값은 로컬 P0용 합성 예제 데이터입니다.",
  "Priority signals are educational rules, not therapeutic efficacy.":
    "우선순위 신호는 교육용 규칙이며 치료 효능을 뜻하지 않습니다.",
  "Dependency without selectivity is not tumour-selective evidence.":
    "선택성이 없는 의존성은 종양 선택적 근거가 아닙니다.",
  "Draft proposal created from immutable synthetic candidate snapshot.":
    "변경할 수 없는 합성 후보 스냅샷에서 검토 초안을 만들었습니다.",
  "Validation request recorded internally; no external experiment was executed.":
    "검증 요청을 앱 내부에 기록했습니다. 외부 실험은 실행되지 않았습니다.",
  "synthetic lung adenocarcinoma model": "합성 폐선암 모델",
  "Fictional model metadata for local P0 only.":
    "로컬 P0 전용 가상 모델 메타데이터입니다.",
};
function koreanError(raw: string): string {
  const direct: Record<string, string> = {
    "Public evidence snapshots are unavailable or failed validation": "공개 근거 파일이 없거나 검증에 실패했습니다.",
    "Unable to connect to the TargetFlow server. Start the server and try again.":
      "TargetFlow 서버에 연결할 수 없습니다. 서버를 시작한 뒤 다시 시도해 주세요.",
    "The server returned an invalid response. Check the server connection.":
      "서버가 올바르지 않은 응답을 보냈습니다. 서버 연결을 확인해 주세요.",
    "The request could not be completed.": "요청을 처리하지 못했습니다.",
    "study not found": "연구를 찾을 수 없습니다.",
    "proposal not found": "검토 초안을 찾을 수 없습니다.",
    "gene_id is not a candidate in this study":
      "이 유전자는 현재 연구의 후보가 아닙니다.",
    "model_id is not allowed for this candidate":
      "이 후보에 허용되지 않은 모델입니다.",
    "proposal state or revision conflict":
      "검토 상태 또는 수정 버전이 현재 기록과 다릅니다. 새로고침 후 다시 시도해 주세요.",
    "idempotency_key belongs to a different proposal":
      "이 요청 키는 다른 검토 초안에 이미 사용되었습니다.",
    "disease must be lung_adenocarcinoma":
      "질병 값은 lung_adenocarcinoma여야 합니다.",
    "csv_text exceeds the 200 KB limit":
      "발현 차이 데이터가 200 KB 제한을 초과합니다.",
    "CSV header must be gene_id,gene_symbol,log2_fold_change,padj":
      "CSV 헤더는 gene_id,gene_symbol,log2_fold_change,padj여야 합니다.",
    "CSV must contain 1..500 data rows":
      "CSV에는 1~500개의 데이터 행이 있어야 합니다.",
    "Choose a file no larger than 200 KB.":
      "200 KB 이하의 파일을 선택해 주세요.",
    "The file could not be read. Select it again.":
      "파일을 읽지 못했습니다. 다시 선택해 주세요.",
  };
  if (direct[raw]) return direct[raw];
  const length = raw.match(
    /^(\w+) must contain (\d+)\.\.(\d+) trimmed characters$/,
  );
  if (length)
    return `${length[1]}은(는) 공백을 제외하고 ${length[2]}~${length[3]}자여야 합니다.`;
  const empty = raw.match(/^CSV row (\d+) contains an empty value$/);
  if (empty) return `CSV ${empty[1]}번째 행에 빈 값이 있습니다.`;
  const duplicate = raw.match(/^CSV contains duplicate gene_id: (.+)$/);
  if (duplicate) return `CSV에 중복된 gene_id가 있습니다: ${duplicate[1]}`;
  const numeric = raw.match(
    /^CSV row (\d+) requires finite numeric log2_fold_change and padj$/,
  );
  if (numeric)
    return `CSV ${numeric[1]}번째 행의 log2_fold_change와 padj는 유한한 숫자여야 합니다.`;
  const range = raw.match(/^CSV row (\d+) padj must be between 0 and 1$/);
  if (range) return `CSV ${range[1]}번째 행의 padj는 0~1 사이여야 합니다.`;
  const symbol = raw.match(
    /^gene_symbol (.+) does not match known gene_id (.+)$/,
  );
  if (symbol)
    return `gene_symbol ${symbol[1]}이(가) 알려진 gene_id ${symbol[2]}와 일치하지 않습니다.`;
  const invalid = raw.match(/^invalid CSV: (.+)$/);
  if (invalid) return `유효하지 않은 CSV입니다: ${invalid[1]}`;
  return raw;
}
export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(() => {
    try {
      return localStorage.getItem(storageKey) === "ko" ? "ko" : "en";
    } catch {
      return "en";
    }
  });
  const setLocale = (next: Locale) => {
    setLocaleState(next);
    try {
      localStorage.setItem(storageKey, next);
    } catch {
      /* Storage can be unavailable in private or embedded contexts. */
    }
  };
  useEffect(() => {
    document.documentElement.lang = locale;
    document.title =
      locale === "ko"
        ? "TargetFlow | 표적 연구 작업대"
        : "TargetFlow | Target research workspace";
  }, [locale]);
  const value = useMemo<LocaleContextValue>(
    () => ({
      locale,
      setLocale,
      t: (en, ko) => (locale === "ko" ? ko : en),
      formatDate: (value) =>
        new Date(value).toLocaleString(locale === "ko" ? "ko-KR" : "en-US", {
          month: "short",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        }),
      evidenceText: (raw) =>
        locale === "ko"
          ? (evidenceTranslations[raw] ??
            (raw.startsWith("Approved by display name ")
              ? `표시 이름 ${raw.slice("Approved by display name ".length).replace(/\.$/, "")}이(가) 승인했습니다.`
              : raw))
          : raw,
      translateError: (raw) => (locale === "ko" ? koreanError(raw) : raw),
    }),
    [locale],
  );
  return (
    <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>
  );
}
export function useLocale() {
  const value = useContext(LocaleContext);
  if (!value) throw new Error("useLocale must be used within LocaleProvider");
  return value;
}
