#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
uv run python ops/prepare_workspace.py --db .local/demo-en.db --kind demo
exec env TARGETFLOW_DB_PATH=.local/demo-en.db TARGETFLOW_WORKSPACE=demo uv run uvicorn targetflow.api:app --host 127.0.0.1 --port 8010
