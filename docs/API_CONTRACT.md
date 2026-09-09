# TargetFlow API Contract

TargetFlow is a local research-workflow demonstration for lung adenocarcinoma evidence review. Application endpoints are rooted at `/api`, with a separate `/health` endpoint. They return JSON and use HTTP error responses with a `detail` field. It does not perform clinical interpretation or execute laboratory work. The running server's `/docs` provides the full generated request schemas.

## Health and evidence snapshots

- `GET /health` returns local workspace status.
- `GET /api/demo` returns the synthetic CSV example.
- `GET /api/expression-evidence` returns the verified local TCGA-LUAD RNA-seq snapshot. It uses author-released CN-naive results for 19,830 tested genes, with the published contrast, provenance, hashes, and seven fixed target records.
- `GET /api/public-evidence` returns the stored Open Targets direct-association snapshot.
- `GET /api/dependency-evidence` returns the stored DepMap 24Q4 LUAD model and Chronos gene-effect snapshot.

Snapshot endpoints are read-only and never fetch external data at request time. A missing or invalid local snapshot returns `503`; synthetic values are never substituted.

## Studies

`POST /api/public-studies` accepts `{ "name": string }` and creates a public-evidence study from the three verified local snapshots. The server assigns the contrast, records provenance, and derives a `public-luad-v1-<hash>` dataset version. Client-supplied numeric evidence is not accepted.

`POST /api/studies` creates a separate synthetic CSV study:

```json
{
  "name": "Example study",
  "disease": "lung_adenocarcinoma",
  "contrast": "case versus control",
  "csv_text": "gene_id,gene_symbol,log2_fold_change,padj\n..."
}
```

The CSV must be UTF-8, at most 200 KB, contain 1–500 rows, and use exactly `gene_id,gene_symbol,log2_fold_change,padj`. Numeric fields must be finite; `padj` must be 0–1. This path remains synthetic and does not attach public evidence.

`GET /api/studies` lists studies. `GET /api/studies/{id}` returns the stored candidate snapshot. Study outputs identify `dataset_version` and `evidence_mode` (`public` or `synthetic`); candidates carry their evidence status and values.

Public candidates retain expression values, Open Targets association scores, and only measured model-specific DepMap effects. Candidate-level dependency and selectivity remain null; no model aggregation is performed.

## Review trail

`POST /api/proposals` accepts `{study_id,gene_id,model_id,rationale}`. The selected model must belong to the stored candidate.

`POST /api/proposals/{id}/approve` accepts `{revision,reviewer,note}` and requires a current draft revision. `POST /api/proposals/{id}/request` accepts `{revision,idempotency_key}` and records one internal validation request per approved proposal. Replaying the same key for the same proposal is idempotent.

`GET /api/proposals`, `GET /api/proposals/{id}`, and `GET /api/requests` return the saved trail. Proposal snapshots and selected models are stored at creation time, so later source-file changes do not alter earlier records.

## Evidence briefs and AI lab

`GET /api/studies/{study_id}/candidates/{gene_id}/brief?model_id=...` and `GET /api/proposals/{id}/brief` create read-only deterministic bilingual evidence briefs from saved snapshots. They do not call an AI provider.

The optional AI evaluation endpoints are separate from study review:

- `GET /api/ai/dashboard` returns safe configuration, cases, history, comparison groups, and budget accounting. It does not call a provider.
- `POST /api/ai/runs` accepts `{case_id, model?, effort?, max_output_tokens?, locale?, request_key}`. Locale defaults to `en`; omitted settings use server defaults. A repeated key with the same input returns the previous run. Conflicting reuse, disabled calls, a missing key, or insufficient budget return `409`; invalid inputs return `422`.
- `POST /api/ai/runs/{id}/review` accepts `{verdict: "pass" | "fail", note}` for a completed output. Notes must contain 10–1000 trimmed characters.

Runs record configurations, token usage, cost estimates, validation flags, and human review. Provider failures are recorded as safe failed-run results, so clients must inspect run status even after an HTTP success. These endpoints do not change studies, proposals, approvals, or requests. See [AI_LAB.md](AI_LAB.md).

## Limits

Association scores, gene effects, candidate signals, and AI outputs are not efficacy, causal, safety, normal-tissue selectivity, or clinical-use claims. See [SOURCES.md](SOURCES.md) and [ARCHITECTURE.md](ARCHITECTURE.md).
