# Validation

The public package includes automated tests and an offline evidence evaluator. It excludes private session logs, live provider-response records, and development screenshots.

## Reproduce

From the repository root after `uv sync --frozen --all-groups`:

```sh
uv run pytest
uv run ruff check src tests ops
uv run ruff format --check src tests ops
uv run python ops/evaluate_evidence_brief.py
```

From `apps/web`, after `npm ci`, run `npm run build`.

## Coverage

The backend suite covers CSV validation, unknown genes, source metadata and integrity, missing values, saved-evidence binding, model membership, approval state/revision checks, duplicate requests, transactions, persistence, and workspace isolation.

AI tests cover cost arithmetic, cache writes, unknown usage, comparison grouping, idempotent calls, budget reservation, fixture isolation, provider failure handling, structural output validation, and separation of human meaning reviews from research approvals. They use fixture or mocked provider responses, not paid API calls.

The deterministic brief evaluator checks 58 fixed cases and seven deliberately corrupted outputs. It compares identities, values/nulls, citation bindings, source fingerprints, and allowed claim scope. Passing means these structured fields match the saved evidence. It does not score free-text scientific validity, clinical utility, or target efficacy.

## Release checks

The curated publication package was checked on 2026-09-10 after independent dependency installation from its lock files:

| Check | Result |
|---|---|
| Python tests | 127 passed; two dependency deprecation warnings |
| Ruff lint and formatting | Passed; 31 Python files formatted consistently |
| Offline brief evaluator | 58/58 cases matched; 7/7 intentional corruptions detected |
| TypeScript and Vite build | Passed |

The warnings concern Starlette's TestClient dependency and an AnyIO alias. Browser behavior and live provider latency were not remeasured for this documentation/publication change. A build verifies types and asset generation; it does not establish a deployed service. These checks do not prove scientific validity or an absence of every security vulnerability.
