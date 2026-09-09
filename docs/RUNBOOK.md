# Local runbook

## Start and stop

Use Python 3.13 and Node.js 24 consistently for dependency installation and execution. From the repository root, run `uv sync --frozen --all-groups`, then `sh ops/start_demo.sh`. In another terminal, run `cd apps/web`, `npm ci`, and `npm run dev`.

The API listens on `127.0.0.1:8010`; the UI listens on `127.0.0.1:5180`. Stop each foreground process with Ctrl-C in its own terminal. Do not terminate unrelated browser or server processes.

`GET /health` confirms that the process responds and identifies its workspace. It does not prove database recovery or end-to-end readiness.

## Preserve data and credentials

The demo launcher seeds `.local/demo-en.db` only when it does not exist. AI history is stored separately in `.local/demo-en.ai.db`. The default API configuration without the demo launcher uses `.local/targetflow.db`. Keep backups private; stop the relevant server before copying databases for a consistent offline backup.

`.env.example` contains no credential. To enable optional AI calls, create `.env` without overwriting an existing file, enter your key privately, and restrict file access on your operating system. Process environment values override `.env`. Reload the AI lab to refresh displayed defaults after editing settings. Set `TARGETFLOW_AI_ENABLED=false` to disable new live calls.

An uncertain or interrupted AI request retains its cost reservation. Reusing the same request key with the same case and settings returns the saved run rather than starting another call. Do not delete run history to treat potentially billed requests as free.

## Offline checks

```sh
uv run pytest
uv run ruff check src tests ops
uv run ruff format --check src tests ops
uv run python ops/evaluate_evidence_brief.py
```

From `apps/web`, run `npm run build`. Backend tests use temporary files and fixture provider responses. No API key is required for these checks.

For manual browser mutation checks, run `sh ops/start_browser_test.sh`, then `npm run dev:test` from `apps/web`. Verify `http://127.0.0.1:8011/health` reports `workspace=browser-test` before making changes. Use port 5181 for this UI. Close test browser contexts and both test servers when finished. The public package does not include development-session-specific browser automation scripts or screenshots.

## Reproduce a source extract

These optional commands access external public sources and write new files under ignored `.local/`. Normal app usage does not need them. They reject an existing output file and validate pinned inputs before producing a derived snapshot.

```sh
uv run python ops/sync_tcga_expression.py --output .local/tcga-reviewed.json
uv run python ops/sync_depmap.py --output .local/depmap-reviewed.json
uv run --group data python ops/sync_expression.py --output .local/legacy-expression-reviewed.json
```

TCGA input is about 3 MB. DepMap's two original files total about 429 MB when uncached. The legacy XLSX uses the optional `data` dependency group. Inspect each command's `--help` before use, and retain source attribution and terms when using its output. Do not replace packaged snapshots without checking their contracts and regression tests.
