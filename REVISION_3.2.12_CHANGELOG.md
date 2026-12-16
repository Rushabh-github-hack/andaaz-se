# Revision 3.2.12 changelog (PROPOSED, NOT APPROVED)

**File:** `DESIGN(3.2.12).md`, built from `DESIGN(3.2.11).md`. **Date:** 2026-12-15.
**Status:** proposed. `DESIGN(3.2.5).md` stays authoritative until the user approves a later revision. Nothing in this revision has been implemented, installed, created, deployed, invoked or tested.

This revision answers the review of 3.2.11. It also takes account of `REVISION_3.2.11_CHANGELOG.md`: its unresolved items (the Strands and `google-genai` (verify) items, rate limits, Hindi quality, package size, O16–O22) are carried forward, and those the review touched are restated in §8.1's integration claims register.

## 1. Summary of changes from 3.2.11

- **Job-level synthetic provenance (new §8.2).** A Gemini call now needs evidence about the specific job, not only deployment settings:
  - The operator registers the SHA-256 of each synthetic file by hand, in a Parameter Store String that no Lambda can write.
  - `build_recipe` hashes the job's frozen source with `IfMatch`, claims the matching entry once for that job, and writes a decision on the job item. A deny can't be undone.
  - Both agent entry points check that decision again, independently, before every run.
- **Deployment settings demoted.** `MODEL_CALLS_ENABLED` is a kill switch and `PURGE_DEADLINE` = `none` is a deployment precondition. Both are still required. Neither is evidence about a job.
- **Integration claims register (IV1–IV18).** Every Strands, `google-genai`, httpx and asyncio claim, with a test, an expected result and a status.
- **Request budget.** Logical model calls and HTTP requests are now told apart. The request ceilings are provisional until measured. A per-job reservation counter is proposed.
- **Timeouts.** The design now states what the 120 s client timeout bounds (each phase, not the whole request). A hard overall deadline per agent run is added in code (300 s, estimate). Partial or cancelled output is never used.
- **Output validation.** Code re-validates model output strictly after Strands' parsing. The model never writes state.
- **Retention.** Documented, rehearsed and verified deletion are kept apart for each location. A practical purge rehearsal is defined.
- **Plan.** The provenance work is scheduled. Model calls can be deferred as a whole, and they stay off unless PV1–PV21 pass.

## 2. Critical issue fixed, and why

**The issue.** In 3.2.11, a model call was allowed when `MODEL_CALLS_ENABLED=true` and `PURGE_DEADLINE` = `none`. Both are deployment settings, and a setting says nothing about the video a job was built from. A wrong value, or an external upload arriving on a deployment set up for synthetic material, would send that video's transcript and frames to Google. Google keeps paid-tier content for up to 55 days and offers no deletion (§12.10). That breaks the approved U2 rule.

**The fix (§8.2).**

1. **What counts as synthetic.** The existing definition: a file the developer made for this project, not derived from any recording, with no real person (the developer included) and nothing private in it.
2. **Who classifies.** Only the developer, acting as the operator, by hand, before the upload. Never the client, metadata, tags, a Lambda, a model or automated video analysis.
3. **How the classification is stored.** As an entry in an operator-written registry: one standard String parameter in Parameter Store holding `id`, `sha256` and `expires_at`. The format is strict, entries are short-lived (at most 7 days ahead, estimate) and versions are kept. No Lambda has an SSM write permission.
4. **Binding to the object and the job.** `build_recipe` hashes `sources/{jobId}/video` with `IfMatch=source_etag`. It claims the entry with a conditional put of `prov#{entry_id}` that names this job and this `source_etag`. It records `provenance` on the job item once, conditional on the `source_etag` and the lease.
5. **No reuse.** One entry allows one job. Running the same file again needs a new entry.
6. **Verification before processing.** `require_eligibility` runs at the start of both `run_text_agent` and `run_vision_agent`, before the reservation, the key read, the client and the agent. It re-reads:
   - the job item;
   - the claim;
   - the registry;
   - the object's ETag (`HeadObject`);
   - for vision, the `source_etag` in `frames.json`.
7. **Every execution path is covered.** S3 events, the self hand-off, `recover_jobs` (the EventBridge Scheduler path), manual retries and duplicate events all reach Gemini only through those two entry points.
   - A duplicate event exits at the lease.
   - A retry keeps `provenance`.
   - `local_run.py` and other offline tools never call Gemini.
8. **Denial is hard and safe.** A missing, invalid, expired, mismatched, reused, revoked or unverifiable classification gives zero requests and a fixed reason code. Segmenting uses the deterministic fallback and vision steps are `unavailable`. The job ends `DONE`, speech-only. A denial never switches to another provider.
9. **Logging.** Only `eligibility:<decision>:<code>`, the agent kind and step, and the registry version are logged. Never the hash, the entry ID, the registry's value, transcript text, frame contents or the key.

**What it doesn't establish.** The operator's statement is the trust anchor. Registering a non-synthetic file by mistake can't be detected. The check doesn't protect against a compromised operator console identity, or a compromised `build_recipe` role, which already holds the key and has internet access. Both limits are stated in §8.2 and §12.12. **If the check isn't built and its tests don't pass, model calls stay off** (§8.2 status, §14.3 step 6, §15).

**Why this mechanism.** It needs no new AWS service: it uses Parameter Store, already proposed in 3.2.11, and the existing table and bucket. It rests on facts read in the documentation:
- S3 `GetObject` with `If-Match` returns `412 Precondition Failed` on a mismatch.
- A standard parameter holds at most 4 KB, and up to 100 versions are kept.

Alternatives rejected in §8.2 and D20:
- client flags, metadata or tags;
- deployment settings alone;
- a second demo code;
- automated detection;
- a signed manifest;
- a DynamoDB registry, which `build_recipe` could write;
- a manual-approval state.

## 3. Sections changed

| Section | Change |
|---|---|
| Header | 3.2.12, PROPOSED, NOT APPROVED |
| §0.15 | The 3.2.11 gate row marked superseded |
| §0.16 (new) | Change summary, lineage, the critical finding, the approval-reserved changes |
| §2 | Diagram: Gemini edge "only after the job's provenance check"; a registry node; key read "after an allowed check" |
| §2.1 | Gemini row; Parameter Store row (second parameter) |
| §2.2 | `build_recipe`: Python 3.11 or later |
| §2.4 | `provenance` and `model_calls_reserved` attributes; the `prov#{entry_id}` claim item |
| §4.1 | The fallback rule now covers eligibility denials |
| §4.5 | A retry never clears `provenance` or `model_calls_reserved` |
| §4.6 | Row 10 extended; new row 17 (a check dependency fails) |
| §6.2 | Part 2 only for an eligible job |
| §7.1, §7.2 | `frames.json` records `source_etag`; a vision check before each agent |
| §8 | The model-call rules; offline tools never call Gemini |
| §8.1 | Eligibility row (replaces the gate row); API key row; hard run deadline row (replaces "Watchdog: none"); provisional request ceilings; new "Logical calls and HTTP requests"; new "What the client timeout bounds, and the hard overall deadline"; outcome rows for `provenance_*`, `model_deadline` and reservation exhaustion; new "Validating model output before it enters application state"; data bullet; blocking-dependency item 8; new "Integration claims register" (IV1–IV18); test classification; SA1, GEM1, GEM4 wording; GEM16–GEM20; live-test header and GEM-L4 |
| §8.2 (new) | Job-level model-call eligibility: definition, registry, establishing and verifying the decision, reason codes, limits, alternatives, PV1–PV21 |
| §12.5 | `ssm:GetParameter` on the registry ARN; new "The synthetic registry" block (no Lambda SSM writes; claim items; `dynamodb:LeadingKeys` noted as later hardening); key-read timing |
| §12.6 | Eligibility, deadline and reservation logging |
| §12.10 | Google row and U2 result reworded to the job-level check; synthetic record; purge rows 3 and 7; new "Documented, rehearsed and verified" with a practical rehearsal |
| §12.11 | `none` as a deployment label and precondition, never evidence |
| §12.12 | Data-flow rows for the registry and decision; threat rows; new trust boundaries |
| §13 | `eligibility.py`; `agents.py` comment |
| §14.1–§14.4 | `SyntheticRegistryParameterName`; `SYNTHETIC_REGISTRY_PARAM`; Python 3.11+; deploy step 6; stop-traffic note; smoke tests (PV, GEM16–GEM20, eligibility checks with deployed roles) |
| §15 | Work item 9 (2.5–3.5 h); total about 17.5–23 h; model calls deferrable as a whole, with a defer order; cut and never-cut notes |
| §16 | D18 wording; new D20 |
| §17.1–§17.4 | Six new risks; A17–A19; §17.3 rows for Lambda runtimes, S3 `IfMatch`, POST policy fields, the IV register, Parameter Store limits, DynamoDB claim atomicity; §17.4 rows for PV/GEM tests, IV items and the rehearsal |
| §18 | O4, O13, O14 extended; O18 revised; new O23–O26 |
| §19 | Demo narration |
| §33 (new) | Revision summary |

## 4. Security implications

- **Fixed:** wrong deployment settings, client claims (fields, headers, metadata, tags), a missing or reused classification, a replaced source object, retries, recovery runs, scheduled executions, duplicate events and direct agent calls can no longer send an external video's content to Gemini. Each case is a test with an expected count of zero requests.
- **New trust anchor:** the operator's AWS console identity, which writes the registry. Its compromise, or an operator mistake, defeats the check (A17).
- **Unchanged exposure:** a compromised `build_recipe` role already holds the key and has internet access (§12.12).
- **IAM:** `build_recipe` gains `ssm:GetParameter` on one more ARN (a String, so no KMS). No Lambda gains any SSM write permission. Claim items use the existing table permission; a wrong claim can only block jobs, never allow them. Restricting table writes with `dynamodb:LeadingKeys` is noted as later hardening and isn't proposed.
- **Logging:** decisions logged as fixed codes only; no hash, entry ID or registry value.
- **Availability:** any failure in the check denies (fail closed). An invalid registry turns model calls off for every job, which is safe.
- **Privacy:** a deny record stores no hash of an external video. The purge deletes `prov#…` items with the job (there should be none for an external video).

## 5. Tests added or revised (all specified; none written or run)

- **PV1–PV16 (negative), each expecting 0 Gemini requests.** Each row gives the initial state, trigger, expected decision, expected job state or error, and request count:
  - an external upload;
  - a client claiming synthetic (body, form field, header);
  - no record;
  - a different object;
  - a different job;
  - invalid or expired entries;
  - a replaced object;
  - retry and recovery bypass;
  - an EventBridge-triggered run;
  - direct text-agent and vision-agent calls;
  - unavailable dependencies;
  - the kill switch;
  - the precondition;
  - a concurrent claim;
  - a revoked entry.

  The stub transport counts requests to every host, so a silent switch to another provider would show.
- **PV17–PV18:** no classification data in logs; a static check that only the eligibility module creates grants and that offline tools don't import the provider.
- **PV19–PV21 (positive):** a valid synthetic job with visuals off; with visuals on (one verification per vision run); a retry reusing its claim.
- **GEM16–GEM20:** no hidden SDK requests; no hidden structured-output requests; the hard deadline and partial output; the reservation counter; strict output validation.
- **Revised:** SA1, GEM1 (an eligible job), GEM4 (deployment settings only), GEM-L4 (the 300 s deadline and the call-versus-request comparison), the §14.4 smoke tests.
- **Unchanged:** every other SA, GEM, PD, PL, MR, G, Q/N/A, ST, E2E, F, R and X test.

## 6. Claims verified versus unverified

**Read for this revision (2026-12-15; documentation or source read word for word, nothing run):**

| Claim | Source | Status |
|---|---|---|
| A standard parameter holds at most 4 KB; it can be upgraded to advanced but not downgraded | <https://docs.aws.amazon.com/systems-manager/latest/userguide/parameter-store-advanced-parameters.html> | Verified (documentation) |
| Each edit creates a version; up to 100 are kept | <https://docs.aws.amazon.com/systems-manager/latest/userguide/sysman-paramstore-versions.html> | Verified (documentation) |
| `GetObject` with `If-Match` returns `412 Precondition Failed` on a mismatch | <https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html> | Verified (documentation; the page was cut off after the header text, so the rest wasn't checked) |
| `PutItem` with `attribute_not_exists` fails when the item exists | <https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html> | Verified for one write. **Concurrent writers not discussed on that page: (verify), PV15, A18** |
| `dynamodb:LeadingKeys` supports `StringLike` prefix matching with `ForAllValues` | <https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/specifying-conditions.html> | Verified (documentation); not used now |
| httpx names connect, read, write and pool timeouts; the read timeout bounds the wait for one chunk; no total timeout is documented | <https://www.python-httpx.org/advanced/timeouts/> | Researched: that one number sets all four is inferred from the page's example |
| `asyncio.timeout` cancels the task and raises `TimeoutError`; added in Python 3.11 | <https://docs.python.org/3/library/asyncio-task.html> | Verified (documentation) |
| The Strands Gemini provider streams through the async client (`client.aio`, `generate_content_stream`); its `structured_output` method calls `generate_content` | <https://raw.githubusercontent.com/strands-agents/harness-sdk/main/strands-py/src/strands/models/gemini.py> | Verified (source) |
| Strands `cancel()`: the documented outside cancel is `cancel_signal`; a cancelled run returns `stop_reason="cancelled"` | <https://raw.githubusercontent.com/strands-agents/harness-sdk/main/strands-py/src/strands/agent/agent.py> | Docstring verified (source). **The `invoke_async` signature was seen only in a summary: (verify), IV10** |

**Still unverified:**
- IV4, IV5, IV8, IV10–IV12 (`MAX_TOKENS` and the success reason), IV14, IV16, IV18. IV13 is assumed.
- Whether cancelling closes the HTTP stream.
- Whether the presigned POST policy rejects extra form fields (PV2).
- Lambda's Python runtimes.
- Registry read throughput.
- Hashing time for 500 MB.
- Everything 3.2.11 listed as unverified (§17.3).
- **No test of any kind has been run.**

## 7. Remaining risks and unresolved decisions

**Risks (§17.1):**
- The provenance check may not be built or tested in time; model calls then stay off.
- The operator could register a non-synthetic file.
- Hashing time.
- Requests below the hook.
- A blocked event loop delaying the deadline.
- The plan grows to about 17.5–23 h added since 3.2.9.
- The 3.2.11 risks remain: external jobs get no AI output, Hindi quality is unknown, a key leak, SDK drift, output that isn't repeatable, and the PRD's departure from Bedrock.

**Decisions:**
- **New:**
  - O23: the eligibility mechanism.
  - O24: entry rules (one job per entry; at most 7 days ahead).
  - O25: the reservation counter.
  - O26: the 300 s run deadline and Python 3.11 or later.
- **Revised:** O18 (the deployment settings as a kill switch and a precondition only).
- **Extended:** O4, O13, O14.
- **Carried forward:** O3–O11, O16, O17, O19–O22, and the earlier §18 items.

**Blockers for live model calls:** approval; the Gemini setup (§8.1 items 1–7); item 8 (PV1–PV21 and GEM16–GEM20 passing, the registry created by hand).

## 8. Left unchanged on purpose

- The architecture: Amplify, S3, Transcribe, FFmpeg, five Lambdas, DynamoDB, EventBridge Scheduler, CloudWatch and SNS, Strands with the Gemini provider, Parameter Store for the key.
- The two bounded agents, their inputs, outputs and schemas; no tools.
- Every deterministic responsibility; the evidence, grounding, quantity and title rules.
- The call ceilings (8 and 70); one manual retry per job (B10); the 390 s reserve (now explained as the 300 s deadline plus 90 s).
- The cutoff rules and PD tests; the retention commitments (U1–U3), the seven-day deletion, the exemptions and the synthetic-only public video.
- No raw video is ever sent to Gemini.
- The key handling (SecureString, never in source, logs, environment or the frontend; the KMS question still (verify)).
- `CLAUDE.md`, `.claude` agents and skills, the PRD, every earlier design file and changelog: not modified.

## 9. Approval status

**PROPOSED, NOT APPROVED.** This revision has not been approved by the user, and this changelog doesn't approve it. `DESIGN(3.2.5).md` remains the authoritative design. 3.2.6–3.2.11 remain proposals, and this file doesn't approve them either. Nothing is implemented, deployed or tested in AWS or anywhere else.
