#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p .local
workspace_dir=$(mktemp -d .local/browser-test.XXXXXX)
uv run python ops/prepare_workspace.py --db "$workspace_dir/test.db" --kind browser-test
exec env TARGETFLOW_DB_PATH="$workspace_dir/test.db" TARGETFLOW_WORKSPACE=browser-test uv run uvicorn targetflow.api:app --host 127.0.0.1 --port 8011
