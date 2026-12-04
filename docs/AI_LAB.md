# AI lab

The optional AI lab compares generated evidence summaries on fixed published inputs. It is separate from the deterministic research briefs and from study approval. Normal research workflows require no model API key.

## Settings

Create a private root `.env` using `.env.example` as a template. Existing process environment variables take precedence. The server reads settings; the browser never receives the API key. Reload the lab to refresh form defaults after editing the file.

| Variable | Packaged default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | empty | Your provider credential, server-side only |
| `OPENAI_MODEL` | `gpt-5.6-luna` | Default model identifier |
| `OPENAI_REASONING_EFFORT` | `low` | Default reasoning setting |
| `OPENAI_MAX_OUTPUT_TOKENS` | `2000` | Output limit, including reasoning tokens |
| `TARGETFLOW_AI_ENABLED` | `true` | Allow explicit live runs when a key is configured |
| `TARGETFLOW_AI_BUDGET_USD` | `1.00` | Local cumulative estimated-cost/reservation limit in USD |

The model and effort dropdowns change one run; they do not write `.env`. The implementation accepts Luna, Terra, and Sol model identifiers listed in `ai_config.py`, the efforts `none/low/medium/high/xhigh/max`, and output limits 512–8000. Provider access and supported identifiers may change; the application does not silently substitute another model. Updating the allowlist also requires validating pricing and response contracts.

## Inputs and execution

Cases are `tcga-kras`, `tcga-alk`, and `legacy-kras`. They exercise observed expression, non-significant expression, and unreported expression. The input includes four numerical or null observations, source identifiers, model context, and interpretation limitations.

Only an explicit Run or CLI action calls the fixed OpenAI Responses endpoint. It uses a strict JSON output schema, `store=false`, no external tools, and no automatic retry. Actual uploaded CSVs, study names, researcher rationales, and review notes are not submitted. The key remains on the server.

The server atomically reserves an estimated maximum cost before calling. The request key and case/settings fingerprint prevent duplicate calls: the same key and input return the stored run; conflicting reuse is rejected. Known usage replaces the reservation with estimated cost. Unknown usage, timeouts, and interrupted runs retain their reservation. This is local accounting for one workspace, not a provider account billing cap.

## Metrics and comparisons

- **Response latency:** elapsed milliseconds around the provider round trip, excluding browser rendering and input preparation. This is not time to first token. Lower values mean faster observed completion.
- **p50/p95 latency:** sorted recorded durations at the 50th/95th percentile using the nearest-rank method. Failed attempt durations are included. Groups under 20 samples are marked as small samples.
- **Token usage:** input, output, cached input, cache writes, and reasoning counts as reported by the provider. Reasoning is already part of output. Missing details remain unknown, not zero.
- **Structural pass rate:** completed runs whose four values, nulls, source identifiers, and required structure match the fixed input, divided by all attempts. This does not measure biological correctness or every unsupported statement.
- **Estimated cost per attempt:** known estimated group cost divided by attempts, shown only when every attempt has a known cost.
- **Human meaning review:** a separate pass/fail and note for a completed output. It is a local annotation, not an authenticated approval of a study or experiment.

Comparable groups use model, effort, output limit, case fingerprint, output language, prompt version, pricing version, and live/fixture mode. Different inputs or versions remain separate. No automatic best-model selection is made.

## Dated price snapshot

The implementation carries `openai-standard-short-2026-09-09`, in USD per million tokens:

| Model | Input | Cached input | Cache write | Output |
|---|---:|---:|---:|---:|
| `gpt-5.6-luna` | 0.20 | 0.02 | 0.25 | 1.20 |
| `gpt-5.6-terra` | 2.00 | 0.20 | 2.50 | 12.00 |
| `gpt-5.6-sol` | 4.00 | 0.40 | 5.00 | 20.00 |

This is the versioned table in the code, not a claim that these are current prices for every account. Check the provider's [pricing](https://developers.openai.com/api/docs/pricing), [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching), and [reasoning guide](https://developers.openai.com/api/docs/guides/reasoning) before updating it or making comparisons.

`cost = ((input - cached - writes) × input_rate + cached × cached_rate + writes × write_rate + output × output_rate) / 1,000,000`.

Unknown or invalid usage, unmatched response models, or unexpected processing tiers yield unknown cost. Estimates do not include taxes, account discounts, other processing tiers, or automatic future pricing updates.

## Recorded live measurements (2026-09-09)

Three live calls were made through this lab on 2026-09-09: one call per setting, with the same `tcga-kras` case, input fingerprint, prompt version `evidence-comparison-v1`, English output, and a 2000-token output limit.

| Model / effort | Full response latency | Input tokens | Output tokens | Reasoning tokens (within output) | Estimated cost (USD) | Structural check | Human meaning review |
|---|---:|---:|---:|---:|---:|---|---|
| `gpt-5.6-luna` / `low` | 5.71 s | 521 | 372 | 107 | 0.0005506 | pass | **fail** |
| `gpt-5.6-luna` / `none` | 3.25 s | 521 | 273 | 0 | 0.0004318 | pass | pass |
| `gpt-5.6-terra` / `low` | 4.97 s | 521 | 271 | 0 | 0.0042940 | pass | pass |

Cached-input and cache-write tokens were 0 in all three calls. The total estimated cost is USD 0.0052764, calculated from the dated price table below; it is not a billing statement.

The human meaning review was recorded by the project author on 2026-12-04. All three outputs kept the four values and source identifiers, so all three passed the structural check. The `luna` / `low` output failed the meaning review: it described a Chronos gene effect of -0.154 in HCC-827, which is close to zero, as "model-specific dependency", and its proposed question presupposed that dependency. The other two reported the value without interpreting it. This is the gap described under the evaluation boundary below.

One call per setting is a record that the pipeline ran end to end, not a benchmark. Latency varies between calls, and these three rows do not rank the models on speed, cost, or quality. The `tcga-alk` and `legacy-kras` cases and Korean output have not been run live.

## Evaluation boundary

An output can preserve every number while overstating its meaning. Tests deliberately cover that case. Structural success is not a hallucination-free certificate, proof of efficacy, or experiment authorization. The `browser-test` workspace always uses fixture responses; its usage and timing are test data, never live model measurements.
