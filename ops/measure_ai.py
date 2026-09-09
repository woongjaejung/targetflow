"""Run one explicit local AI experiment; request keys make reruns idempotent."""

import argparse
import json
import urllib.error
import urllib.request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--port", type=int, choices=[8010, 8011], default=8010)
parser.add_argument("--case", default="tcga-kras")
parser.add_argument("--model", default="gpt-5.6-luna")
parser.add_argument("--effort", default="low")
parser.add_argument("--max-output-tokens", type=int, default=2000)
parser.add_argument("--locale", choices=["en", "ko"], default="en")
parser.add_argument("--request-key", required=True)
args = parser.parse_args()
base = f"http://127.0.0.1:{args.port}"
with urllib.request.urlopen(base + "/health") as response:
    assert json.load(response)["workspace"] in {"demo", "local", "browser-test"}
body = {
    "case_id": args.case,
    "model": args.model,
    "effort": args.effort,
    "max_output_tokens": args.max_output_tokens,
    "locale": args.locale,
    "request_key": args.request_key,
}
request = urllib.request.Request(
    base + "/api/ai/runs",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
try:
    with urllib.request.urlopen(request, timeout=100) as response:
        result = json.load(response)
    # All content here is a fixed public case. No API key or user study text is present.
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["status"] != "completed":
        raise SystemExit(1)
except urllib.error.HTTPError as error:
    print(json.dumps({"http_status": error.code, "error": "AI preflight or record request failed"}))
    raise SystemExit(1) from None
