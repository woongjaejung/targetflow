export type Model = { id: string; name: string; context: string; note: string; dependency_effect?: number; reference_metadata?: Record<string, string> };
export type Candidate = {
  gene_id: string;
  gene_symbol: string;
  log2_fold_change: number | null;
  padj: number | null;
  signal_count: number;
  signal_total?: number;
  evidence_provenance?: { sources: Record<string, { source: string; accession?: string; sha256?: string; selected_sha256?: string; contrast?: string }> };
  signals: { expression: boolean; association: boolean; dependency: boolean };
  disease_association: number | null;
  dependency_effect: number | null;
  selective: boolean | null;
  evidence_status: "synthetic" | "missing" | "public";
  evidence_note: string;
  warnings: string[];
  models: Model[];
};
export type StudySummary = {
  id: string;
  name: string;
  disease: string;
  contrast: string;
  created_at: string;
  candidate_count: number;
  dataset_version: string;
  evidence_mode: "public" | "synthetic";
};
export type Study = StudySummary & { candidates: Candidate[] };
export type StudyInput = {
  name: string;
  disease: string;
  contrast: string;
  csv_text: string;
};
export type Proposal = {
  id: string;
  study_id: string;
  study_name: string;
  gene_id: string;
  gene_symbol: string;
  model: Model;
  rationale: string;
  status: "DRAFT" | "APPROVED" | "REQUESTED";
  revision: number;
  created_at: string;
  reviewer: string | null;
  review_note: string | null;
  snapshot: Candidate;
  dataset_version: string;
  evidence_mode: "public" | "synthetic";
  events: { kind: string; created_at: string; detail: string }[];
};
export type RequestRecord = {
  id: string;
  proposal_id: string;
  study_name: string;
  gene_symbol: string;
  model_name: string;
  status: "RECORDED";
  created_at: string;
  dataset_version: string;
};

export async function api<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(
      path,
      body === undefined
        ? undefined
        : {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          },
    );
  } catch {
    throw new Error(
      "Unable to connect to the TargetFlow server. Start the server and try again.",
    );
  }
  let result: unknown;
  try {
    result = await response.json();
  } catch {
    throw new Error(
      "The server returned an invalid response. Check the server connection.",
    );
  }
  if (!response.ok) {
    const detail = (result as { detail?: unknown }).detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail
              .map(
                (v: { loc?: string[]; msg?: string }) =>
                  `${v.loc?.slice(1).join(".")}: ${v.msg}`,
              )
              .join(" / ")
          : "The request could not be completed.";
    throw new Error(message);
  }
  return result as T;
}
