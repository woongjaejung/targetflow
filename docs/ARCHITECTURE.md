# Architecture

TargetFlow is a local single-user application: React and TypeScript render the interface; FastAPI validates inputs and controls workflow transitions; SQLite persists studies and review records. The interface defaults to English and stores the Korean/English preference locally. User-written text is preserved in its original language.

## Research workflow

![TargetFlow workflow from public data to one approved request record, with the optional AI lab as a separate path](assets/workflow.png)

1. **Input:** a public-study request loads verified packaged data, or a CSV upload enters a separate synthetic-evidence exercise.
2. **Evidence:** server modules validate source metadata, selected records, hashes, numerical values, and missingness. They construct a versioned study bundle.
3. **Selection:** the researcher chooses a target and an allowed cell model and writes a rationale. The server copies the stored study evidence into a proposal snapshot.
4. **Review:** an explicit approval checks the proposal state and revision. A reviewer display name is an annotation, not proof of identity.
5. **Request:** only an approved proposal can create an internal request record. Database uniqueness and a transaction prevent duplicate or partially applied transitions.

Proposal states are `DRAFT → APPROVED → REQUESTED`; request status is `RECORDED`. No external laboratory action occurs. Updating packaged sources cannot silently change evidence already stored in a study or proposal.

## Evidence modules

- `tcga_expression.py`: current TCGA-LUAD expression extract and source validation.
- `public_evidence.py`: Open Targets direct associations for the fixed target panel.
- `depmap_evidence.py`: model-specific dependency values and missing measurements.
- `expression_evidence.py`: legacy GSE40419 significant-only results, retained for saved-evidence compatibility and missing-data evaluation.
- `study_bundle.py`: constructs public studies from the three selected evidence types.
- `evidence_brief.py`: deterministic bilingual observations and research questions from saved evidence.

Public-source downloads are explicit maintenance commands. Normal source views read packaged snapshots; unavailable or invalid sources produce an error rather than fabricated replacement values.

## AI lab

`ai_benchmark.py` builds three fixed published cases. `ai_service.py` validates settings, reserves an estimated budget, performs one explicit provider request, and stores a run. `ai_metrics.py` calculates comparable groups and cost estimates. `ai_config.py` reads server-side configuration.

Only the fixed case's compact published observations and context go to the provider. Uploaded CSVs, study names, researcher rationales, and review notes are not model inputs. The model proposes text; the server owns numerical checks, persistence, and approval transitions. AI reviews are separate from experiment-request approvals.

## Persistence and local boundary

The demo uses `.local/demo-en.db`; AI runs use `.local/demo-en.ai.db`. A separate `browser-test` workspace forces fixture provider responses and isolated ports 8011/5181. The default preview uses 8010/5180. Tests use temporary databases.

Origin checks protect the intended local browser flow, but they are not authentication. Keep the service bound to loopback. Network deployment would require a separate authentication, authorization, data-governance, and operational design.
