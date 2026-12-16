# Revision 3.2.11 changelog: the Google Gemini API replaces Amazon Bedrock

**Status: PROPOSED, NOT APPROVED.** `DESIGN(3.2.5).md` stays authoritative until the user approves a later revision. This changelog doesn't approve 3.2.11, and neither does the design file.

| | |
|---|---|
| Previous revision | `DESIGN(3.2.10).md` (proposed; as left by its final correction pass on 2026-12-13) |
| New revision | `DESIGN(3.2.11).md` (proposed) |
| Direction | The user's task of 2026-12-14: replace Bedrock with the Google Gemini API; keep Strands Agents as the model-calling layer; keep AWS as the infrastructure; don't redesign the application |
| Written | 2026-12-15. Sources read 2026-12-14 |

## 1. What 3.2.11 does, in short

- Amazon Bedrock and Converse are removed as the model provider. The two bounded agents now use Strands' Gemini provider (`GeminiModel`), with a `google-genai` client that code builds: one HTTP attempt and a request timeout.
- `BEDROCK_REGION` and `bedrock:InvokeModel` are gone. The Gemini API has no Region setting, and no AWS Region controls where Google processes data.
- The API key is proposed to live in one AWS Systems Manager Parameter Store SecureString, entered by hand and read only by `build_recipe` (O16).
- **The main finding:** Google's documentation fails the approved U2 retention requirement for external-video content. Paid-tier prompts and responses are logged for abuse monitoring (55 days), may be cached in any country, and can't be deleted by the project; there is no zero-retention option for the Gemini API. The free tier may use content to improve Google's products, with human review. So external-video content never goes to Gemini. A proposed model-call gate enforces this in code (O18).
- The agent boundaries, the schemas, the evidence rules, every deterministic responsibility and the model-call budget are unchanged.

## 2. Sections changed, and why

| Section | Change | Reason |
|---|---|---|
| Header | Revision 3.2.11, PROPOSED, NOT APPROVED; built on the proposed 3.2.10 | New revision file, per the project rule |
| §0.15 (new) | What changes, lineage, the main finding, the change table, the changes reserved for the user | Revision history |
| §1 | The text and vision models are Gemini models; a sentence on recipes without any model | Provider change; the gate |
| §2 diagram | Bedrock node replaced by the Google Gemini API (external, synthetic material only); a Parameter Store node | Provider change; key storage |
| §2.1 | Bedrock row replaced by a Gemini API row (external, Google keeps content); a Parameter Store row; "Not added" updated (Bedrock, Vertex AI, Secrets Manager) | Provider change; O16; O20 |
| §2.2 | `build_recipe` package gains the `gemini` extra and `google-genai`; outbound HTTPS | Provider change |
| §3.2 | Sequence diagram: a streamed request to the Gemini API, only when model calls are on | The provider streams; the gate |
| §4.1 | Segmenting fallback rule: Gemini failure cases; the first attempt falls back when model calls are off | The gate (O18) |
| §4.2 (U4 line), §4.6 rows 2 and 10 | Bedrock wording replaced with Gemini cases (`429`, `503`, rejected key, `402`, gate off) | Provider change |
| §7.6 | "where the design calls a model"; the wrapper is the Gemini provider | Provider change |
| §8 | "Bedrock calls" becomes "Model calls": no Google SDK use outside the provider except building its client; the gate; no Region; the key never in a prompt | Provider change; B11's rule against direct SDK calls |
| §8.1 status, agent rules | No Google key, project or billing exists; the key exists only in the code-built client, never in agent input | Task requirement on credentials |
| §8.1 configuration table | Rewritten: provider, model, gate, key, environment, client (`HttpRetryOptions(attempts=1)`, 120 s timeout), no Region, streaming, images, temperature not relied on, thinking, output size, Strands retries off, logs, version pins | Gemini and `google-genai` behavior from the sources |
| §8.1 limits | Strands invocation `limits` names; SDK retries via `HttpRetryOptions`; the watchdog row restated for streaming | Strands source; streaming |
| §8.1 budget | Request definition and billing bullet restated for Gemini; table header | Google's billing page |
| §8.1 token ceilings and cost (new) | Per-request and per-job token ceilings; worst-case cost for two candidate models; the prepaid balance as Google's hard bound | Task item 6 |
| §8.1 time limits | The 390 s reserve kept, with the reason restated; row 4 restated for streaming | Task item 6; nothing measured supports a change |
| §8.1 SDK retries and the cutoff | botocore rows replaced by `google-genai` rows; approach B restated for streaming; "not guaranteed" items name Google | Provider change |
| §8.1 outcomes | Gemini finish-reason mapping; `ClientError`/`ServerError` cases (`400`, `401`, `402`, `403`, `404`, `5xx`); `model_calls_disabled`; log code with HTTP status; error text never logged | Provider source and SDK source |
| §8.1 data and U2; blocking dependency; what's verified | Rewritten for Google: external processor, U2 fails for external video; the seven set-up steps a live call needs; the 15-item verification table with sources | Task items 2 and 7 |
| §8.1 tests | SA classification; SA1, SA2, SA8 rewritten; SA14 replaced; GEM1–GEM15 (stub) and GEM-L1–GEM-L4 (live) | Task item 9 |
| §12.3 | Cost wording uses Gemini prices; the Gemini part of the per-job ceiling | Provider change |
| §12.5 | `bedrock:InvokeModel` replaced by `ssm:GetParameter` on one ARN (`kms:Decrypt` only if needed, verify); a new block on the Gemini key | Key storage (O16) |
| §12.6 | `google-genai` error text (with the response body), the key, the parameter value and headers are never logged | SDK source |
| §12.10 | Permission wording; retention heading and rule cover Google; the Bedrock row and the "four layers" table replaced by Google's documented data handling; the U2 result; the record for synthetic material; CloudTrail, purge row 7 and kind D updated | Task item 7 |
| §12.11 | `none` also opens the gate; the worker rule names Gemini | The gate depends on `none` |
| §12.12 (new) | Google as an external processor: data flow and threats | Task item 7 (threat model) |
| §13 | Comments: the key parameter's name in the template, the Gemini provider in `agents.py`, GEM tests | Provider change |
| §14.1, §14.2 | Parameters `ModelCallsEnabled`, `GeminiApiKeyParameterName`; variables `MODEL_CALLS_ENABLED`, `GEMINI_API_KEY_PARAM`; never set: `BEDROCK_REGION`, `GEMINI_API_KEY`, `GOOGLE_API_KEY` | Task item 5 |
| §14.3, §14.4 | Deploy step 6 (turning model calls on); smoke tests GEM1–GEM15, GEM-L1–GEM-L4, a gate check, a key search in logs | Provider change |
| §15 | Event-rule note on a non-AWS provider; pre-event and Day 1–4 work; the work table (item 8 added, total 15–19.5 h); "never cut" adds the gate and key handling | Plan |
| §16 | D10's Converse alternative marked not applicable; D18 (provider) and D19 (key storage) | Decisions recorded |
| §17.1–§17.4 | Bedrock risks replaced; six new risks; A16 (internet egress); the Bedrock verify row replaced by a Gemini and `google-genai` row; a Parameter Store row; status rows updated | Task items 8 and 12 |
| §18 | Item 5 and item 14 updated; B11; O10 revised; O12 closed; O13 and O14 extended; O16–O22 | Decisions |
| §19 | Success criterion 7 lists the AWS services still used and names Google's part; a row for the PRD's Bedrock entry; demo script note | PRD mapping |
| §32 (new) | Revision summary | History |

Sections not listed are carried forward unchanged, including the grounding (§6.3), the quantity parser (§6.4–§6.5), titles (§6.6), the freeze (§5), recovery (§4.4, §4.7), the schema (§9), the API (§10) and the frontend (§11). Earlier history sections (§0.2–§0.14, §20–§31) keep their Bedrock wording as history.

## 3. Unchanged on purpose

- The two bounded agents: one text agent per `SEGMENTING` run, one vision agent per step; their inputs, outputs (`SegmentationResult`, `StepVisuals`), and the rule of no custom tools, no AWS access and no credentials in their input.
- No merged agents, graph, swarm, session manager or extra tools.
- Every deterministic responsibility (upload, S3, DynamoDB, Transcribe, FFmpeg, states, leases, attempts, recovery, grounding, evidence, quantities, titles, `PURGE_DEADLINE`, retention, purge, deletion, infrastructure, authorization).
- The budget: 1 request per call, at most 2 calls per run, 4 per segmenting allowance, 8 requests per job with visuals off, 70 with them on, the one manual retry included.
- SDK retries off; Strands retries off; one manual retry per job (B10); the 390 s reserve and cutoff margin; no persistence after the cutoff; visual degradation.
- The seven-day deletion rule, the U2 gate (now also applied to Google), the synthetic-only public video, the purge rehearsal and all other approved controls.
- S3, Transcribe, FFmpeg, Lambda, DynamoDB, EventBridge Scheduler, Amplify, CloudWatch and SNS.

## 4. Decisions carried forward

B1–B10 (Strands direction, `look_closer` and bisection deferred, one manual retry), U1–U10, P4, D1–D6, C1, C2, and the open items O3–O9, O11 and O15 (decided as B10), all as in 3.2.10. Everything 3.2.10 marks proposed stays proposed.

## 5. New and changed decisions

| ID | Status | Content |
|---|---|---|
| B11 | **Approved as direction** (the user's task, 2026-12-14) | Replace Bedrock with the Gemini API; keep Strands and AWS; keep the agents and the deterministic responsibilities; no direct Google SDK call outside Strands without approval. The 3.2.11 rules that implement it are proposed |
| O10 | Revised, open | If the Gemini provider fails a Day-1 check: model calls off (recommended), or a direct `google-genai` call, which needs approval and a design revision |
| O12 | Closed | Bedrock inference profiles no longer apply |
| O13 | Extended, open | The reserved changes listed in §6 below |
| O14 | Extended, open | `CLAUDE.md`, both agents and four skills name Bedrock; update after approval. Not changed by this revision |
| O16 | New, needs approval | Parameter Store SecureString for the key, read by `build_recipe` only (recommended) |
| O17 | New, needs approval | Paid tier with Prepay and a small balance for every call (recommended), or the free tier for synthetic-only development |
| O18 | New, needs approval | The model-call gate: `MODEL_CALLS_ENABLED=true` and `PURGE_DEADLINE` = `none` (recommended; depends on O4) |
| O19 | New, open | Model IDs: `gemini-3.5-flash-lite` (suggested) or `gemini-3.6-flash`; decide after the live tests |
| O20 | New, not proposed now | Vertex AI (zero data retention) for external-video content after the hackathon |
| O21 | New, needs acknowledgment | The PRD lists Amazon Bedrock; accept the departure |
| O22 | New, needs approval | Pin a `google-genai` 2.x release (recommended) |

## 6. Changes the project rules reserve for the user (part of O13)

1. Removing an AWS service (Amazon Bedrock) and adding an external, non-AWS model provider (Google).
2. Adding an AWS service: Systems Manager Parameter Store, one standard SecureString parameter (O16).
3. IAM: `bedrock:InvokeModel` removed; `ssm:GetParameter` on one parameter ARN added for `build_recipe` (and `kms:Decrypt` only if the Day-1 check shows it's needed).
4. Environment variables: `BEDROCK_REGION` removed; `MODEL_CALLS_ENABLED` and `GEMINI_API_KEY_PARAM` added. Template parameters `ModelCallsEnabled` and `GeminiApiKeyParameterName` added.
5. A new outcome code, `model_calls_disabled`, and the rule that segmenting falls back on its first attempt when model calls are off.

No Lambda, table, trigger, route, state, schema field, lease, deadline or retry setting changes. No grounding, lexicon or quantity rule is relaxed. `OBSERVED_QUANTITY_PROMOTION` stays off.

## 7. Verified facts (documentation and source read on 2026-12-14; nothing run)

"Source" = the file was read word for word. "Summary" = only a fetch tool's summary of that part was seen; treated as weaker.

**Strands**
- The Python SDK now lives in `strands-agents/harness-sdk` under `strands-py/`; the old `sdk-python` source paths return 404.
- `GeminiModel.__init__(*, client=None, client_args=None, **model_config)`; `model_id` is required; `params` are merged into the request configuration; `client` and `client_args` can't both be given (source).
- The `gemini` extra requires `google-genai>=1.68.0,<3.0.0` (source).
- The agent path calls `generate_content_stream`; no option to turn streaming off was found (source).
- Images are sent inline with a MIME type from Python's `mimetypes` table (source).
- `429`, `503`, `RESOURCE_EXHAUSTED` and `UNAVAILABLE` become `ModelThrottledException`; a token-limit `INVALID_ARGUMENT` becomes `ContextWindowOverflowException`; others are re-raised (source).
- Finish reasons: `MAX_TOKENS` → `max_tokens`, `SAFETY` → `guardrail_intervened`, other block reasons → `content_filtered` (source).
- The provider has no retry, timeout or HTTP-option code (source).
- `retry_strategy=None` gives one attempt; the default retries `ModelThrottledException` up to 6 attempts with 4–240 s delays (source).
- `BeforeModelCallEvent.cancel` "ends the turn without calling the model" (source).
- Invocation `limits` keys: `turns`, `output_tokens`, `total_tokens`, `structured_output_attempts` (source docstrings).
- Agent-level structured output is a forced tool through the normal model call (documentation summary and source).

**`google-genai`**
- `genai.Client(api_key=…)`; without one it reads `GOOGLE_API_KEY` or `GEMINI_API_KEY`, `GOOGLE_API_KEY` first (documentation and source).
- With no retry options, the synchronous path makes one attempt; `HttpRetryOptions.attempts` includes the first request (source; the field docstring from a summary).
- `HttpOptions.timeout` is in milliseconds and handed to the HTTP library as one number (source).
- `APIError` text includes the parsed response body (source).
- Latest release 3.9.0; latest 2.x 2.34.0 (2026-10-29); 3.0.0 changed the default API version and HTTP client; PyPI advises pinning below 3.0.0.

**Gemini API**
- Stable models include `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite`. `gemini-3.5-flash-lite`: 1,048,576 input and 65,536 output tokens, image input, $0.30 and $2.50 per 1M tokens (model page). `gemini-3.6-flash` and `gemini-3.8-flash`: $0.75 and $3.75 until 31 Dec 2026, then $1.50 and $7.50 (pricing page).
- Thinking is on by default; Flash-Lite 3.5 and 3.1 default to `minimal`; thinking tokens are billed as output (thinking page).
- JPEG is supported; at most 3,600 images and 20 MB inline per request; 258-token tiles (image understanding page).
- Structured output: some JSON Schema keywords are stripped; values aren't guaranteed (structured output page).
- Rate limits are per project, measured as RPM, input TPM and RPD; numbers shown in AI Studio; Tier 1 needs billing and at least $5 prepaid (rate limits page).
- Billing: HTTP 4xx and 5xx not billed; `SAFETY` bills input; a stream cancelled after its first chunk "May be billed"; with Prepay at $0 all keys stop with HTTP `402` (billing page).
- Terms (effective 23 March 2026): the free tier may use content to improve products, with human review, and says not to submit personal information; the paid tier doesn't use content to improve products but logs it for a limited period; data may be cached in any country; users must be 18 or older; professional or business use.
- Usage policies: 55 days' retention for abuse detection. Logs policy: AI Studio logs on by default for newer projects, up to 55 days. Zero data retention: not offered for the Gemini API ("use Vertex AI"). Files API: 48 hours (not used). India and Australia are available regions.
- API key page: treat the key like a password; never in Git or client-side; restrict it; rotate by deploying a new key and then disabling the old one.

**AWS**
- Parameter Store standard parameters and standard-throughput API calls: "No additional charge" (pricing page).
- The default `aws/ssm` key "has `Decrypt` permission for all IAM principals within the AWS account" (Parameter Store access page).
- `ssm-secure` dynamic references aren't supported in Lambda environment variables (CloudFormation page).
- Secrets Manager: $0.40 per secret per month (from the pricing page's examples).
- A Lambda function without a VPC configuration has internet access by default (Lambda VPC internet page).

## 8. Unresolved verification items

- Whether the before-call hook fires before a forced structured-output retry; whether hitting the attempt limit raises or returns `limit_structured_output_attempts` (the documentation says both); the success stop reason with forced structured output.
- `HttpRetryOptions(attempts=1)` on the asynchronous path and in the pinned 2.x release; what `HttpOptions.timeout` bounds for a streamed request.
- How a client-side timeout, or a response discarded after the cutoff, is billed.
- The thinking field's name and lowest level through `generateContent`; whether `max_output_tokens` includes thinking tokens; whether `temperature` is ignored (seen only as a summary).
- Frame token counts for Gemini 3 models (tiles or `media_resolution`).
- The `jpeg` MIME lookup on the Lambda runtime.
- Hindi and Hinglish quality (no supported-language list found).
- This project's rate limits; the Gemini endpoint's host name; the loggers `google-genai` and its HTTP library use.
- That an explicit `api_key` wins over environment variables in practice (GEM5).
- Whether the role needs `kms:Decrypt` for an `aws/ssm` SecureString; any KMS charge; whether CloudTrail records `GetParameter`; whether CloudFormation can create a SecureString (not needed).
- Whether the 55-day abuse retention applies to both tiers.
- The Strands Python release number on PyPI before pinning.
- Package size and cold start (unmeasured).
- Everything 3.2.10 left unverified that isn't Bedrock-specific.

## 9. Official sources (all accessed 2026-12-14)

Google's `ai.google.dev/gemini-api/docs/...` pages redirected (301) to the same paths under `aistudio.google.com/docs/...`; the redirected addresses are listed.

- Strands: <https://strandsagents.com/docs/user-guide/sdk/model-providers/google/>, <https://strandsagents.com/docs/user-guide/sdk/agents/structured-output-behavior/>, <https://strandsagents.com/docs/user-guide/sdk/agents/retry-strategies/>, <https://strandsagents.com/docs/user-guide/sdk/agents/hooks-events/>, <https://strandsagents.com/docs/user-guide/sdk/agents/lifecycle-controls/>, <https://strandsagents.com/docs/user-guide/sdk/agents/agent-loop/>
- Strands source: <https://raw.githubusercontent.com/strands-agents/harness-sdk/main/strands-py/src/strands/models/gemini.py>, <https://raw.githubusercontent.com/strands-agents/harness-sdk/main/strands-py/pyproject.toml>, `strands-py/src/strands/agent/agent.py`, `strands-py/src/strands/retry/model_retry_strategy.py`, `strands-py/src/strands/hooks/events.py`, `strands-py/src/strands/types/agent.py`, `strands-py/src/strands/tools/structured_output/_structured_output_context.py` (same repository and branch), <https://github.com/strands-agents/harness-sdk/releases>
- `google-genai`: <https://googleapis.github.io/python-genai/>, <https://pypi.org/project/google-genai/>, <https://raw.githubusercontent.com/googleapis/python-genai/main/google/genai/_api_client.py>, <https://raw.githubusercontent.com/googleapis/python-genai/main/google/genai/types.py>, <https://raw.githubusercontent.com/googleapis/python-genai/main/google/genai/errors.py>, <https://raw.githubusercontent.com/googleapis/python-genai/main/pyproject.toml>, <https://raw.githubusercontent.com/googleapis/python-genai/main/CHANGELOG.md>
- Gemini API: <https://aistudio.google.com/docs/models>, <https://aistudio.google.com/docs/models/gemini-3.5-flash-lite>, <https://aistudio.google.com/docs/models/gemini-3.6-flash>, <https://aistudio.google.com/docs/structured-output>, <https://aistudio.google.com/docs/image-understanding>, <https://aistudio.google.com/docs/tokens>, <https://aistudio.google.com/docs/thinking>, <https://aistudio.google.com/docs/troubleshooting>, <https://aistudio.google.com/docs/api-errors>, <https://aistudio.google.com/api-reference/generate-content>, <https://aistudio.google.com/llms.txt>, <https://aistudio.google.com/docs/pricing>, <https://aistudio.google.com/docs/rate-limits>, <https://aistudio.google.com/docs/billing>, <https://aistudio.google.com/docs/api-key>
- Gemini terms and data: <https://aistudio.google.com/docs/terms>, <https://aistudio.google.com/docs/usage-policies>, <https://aistudio.google.com/docs/logs-policy>, <https://aistudio.google.com/docs/available-regions>, <https://aistudio.google.com/docs/files>, <https://aistudio.google.com/docs/zero-data-retention>
- AWS: <https://aws.amazon.com/systems-manager/pricing/>, <https://docs.aws.amazon.com/systems-manager/latest/userguide/sysman-paramstore-access.html>, <https://aws.amazon.com/secrets-manager/pricing/>, <https://docs.aws.amazon.com/lambda/latest/dg/configuration-envvars-encryption.html>, <https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/dynamic-references-ssm-secure-strings.html>, <https://docs.aws.amazon.com/lambda/latest/dg/configuration-vpc-internet.html>

Pages that failed or weren't usable: the Gemini languages page (404); the Parameter Store SecureString page (no content returned); the old `strands-agents/sdk-python` source paths (404).

## 10. Confirmation of scope

- **Files created:** `DESIGN(3.2.11).md` and this file. No other file in the project was created or modified. `DESIGN(3.2.10).md`, `DESIGN(3.2.5).md`, every earlier design and changelog, `CLAUDE.md`, the PRD and the `.claude` agents and skills are unchanged.
- **No implementation work:** no application, infrastructure, deployment or test code was written; no package was installed; no project script was run.
- **No cloud or account action:** no AWS resource was created, changed or deleted; no IAM policy was changed; nothing was deployed; no Google API key, project or billing account was created; Gemini and Bedrock were not invoked; no live API test was run.
- Research consisted of reading public documentation and source files. Nothing was committed to Git.
- The revision is **proposed, not approved**.
