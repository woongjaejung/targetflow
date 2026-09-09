# TargetFlow

**From evidence to the next research question.** A local research workbench for reviewing lung adenocarcinoma targets, preserving evidence, and recording human-approved validation requests.

TargetFlow combines published expression statistics, disease associations, and cell-model dependency measurements in an English-first interface with a Korean language toggle. An optional AI lab compares evidence summaries across model settings, response times, token usage, and estimated cost.

## What you can do

- Create a public-evidence study from pinned TCGA-LUAD, Open Targets, and DepMap snapshots.
- Upload a differential-expression CSV for a clearly labelled synthetic workflow exercise.
- Compare seven supported targets and select a cell model with measured dependency evidence.
- Read bilingual evidence briefs with numerical observations, source links, and limitations.
- Save a review draft, explicitly approve it, and record one internal validation request.
- Compare optional AI outputs on fixed published cases; inspect structural checks and separately record a human review of meaning.

Requests remain local records. The app does not execute experiments, predict drug efficacy, or provide clinical recommendations. Reviewer names are local labels, not authenticated identities. It is a single-user portfolio application, without production authentication or multi-tenant isolation.

## Run locally

Requirements: Python 3.13, Node.js 24, and `uv`. The lock files pin Python and JavaScript dependencies. No API key is needed for the core research workflow.

From the repository root, install Python dependencies and start the demo API:

```sh
uv sync --frozen --all-groups
sh ops/start_demo.sh
```

In a second terminal, start the web interface:

```sh
cd apps/web
npm ci
npm run dev
```

Open [TargetFlow](http://127.0.0.1:5180). The [interactive API reference](http://127.0.0.1:8010/docs) runs on port 8010. Both bind to the local computer. The demo launcher creates synthetic examples only when its database is absent; use **New study → Create public study** to start with published evidence.

## Optional AI lab

Create a local `.env` from `.env.example` if you do not already have one, and enter your own API key there. Keep this file private. `OPENAI_MODEL` and `OPENAI_REASONING_EFFORT` set defaults; the AI lab dropdowns apply to an individual run. Only an explicit Run action calls the provider.

The lab records full response latency, token breakdown, estimated cost, and value/source checks in a separate database. Its price table is a dated snapshot, and model availability depends on the provider account. Review [AI lab settings and limitations](docs/AI_LAB.md) before making paid calls.

## Documentation

| Guide | Contents |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Data flow, persistence, approval boundaries |
| [Data contract](docs/DATA_CONTRACT.md) | CSV format, signals, missing values |
| [API contract](docs/API_CONTRACT.md) | Studies, reviews, requests, AI runs |
| [Sources and attribution](docs/SOURCES.md) | Pinned datasets, transformations, interpretation limits |
| [AI lab](docs/AI_LAB.md) | Settings, metrics, budget accounting |
| [Runbook](docs/RUNBOOK.md) | Operation, tests, local data management |
| [Validation](docs/VALIDATION.md) | Reproducible checks and their limits |

## Verification

Run backend checks from the repository root:

```sh
uv run pytest
uv run ruff check src tests ops
uv run ruff format --check src tests ops
uv run python ops/evaluate_evidence_brief.py
```

Run `npm run build` from `apps/web` for TypeScript validation and a production asset build. These checks do not require a live model call. See the validation guide for what they establish.

## Repository scope

This public repository contains source code, tests, synthetic examples, small attributed public-data extracts, dependency lock files, and curated technical documentation. Credentials, user studies, local databases, raw downloaded datasets, generated assets, provider response logs, and private development notes are excluded. Third-party data retains its own terms; see the source guide and the included [upstream MIT notice](docs/third-party/deconveil-MIT.txt).
