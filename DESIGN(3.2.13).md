# Andaaz Se: System Design for a Four-Day Solo Build

**Companion to:** `PRD for AWS.txt` · **Event:** AWS Winter Hacks, Thu 17 – Sun 20 Dec 2026 · **Builder:** 1 person · **Design revision:** 3.2.13 **PROPOSED, NOT APPROVED** (an AWS retention gate before Transcribe, a tighter source-integrity argument, and exact wording for what the synthetic registry proves). Built on the proposed 3.2.12, which hasn't been approved. `DESIGN(3.2.5).md` stays authoritative until the user approves this file

---

## 0. About this revision

### 0.1 How to read the markers

| Marker | Meaning |
|---|---|
| **(verify)** | AWS or tool behavior this design relies on that **must be checked against current official documentation** or tested before relying on it. Collected in §17. |
| **(estimate)** | A planning number such as a threshold, limit, timing or cost. It's a starting value, not a measured fact. Tune it. |
| **(decision)** | A choice that needs your approval. Collected in §18. |

Anything unmarked is either a design rule this project sets for itself or well-established behavior.

### 0.2 What changed from revision 2

| Area | Revision 2 | Revision 3 | Why |
|---|---|---|---|
| Stuck-job recovery | Lambda async retries plus a `job_api` watchdog that only ran while someone was polling | A **scheduled recovery function** (`recover_jobs`, every minute) plus leases that **can't expire while their holder is still running**. Async retries for `build_recipe` are turned off. | A retry could see a crashed invocation's lease, exit "successfully" and get used up, and then nothing would ever restart the job (§4.6). |
| Source video | Processing read `uploads/{jobId}/video`, which a reused presigned POST could overwrite | The accepted upload is **frozen**: copied, pinned to its ETag, to `sources/{jobId}/video`, which nobody else can write. Every stage reads only that copy. | One consistent source video, guaranteed (§5). |
| Duration check | After transcription ("the 500 MB limit keeps cost small") | **Before** transcription, with `ffprobe` | That earlier reasoning was wrong. File size doesn't limit duration, and Transcribe charges by duration. |
| Abuse protection | Demo code, CORS, reserved concurrency | Adds rate limits and **daily caps** stored in DynamoDB, lockout after repeated wrong codes, strict request checks, limits on cost per job, a kill switch, and logging that keeps secrets out | CORS and reserved concurrency are not rate limiting (§12). |
| Action timestamps | `action_start` = the first frame where the action is seen, ± precision | **Boundary intervals**, each set by the two nearest frames that disagree (absent then present), using the frames' real times. Unknown boundaries stay `null`. | The real boundary lies somewhere *between* two observations (§7.3). |
| Quantities | A "teaspoon-sized spoon" counted as a valid reference | Only **calibrated references** (marked measuring tools) count. Counts are scoped to the frame they were seen in. A recipe quantity only comes from a visual if strict conditions hold. | Seeing a spoon doesn't prove it's a teaspoon. Seeing 3 chillies doesn't prove the recipe uses 3 (§7.4). |
| Priorities | Visual analysis was part of the MVP | The MVP is a **speech-only recipe with source evidence**. Visual analysis is an enhancement, and it can **never fail a job**: it degrades instead. | Lowers the risk for one person in four days (§15). |
| Strands | Optional agent, still in the plan | **Not part of the MVP.** The core uses direct Bedrock Converse calls. Strands is used only if the event requires it. | It isn't needed for any core function (§7.6). *Reversed in 3.2.10: Strands is now the bounded model-calling layer (§7.6, §8.1).* |
| Lambda count | 4 | **5** (adds `recover_jobs`) plus one EventBridge Scheduler schedule | Recovery has to run whether or not anyone has the app open. |

Kept from revision 2: utterances and their five classes, the model refers only to IDs, code owns all timestamps and quotes, the frame plan, honest handling of missing frames, one stage per invocation, S3 trigger rules, the demo code plus job token approach, presigned GET refresh, TTL and lifecycle cleanup, SAM, and the Day-1 Hinglish test (now more rigorous).

### 0.3 What changed from revision 3 (revision 3.1: five targeted corrections)

The architecture is unchanged: the same five Lambdas, one bucket, one table and one schedule. The only new pieces are three CloudWatch alarms and one SNS email topic (§4.7). The full summary is in §20.

| # | Issue | Fix | Main sections |
|---|---|---|---|
| 1 | A partly seen count could become the recipe quantity | Separate **`observed_counts`** (evidence from particular frames) from **`recipe_quantity`**. A count can become the recipe quantity only if **all six promotion conditions** hold. That promotion is **off for the MVP**. | §7.2, §7.4, §9.3, §11 |
| 2 | Freezing the upload wasn't fully safe under concurrent or repeated runs | A **freeze lease** in DynamoDB. The frozen copy carries **metadata recording the accepted upload**, which is checked before it's reused. *(3.2: metadata is now only a label; reuse requires a full-object checksum match, see §0.4.)* An existing copy is **never overwritten**. Every crash point is defined. | §2.4, §3.1, §4.5, §5.2, §5.5 |
| 3 | Recovery depended on the schedule silently continuing to run | A **heartbeat record** written on every run, **3 CloudWatch alarms** sending email through SNS, deploy-time checks, a "recovery delayed" notice in the UI *(3.2: now three states, `healthy`/`delayed`/`unknown`, see §0.4)*, per-job error isolation, and stated reliability limits | §4.4, §4.7, §10, §11, §14 |
| 4 | AI-simplified instructions could add facts that were never said | Instructions become **sentences that each cite utterances**. **Deterministic checks** cover numbers, durations, heat, completion conditions, equipment, ingredients and order, and a failing sentence is **replaced by the cook's own words**. Per-step "not stated" details are shown. | §6.2, §6.3, §8, §9.4, §11 |
| 5 | Hinglish quantity parsing was barely specified | A **deterministic spoken-quantity parser** with an expression type (exact, approximate, range, vague, ambiguous) and **51 specified test rows** (each with spelling and script variants), including false positives (N1–N10) and ambiguous cases (A1–A6) | §6.4, §7.4, §15 |

### 0.4 What changed from revision 3.1 (revision 3.2: four targeted corrections)

The architecture, services and scope are unchanged. Nothing was added except checks, fields and tests. The full summary is in §21 and in `REVISION_3.2_CHANGELOG.md`.

| # | Issue in 3.1 | Fix in 3.2 | Main sections |
|---|---|---|---|
| 1 | An existing frozen copy was trusted if its metadata and size matched, which doesn't prove its bytes match | The accepted upload's **S3 full-object checksum** is recorded when the upload is accepted. A frozen copy is reused only if **its own S3 checksum equals the recorded one**. Metadata is now just a label. A copy that doesn't match, or that can't be checked, is never reused or overwritten. The fallback when S3 doesn't provide a checksum is one streaming SHA-256 read. | §2.4, §3.1, §5.2, §5.3, §5.5, §17 |
| 2 | If the heartbeat couldn't be read, recovery was reported as fine | **`recovery.status`** (named consistently in 3.2.1, §0.5) now has three values: `healthy`, `delayed` or `unknown`. `unknown` is never treated as `healthy`. | §2.4, §4.7, §10, §11, §14 |
| 3 | Citing an utterance didn't prove that every action in a rewritten sentence was said | **Action matching:** every action and manner word in an AI sentence must match one detected in the cited utterances. AI sentences may only use a **closed vocabulary**. Negations, conditions and optional steps make the sentence fall back to the cook's words. Translations go through the same checks. The optional verifier can only make the result stricter. | §1, §6.2, §6.3, §8, §9.4, §11, §17 |
| 4 | The parser said servings went into a `servings` field that the schema didn't have | **Working out servings for the whole recipe is deferred until after the MVP.** The parser classes a serving count as `none`, with no field produced. The utterance stays in the transcript. The "servings never mentioned" gap is removed, because the system doesn't check for it. | §6.4, §6.5, §9.1, §20 |

### 0.5 What changed from revision 3.2 (revision 3.2.1: two narrow corrections)

Nothing else changed: the architecture, services, scope and requirements are the same, and every 3.2 safeguard and test is kept. The details, with reasons, are in `REVISION_3.2.1_CHANGELOG.md`.

| # | Issue in 3.2 | Fix in 3.2.1 | Sections |
|---|---|---|---|
| 1 | The action lexicon's example mapped both *sauté* and *roast* to the cook's *bhun*. That merges different techniques, and lets a translation be more specific than the cook was. | A **conservative action lexicon** (§6.3.1). Each cook-side verb has **one** action ID. Ambiguous verbs (*bhun, sek, tadka, dum, chadha*) have **no English rendering**: the AI sentence keeps the cook's word, or falls back. English technique words (*sauté, roast, bake, toast, fry, shallow-fry, deep-fry, simmer*) are separate IDs that must match exactly. There's no generalizing or specializing, and the same applies to translations. Uncertain mappings are listed. Technique regression tests G28–G51 and lexicon checks L1–L5 were added. | §6.3 (G-A, examples, new §6.3.1, tests, acceptance), §9.2 example, §9.4 field rules, §11, §17.1 |
| 2 | The recovery status had several names in active text: `recovery_status`, `recovery.status`, and the historical `recovery_delayed` | **One public representation: `recovery.status`** (with `recovery.reason` and `recovery.last_completed_at`) in the API, frontend and tests. `recovery_status` is kept only as the **documented flat log key** for that same value. `recovery_delayed` appears only in clearly marked history. Tests R10–R12 were added. | §0.4, §3.3, §4.6, §4.7, §10, §11, §12.6, §14.4 |

### 0.6 What changed from revision 3.2.1 (revision 3.2.2: one transliteration correction)

| Issue in 3.2.1 | Fix in 3.2.2 | Sections |
|---|---|---|
| §6.3.1 rule 2 only accepted a kept technique word if it was written in Latin script in the cited utterance. So a faithful *bhunte rahiye* for the Devanagari "भूनते रहिए" was rejected. | A **fixed Devanagari-to-Latin table** for the forms of the five `retain` verbs only (§6.3.1). A kept word is accepted if it is (a) the exact token from the cited utterance, in its own script, or (b) **the table's Latin rendering of that exact Devanagari token**. Nothing else is accepted: no model-made transliteration, no other inflection, no spelling variant. Without a table entry the sentence falls back to the cook's words. `retained_terms` now records the source token. Tests G52–G58 and checks L6–L7 were added. | §6.3 G-D, §6.3.1, §9.4 field rules |

Nothing else changed. The details are in `REVISION_3.2.2_CHANGELOG.md`.

### 0.7 What changed from revision 3.2.2 (revision 3.2.3: S3 permissions)

| Issue in 3.2.2 | Fix in 3.2.3 | Sections |
|---|---|---|
| Without `s3:ListBucket`, S3 answers a request for a **missing** object with `403`, not `404`. No role had it, so "is this object there yet?" couldn't be answered, and the freeze's "missing → copy" branch (§5.2 C.3) would never run. Two grants were also missing: `start_transcription` writes `work/{id}/probe.json`, and `recover_jobs` checks for the transcript. | `s3:ListBucket` for `start_transcription`, `build_recipe` and `recover_jobs`; put on `work/*/probe.json` for `start_transcription`; get on `transcripts/*` for `recover_jobs`. **Only `404` means "missing"**; `403` or any other error is a handled error. Test F18 and one smoke test added. | §5.2, §5.5, §12.5, §14.4, §17.3 |

Nothing else changed. The details are in `REVISION_3.2.3_CHANGELOG.md`.

### 0.8 What changed from revision 3.2.3 (revision 3.2.4: risk wording)

| Issue in 3.2.3 | Fix in 3.2.4 | Sections |
|---|---|---|
| The `s3:ListBucket` trade-off said job IDs "grant nothing on their own". That's true through the public API, but not for a compromised function role. | The trade-off now says what a compromised role could list and read, and that the grant is kept knowingly. **No permission or behavior changed.** | §12.5 |

Nothing else changed. The details are in `REVISION_3.2.4_CHANGELOG.md`.

### 0.9 What changed from revision 3.2.4 (revision 3.2.5: security wording)

Wording only. **No permission, architecture, behavior or test changed.**

| Topic | What 3.2.5 states | Sections |
|---|---|---|
| `s3:ListBucket` risk | What listing allows, what it doesn't, how each role's object permissions affect it, and that the roles aren't least privilege | §2.1, §12.5 |
| Demo trade-off | Unrestricted listing is temporary and consciously accepted for the demo; a tighter design is a future improvement | §12.5 |
| Demo-data conditions | Mandatory: consenting test videos only, no real or private recordings, deletion after seven days. The deletion isn't verified, and the clock's starting point must be decided before implementation | §12.5, §12.9, §18 |
| Verification | The AWS tests are **outstanding, not verified** | §17.4 |

The details are in `REVISION_3.2.5_CHANGELOG.md`.

### 0.10 What changes from revision 3.2.5 (revision 3.2.6: demo recordings and retention) — PROPOSED, superseded in part by 3.2.7

*History of the 3.2.6 proposal, which was never approved as a whole. Where it differs from §0.11, §0.11 applies (for example, 3.2.7 does not apply the `expires_at` change).*

| Topic | Proposal | Sections |
|---|---|---|
| Demo recordings | Consenting **non-family** participants only | §6.1, §12.5, §15, §17.2 |
| Data classes and `samples/` | Participant data stays outside the repository; only synthetic fixtures are committed | §12.10, §13 |
| Seven-day clock | Starts when the recording is made; a manual purge enforces it | §12.9, §12.10 |
| Backstops | S3 lifecycle and `expires_at` 7 → 5 days; log retention 14 → 3 days | §2.1, §2.3, §5.2, §12.6, §12.9, §14.1 |
| Logs | In scope, not exempt; a short list of named exemptions elsewhere | §12.6, §12.10 |
| Verification | Purge checklist and new open items | §12.10, §17.3, §17.4, §18 |

No IAM permission, route, state, schema field or AWS service changes. The details are in `REVISION_3.2.6_CHANGELOG.md`.

### 0.11 What changes from revision 3.2.6 (revision 3.2.7: retention and deletion) — PROPOSED, superseded in part by 3.2.8

**Proposed, not approved.** Five decisions inside it were approved on 2026-12-12 (§18, P1–P4 and D1). Nothing is implemented or verified.

| Topic | Change | Sections |
|---|---|---|
| Approved decisions | Non-family participants; separate submission video without participants; consent record kept through judging and a dispute period; 5-day and 3-day backstops | §12.10, §18 |
| Seven-day clock | How `T0` is obtained, its limits, and what happens when it's missing or passed | §12.10 |
| Behavior changes | 3.2.6's 5-day `expires_at` and two logging rules are **taken back out of the design** and listed for approval | §5.2, §12.6, §12.9, §12.11 |
| Bedrock | The "nothing is stored" statement is corrected; four layers of retention are separated | §2.1, §12.10 |
| CloudTrail | Content, undeletable metadata and linkable data are separated | §12.10 |
| Purge | Fuller runbook, delete categories, success evidence, rehearsal | §12.10, §17.4 |
| Participant data in the plan | Submission video, saved samples, new test rows and the demo script no longer use participant material | §6.1, §6.5, §15, §19 |

No IAM permission, route, state, schema field or AWS service changes. The details are in `REVISION_3.2.7_CHANGELOG.md`.

### 0.12 What changes from revision 3.2.7 (revision 3.2.8: approved decisions) — PROPOSED, superseded in part by 3.2.9

**The revision is proposed.** It applies the user's decisions of 2026-12-12 (§18). Nothing is implemented or verified.

| Topic | Change | Sections |
|---|---|---|
| Test inputs | Participant recordings, **authorized external videos** and synthetic material; a policy for obtaining external videos | §6.1, §12.5, §12.10, §15, §17.2 |
| Test phrases (D4) | Independently authored only | §6.5, §12.10 |
| Exemptions (D5), AWS retention (D6) | Closed exemption list; a verification gate before participant data is sent | §12.10, §17.3, §17.4 |
| Consent record (D2) | 31 March 2027 long-stop | §12.10 |
| Backend cutoff (C1) | `PURGE_DEADLINE`; `expires_at` is now 5 days, capped by it; capped upload and media URLs | §4.2, §4.4, §5.2, §10, §11, §12.1, §12.9, §12.11, §14, §15 |
| Safe logging (C2) | No sensitive error contents; no identifiers in metric dimensions | §12.6, §12.11 |

This changes application behavior (C1, C2). No IAM permission, route, state, schema field or AWS service changes. The details are in `REVISION_3.2.8_CHANGELOG.md`.

### 0.13 What changes from revision 3.2.8 (revision 3.2.9: no participant recordings) — PROPOSED; carried forward in 3.2.10

**The revision is proposed.** It applies the user's decisions U1–U10 (§18). Nothing is implemented or verified. **Participant recordings are removed from the project.** Earlier change tables (§0.10–§0.12) and summaries (§27–§29) mention them; that is history and no longer applies.

| Topic | Change | Sections |
|---|---|---|
| Test inputs | Authorized external videos (primary) and synthetic material. No recordings are collected from anyone | §6.1, §12.5, §12.10, §15, §17 |
| Retention clock (U1) | Starts when the file is obtained; one deadline per video; an earlier permission deadline wins | §12.9, §12.10 |
| Retention gate (U2) | The D6 checks apply to external-video content | §12.10 |
| Permission record (U3) | Replaces the consent record | §12.10 |
| Cutoff (U4) | Worker rules and fail-closed parameter approved; set to the earliest cutoff in the system | §4.2, §4.4, §12.11 |
| Results and words (U5, U6) | No source-derived results after the deadline; common cooking words may enter the lexicon | §6.1, §6.5, §12.10 |
| Removed (U7–U9) | Consent text and forms, recording log, batch date, 24-hour participant upload, participant live demo | §12.10, §18 |
| Event rules (U10) | Official pages read; findings and gaps recorded | §15, §17.3, §18, §19 |

No IAM permission, route, state, schema field or AWS service changes. The details are in `REVISION_3.2.9_CHANGELOG.md`.

### 0.14 What changes from revision 3.2.9 (revision 3.2.10: bounded Strands integration) — PROPOSED

**The revision is proposed.** It applies the user's direction of 2026-12-13 (decisions B1–B8, §18; review corrections the same day, including B9 and B10): Strands Agents becomes the model-calling layer inside the two `build_recipe` stages that already call Bedrock, and nowhere else. It also resolves two findings of `STRANDS_INTEGRATION_RESEARCH.md`: unchecked step titles (R6) and gaps in the English vocabulary (R7). Nothing is implemented, installed, invoked or verified. **No model is known to be callable in the project's AWS account** (§8.1, §17.1).

**Revision lineage.**
- The text is based on `DESIGN(3.2.9).md`, after a full comparison with `DESIGN(3.2.5).md` and a reading of the 3.2.6–3.2.9 changelogs.
- Every requirement 3.2.9 changed from 3.2.5 traces to a decision the user approved on 2026-12-12 (P4, D1–D6, C1, C2, U1–U6 and U9; O1 answered, O2 decided; §18), or follows directly from one. Those changes are carried forward unchanged.
- Items 3.2.9 itself marks *(proposed)* or open stay that way: the earliest-cutoff rule (O3), the `none` value (O4), O5–O9, the 24-hour upload guideline, "another copy doesn't restart a clock", the permission record's location and access, and the acquisition record's form.
- One 3.2.9 change isn't a decision: the §2.1 wording that Bedrock-side retention depends on settings and the model. It corrects an unverified 3.2.5 claim ("Nothing is stored") and supports D6, so it's kept and flagged here.
- **This file doesn't approve 3.2.9.** Approving 3.2.10 would approve its own changes and the carried-forward text together. Until then, both are proposals.

| Topic | Change | Sections |
|---|---|---|
| Model-calling layer (B1–B5) | `SEGMENTING`: one bounded text agent per stage run. `ANALYZING_VISUALS`: one bounded vision agent per step. No custom tools; structured output with the existing schemas. Everything else stays deterministic code | §1, §2, §3.2, §6.2, §7.2, §7.6, §8, §8.1, §13, §16 |
| Configuration and safety (B6) | Explicit model IDs and Region with no defaults; no console printing, telemetry, sessions or shared history; at most 2 model calls per run; no retry inside a call (final correction); every stop reason handled; a time reserve; the cutoff checked before, inside and after each model call | §4.2, §8.1, §12.6, §12.11, §14 |
| `look_closer` (B4) | **Deferred.** Not in the MVP, the plan, the permissions or the tests | §7.6 |
| Step titles (B7, R6) | The model no longer writes titles. Code builds each step title from a sentence that passed grounding; the recipe title is the cook's exact phrase or a neutral one | §6.2, §6.6, §8, §9 |
| English vocabulary (B8, R7) | English vague amounts, completion cues and preparation descriptors, each accepted only against the cook's words. Vague amounts now need the same phrase or its fixed rendering | §6.3, §6.3.1, §6.4, §6.5 |
| Tests | SA1–SA17, ST1–ST15, E2E1, G59–G73, Q36–Q43, N11–N14, A7, L8–L10, PD10–PD15, PL3, MR1–MR6 | §4.5, §6.3–§6.6, §8.1, §12.11 |
| Plan, risks, decisions | Strands work scheduled with estimates; model access recorded as blocking; open items O10–O14 (O15 decided as B10) | §15, §17, §18, §19 |
| Review corrections (2026-12-13) | Visual bisection deferred (B9). One authoritative model-call budget that counts possibly billable SDK attempts (one per call after the final pass). Explicit time rules before, during and after a call, with no watchdog thread and a cutoff margin. Stricter title rules and more title tests. An end-to-end English test | §4.2, §4.6, §6.6, §7.3, §7.4, §7.6, §8, §8.1, §9.4, §12.3, §12.11, §13, §14.4, §15, §17, §18 |
| Final correction pass (2026-12-13) | One manual retry per job (B10). SDK retries off for model requests, so one request per call (the earlier text also miscounted `max_attempts`). The cutoff margin no longer claims that SDK retries can't cross the cutoff: a request in flight at the cutoff is accepted, and its response discarded. Budget per job, the retry included: 8 requests (visuals off) or 70 (visuals on) | §2.4, §4.5–§4.7, §8.1, §10, §11, §12.3, §12.11, §14.4, §15, §17, §18 |

No new AWS service, Lambda, trigger, route, state or IAM permission. Changes the project rules reserve for the user's approval (O13): one environment variable (`BEDROCK_REGION`), one optional schema field (`title_utterance`), no SDK retries for model calls (was 5), a `manual_retries` attribute with one retry per job (B10), a larger continuation reserve (120 s → 390 s), a 390 s cutoff margin before model calls, and a stricter vague-amount rule in G-H. The details are in `REVISION_3.2.10_CHANGELOG.md`.

### 0.15 What changes from revision 3.2.10 (revision 3.2.11: the Google Gemini API replaces Amazon Bedrock) — PROPOSED

**The revision is proposed.** It applies the user's direction of 2026-12-14 (B11, §18): the Google Gemini API replaces Amazon Bedrock as the model provider. Strands Agents stays the model-calling layer, through its Gemini provider. AWS stays the infrastructure. The two bounded agents, every deterministic responsibility, the schemas, the evidence rules and the model-call budget are unchanged. Sources were read on 2026-12-14 (§8.1, "What's verified and what isn't"). Nothing is implemented, installed, created or invoked: no Google API key, no Google Cloud project, no billing account and no Gemini call.

**Revision lineage.** Based on `DESIGN(3.2.10).md` as left by its final correction pass. Everything 3.2.10 marks proposed or open stays that way unless this section says otherwise. **This file doesn't approve 3.2.10.** Approving 3.2.11 would approve its own changes and the carried-forward text together. Earlier history sections keep their Bedrock wording as history.

**The main finding.** Google's documentation doesn't meet the U2 retention requirement for external-video content. Paid-tier prompts and responses are logged for abuse monitoring (55 days, on the usage-policies page) and may be stored transiently in any country, and the Gemini API has no zero-data-retention option. The free tier may use content to improve Google's products, with human review. So **external-video content never goes to Gemini** (§12.10, §12.12). A job built from an external video gets the speech-only recipe from the deterministic fallback. AI wording, the dish-name title and visual evidence come only from synthetic material.

| Topic | Change | Sections |
|---|---|---|
| Provider (B11) | Amazon Bedrock and Converse removed. The bounded agents use `GeminiModel` from `strands.models.gemini`, with a `google-genai` client that code builds (one HTTP attempt, a request timeout) | §1, §2, §2.1, §2.2, §3.2, §7.6, §8, §8.1, §16 |
| Configuration | `BEDROCK_REGION` removed: the Gemini API has no Region setting, and no AWS Region controls where Google processes data. New: `MODEL_CALLS_ENABLED` (default `false`) and `GEMINI_API_KEY_PARAM` (a parameter name, not the key) | §8.1, §14.1, §14.2 |
| API key (proposed, O16) | One SecureString in AWS Systems Manager Parameter Store, entered by hand, read once per cold start; never in source, Git, plain configuration, logs, prompts or the frontend | §2, §2.1, §12.5, §12.6, §14 |
| IAM | `bedrock:InvokeModel` removed. `build_recipe` gets `ssm:GetParameter` on one parameter ARN | §12.5 |
| Model-call gate (proposed, O18; **superseded in 3.2.12**, §0.16) | A model call needs `MODEL_CALLS_ENABLED=true` **and** `PURGE_DEADLINE` = `none` (3.2.11 called this a synthetic-only deployment; 3.2.12 treats these two settings only as a kill switch and a deployment precondition, never as evidence about a job). Otherwise segmenting uses the deterministic fallback on its first attempt (`model_calls_disabled`) and vision steps are `unavailable` | §4.1, §4.6, §8, §8.1, §12.10, §12.11 |
| Privacy and threat model | Google added as an external processor outside AWS; its retention, location, training use and deletion recorded from Google's pages; the free tier marked unsuitable; the purge and CloudTrail rows updated | §12.10, §12.11, §12.12 |
| Budget and time | Ceilings unchanged: 1 request per call, 8 requests per job with visuals off and 70 with them on. New token ceilings and a cost estimate from Gemini prices. Retry, timeout and billing behavior restated for `google-genai` and Gemini. The 390 s reserve is kept, with its reason restated | §8.1, §12.3 |
| Tests | SA tests classified; SA1, SA2 and SA8 rewritten for Gemini; SA14 replaced; new GEM1–GEM15 (stub) and GEM-L1–GEM-L4 (live, synthetic only) | §8.1, §13, §14.4, §15, §17.4 |
| Plan, risks, decisions | Day-1 checks and estimates updated; Bedrock risks replaced; B11; open items O16–O22; O10, O12, O13 and O14 revised | §15, §16, §17, §18, §19 |

**Changes the project rules reserve for the user's approval (O13, extended):** removing Amazon Bedrock and adding an external, non-AWS model provider; adding AWS Systems Manager Parameter Store (one standard SecureString parameter); the IAM change (`bedrock:InvokeModel` out, `ssm:GetParameter` in); two environment variables and two template parameters; and the gate with its outcome code `model_calls_disabled`. No Lambda, table, trigger, route, state, schema field or retry setting changes. The PRD lists Amazon Bedrock in its technology table; this revision departs from it (O21). The details are in `REVISION_3.2.11_CHANGELOG.md`.

### 0.16 What changes from revision 3.2.11 (revision 3.2.12: job-level synthetic provenance and review corrections) — PROPOSED

**The revision is proposed.** It corrects review findings on 3.2.11. Nothing is implemented, installed, created or invoked: no Google API key, no registry parameter, no AWS resource and no Gemini call. Sources read on 2026-12-15 for this revision are cited where they're used (§8.1 "Integration claims register", §8.2).

**Revision lineage.** Based on `DESIGN(3.2.11).md`. Everything 3.2.11 marks proposed or open stays that way unless this section says otherwise. **This file doesn't approve 3.2.11 or 3.2.10.** Approving 3.2.12 would approve its own changes and the carried-forward text together.

**The critical finding.** 3.2.11 allowed a Gemini call when `MODEL_CALLS_ENABLED=true` and `PURGE_DEADLINE` = `none`. Those are deployment settings. They say nothing about the video a job was built from. A deployment with `none` set by mistake, or one that accepts an external upload anyway, would send that video's transcript and frames to Google, which keeps them (§12.10). 3.2.12 adds a **job-level, fail-closed eligibility check** (§8.2). A model call is allowed only for a job whose frozen source video's SHA-256 matches an entry the operator registered by hand, in a registry no Lambda can write. The match is claimed once for that job, recorded on the job item, and verified again, independently, before every text-agent and vision-agent run. The two deployment settings stay as extra conditions (a kill switch and a deployment precondition), never as evidence. **Until the check is built and its tests pass, model calls stay off** (§15).

| Topic | Change | Sections |
|---|---|---|
| Synthetic provenance (proposed, O23, O24) | An operator-written registry (one String parameter in Parameter Store); the SHA-256 of the frozen source, computed by `build_recipe` with `IfMatch`; a single-use claim item `prov#{entry_id}`; a write-once `provenance` record on the job item, with a deny that can't be undone; the check inside both agent entry points; reason codes; tests PV1–PV21 | §2, §2.1, §2.2, §2.4, §4.1, §4.5, §4.6, §6.2, §7.1, §7.2, §8, §8.1, §8.2, §12.5, §12.6, §12.10–§12.12, §13, §14 |
| Deployment settings (O18 revised) | `MODEL_CALLS_ENABLED` is a kill switch and `PURGE_DEADLINE` = `none` a deployment precondition. Both are needed, and neither is evidence about a job | §8.1, §8.2, §12.11 |
| Integration claims | One register of the Strands, `google-genai`, httpx and asyncio claims (IV1–IV18), each with a test, an expected result and a status | §8.1 |
| Request budget | Logical model calls and HTTP requests told apart; retry layers, streaming, timeouts, failures, recovery runs and duplicate events accounted for; the request ceilings marked provisional until measured; a per-job reservation counter (proposed, O25) | §8.1 |
| Time limits | What the 120 s client timeout bounds (each phase, not the whole request; researched, untested); a hard overall deadline per agent run in code (300 s, estimate; O26); partial and cancelled output never used | §8.1 |
| Output validation | Strict validation in code after Strands' parsing: unknown fields, wrong types, missing fields, and empty or truncated output are all invalid; the retry limit and the fallback restated; the model never writes state | §8.1 |
| Retention | Documented, rehearsed and verified deletion kept apart for each location; a practical purge rehearsal with its evidence | §12.10, §17.4 |
| Plan | The provenance work scheduled; model calls made deferrable as a whole; they stay off unless PV1–PV21 pass | §15 |
| Tests | PV1–PV21 (provenance); GEM16–GEM20 (requests, deadline, reservation, strict schema); GEM4, GEM-L4 and the smoke tests revised | §8.1, §8.2, §14.4, §17.4 |
| Decisions | O18 revised; O23–O26 new; O4, O13 and O14 extended; D20 | §16, §17, §18 |

**Changes the project rules reserve for the user's approval (O13, extended):** a second Parameter Store parameter (a String, not secret) with `ssm:GetParameter` on its ARN for `build_recipe`; a job-item attribute (`provenance`), a new item type (`prov#…`), a manifest field (`source_etag` in `frames.json`) and a counter attribute (`model_calls_reserved`, O25); one environment variable (`SYNTHETIC_REGISTRY_PARAM`) and one template parameter; the hard run deadline and a Python 3.11 or later runtime (O26); the eligibility reason codes. No Lambda, table, trigger, route, state, retry setting or AWS service is added. The details are in `REVISION_3.2.12_CHANGELOG.md`.

### 0.17 What changes from revision 3.2.12 (revision 3.2.13: targeted review corrections) — PROPOSED

**The revision is proposed.** It corrects four points in 3.2.12 and changes nothing else. Nothing is implemented, installed, created, deployed, invoked or tested. Pages read on 2026-12-16 are cited where they're used (§5.7, §12.10).

**Revision lineage.** Based on `DESIGN(3.2.12).md`. Everything 3.2.12 marks proposed or open stays that way unless this section says otherwise. **This file doesn't approve 3.2.12, 3.2.11 or 3.2.10.**

**How to read "synthetic" from here on.** "Registered synthetic" means **registered by the operator as synthetic**. The system checks that a job's bytes match a registered file. It never checks, and can't check, that the file is synthetic. Where an earlier section says that only synthetic material reaches Gemini, read it as "only files the operator registered as synthetic" (§8.2, "What is verified, and what is only stated").

| Topic | Finding in 3.2.12 | Correction | Sections |
|---|---|---|---|
| What the registry proves | Some wording read as if synthetic origin were verified | Four things kept apart: what the system verifies, what the operator states, what nobody can establish here, and what happens if the wrong file is registered. A registration procedure | §8, §8.2, §12.10, §12.12, §19 |
| The AWS retention gate (proposed, O27) | Only a manual rule. The provenance check runs in `SEGMENTING`, **after** Transcribe has had the audio, so it doesn't protect Transcribe | An admission check in `start_transcription`, before the freeze, ffprobe and Transcribe. While the gate is closed, only a registered file gets through, and every other file is treated as external | §3.1, §4.1, §4.4–§4.6, §5.2, §5.6, §6.1, §10, §12.5, §12.10, §12.11, §14 |
| Same source for the check and for Transcribe (proposed, O29) | Rested on "only one role writes `sources/`" | A chain: a create-only copy, a bucket policy, `ETag` and `Last-Modified` recorded at the freeze, checked just before Transcribe starts and again after the transcript arrives, then SHA-256 of the same object. What it can't cover is stated | §2.4, §5.2, §5.7, §7.1, §8.2, §12.5 |
| Revocation (proposed, O30) | Left open for a run already in progress | Stops every **new** agent run. A run that already passed its check may finish (at most 2 calls). An emergency stop is defined separately | §8.2, §14.3 |
| Integration register | — | IV1–IV18 keep their statuses. The 8 and 70 request ceilings stay **provisional** | §8.1 |
| Tests | — | AG1–AG17 (AWS gate), SI1–SI12 (source integrity), PV22 and PV23; PV1, PV2, PV7 and PV16 revised | §5.6, §5.7, §8.2, §14.4, §17.4 |

**Two gates, two jobs.**

| | AWS retention gate (§5.6) | Gemini provenance gate (§8.2) |
|---|---|---|
| Protects | Amazon Transcribe, and every AWS step after the upload | Google Gemini |
| Runs in | `start_transcription`, before the freeze, ffprobe and Transcribe | `build_recipe`, in `SEGMENTING` and before every agent run |
| Lets an unregistered (external) video through? | Only when the gate is open and `PURGE_DEADLINE` is a time | **Never** |
| Doesn't protect | The upload to S3 itself, which happens first (§5.6, "What it can't do") | Transcribe, which has already run |

**Changes the project rules reserve for the user's approval (O13, extended):** `ssm:GetParameter` on the registry ARN for `start_transcription`; one environment variable and template parameter (`AWS_RETENTION_GATE`, `AwsRetentionGate`); two job-item attributes (`admission`, `source_last_modified`); one error code (`SOURCE_NOT_ALLOWED`); `If-None-Match: *` on the freeze copy; one bucket-policy statement on `sources/*`. No Lambda, table, trigger, route, state, retry setting or AWS service is added. The details are in `REVISION_3.2.13_CHANGELOG.md`.

---

## 1. The idea in one paragraph

Someone uploads a cooking video. The upload is **frozen** as one unchangeable copy, and its length is checked. **Amazon Transcribe** turns the speech into text, with a timestamp for every word. Code splits the words into **utterances**, each with an ID and the speech timestamps exactly as Transcribe reported them. A text model from the **Google Gemini API** (outside AWS; 3.2.11), called through a bounded Strands agent with no tools (§8.1), labels each utterance (instruction, tip, context, chatter, unresolved) and groups the instructions into steps, referring only to IDs. It writes simplified instruction sentences, **each citing the utterances it rephrases**. Code checks every sentence and **replaces any that add or change an action, a manner (such as "continuously"), a number, duration, heat level, completion condition, ingredient, piece of equipment or order, or that it can't confirm, with the cook's own words**. A citation alone is never accepted as proof. A deterministic parser reads spoken quantities, including Hinglish forms like *dedh*, *sava* and *paune*, without forcing vague ones into numbers. **Code assembles a speech-only recipe**: the cook's own words, exact speech times, nothing dropped. That's the MVP. **As an enhancement**, FFmpeg takes keyframes and a Gemini vision model labels each frame. It says whether the action is present, absent or unclear, what is visibly happening, and whether any amount can be read from a **calibrated** reference. Code turns those labels into **boundary intervals** and **evidence-labeled claims**: spoken, observed (in a particular frame), estimated, or not estimable. If visual analysis fails or takes too long, the job still finishes with the speech recipe. Nothing the system shows is invented: no instruction, quantity, timestamp or quote.

No model training anywhere. (3.2.11) When model calls are off, as they must be for every external video (§12.10), the recipe is built from the cook's words without any model.

---

## 2. Architecture

```mermaid
flowchart LR
    U["React app<br/>Amplify Hosting"] -- "POST /jobs<br/>(demo code)" --> CJ["λ create_job"]
    CJ -- "rate limits, job row" --> DB[("DynamoDB<br/>AndaazJobs")]
    CJ -- "job_id, job_token,<br/>presigned POST" --> U
    U -- "POST video" --> S3U[("S3 uploads/")]
    S3U -- "ObjectCreated" --> ST["λ start_transcription<br/>validate, admit (AWS gate),<br/>freeze, ffprobe"]
    ST -- "copy, pinned to ETag" --> S3S[("S3 sources/<br/>frozen, no trigger")]
    ST --> TR["Amazon Transcribe"]
    TR -- "reads" --> S3S
    TR -- "transcript .json" --> S3T[("S3 transcripts/")]
    S3T -- "ObjectCreated<br/>suffix .json" --> BR["λ build_recipe<br/>one stage per invocation"]
    BR -- "async: next stage" --> BR
    BR <--> W[("S3 work/<br/>no trigger")]
    BR -- "HTTPS, through bounded<br/>Strands agents, only after<br/>the job's provenance check" --> GEM["Google Gemini API<br/>(external, outside AWS;<br/>operator-registered files only)"]
    BR -- "API key, after an<br/>allowed check" --> SSM[("SSM Parameter Store<br/>SecureString")]
    BR -- "synthetic registry<br/>(read only)" --> REG[("SSM Parameter Store<br/>String: synthetic registry,<br/>written by hand by the operator")]
    ST -- "synthetic registry (read only),<br/>before Transcribe" --> REG
    BR -- "status, lease" --> DB
    SCH["EventBridge Scheduler<br/>every 1 min"] --> RJ["λ recover_jobs"]
    RJ -- "scan active jobs,<br/>write heartbeat" --> DB
    RJ -. "re-invoke stuck stage" .-> BR
    RJ -. "re-invoke" .-> ST
    RJ -. "GetTranscriptionJob" .-> TR
    RJ -- "metrics (EMF logs)" --> CW["CloudWatch alarms (3)"]
    CW -- "alarm" --> SNS["SNS topic<br/>email to developer"]
    U -- "GET /jobs/id<br/>(job token)" --> JA["λ job_api"]
    JA --> DB
    JA -- "recipe + presigned GETs" --> U
```

### 2.1 Services and why each is kept

| Service | Why it's needed | What it's responsible for | Data it stores or processes |
|---|---|---|---|
| **Amazon S3** (one private bucket) | Videos and intermediate files are too big for a database. Two prefixes start the pipeline. | Uploads, frozen source videos, raw transcripts, stage outputs, keyframes, the recipe | `uploads/` (temporary), `sources/` (frozen video), `transcripts/`, `work/{jobId}/` |
| **Amazon Transcribe** | Speech-to-text with word timestamps, without training a model | Batch transcription | Reads `sources/{id}/video`, writes `transcripts/{id}.json` |
| **Google Gemini API** (external; not an AWS service; 3.2.11) | Language and image understanding, without training a model | Utterance labels and step grouping, translations, per-frame visual labels | Utterance text and JPEG frames go out over HTTPS; structured JSON comes back. Called only through the Strands Agents SDK's Gemini provider, a pinned Python library inside `build_recipe` (§8.1). The application stores nothing at Google. **Google keeps request content for its own purposes** (paid tier: logged for abuse monitoring, 55 days; may be cached in any country), so only files the operator registered as synthetic may be sent, and (3.2.12) only for a job that passes the job-level provenance check (§8.2, §12.10, §12.12) |
| **AWS Systems Manager Parameter Store** (one standard SecureString parameter, proposed, O16; and since 3.2.12 one standard String parameter, proposed, O23) | Keeps the Gemini API key out of source, Git and plain configuration. (3.2.12) Holds the operator's synthetic registry where no Lambda can write it | Holds the key, which `build_recipe` reads only after an allowed eligibility check. (3.2.12) Holds the registry, which `build_recipe` reads before every agent run and (3.2.13) `start_transcription` reads before Transcribe | The key; (3.2.12) SHA-256 values, entry IDs and expiry times of synthetic files, and no content |
| **AWS Lambda** (5 functions) | Serverless backend | API, upload freezing, pipeline stages, recovery | Nothing persistent. `/tmp` is scratch space during a stage. |
| **Amazon DynamoDB** (one table, on-demand) | Conditional writes make duplicates, retries and rate limits safe | Job state, leases, attempts, errors, token hash, rate-limit counters, daily quotas | Small items only. **No transcripts, frames or recipes.** |
| **Amazon EventBridge Scheduler** (one schedule) — **new** | The only thing that runs on a timer, so recovery doesn't depend on a user polling | Invoke `recover_jobs` every minute | Nothing |
| **AWS Amplify Hosting** | Hosting for the React build | Serving the static frontend over HTTPS | Static files only |
| IAM, CloudWatch Logs | They come with Lambda | One role per function (not fully least privilege, §12.5); logs kept for 3 days (backstop, §12.10) | Logs with secrets removed (§12.6) |
| **CloudWatch alarms** (3) and **Amazon SNS** (one topic, one email subscription), **new in 3.1** | A schedule existing doesn't prove recovery is running. Something has to notice when it stops (§4.7). | Alarm when recovery isn't completing runs, is erroring, or jobs are stuck past their deadline. Email the developer. | Metrics published by `recover_jobs` through Embedded Metric Format log lines. Alarm notifications only. |

**Not added, and why:** SQS, Step Functions and DynamoDB Streams for recovery (§16). WAF, CloudFront and API Gateway for rate limiting (§12.7). Cognito (an upgrade path, §12.8). S3 versioning (§5.4). Secrets Manager: the demo code is stored only as a hash in an environment variable (§12.1), and (3.2.11) a standard Parameter Store parameter holds the Gemini key at no additional charge (§12.5). (3.2.11) Amazon Bedrock: replaced by the Gemini API (B11). Vertex AI: not proposed (O20). (3.2.10) Strands multi-agent graphs or swarms, Strands session managers, Strands telemetry, and agent tools (§7.6, §8.1).

### 2.2 Lambda functions

| Function | Trigger | Responsibility | Config (estimate) |
|---|---|---|---|
| `create_job` | Function URL `POST /jobs` | Validate the request, apply rate limits and daily caps, check the demo code, create a `CREATED` job, issue the job token and presigned POST | 128 MB, 10 s, reserved concurrency 2 |
| `start_transcription` | S3 `uploads/` ObjectCreated; direct invocation from `recover_jobs` | Accept the upload, then **under a lease**: (3.2.13) run the admission check (§5.6), freeze it, run `ffprobe` for duration and streams, start Transcribe (§5.2) | 512 MB, 180 s, ffmpeg layer (ffprobe), async retries 2, lease 240 s |
| `build_recipe` | S3 `transcripts/*.json`; self hand-off; `recover_jobs` | Run **one** stage, save its output, advance and hand off | 3008 MB, **600 s**, 2 GB `/tmp`, ffmpeg layer, reserved concurrency 3, **async retries 0**; (3.2.10) the pinned `strands-agents` library in the package, (3.2.11) with its `gemini` extra and `google-genai` (size unmeasured, §17.1); outbound HTTPS to Google, with no VPC configuration (§12.12); (3.2.12) a Python 3.11 or later runtime, for `asyncio.timeout` (§8.1) |
| `job_api` | Function URL `GET /jobs/{id}`, `POST /jobs/{id}/retry` | Token check; status, recipe and presigned URLs; mark a failed job for retry. **Doesn't invoke other functions.** | 256 MB, 10 s, reserved concurrency 5 |
| `recover_jobs` | EventBridge Scheduler, `rate(1 minute)` | Find stuck jobs, re-invoke them, fail them or degrade them; check Transcribe jobs; **write the heartbeat and emit metrics** (§4.7) | 256 MB, 60 s, reserved concurrency 1 |

Reserved concurrency needs enough account-level concurrency left unreserved. New accounts with a low concurrency quota may not be able to set it at all **(verify)**. If not, leave it unset; the daily caps (§12.3) still bound cost.

**Input limits** (enforced by the backend): MP4 or MOV, at most **500 MB**, at most **20 minutes** of video, and it must contain an audio stream.

### 2.3 S3 layout and trigger rules

```
uploads/{jobId}/video                 ← TRIGGER start_transcription  (prefix "uploads/")          deleted after freeze; lifecycle 1 day
sources/{jobId}/video                 ← no trigger; written only by start_transcription, never overwritten;
                                        full-object checksum checked vs upload; metadata labels (§5.2) lifecycle 5 days (backstop)
transcripts/{jobId}.json              ← TRIGGER build_recipe (prefix "transcripts/", suffix ".json") lifecycle 5 days (backstop)
work/{jobId}/utterances.json          ← no trigger
work/{jobId}/segments.json            ← no trigger
work/{jobId}/frames/s03-f2.jpg        ← no trigger
work/{jobId}/frames.json              ← no trigger (manifest, written last)
work/{jobId}/visuals/step-03.json     ← no trigger (one file per step)
work/{jobId}/recipe.json              ← no trigger                                                lifecycle 5 days (backstop)
```

- Only `uploads/` and `transcripts/*.json` have triggers. Freezing, frames and recipes are written to prefixes that trigger nothing.
- The `.json` suffix filter is there because Transcribe writes a write-access test file to its output location **(verify)**.
- Handlers also match the key against an exact pattern and check that the job exists. Anything else is logged (key only) and ignored.

### 2.4 DynamoDB items (single table, partition key `pk`)

The partition key changes from `jobId` to a generic `pk`, so rate-limit and quota counters can live in the same table without adding a second one.

**Job item** (`pk = job#{jobId}`)

| Attribute | Example | Purpose |
|---|---|---|
| `token_hash` | SHA-256 of the job token | Access check |
| `status` | `ANALYZING_VISUALS` | Current state (§4.1) |
| `attempts`, `continuations` | `1`, `0` | Claims of the current stage (including `UPLOADED`, which `start_transcription` works under); hand-offs to itself within a stage |
| `lease_owner`, `lease_until` | request ID, epoch seconds | Stage lock (§4.3). Used by `start_transcription` while the status is `UPLOADED` (lease 240 s), and by `build_recipe` in its stages (660 s). Only one function ever works on a given status, so they never compete. |
| `recovery_errors` | `0` | How many `recover_jobs` runs failed while handling this job. At 3, the job is failed with `RECOVERY_ERROR` so it can't block recovery (§4.4). |
| `next_attempt_at`, `recovery_at` | epoch seconds | Backoff after a handled error; last time `recover_jobs` re-invoked the job |
| `upload_etag`, `upload_size` | `"9b2c…"`, `412337152` | The upload object that was **accepted**: written once, by the conditional update that wins acceptance. ETags are stored without quotes. |
| `upload_checksum` (3.2) | `{"alg": "CRC64NVME", "value": "…"}` or `{"alg": "SHA256", "value": "…"}` | **Reference content checksum** of the accepted upload: the S3 full-object checksum read at acceptance (pinned by `IfMatch`), or the fallback streamed SHA-256 (§5.2 C.2). Written once and never changed. |
| `source_key`, `source_etag`, `source_checksum`, `duration_s` | `sources/…/video`, `"9b2c…"`, `{…}`, `612.4` | The **frozen** source every stage uses. `source_etag` and `source_checksum` are written only after the frozen object **passes the integrity check** (§5.2 C.4). Their presence means "freeze complete and verified". |
| `source_last_modified` (3.2.13; proposed, O29) | `"2026-12-18T05:12:09Z"` | The frozen object's `Last-Modified`, from the same `HeadObject` response as `source_etag`, and written with it. S3 sets it on every write, so a later value means the object was written again (§5.7) |
| `admission` (3.2.13; proposed, O27) | `{"basis": "registered", "registry_version": 7, "decided_at": …}` or `{"basis": "external", "decided_at": …}` | Why the job was let through the AWS retention gate (§5.6). **A record only: it's never read as permission.** The check runs again before every Transcribe start. Holds no hash |
| `language_mode`, `transcribe_attempt`, `transcribe_job`, `transcribe_checked_at` | `hi_mixed`, `1`, `andaaz-…-1`, epoch | Transcription tracking. A retry increments the attempt number, which goes into the job name. |
| `visuals_status` | `pending`, `ok`, `partial`, `unavailable`, `skipped` | Result of the visual enhancement |
| `failed_stage`, `error_code`, `error_message`, `retryable` | | Failure details |
| `manual_retries` (3.2.10, B10) | `0`, `1` | Manual retries used. At most 1 per job, enforced by the retry's conditional write (§4.5). A missing attribute counts as 0 |
| `provenance` (3.2.12; proposed, O23) | `{"decision": "allow", "reason": "ok", "entry_id": "syn-03", "sha256": "…", "source_etag": "9b2c…", "source_checksum_value": "…", "registry_version": 7, "valid_until": …, "decided_at": …}`, or `{"decision": "deny", "reason": "provenance_missing", "decided_at": …}` | The job's model-call eligibility (§8.2). Written once, by `build_recipe` in `SEGMENTING`. Never changed and never cleared by a retry. A deny record holds no hash |
| `model_calls_reserved` (3.2.12; proposed, O25) | `0`–`70` | Model calls reserved for the job, two per agent run, by a conditional update before the run (§8.1). A missing attribute counts as 0 |
| `created_at`, `updated_at`, `uploaded_at`, `deadline_at`, `visuals_deadline_at`, `expires_at` | epoch seconds | Timestamps, deadlines, TTL |
| `title`, `step_count`, `warnings` | | Summary for the UI |

**Rate-limit items** (`pk = rl#{scope}#{hmac(ip)}#{window}`, with `count` and `expires_at` as TTL) and **quota items** (`pk = quota#jobs#{YYYY-MM-DD}`, with `count`). IP addresses are stored only as an HMAC with a secret key, never in raw form.

**Recovery heartbeat item** (`pk = system#recover_jobs`, new in 3.1): `last_started_at`, `last_completed_at`, `consecutive_failures`, `last_error_code`. Written by `recover_jobs` on every run (§4.7). `job_api` reads it to work out the **three-state `recovery.status`** (`healthy`, `delayed`, `unknown`) shown in the UI (§4.7, 3.2).

**Provenance claim item** (`pk = prov#{entry_id}`; new in 3.2.12, proposed, O23): `job_id`, `source_etag`, `claimed_at`, and `expires_at` as TTL (the job's own `expires_at`). Created once, by a conditional put. It binds one registry entry to one job and one source object (§8.2). It holds no content, and the purge deletes it with the job (§12.10).

---

## 3. Main flows

### 3.1 Upload, freeze and transcription

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant CJ as create_job
    participant DB as DynamoDB
    participant S3 as S3
    participant ST as start_transcription
    participant TR as Transcribe
    B->>CJ: POST /jobs {file_size, content_type, language_mode} + X-Demo-Code
    CJ->>DB: lockout check, per-IP limit, daily cap (conditional ADD)
    CJ->>DB: Put job#{id} status=CREATED (IF not exists)
    CJ-->>B: job_id, job_token (once), presigned POST (10 min, exact key, ≤500 MB)
    B->>S3: POST uploads/{id}/video
    S3-->>ST: ObjectCreated {key, eTag, size}
    ST->>S3: HeadObject(uploads/, IfMatch=eTag, ChecksumMode): size, type, full-object checksum
    ST->>DB: ACCEPT: CREATED→UPLOADED, upload_etag=eTag, upload_checksum IF status=CREATED
    ST->>DB: CLAIM lease IF status=UPLOADED AND upload_etag=:etag AND lease free AND attempts<3
    Note over ST: ADMISSION (3.2.13, §5.6): AWS gate, PURGE_DEADLINE,<br/>SHA-256 of the upload (IfMatch=upload_etag), registry lookup
    opt refused (unregistered, and the AWS gate is closed or PURGE_DEADLINE is none)
        ST->>DB: FAILED / SOURCE_NOT_ALLOWED IF lease_owner=me
        ST->>S3: delete uploads/{id}/video. Stop: no copy, no ffprobe, no Transcribe
    end
    opt no S3 checksum on the upload (fallback)
        ST->>S3: GetObject(uploads/, IfMatch=upload_etag), streamed through SHA-256
        ST->>DB: SET upload_checksum IF lease_owner=me AND not set
    end
    ST->>S3: HeadObject(sources/{id}/video, ChecksumMode): exists?
    alt destination missing
        ST->>S3: CopyObject → sources/ (CopySourceIfMatch=upload_etag, ChecksumAlgorithm=ref alg, metadata labels, If-None-Match=*)
    end
    ST->>S3: HeadObject(sources/, ChecksumMode): integrity check (checksum = upload_checksum, size, labels)
    ST->>DB: SET source_key, source_etag, source_last_modified, source_checksum IF status=UPLOADED AND lease_owner=me
    ST->>S3: ffprobe on presigned GET of sources/ (duration, streams)
    ST->>S3: HeadObject(sources/): ETag and Last-Modified unchanged? (3.2.13)
    ST->>TR: StartTranscriptionJob(name=andaaz-{id}-{n}, media=sources/{id}/video)
    ST->>DB: UPLOADED→TRANSCRIBING, release lease IF lease_owner=me
    ST->>S3: delete uploads/{id}/video
    TR->>S3: transcripts/{id}.json
```

### 3.2 Stages and hand-off

```mermaid
sequenceDiagram
    autonumber
    participant S3 as S3
    participant BR as build_recipe
    participant DB as DynamoDB
    participant GEM as Gemini API (Google)
    S3-->>BR: transcripts/{id}.json created
    BR->>DB: TRANSCRIBING→SEGMENTING (conditional)
    BR->>DB: claim SEGMENTING lease (conditional)
    BR->>S3: read transcript, write utterances.json
    BR->>GEM: streamed request via bounded text agent (labels and groups; only after the job-level provenance check, §8.2)
    BR->>S3: write segments.json
    BR->>DB: advance → EXTRACTING_FRAMES (or ASSEMBLING if visuals off) IF lease_owner=me
    BR-->>BR: async invoke {job, next stage}
    Note over BR: ...same pattern for each stage...
    BR->>S3: write recipe.json
    BR->>DB: ASSEMBLING→DONE
```

### 3.3 Recovery (no user involved)

```mermaid
sequenceDiagram
    autonumber
    participant SCH as Scheduler
    participant RJ as recover_jobs
    participant DB as DynamoDB
    participant BR as build_recipe
    Note over BR: t=0 claims stage, lease_until = t+660
    Note over BR: t=200 out of memory, crashes (no code runs)
    loop every minute
      SCH->>RJ: invoke
      RJ->>DB: scan active jobs
      Note over RJ: t<660: lease still live → skip
    end
    Note over RJ: t≈660–720: lease expired, updated_at stale
    RJ->>DB: SET recovery_at=now IF lease expired AND recovery_at older than 3 min
    RJ-->>BR: async invoke {job, stage}
    BR->>DB: claim (attempts=2) → resume from saved output
    RJ->>DB: heartbeat: last_completed_at=now (every run)
```

If the loop above stops running (the schedule is disabled, or `recover_jobs` keeps failing), the heartbeat goes stale. The `RecoveryNotRunning` alarm emails the developer, and the UI shows `recovery.status = "delayed"` (or `"unknown"` if the heartbeat can't be read; §4.7).

---

## 4. Job lifecycle and reliability

### 4.1 States

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> UPLOADED: upload accepted (ETag recorded)
    UPLOADED --> TRANSCRIBING: frozen, length checked, Transcribe started
    TRANSCRIBING --> SEGMENTING: transcript arrived
    SEGMENTING --> EXTRACTING_FRAMES: visuals enabled
    SEGMENTING --> ASSEMBLING: visuals disabled
    EXTRACTING_FRAMES --> ANALYZING_VISUALS
    EXTRACTING_FRAMES --> ASSEMBLING: degrade (frames unavailable)
    ANALYZING_VISUALS --> ASSEMBLING: done, or degraded (partial / unavailable)
    ASSEMBLING --> DONE
    UPLOADED --> FAILED
    TRANSCRIBING --> FAILED
    SEGMENTING --> FAILED: only on a storage/database error after 3 attempts
    ASSEMBLING --> FAILED
    FAILED --> UPLOADED: retry (if retryable)
    FAILED --> SEGMENTING: retry
    FAILED --> ASSEMBLING: retry
    DONE --> [*]
```

**Rule: the visual stages never fail a job.** `EXTRACTING_FRAMES` and `ANALYZING_VISUALS` either succeed or **degrade**: the job advances to `ASSEMBLING` with `visuals_status = partial` or `unavailable`, and a warning. Once a transcript exists, the job ends with a recipe unless there's a code bug or AWS storage stops working.

**Rule: segmenting falls back instead of failing.** If the model keeps failing (throttling, a rejected or missing API key, invalid output, or, since 3.2.10, a missing or invalid model configuration), the **last allowed attempt** skips the model and uses the deterministic fallback (§6.2). (3.2.11, changed in 3.2.12) If the job isn't eligible for model calls, the **first** attempt uses the fallback, with no key read and no model call. Not eligible means: the kill switch or the deployment precondition is off (`model_calls_disabled`), or the job-level provenance check denies (a `provenance_*` code; §8.2). A denial is never a failure. `SEGMENTING → FAILED` only happens if S3 or DynamoDB fails 3 times.

| Stage | Run by | Reads | Writes | "Already done" check |
|---|---|---|---|---|
| `UPLOADED` | `start_transcription` (under a lease) | upload object (pinned to `upload_etag`) | `sources/` copy (checksum-verified), job row | `source_etag` recorded (freeze done and verified); Transcribe job exists (start done). (3.2.13) The admission check (§5.6) has no "already done" check: it runs in every invocation |
| `TRANSCRIBING` | Transcribe | `sources/{id}/video` | `transcripts/{id}.json` | transcript exists |
| `SEGMENTING` | `build_recipe` | transcript | `utterances.json`, `segments.json` | `segments.json` exists and is valid |
| `EXTRACTING_FRAMES` | `build_recipe` | `sources/` (IfMatch `source_etag`), segments | `frames/*.jpg`, `frames.json` | `frames.json` exists (written last) |
| `ANALYZING_VISUALS` | `build_recipe` | segments, frames | `visuals/step-NN.json` | a file exists for every step being analyzed |
| `ASSEMBLING` | `build_recipe` | all of the above | `recipe.json` | `recipe.json` exists |

### 4.2 How a stage runs

Each `build_recipe` invocation receives `{job_id, stage, continuation?}`:

1. **Claim** (conditional update):
   `SET lease_owner=:me, lease_until=:now+660, attempts=attempts+1, updated_at=:now`
   `IF status=:stage AND (attribute_not_exists(lease_until) OR lease_until < :now) AND (attribute_not_exists(next_attempt_at) OR next_attempt_at <= :now) AND attempts < :max`
   A continuation increments `continuations` instead of `attempts`. **If the condition fails, exit.** This is safe because `recover_jobs`, not the duplicate invocation, is responsible for making sure the work happens later (§4.4).
2. **Skip if already done:** if the completion marker exists and is valid, go to step 4.
3. **Work:** write outputs under `work/{jobId}/`, with the completion marker last. Each S3 write is atomic, so a half-finished stage never looks finished.
4. **Advance:** `SET status=:next, attempts=0, continuations=0, updated_at=:now REMOVE lease_owner, lease_until, next_attempt_at IF status=:stage AND lease_owner=:me`.
5. **Hand off:** async invoke `{job_id, stage: next}`. If the hand-off is lost, `recover_jobs` picks it up.

**Handled errors** (the exception is caught): `REMOVE lease_owner, lease_until`, then `SET next_attempt_at = now + 60 s × attempts` (estimate), `last_error`. **Return normally.** Retries are never left to Lambda's async retry.

**Continuation** (only in `ANALYZING_VISUALS`): before each step, if the remaining time is below the model-call reserve (3.2.10: 390 s, estimate, §8.1; was `get_remaining_time_in_millis() < 120 000`), or `visuals_deadline_at` has passed, release the lease and self-invoke with `continuation: true`. The cap is 5 continuations (estimate); after that, degrade. (3.2.10) Inside a step, the same reserve and the cutoff margin are checked again before every model call (§8.1, "Time limits").

*(U4)* At or after `PURGE_DEADLINE`, `build_recipe` makes no Transcribe or Gemini call and writes no new object (§12.11).

*(3.2.10)* Inside a stage, the model is called only through the bounded agents of §8.1. An agent never claims, advances, releases or writes anything; the stage code does all of that, exactly as above.

### 4.3 Why the lease is safe: no overlap by design

- **Lease length = function timeout (600 s) + 60 s margin.** Lambda stops an invocation when it reaches its timeout **(verify: documented behavior)**. So **once a lease has expired, the invocation that held it cannot still be running.** Two invocations never work on the same stage at the same time, and no fencing tokens or attempt-specific output paths are needed.
- The same rule applies to `start_transcription`'s lease in `UPLOADED` (3.1): **240 s = 180 s timeout + 60 s**.
- The 60 s margin covers clock differences between the worker and `recover_jobs`. Both use their host's system clock, which is normally NTP-synchronized **(estimate)**.
- **The trade-off:** after a hard crash (out of memory, or a timeout), the job waits until the lease expires, up to about 11 minutes, before recovery begins. Handled errors release the lease straight away, and those are the common case. Lowering the function timeout to 600 s (it was 900 s) shortens that wait. It's safe because the long stage (`ANALYZING_VISUALS`) continues across invocations. **(decision)**
- **Rejected alternative:** short leases renewed by a heartbeat, plus fencing. Crash recovery would be faster, but a stalled worker whose lease was taken can keep writing. Handling that needs output paths per attempt and commit pointers, which is more code and more ways to be wrong. It's not worth it for a hackathon.

### 4.4 `recover_jobs`: the recovery mechanism

Runs every minute. It does a **Scan** of job items (`begins_with(pk, "job#")`) that are not terminal. That's fine for a hackathon-sized table. The upgrade path is a sparse GSI on an `active` attribute. Every write it makes is conditional on the status it saw, so it can never race a worker into a wrong state.

| Job condition | What `recover_jobs` does |
|---|---|
| `CREATED`, older than 2 min, and the upload object exists (`HeadObject`) | The S3 event was lost: invoke `start_transcription` with `{job_id}`. It accepts the upload's current ETag (§5.2). |
| `UPLOADED`, lease expired or absent, and no update for 3 min or `next_attempt_at` reached (after a manual retry) | If `attempts < 3`: invoke `start_transcription` with `{job_id}`. Every step in it is idempotent (§5.5). (3.2.13) It runs the admission check again, so recovery can't carry an external video past a closed AWS gate (§5.6, AG4, AG5). If `attempts ≥ 3`: `FAILED / INTERNAL` (retryable). |
| `TRANSCRIBING`, last check more than 1 min ago | `GetTranscriptionJob`. `FAILED` → job `FAILED` (`TRANSCRIBE_FAILED`; retryable unless the reason is unsupported media). `COMPLETED` and transcript exists, but no progress for 2 min → move to `SEGMENTING` conditionally and invoke `build_recipe`. `IN_PROGRESS` → check the deadline. |
| `build_recipe` stage, **lease live** | Skip. It's working. |
| `build_recipe` stage, lease expired or absent, `updated_at` older than 90 s, `next_attempt_at` reached | If `attempts < 3`: `SET recovery_at=:now IF status=:s AND lease expired AND (recovery_at absent OR recovery_at < now−180)`, then invoke `{job_id, stage}`. If `attempts ≥ 3`: visual stage → **degrade** to `ASSEMBLING` and invoke it. `SEGMENTING` or `ASSEMBLING` → `FAILED` (retryable). `SEGMENTING`'s third claim has already used the model-free fallback (§4.1), so failing there means storage or a code bug. |
| Visual stage past `visuals_deadline_at` (entering frames + 20 min, estimate) | Degrade to `ASSEMBLING` with whatever per-step results exist |
| Any other non-terminal job past `deadline_at` (`uploaded_at` + 60 min, estimate) | `FAILED / TIMED_OUT` (retryable; a retry extends the deadline). Visual stages are never failed this way; they degrade instead. |

*(U4)* Jobs past `PURGE_DEADLINE` are not re-invoked, including queued jobs and retries (§12.11).

**Per-job error isolation (new in 3.1):** `recover_jobs` handles each job inside its own error handler, oldest `updated_at` first, and stops taking new jobs after 45 s of its 60 s budget (estimate). An error while handling one job increments that job's `recovery_errors` and moves on, so one bad job can't block the others. At `recovery_errors ≥ 3`, the job leaves the active set so it stops being retried. In `UPLOADED`, `TRANSCRIBING`, `SEGMENTING` or `ASSEMBLING`, it becomes `FAILED / RECOVERY_ERROR` (retryable). A visual stage **degrades** to `ASSEMBLING` instead, keeping the rule that visual stages never fail a job. A `CREATED` job is left to expire, since nothing has been spent on it. Jobs not reached in this run are handled in the next.

**Why a job doesn't get stuck forever, and what that depends on:** every non-terminal job is looked at by each **successful** `recover_jobs` run. Each visit either sees progress (a live lease or a recent update), re-invokes the job (at most 3 attempts per stage, at least 3 minutes apart), degrades it, or fails it. There are a fixed number of stages, a fixed number of attempts and a deadline, so **while recovery is running**, every job reaches `DONE` or `FAILED` within a bounded time. **This is not an unconditional guarantee.** It depends on the Scheduler invoking `recover_jobs`, the function running successfully, and DynamoDB and Lambda being available. §4.7 explains how a failure of any of these is **detected and reported**, and what happens to jobs while recovery is down.

**Duplicates:** if Scheduler delivers the same tick twice **(verify: at-least-once delivery)**, or a `recover_jobs` run overlaps a hand-off, the result is two invocations of the same stage. One wins the claim and the other exits. The `recovery_at` guard stops `recover_jobs` piling up repeated invocations.

### 4.5 Retry behavior summary

| Function | Async retries | Why |
|---|---|---|
| `start_transcription` | 2 (Lambda default) | A retry helps when the first try fails **before** it has taken the lease (for example a transient error during acceptance). A retry that arrives while the lease is still live fails to claim it and exits. That's harmless, because `recover_jobs` re-invokes once the lease expires (§5.5). Every step is idempotent. |
| `build_recipe` | **0** | Avoids the used-up retry problem entirely. There's **one recovery path**: `recover_jobs`. Throttled async invocations are still queued and retried by Lambda, separately from error retries **(verify)**. |

**Manual retry** (`POST /jobs/{id}/retry`; at most **one per job** since 3.2.10, B10): `SET status=failed_stage, attempts=0, recovery_errors=0, next_attempt_at=:now, deadline_at=:now+3600, manual_retries=if_not_exists(manual_retries, :zero) + :one REMOVE error_code, error_message, recovery_at, lease_owner, lease_until IF status=FAILED AND retryable=true AND (attribute_not_exists(manual_retries) OR manual_retries < :max_retries)`, with `:max_retries = 1`. `upload_etag` and `source_etag` are **never** cleared by a retry, so a retried job always uses the same frozen source. (3.2.12) Nor are `provenance` and `model_calls_reserved`: a retry can't reset an eligibility decision or the calls already reserved (§8.1, §8.2; PV8). `job_api` invokes nothing. `recover_jobs` starts the work within about a minute. Earlier outputs are reused. **A transcription failure goes back to `UPLOADED`, not `TRANSCRIBING`.** Otherwise `recover_jobs` would just find the old failed Transcribe job again. `start_transcription` then runs the admission check again (3.2.13, §5.6, AG6), skips the freeze (because `source_etag` is already recorded) and starts the next Transcribe job name (`…-2`, tracked by a `transcribe_attempt` counter). A double-click fails the condition the second time.

**One manual retry per job (3.2.10 final correction, B10).**
- **Atomic.** The counter and the status change are in one conditional `UpdateItem` on the job's own item. DynamoDB applies a conditional write to one item as a single operation, so of several concurrent requests at most one meets the condition **(verify against the DynamoDB documentation; MR3)**. Nothing else enforces the cap: not the per-IP limits, and not the frontend.
- **Error codes.** `job_api` has already read the item for the token check. If `manual_retries ≥ 1`, it returns `409 RETRY_LIMIT_REACHED` without writing. If the job isn't `FAILED` or `retryable = false`, it returns `409 NOT_RETRYABLE`. If the conditional write fails after the read looked fine (a concurrent request won), it reads the item again and maps the result the same way.
- **What the client sees.** `GET /jobs/{id}` reports `error.retryable` as `retryable AND manual_retries < 1`, so the Retry button disappears once the retry is used (§10, §11).
- **Model calls and cost.** The retry is counted in the §8.1 model-call budget and the §12.3 spend bound.

**Conflict with the earlier behavior, and the smallest change.** Until 3.2.10, every retryable failure could be retried any number of times (§4.6 #12, §4.7). The cap counts retries per job, whatever stage failed. So a second failure is final for that job, even one unrelated to the model (a Transcribe failure, an `ASSEMBLING` bug fixed by a redeploy); the user then starts a new job, which goes through the daily cap again. A per-stage cap would keep more retries, but it would need a counter per stage and would still let one job retry several stages. The smallest safe change is the one per-job counter: one new attribute, one extra condition and one error code, with no new state, route, permission or IAM change.

**Manual retry tests (3.2.10 final correction; specified, not written or run).**

| # | Setup | Expected |
|---|---|---|
| MR1 | A `FAILED`, retryable job with no `manual_retries` attribute; one `POST /retry` with its token | `202`; `manual_retries = 1`, `attempts = 0`; `recover_jobs` restarts the failed stage |
| MR2 | The same job fails again with a retryable error; `GET`, then `POST /retry` | `GET` shows `error.retryable = false`, and the UI shows no Retry button. `POST` returns `409 RETRY_LIMIT_REACHED`; the item is unchanged |
| MR3 | 10 parallel `POST /retry` requests with a valid token for one `FAILED` job: against DynamoDB Local, and against the deployed table once one exists | Exactly one `202`. The others get `409` (`RETRY_LIMIT_REACHED` or `NOT_RETRYABLE`). `manual_retries = 1`; the stage restarts once |
| MR4 | MR2 repeated from different IP addresses, each in a fresh rate-limit window | Still `409 RETRY_LIMIT_REACHED`: the cap doesn't depend on IP limits |
| MR5 | Error mapping: a job not `FAILED`; a job with `retryable = false`; a job whose retry is used; a wrong token | `NOT_RETRYABLE`; `NOT_RETRYABLE`; `RETRY_LIMIT_REACHED`; `404`, with the token checked first |
| MR6 | A job whose `SEGMENTING` fails after its model attempts (a storage stub fails every write), retried once, and failing again the same way | At most 8 model requests for the job (visuals off), counted at the stub; a second retry is refused; no request after the job's allowance is used |

### 4.6 Failure scenarios

| # | Scenario | What happens |
|---|---|---|
| 1 | **The scenario you raised:** a stage crashes, a Lambda retry arrives while the lease is still live, exits, and the retry is used up | Can't happen any more: `build_recipe` has async retries set to 0. The crashed stage's lease expires (≤ 660 s). `recover_jobs` sees it on its next run (≤ 60 s later) and re-invokes. **No user needed.** |
| 2 | A handled error inside a stage (Gemini throttling, `429` or `503`; since 3.2.10 the SDK doesn't retry model requests, §8.1) | Lease released, `next_attempt_at` set with backoff. `recover_jobs` re-invokes after the backoff. After 3 attempts: degrade, fall back or fail, depending on the stage (§4.1). |
| 3 | The stage times out at 600 s | Same as #1. A timeout in `ANALYZING_VISUALS` shouldn't happen, because of the continuation check. (3.2.10) A model call that runs past its estimated time can still cause one, in either model stage. It's handled as #1, and the re-run is counted in the model-call budget (§8.1). |
| 4 | The hand-off invocation is lost | The status has advanced and there's no lease. `recover_jobs` re-invokes after 90 s. |
| 5 | Duplicate S3 event for the transcript | The `TRANSCRIBING→SEGMENTING` condition fails, so the duplicate exits. |
| 6 | Duplicate S3 event for the upload, or an **overwrite after acceptance** | The status is past `CREATED`, or the event's ETag doesn't match `upload_etag`, so it's ignored. The frozen source is never affected (§5). |
| 7 | `start_transcription` crashes between steps, or two run at once | Only the lease holder freezes and starts Transcribe. After a crash, the lease expires (240 s) and `recover_jobs` re-invokes. Every step is idempotent, and the full case-by-case list is in §5.5. |
| 8 | Transcribe job fails | `recover_jobs` finds it with `GetTranscriptionJob` → `FAILED / TRANSCRIBE_FAILED`. |
| 9 | Transcribe finished but the S3 event was lost | `recover_jobs` finds `COMPLETED` with no progress and starts `SEGMENTING`. |
| 10 | (3.2.11) The Gemini API unusable for the whole run (key missing, rejected or disabled; prepaid balance used up; service down), or model calls off, or (3.2.12) the job not eligible (§8.2) | Segmenting uses the deterministic fallback on its final attempt (on its first when model calls are off or the job isn't eligible). Visuals degrade. The job finishes as a speech-only recipe with warnings. |
| 11 | The video can't be decoded for frames | Visuals degrade (`unavailable`). The speech recipe is still produced. |
| 12 | `ASSEMBLING` throws (a code bug) | After 3 attempts: `FAILED`, retryable. Fix, redeploy, press Retry (3.2.10: once per job, §4.5; after that, a new job). Earlier outputs are reused. |
| 13 | `recover_jobs` itself errors on one run | The next run a minute later tries again. Its writes are conditional, so a half-finished run does no harm. If it keeps failing, the `RecoveryErrors` and `RecoveryNotRunning` alarms email the developer (§4.7). |
| 14 | The Scheduler schedule is missing, disabled, or silently stops | **Jobs can stall until it's fixed.** It's detected within about 5–10 minutes by `RecoveryNotRunning`, which treats missing data as a breach. Users see a "background recovery is delayed" notice (`recovery.status = "delayed"`), or a "can't confirm" notice if the heartbeat can't be read (`"unknown"`). Once the schedule runs again, the next run picks up every stalled job, because recovery works from stored state, not from events. Jobs that passed their deadline during the outage become `FAILED / TIMED_OUT` (retryable). |
| 15 | One job keeps making `recover_jobs` fail | Per-job error isolation. After 3 recovery errors the job becomes `FAILED / RECOVERY_ERROR`, and the other jobs are unaffected. |
| 16 | Recovery keeps re-invoking a job but it never finishes | Capped by attempts, then degraded or failed. If a job still isn't terminal 10 minutes after its deadline, the `JobsPastDeadline` alarm fires, because recovery is running but not working. |
| 17 | (3.2.12) A store the provenance check reads fails during the check (Parameter Store, DynamoDB, S3) | The check denies (`provenance_unavailable`) and no model call is made; the job gets the speech-only recipe. If writing the fallback also fails, the stage's normal storage-error path applies, and the next attempt checks again from the start (§8.2, PV12) |
| 18 | (3.2.13) An unregistered video is uploaded while the AWS retention gate is closed, or while `PURGE_DEADLINE` is `none` | Refused before the freeze, ffprobe and Transcribe: `FAILED / SOURCE_NOT_ALLOWED`, not retryable. The upload object is deleted (§5.6). S3 held the file briefly; the operator checks that it's gone (purge row 2) |
| 19 | (3.2.13) The admission check can't be completed (registry unreadable or invalid, or the hash read fails) | Handled error: no copy, no Transcribe job. Retried with backoff; after 3 attempts `FAILED / INTERNAL` (§5.6, AG8) |

### 4.7 Watching the recovery mechanism itself (new in 3.1)

A schedule existing doesn't mean recovery is happening. These pieces make a recovery failure **visible**. Fixing it is still a manual step.

**1. Heartbeat record.** At the start of each run, `recover_jobs` sets `last_started_at` on `pk = system#recover_jobs`. After the scan finishes (even if some jobs were isolated as errors), it sets `last_completed_at` and resets `consecutive_failures` to 0. On an unhandled error, it increments `consecutive_failures` and records `last_error_code`. This is one write per minute.

**A run counts as completed only once its `last_completed_at` write has succeeded** (3.2). `RecoveryRunCompleted` is emitted after that write. If the write fails, the run ends with an unhandled error, which counts in Lambda `Errors`. This keeps the alarms and the UI's view of the heartbeat consistent: a recovery that works but can't write its heartbeat raises `RecoveryErrors` and `RecoveryNotRunning`, rather than appearing healthy to the alarms and delayed to users.

**2. Metrics** come from `recover_jobs` as Embedded Metric Format log lines, so no metrics API call or extra IAM permission is needed:
- `RecoveryRunCompleted` (1 per completed run)
- `ActiveJobs`
- `RecoveryInvocations` (re-invocations made)
- `JobsFailedByRecovery`
- `JobsPastDeadline`: non-terminal jobs more than 10 minutes past `deadline_at` (estimate)

Custom metrics cost a small monthly amount each **(verify current pricing)**.

**3. Three CloudWatch alarms**, all sending to one SNS topic with an email subscription to the developer:

| Alarm | Condition (estimate) | What it catches |
|---|---|---|
| `RecoveryNotRunning` | Sum of `RecoveryRunCompleted` below 3 over 5 minutes, for 2 periods; **missing data counts as breaching** | The schedule being disabled or deleted, the Scheduler not invoking, `recover_jobs` crashing or timing out before it finishes, broken permissions. This is the main safety net: it watches for **completed runs**, not just invocations. |
| `RecoveryErrors` | Lambda `Errors` for `recover_jobs` of 2 or more in 5 minutes | Repeated failures, with a quicker diagnosis than the first alarm |
| `JobsPastDeadline` | Maximum of `JobsPastDeadline` above 0 for 2 periods of 5 minutes | Recovery is running but jobs still aren't finishing, for example a degrade or fail path that's broken |

Alarms cost a small monthly amount each **(verify current pricing)**. CloudWatch publishing to an SNS topic in the same account is the standard setup, but check the topic's access policy **(verify)**. **The email subscription must be confirmed** before it delivers anything, and that's part of the deploy checklist.

**4. Recovery status in the API and UI (three states; replaces the historical 3.1 boolean `recovery_delayed`, which no longer exists).**

**Naming (3.2.1):** one public representation is used everywhere: the API, the frontend, tests and examples.
- **`recovery.status`**: `"healthy"`, `"delayed"` or `"unknown"`.
- **`recovery.reason`**: `null`, `"stale"`, `"heartbeat_missing"`, `"heartbeat_unreadable"` or `"heartbeat_invalid"`.
- **`recovery.last_completed_at`**: an epoch time or `null`.

The only other names are flat keys in `job_api`'s structured logs, `recovery_status` and `recovery_reason`, which carry exactly the same values. They're never part of the API. No boolean recovery field exists anywhere.

For every `GET /jobs/{id}`, `job_api` reads the heartbeat with a strongly consistent `GetItem` and a short timeout (1 s, estimate), then works out:

| `recovery.status` | Exactly when | `recovery.reason` |
|---|---|---|
| **`healthy`** | The heartbeat item was read, `last_completed_at` is a valid epoch time, and `0 ≤ now − last_completed_at ≤ RECOVERY_STALE_S` (300 s, estimate). A timestamp up to 60 s ahead counts as age 0 (clock skew). | `null` |
| **`delayed`** | The heartbeat item was read, `last_completed_at` is valid, and `now − last_completed_at > RECOVERY_STALE_S` | `stale` |
| **`unknown`** | Anything else: the read failed or timed out (`heartbeat_unreadable`); the item doesn't exist (`heartbeat_missing`, which always counts as unexpected after deploy, since the first run creates it); `last_completed_at` is missing or not a number (`heartbeat_invalid`); or it's more than 60 s in the future (`heartbeat_invalid`) | as listed |

Rules:
- **`unknown` is never treated as `healthy`.** No code path defaults to `healthy`. `healthy` needs a successful read **and** a valid, fresh timestamp.
- A heartbeat problem **never fails the request**. The job's own data is still returned with `recovery.status = "unknown"`. (If the job item itself can't be read, that's a different failure, handled under the existing error rules.)
- The status is **only for display**. It doesn't change any job state or what recovery does, and recovery never depends on anyone polling.
- It's only shown while the job isn't terminal. For `DONE` and `FAILED` jobs the API still returns it, but the UI ignores it.
- `job_api` logs the log keys `recovery_status` and `recovery_reason` (the same values as `recovery.status` and `recovery.reason`) on each non-healthy result, and emits an EMF count, `RecoveryStatusUnknown` (by `reason`), for diagnosis. **There's no extra alarm for it in the MVP.** Alerting comes from the three alarms below, which **don't depend on the heartbeat item being readable**, because they use `recover_jobs`' own metrics and Lambda's metrics.

**Tests (recovery status):**

| # | Situation (test fixture) | Expected |
|---|---|---|
| R1 | Heartbeat present, completed 30 s ago | `healthy` |
| R2 | Completed exactly 300 s ago / 301 s ago | `healthy` / `delayed (stale)` |
| R3 | Completed 20 min ago (schedule disabled) | `delayed (stale)` |
| R4 | Heartbeat item missing | `unknown (heartbeat_missing)`, **not** `healthy` and not `delayed` |
| R5 | `GetItem` throws or times out (test: IAM deny, or injected error) | `unknown (heartbeat_unreadable)`. The job data is still returned (200). |
| R6 | `last_completed_at` absent, a string, or `null` | `unknown (heartbeat_invalid)` |
| R7 | `last_completed_at` 30 s ahead / 10 min ahead | `healthy` / `unknown (heartbeat_invalid)` |
| R8 | Heartbeat write fails inside `recover_jobs` | No `RecoveryRunCompleted` for that run; Lambda `Errors` counts it; the alarms fire if it repeats; the UI turns `delayed` once the old heartbeat is over 300 s old |
| R9 | Frontend gets each value | `healthy`: no notice. `delayed`: amber notice. `unknown`: neutral notice. **No message ever says recovery is fine.** |
| R10 (3.2.1) | API contract: every `GET /jobs/{id}` response for R1–R7 | Has a `recovery` object whose `status` is one of the three values and whose `reason` is from the list. **No `recovery_delayed` key and no boolean recovery field.** |
| R11 (3.2.1) | Frontend gets a response with no `recovery` object, or `recovery.status` missing, `null` or `"ok"` | Treated as `"unknown"`: neutral notice. Never `healthy`, never no notice. |
| R12 (3.2.1) | Frontend gets an old-style `{"recovery_delayed": false}` and no `recovery` object | The boolean is ignored, and the response is treated as `"unknown"` (as in R11). |

**5. Deploy-time checks** (§14.4): the schedule's state is `ENABLED`, the heartbeat's `last_completed_at` is under 2 minutes old, `GET /jobs/{id}` on a test job returns `recovery.status = "healthy"`, the alarms reach `OK` within about 10 minutes, and the SNS subscription is confirmed.

**What happens when recovery itself fails:**

| Failure | How it's detected | What happens to jobs | How it recovers |
|---|---|---|---|
| Schedule disabled or deleted by accident | `RecoveryNotRunning` (about 5–10 min); UI `delayed` notice | Jobs that are working carry on. Jobs that crash or lose a hand-off wait. | Re-enable or redeploy. The next run handles every stalled job from stored state. |
| Scheduler stops invoking without any error | Same alarm (missing data counts as breaching) | Same | Same. If it doesn't come back, recreate the schedule. |
| `recover_jobs` failing repeatedly (code bug, permissions, timeout) | `RecoveryErrors` plus `RecoveryNotRunning`; `consecutive_failures` in the heartbeat | Same | Fix and redeploy. The next run resumes. |
| One job makes it fail | Per-job isolation; `recovery_errors` on that job | Other jobs unaffected; that job fails with `RECOVERY_ERROR` after 3 errors | The user can retry it after a fix (once per job, §4.5) |
| Recovery runs but a job stays stuck | `JobsPastDeadline` | Job stays non-terminal | Investigate. Manual action: mark the job `FAILED` from the console, then retry. |
| Heartbeat item can't be read by `job_api` (permissions, throttling, deleted item) | UI `unknown` notice; `RecoveryStatusUnknown` metric in logs. The alarms keep working, because they don't read the item. If `recover_jobs` can't write it either → `RecoveryErrors` and `RecoveryNotRunning` fire (R8). | Unaffected by the read failure itself | Fix the permission or the item. Recovery isn't affected by a failed **read**. |
| Recovery was down for longer than job deadlines | Any of the above | When recovery resumes, jobs past their deadline become `FAILED / TIMED_OUT`, retryable. Visual stages degrade instead. | The user presses Retry (once per job, §4.5). Saved outputs are reused. |

**Reliability limits, stated plainly:**
- Recovery depends on EventBridge Scheduler, Lambda, DynamoDB and IAM, all in one region.
- Alerting depends on CloudWatch, SNS email delivery, and **a person reading the email**. During the hackathon, the developer is the only operator.
- Detection takes about 5–10 minutes. Repair is manual.
- Recovery isn't promised during a regional service outage. Nothing is promised once the event is over and nobody is watching.

**Post-MVP (not built now):** a dead-letter queue for failed Scheduler deliveries, alarms on the Scheduler's own metrics **(verify their names)**, a synthetic test job every hour, and a dashboard.

---

## 5. Upload integrity: one consistent source video

### 5.1 The problem

The presigned POST is valid for its whole expiry time. Anyone holding it, including the user's own browser retrying, could upload again and replace `uploads/{jobId}/video` while transcription or frame extraction is reading it.

### 5.2 The chosen mechanism: accept once, then freeze an ETag-pinned copy under a lease

Revision 3.1 keeps the S3 copy approach and makes every step safe when runs overlap or repeat. **Checking whether the destination exists is never relied on alone.** Five things are combined:
- a DynamoDB lease;
- a single pinned source ETag;
- a **reference checksum of the accepted upload**, recorded when it's accepted (new in 3.2);
- a **content-integrity check** of the frozen copy against that reference, done before anything is reused or recorded (new in 3.2);
- metadata on the frozen copy, which is now **only a label for diagnosis and never proof of content**.

`start_transcription` receives either an S3 event (`key`, `eTag`, `size`) or `{job_id}` from `recover_jobs`. ETags are compared without quotes, because the event's `eTag` has none and `HeadObject` returns one with quotes **(verify the event field)**.

**Step A: acceptance (exactly one winner).**
1. Get the job. If the job is missing or expired, its key doesn't match the pattern, or `PURGE_DEADLINE` has passed (§12.11): log and exit.
2. Work out the candidate ETag: the event's `eTag` for an S3 event, or for a recovery invocation in `CREATED`, the ETag from `HeadObject(uploads/…)`. Check the object with `HeadObject(IfMatch=candidate, ChecksumMode=ENABLED)`. If that fails because the object has changed since the event, this event is stale. Exit, since a newer event exists for the current object. If the object is gone (`404`, for example a late duplicate event after Step D.4 deleted it), there's nothing to accept: exit (3.2.3). Check size and type. **Read the object's full-object checksum** from the same response: S3 is expected to compute a default full-object CRC64NVME checksum for new uploads **(verify: that this applies to browser presigned-POST uploads, and the response fields `ChecksumCRC64NVME` / `ChecksumType=FULL_OBJECT`)**. Because the request is pinned with `IfMatch`, the checksum describes exactly the object version being accepted.
3. Conditional update: `SET status=UPLOADED, upload_etag=:c, upload_size=:s, upload_checksum=:ck, uploaded_at=:now, attempts=0, expires_at=min(:now+5d, :purge_deadline) IF status=CREATED`. `upload_checksum` is `{alg: "CRC64NVME", value}`, or left out if S3 returned no full-object checksum (see Step C.2). **DynamoDB's conditional write means exactly one invocation can win this**, however many run at once.
4. If the condition fails, read the job again and decide:
   - `status = UPLOADED` and `upload_etag = candidate` (a duplicate of the accepted upload, or a recovery invocation): go on to Step B, which has its own lock.
   - `status = UPLOADED` or later, and `upload_etag ≠ candidate` (an overwrite or a later upload): **log and exit**. The job's state isn't touched.
   - Status past `UPLOADED`: exit. The work is already done.

**Step B: claim the lease** (the same lease attributes `build_recipe` uses, see §4.2; only one function works on a given status):
`SET lease_owner=:me, lease_until=:now+240, attempts=attempts+1 IF status=UPLOADED AND upload_etag=:c AND (attribute_not_exists(lease_until) OR lease_until < :now) AND attempts < :max`.
The lease is 240 s, which is the 180 s timeout plus a 60 s margin. As in §4.3, once it has expired, its holder can't still be running. **If the claim fails, exit.** Someone else holds the lease, or the job has moved on. `recover_jobs` makes sure the work happens later.

**Step B2: admission (3.2.13; proposed, O27).** Run the AWS retention gate (§5.6) **in every invocation that holds the lease**, before Step C, and also when the freeze is already recorded. Refused: stop here. Nothing is copied, probed or sent to Transcribe.

**Step C: freeze, which is idempotent, checks the content, and never overwrites.**
1. If `source_etag` is already recorded, the freeze is done **and was already verified** (C.5 records it only after C.4 passes). Go to Step D.
2. **Make sure there's a reference checksum.** If `upload_checksum` is absent (S3 gave no full-object checksum at acceptance), use the **fallback**. Stream `GetObject(uploads/{id}/video, IfMatch=upload_etag)` through SHA-256 in memory, without using `/tmp` (one read of up to 500 MB; **estimate 10–40 s**, measure on Day 1). Then `SET upload_checksum={alg: "SHA256", value} IF status=UPLOADED AND lease_owner=:me AND attribute_not_exists(upload_checksum)`. An `IfMatch` failure means the upload was replaced → `FAILED / UPLOAD_CHANGED`. This is the only case where the freeze itself reads the video's bytes in Lambda. (3.2.13) If the admission check already hashed the upload in this invocation, the fallback uses that value and reads nothing again.
3. `HeadObject(sources/{id}/video, ChecksumMode=ENABLED)`:
   - **Exists:** run the **integrity check** (C.4). If it **passes**, the object holds the accepted bytes (within the limits stated below), so reuse it with no second copy. If it **fails or can't be evaluated**: `FAILED / SOURCE_MISMATCH` (`reason`: `checksum_mismatch`, `checksum_unavailable`, `size_mismatch` or `label_mismatch`), **not retryable**, logged as an error. The object is **never overwritten and never reused**. This "can't happen" case means a bug or manual tampering, and needs a look.
   - **Missing** (`404` only; a `403` or any other error is a handled error and is **never** read as missing, §12.5): `CopyObject` from `uploads/{id}/video` with `CopySourceIfMatch=upload_etag`, **`ChecksumAlgorithm` = the reference's algorithm** (CRC64NVME, or SHA256 in the fallback), `MetadataDirective=REPLACE`, and metadata `{andaaz-job-id, andaaz-upload-etag}` **(verify: that a single-request copy stores a full-object checksum of the requested algorithm that HeadObject returns)**. (3.2.13; proposed, O29) The copy also carries `If-None-Match: *`, so S3 itself refuses to write over an existing object. Both conditions can answer `412`, so on a `412` code calls `HeadObject` on the destination: if it exists, run C.4 on it; if it doesn't, the source condition failed. A `409` is a handled error (retry). A source precondition failure means the upload was replaced after acceptance → `FAILED / UPLOAD_CHANGED` (permanent: "The video changed during upload. Please start again."). Then run C.4 on the new object. A freshly copied object that fails C.4 is handled exactly like an existing one (`SOURCE_MISMATCH`).
4. **Integrity check** (deterministic; **all** must hold):
   - `ContentLength = upload_size`;
   - the destination reports a **full-object** checksum (`ChecksumType = FULL_OBJECT`) **of the same algorithm as `upload_checksum`**;
   - **that checksum value equals `upload_checksum.value`**;
   - the metadata labels `andaaz-job-id` and `andaaz-upload-etag` match. These labels are needed but **never enough on their own**: they only catch a mix-up with another job's object early.

   A missing checksum, a different algorithm, or a composite (multipart) checksum type counts as **can't be evaluated**, which is a failure, not a pass. A transient error calling HeadObject is a **handled error** (retry), not a failure.
5. **Record:** `SET source_key, source_etag=:dest_etag, source_last_modified=:dest_lm, source_checksum=:ck, updated_at=:now IF status=UPLOADED AND lease_owner=:me`. (3.2.13) Both `:dest_etag` and `:dest_lm` come from the one `HeadObject` response that passed C.4. If this condition fails, the lease was lost, which shouldn't happen inside the timeout. Exit without doing anything else.

**What the integrity check proves, and its limits** (new in 3.2):
- **Primary path (S3 CRC64NVME):** S3 works out both checksums on the server, so **no video bytes are downloaded and no second copy is made**. Matching full-object CRC64 values plus matching length catch accidental differences: a wrong or stale object, truncation, a mix-up with another upload, corruption. The chance that two different files match by accident is about 1 in 2⁶⁴. **CRC64 is not cryptographic.** Someone deliberately building a colliding file could in principle pass it. In this design, only `start_transcription`'s role can write to `sources/`, and the uploader can't choose what is written there (the copy is pinned to the accepted ETag). So this risk sits outside the threat model. It is **documented, not eliminated.**
- **Fallback path (SHA-256):** a cryptographic hash, so a deliberate collision isn't practical. The cost is one streaming read of the upload.
- **What both paths rely on:** S3 computing and reporting checksums correctly. That is trust in S3's own data integrity, which this design doesn't verify independently.
- **After verification:** readers make sure they see the verified object. `EXTRACTING_FRAMES` reads with `IfMatch=source_etag`, so an object replaced after verification is detected (visuals degrade). **Transcribe reads by key with no precondition.** It is protected by prevention (IAM, the bucket policy and the create-only copy), not by a check at read time. (3.2.13) A write during its read is detected **afterwards**, before anything goes to Gemini (§5.7). Detection comes too late to protect Transcribe itself.
- **Optional extra (post-MVP):** a "verify mode" that also streams the destination through SHA-256 and compares it with a streamed hash of the upload. It's only worth it if the primary path's assumptions fail verification.

**Why racing copies can't leave the source inconsistent:**
- Only the lease holder copies.
- Every copy that could ever happen for a job uses **the same pinned source ETag, the same checksum algorithm and the same metadata**. Even an unexpected double copy (for example a lease broken by clock skew) produces identical bytes, and both pass or fail the same integrity check.
- The destination's **content is checked against the recorded reference checksum** before it's reused or recorded. Metadata and size alone are never accepted. A mismatch, or a check that can't be evaluated, is never overwritten and never reused.
- Only `start_transcription`'s role can write to `sources/`.
- (3.2.13; proposed, O29) The copy is create-only (`If-None-Match: *`). The `CopyObject` API reference (read 2026-12-16) documents the header: it copies "only if the object key name at the destination does not already exist", and otherwise returns `412` **(untested; SI11)**. Correctness of the freeze doesn't depend on it.

**Step D: check and start, all idempotent.**
1. `ffprobe` on a short-lived presigned GET of `sources/` **(verify: ffprobe reads MP4/MOV metadata over HTTPS with range requests, including when the index is at the end of the file)**. Reject anything over 20 minutes (`VIDEO_TOO_LONG`), with no audio (`NO_AUDIO`), or undecodable (`VIDEO_UNREADABLE`), all permanent. Save the result as `work/{id}/probe.json`. That save is idempotent, since the same source always gives the same result. If the HTTPS approach fails in testing, download the video to `/tmp` instead (timeout and `/tmp` raised).
2. (3.2.13) **Immediately before the call,** `HeadObject` on `sources/{id}/video` must return the recorded `source_etag` and `source_last_modified`. If either differs or the object is missing: `FAILED / SOURCE_MISMATCH` (`reason`: `changed_after_freeze`), and no Transcribe job. This is the only place in the code that starts a Transcribe job, and it needs an admission from **this** invocation (§5.6). Then `StartTranscriptionJob(name = andaaz-{id}-{transcribe_attempt}, MediaFileUri = sources/{id}/video)`. `ConflictException` means it's already started **(verify)**, which counts as success.
3. Advance: `SET status=TRANSCRIBING, transcribe_job=:name, updated_at=:now REMOVE lease_owner, lease_until IF status=UPLOADED AND lease_owner=:me`.
4. Delete `uploads/{id}/video`. Deleting a missing object is fine. The 1-day lifecycle rule removes anything uploaded later.

**Handled errors** (transient S3, DynamoDB or Transcribe errors in Steps C–D, including a timeout during the fallback hash): release the lease, set `next_attempt_at = now + 60 s × attempts` and `last_error`, then return normally, the same as §4.2. `recover_jobs` re-invokes. A repeated fallback hash is idempotent, because the read is pinned to the same ETag and gives the same value, and the write is conditional on `attribute_not_exists(upload_checksum)`. Permanent outcomes ((3.2.13) `SOURCE_NOT_ALLOWED`, `UPLOAD_CHANGED`, `SOURCE_MISMATCH`, `VIDEO_TOO_LONG`, `NO_AUDIO`, `VIDEO_UNREADABLE`) set `FAILED` with the condition `lease_owner = me`.

**Every reader uses the frozen copy.** Transcribe reads `sources/{id}/video`. `EXTRACTING_FRAMES` downloads with `GetObject(IfMatch=source_etag)`. If that ever fails, visuals degrade. The recipe records `source.video_etag`.

`CopyObject` of an object up to 500 MB is one atomic API call: the destination either appears complete or doesn't appear. The single-request copy limit is 5 GB **(verify)**. Its time isn't measured **(estimate: well under the 180 s timeout)**.

### 5.3 Upload limits that are actually enforced

- The presigned POST policy sets an **exact key**, `content-length-range` from 1 byte to 500 MB, `Content-Type` limited to `video/mp4` or `video/quicktime`, and **expires in 10 minutes**. Whether S3 checks expiry at the start or the end of a long upload is something to confirm **(verify)**.
- One presigned POST per job. Jobs are rate-limited and capped per day (§12.3).
- The size is checked again with `HeadObject`. The real format, duration and streams are checked with `ffprobe`. The browser's `Content-Type` is not trusted on its own.

### 5.4 Alternatives considered

| Alternative | Verdict |
|---|---|
| **S3 versioning** and recording the `VersionId` | Rejected. Transcribe's `MediaFileUri` takes a bucket and key, and (3.2.13) its API reference shows no version, ETag or checksum parameter (read 2026-12-16), so it would read the latest version anyway. Versioning also keeps every overwrite as stored data. |
| **Presigned PUT with a signed `If-None-Match: *`**, making the URL create-only | Deferred, as optional hardening. S3 supports conditional writes on PutObject, but how a signed conditional header behaves in a presigned URL needs testing **(verify)**. A PUT also loses the POST policy's size range. The freeze already guarantees consistency. |
| Trusting the upload key and hoping it isn't reused | Rejected. That's the bug. |
| Checking only whether the destination exists | Rejected. It can't tell a good copy from a leftover, and it races. It's always combined with the lease and the integrity check. |
| **Metadata + size as proof of content** (revision 3.1) | Rejected in 3.2. Metadata is a label that any writer can set, and equal sizes don't mean equal bytes. Both are kept only as early mismatch signals. |
| **Comparing destination ETag with `upload_etag`** | Not used as proof. An ETag is only an MD5 of the content for some single-part, SSE-S3 objects **(verify)**. It isn't defined that way for multipart uploads or SSE-KMS, and copies may change it. At most a diagnostic. |
| **Always downloading and hashing both objects** | Rejected as the default. It reads about 1 GB per job, adds time, and adds nothing when S3 provides full-object checksums. Kept as the post-MVP "verify mode" (§5.2). |
| A separate "freeze lock" table or item | Rejected. The job item's existing lease attributes do the same job (§4.2). |

### 5.5 Freeze: failure scenarios and outcomes

| # | Scenario | Outcome |
|---|---|---|
| F1 | Two `start_transcription` runs at once for the same upload event | One wins acceptance (Step A.3). The other sees `UPLOADED` with the same ETag and tries to claim (Step B). Only one gets the lease; the other exits. **One copy, one Transcribe job.** |
| F2 | Duplicate S3 event after the freeze has finished | The claim fails (lease live), or `source_etag` is recorded and Step C is skipped, or the status is already `TRANSCRIBING` → exit. No change. |
| F3 | Event for an upload that **overwrote** the accepted one | `upload_etag ≠ candidate` → log and exit. The job's state doesn't change. |
| F4 | Overwrite between acceptance and copy | `CopySourceIfMatch` fails → `FAILED / UPLOAD_CHANGED` (permanent). The user starts again. A browser retrying with **identical bytes** normally keeps the same ETag, because a single-part upload's ETag is the MD5 of its content **(verify for SSE-S3)**. The copy then goes ahead. |
| F5 | Two **different** uploads race (A, then B) | Whichever wins acceptance pins its ETag. If the object in `uploads/` is now the other one, the copy fails → `UPLOAD_CHANGED`. **Never a mix of the two.** |
| F6 | Crash **during** the copy | The copy is atomic, so the destination is absent. The lease expires (240 s), and `recover_jobs` re-invokes (§4.4). The new run copies again. |
| F7 | Crash **after** the copy, **before** `source_etag` is recorded | The lease expires and recovery re-invokes. Step C finds the destination, **checks its full-object checksum against `upload_checksum`** (C.4), reuses it if they match, and records it. There's no second copy and no download (in the primary path). |
| F8 | Crash after recording, before Transcribe starts or before the advance | Recovery re-invokes. Step C is skipped. ffprobe runs again. `StartTranscriptionJob` either starts or returns `ConflictException`. The advance succeeds. |
| F9 | Destination exists but **fails the integrity check** (different checksum, different size or wrong labels) | `FAILED / SOURCE_MISMATCH` with the reason, not retryable. The object isn't touched. Logged as an error for investigation. |
| F10 | Lambda's own async retry arrives while the lease is live | The claim fails and it exits. That retry is used up, which is harmless: `recover_jobs` handles it after the lease expires. |
| F11 | Freezing fails 3 times (for example S3 errors) | `recover_jobs` sets `FAILED / INTERNAL` (retryable). A manual retry starts again at Step B, and the checks in Step C make it safe. |
| F12 | Frozen object deleted later (by hand, or by lifecycle on a very old job) | `EXTRACTING_FRAMES` fails its `IfMatch` read, so visuals degrade. A Transcribe run reading it would fail → `TRANSCRIBE_FAILED`. The source is never silently re-created from a different upload. |
| F13 (3.2) | Destination has **correct metadata and size but different bytes** | Checksum mismatch → `SOURCE_MISMATCH` (`checksum_mismatch`). This is exactly the case 3.1 would have accepted. |
| F14 (3.2) | Destination has **no full-object checksum**, a different algorithm, or a composite (multipart) checksum | Can't be evaluated → `SOURCE_MISMATCH` (`checksum_unavailable`). It isn't reused, overwritten or assumed to be fine. |
| F15 (3.2) | S3 gave **no checksum for the upload** at acceptance | Fallback: a streaming SHA-256 under the lease (C.2). The copy requests SHA256, and C.4 compares SHA-256 values. If the destination then shows no SHA-256 checksum → F14. |
| F16 (3.2) | Crash or timeout **during the fallback hash** | Handled error, or lease expiry → recovery re-invokes. The hash is recomputed from the same ETag-pinned read. Nothing was recorded, so nothing is inconsistent. If the hash can't finish within the timeout on real files, raise the timeout or memory for `start_transcription` (measured on Day 1). |
| F17 (3.2) | Transient error on the integrity check's HeadObject | Handled error → retry. Never treated as a pass. |
| F18 (3.2.3) | `HeadObject(sources/…)` returns `403` (a permission or policy error) | Handled error → retry, logged. **Not** treated as missing: no `CopyObject` is made. Only `404` leads to the copy. |

**Acceptance tests (freeze):**
- Invoke `start_transcription` twice at the same moment with the same event: exactly one `CopyObject` and one Transcribe job, and the final status is `TRANSCRIBING`.
- Kill it right after the copy (a test environment variable): recovery finishes the job, with no second copy and the same `source_etag`.
- (3.2.13: tests that place an object at `sources/` by hand need a test stack without the §12.5 bucket-policy statement, or must write through the `start_transcription` role.)
- Put a mismatching object at `sources/{id}/video` in a test bucket: `SOURCE_MISMATCH`, and the object is unchanged.
- **(3.2)** Put an object at `sources/{id}/video` with **the correct metadata and the same size but different bytes** (for example, one byte flipped): `SOURCE_MISMATCH (checksum_mismatch)`, and the object is unchanged.
- **(3.2)** Put an object there with no full-object checksum: `SOURCE_MISMATCH (checksum_unavailable)`.
- **(3.2)** Force the fallback path (a test environment variable that ignores the S3 checksum): `upload_checksum.alg = SHA256`, and the freeze still passes for a real upload.
- **(3.2)** On a normal job, check that `source_checksum` equals `upload_checksum`, and that the primary path made **no** GetObject call on the video apart from the admission check's one hash read (3.2.13, §5.6).
- Re-upload different bytes with the same presigned POST after acceptance: `upload_etag` and `source_etag` don't change, or the job goes to `UPLOAD_CHANGED` if this happened before the copy.

### 5.6 Admission before processing: the AWS retention gate (new in 3.2.13; proposed, O27)

**Status.** Proposed. Not written and not tested.

**Why.** The approved rule (U2, D6) is that no external-video content goes to an AWS service until that service's retention settings are verified and recorded (§12.10). Until now only the operator's care enforced it. The Gemini provenance check can't help: it runs in `SEGMENTING`, after Transcribe has already processed the audio. **It protects Gemini, not Transcribe.** This check protects Transcribe.

**The gate.** `AWS_RETENTION_GATE` is `open` only if its value is exactly `open`. A missing value, or anything else, means **closed**. The default is `closed`, and it's closed today, because no AWS row in the §12.10 table has been verified. The operator sets `open` only after the steps in §14.3 step 7. The setting is the operator's statement that those checks were done. Code can't confirm them. A deployment-level setting fits here, unlike in §8.2, because retention settings belong to the account and Region, not to a video.

**What counts as external.** The system can't recognize an external video. So it treats **every file that isn't in the synthetic registry (§8.2) as external**.

| `PURGE_DEADLINE` | Gate | File registered as synthetic | Any other file (treated as external) |
|---|---|---|---|
| Passed, missing or unreadable | Any | Not processed (§12.11) | Not processed (§12.11) |
| `none` | Any | Admitted | **Refused:** `none` is never used with external data (§12.11); code now enforces that |
| A time | Closed | Admitted | **Refused** |
| A time | Open | Admitted | Admitted. Gemini still refuses it (§8.2) |

**The check** (Step B2 of §5.2, under the lease, in every invocation):
1. If `PURGE_DEADLINE` is a time, hasn't passed, and the gate is `open`: admit, with basis `external`. No hash is needed, because both kinds are allowed.
2. Otherwise compute the file's SHA-256 by streaming it in memory. Read `uploads/{jobId}/video` with `IfMatch=upload_etag` if the freeze isn't recorded yet, or `sources/{jobId}/video` with `IfMatch=source_etag` if it is (a manual retry, after the upload object is gone).
3. Read the registry and look for a valid, unexpired entry with that hash, by the same rules and the same parser as §8.2. Found: admit, with basis `registered`. This doesn't use up the entry; only the Gemini check claims it.
4. Not found, or only an expired entry: **refuse**. In this order: set `FAILED / SOURCE_NOT_ALLOWED` (not retryable) if `lease_owner = me`, then delete `uploads/{jobId}/video`. Nothing has been copied, probed or sent to Transcribe.
5. Registry unreadable or invalid, or the hash read fails: a **handled error** (§5.2). No copy and no Transcribe job. An `IfMatch` failure on the upload is `UPLOAD_CHANGED`; on the frozen copy it's `SOURCE_MISMATCH`.

The result lives in memory for that invocation. `StartTranscriptionJob` has one call site, which needs that in-memory result. The `admission` attribute on the job is a record for the operator and is **never** read as permission. Logs hold only `admission:<admit|refuse|error>:<code>` and the registry version, never the hash or the entry ID. The codes are `registered`, `external`, `external_gate_closed`, `external_purge_none`, `registry_unavailable`, `registry_invalid` and `hash_failed`.

**Every path to Transcribe.**

| Path | Why it can't skip the check |
|---|---|
| S3 upload event; a duplicate event; Lambda's async retry | All enter `start_transcription`. Without the lease they exit; with it they run Step B2 |
| `recover_jobs`, for a lost event (`CREATED`) or a stuck job (`UPLOADED`) | It only invokes `start_transcription`. Its role has no `transcribe:StartTranscriptionJob` |
| Manual retry (`FAILED` → `UPLOADED`) | The next invocation runs Step B2 again, on the frozen copy |
| `recover_jobs` finding a finished Transcribe job | Starts `SEGMENTING`, which makes no Transcribe call |
| `build_recipe`, `create_job`, `job_api` | Their roles have no Transcribe permission (§12.5) |
| **The console, the CLI or a script** (for example the §6.1 experiment) | **Nothing in code stops this.** The same rule applies by hand: no external clip until the §12.10 checks are recorded |

**What it can't do.**
- **It can't stop the upload.** The browser sends the file straight to S3, and no code sees the bytes before S3 has them. So **while the gate is closed, external videos must not be uploaded at all**. That part is a rule for the operator. To support it, the demo code is given to nobody else while the gate is closed. If someone uploads one anyway, S3 stores it and Lambda reads it in memory for the hash. The check then refuses it and deletes the upload object. The upload form stays valid until it expires (10 minutes), so the same file could be sent again. That copy is never processed, because the job is already `FAILED`, but nothing deletes it until the lifecycle rule or the purge. The operator records a miss and confirms the object is gone (§12.10, purge row 2); the 1-day lifecycle rule is the backstop. O28 asks whether to add a check before the upload.
- **It can't recognize a wrongly registered file.** Registering an external file opens this gate for it too (§8.2).
- **It can't recall a job.** Closing the gate doesn't stop a Transcribe job that's already running, or an invocation already past the check. To close it safely: `JOBS_ENABLED=false`, set the gate to `closed`, redeploy, wait out the 240 s lease, then purge.
- **It can't remove a frozen copy.** If a job was frozen while the gate was open and is refused on a later retry, its `sources/` object stays until the purge or the lifecycle rule. `start_transcription` has no delete permission there, on purpose (§12.5).

**Time.** The hash read takes an estimated 10–40 s for 500 MB, inside the 180 s timeout, next to the copy and ffprobe. **Measure on Day 1.** If they don't fit, changing the timeout and the lease together needs a design revision.

**Tests (specified; not written or run).** A stub Transcribe records every `StartTranscriptionJob` call. The unregistered "external" video is a stand-in: an unregistered synthetic file. No real external video is used in any of these tests. Unless a row says otherwise, the gate is closed and `PURGE_DEADLINE` is a future time.

| # | Initial state | Trigger | Expected decision | Expected job state or error | Transcribe starts |
|---|---|---|---|---|---|
| AG1 | An unregistered upload | The S3 event | Refuse, `external_gate_closed` | `FAILED / SOURCE_NOT_ALLOWED`, not retryable; upload deleted; no `sources/` object, no `probe.json` | 0 |
| AG2 | As AG1, with the gate missing, empty, `OPEN`, `true`, or `closed` | The S3 event | Refuse in every case | As AG1 | 0 |
| AG3 | An unregistered upload | The same event delivered twice; two invocations at the same moment; after the refusal, a second upload with the same form | One refuses; every other run fails acceptance or the lease claim, or sees `FAILED`, and exits | As AG1; the second upload object stays until the lifecycle rule or the purge | 0 |
| AG4 | An unregistered upload; the first run killed after the lease claim, during the hash | Lambda's async retry; then `recover_jobs` after the lease expires | The retry exits; the recovery run refuses | As AG1 | 0 |
| AG5 | An unregistered upload whose S3 event was lost (`CREATED`) | `recover_jobs` invokes `start_transcription` | Refuse | As AG1 | 0 |
| AG6 | An unregistered job admitted while the gate was open, then `TRANSCRIBE_FAILED`; the gate is closed and redeployed | `POST /retry`, then `recover_jobs` | Refuse, after hashing the frozen copy | `FAILED / SOURCE_NOT_ALLOWED`; the `sources/` object remains for the purge | 0 after the gate closed; no `…-2` job |
| AG7 | A job refused as in AG1 | `POST /retry` | — | `409 NOT_RETRYABLE` | 0 |
| AG8 | A registered file. In separate runs: the registry read denied or throttled; the registry invalid; the hash read cut off | The S3 event, then the recovery attempts | Error, never admit | Handled error; after 3 attempts `FAILED / INTERNAL` | 0 |
| AG9 | An unregistered upload; the gate `open`, `PURGE_DEADLINE` = `none` | The S3 event | Refuse, `external_purge_none` | As AG1 | 0 |
| AG10 | An unregistered upload whose client claims it's synthetic (a header, a form field, object metadata) | The S3 event | Refuse; the claim isn't read | As AG1 | 0 |
| AG11 | A file whose entry expired or was removed after the upload was accepted | The S3 event | Refuse | As AG1 | 0 |
| AG12 | A registered file accepted, then overwritten in `uploads/` by an unregistered one, (a) before the hash read; (b) between the hash and the copy | The running invocation | (a) `IfMatch` fails; (b) `CopySourceIfMatch` fails | `FAILED / UPLOAD_CHANGED` | 0 |
| AG13 | A job item that already carries an `admission` record (written by the test) for an unregistered file | `recover_jobs` re-invokes | Refuse: the record isn't permission | As AG1 | 0 |

| # | Positive and supporting cases | Expected |
|---|---|---|
| AG14 | A registered file, gate closed | Admitted (`registered`); 1 Transcribe job; no claim item written by this check |
| AG15 | An unregistered file, gate open, `PURGE_DEADLINE` a future time | Admitted (`external`); 1 Transcribe job; 0 Gemini requests for the whole job |
| AG16 | A registered file; a crash right after `StartTranscriptionJob` | Recovery runs the check again and gets `ConflictException`; still 1 Transcribe job |
| AG17 | A static check, then the deployed roles | One `StartTranscriptionJob` call site, reachable only with this invocation's admission; only `start_transcription`'s role has `transcribe:StartTranscriptionJob` |

### 5.7 The same source for the check, Transcribe and the frames (new in 3.2.13; proposed, O29)

**The question.** The Gemini check hashes `sources/{jobId}/video` after Transcribe has read it. What shows that Transcribe read the same bytes?

**What the AWS documentation says** (read 2026-12-16; nothing tested):
- **Transcribe can't pin its input.** `Media` has no version, ETag or checksum field, and neither does `StartTranscriptionJob` (<https://docs.aws.amazon.com/transcribe/latest/APIReference/API_Media.html>, <https://docs.aws.amazon.com/transcribe/latest/APIReference/API_StartTranscriptionJob.html>). The pages read don't say when, during a job, it reads the object.
- **S3 controls `Last-Modified`.** It's "The object creation date or the last modified date, whichever is the latest", and a user can't change the value (<https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html>). So writing an object again, even with the same bytes, gives it a new time.
- **S3 reads are strongly consistent** after overwrites and deletes, and updates to one key are atomic: a reader gets the old data or the new data, never a mix (<https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html#ConsistencyModel>).
- **A copy can be create-only**, with `If-None-Match: *` (<https://docs.aws.amazon.com/AmazonS3/latest/API/API_CopyObject.html>). But a bucket policy that *requires* that header makes `CopyObject` fail with `501 Not Implemented` (<https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html>). So the design sends the header and **doesn't** enforce it by policy.

**The chain, stage by stage.**

| Stage | What ties it to the stage before | If the object was changed |
|---|---|---|
| 1. Acceptance | `upload_etag` recorded once | A later upload is ignored (F3) |
| 2. Admission hash | Read with `IfMatch=upload_etag` | `UPLOAD_CHANGED` (AG12) |
| 3. Freeze | `CopySourceIfMatch=upload_etag`, create-only; full-object checksum and size compared (C.4); `source_etag` and `source_last_modified` recorded | `UPLOAD_CHANGED` or `SOURCE_MISMATCH` (SI1, SI2) |
| 4. Transcribe start | `HeadObject` just before: the same ETag and `Last-Modified` | `SOURCE_MISMATCH`, no job (SI3) |
| 5. Transcribe reads | **No check is possible.** Prevention only: IAM, the bucket policy, the create-only copy | Not stopped. Detected at stage 6 |
| 6. Gemini check, after the transcript | `GetObject` with `IfMatch=source_etag`, and its `Last-Modified` equals the recorded one; SHA-256 of those bytes equals the registered hash; the transcript's `jobName` equals `transcribe_job` | Deny, `provenance_mismatch`; 0 Gemini requests (SI4, SI5, SI9) |
| 7. Frames | Download with `IfMatch=source_etag`, and the same `Last-Modified` | Visuals `unavailable` (SI7) |
| 8. Every agent run | `HeadObject`: the same ETag and `Last-Modified` | Deny; 0 further runs (SI6, SI8) |

**Why stage 6 covers stage 5.** The frozen object had ETag E and time M before the job started (stage 4), and has E and M after it finished (stage 6). Any write in between would have changed M, including one that swapped the file and then put the original back. So nothing was written while Transcribe was reading, and the bytes hashed at stage 6 are the bytes Transcribe could read. `Last-Modified` may only be as fine as one second **(verify)**, so a rewrite in the same second as the freeze could go unseen. To fool the check that way, ffprobe, the job start, the swap, Transcribe's read and putting the original back would all have to fit in that one second. That's very unlikely, but it isn't proven impossible.

**This argument holds only if** (A14, A20, A21):
1. S3 behaves as documented above.
2. The Transcribe job reads only its `MediaFileUri`, and only between its start and its completion.
3. The file at `transcripts/{jobId}.json` is the output of that job. The `jobName` check catches a mix-up, not a forgery. The field appears in AWS's example output, not in a schema **(verify on the first real transcript; if it's missing, the check denies)**.
4. The job item's `source_etag` and `source_last_modified` weren't rewritten.

**What it can't cover.**
- **A compromised or badly broken `start_transcription` role.** It can write `sources/*`, `transcripts/*` and the job item, so it could swap the file, rewrite the recorded values and forge a transcript. Nothing here detects that.
- **A compromised `build_recipe` role**, which writes the utterances and frames that go into the agents, and holds the key (§12.12).
- **Someone with administrator access to the account**, who can edit the bucket policy, the registry or the code.
- **Protecting Transcribe.** A swap during its read is found only afterwards. For Transcribe itself the design has prevention and nothing else.

**So model calls stay disabled** until SI1–SI12 pass, together with PV1–PV23 and GEM16–GEM20 (§8.2). If a Day-1 check disproves any of points 1–3, model calls stay off until a new revision.

**Tests (specified; not written or run).** Every job below starts from a registered file with model calls on, so only the source check can deny. "Replace" means a write with different bytes.

| # | When | What happens | Expected | Gemini requests |
|---|---|---|---|---|
| SI1 | Between acceptance and the copy | The upload is replaced | `UPLOAD_CHANGED`; no Transcribe job | 0 |
| SI2 | After the copy, before it's recorded | The frozen object is replaced | `SOURCE_MISMATCH`; no Transcribe job | 0 |
| SI3 | After the freeze is recorded, before Transcribe starts | (a) The frozen object is replaced; (b) it's written again with the same bytes; (c) it's deleted | `SOURCE_MISMATCH` (`changed_after_freeze`); no Transcribe job | 0 |
| SI4 | While Transcribe runs | The frozen object is replaced and left that way | The transcript arrives. Deny, `provenance_mismatch`; the speech-only recipe | 0 |
| SI5 | While Transcribe runs | Replaced, **then the original bytes are put back** (the same ETag) | Deny, `provenance_mismatch`: `Last-Modified` differs | 0 |
| SI6 | After the decision is recorded, before the text agent | The frozen object is replaced | Deny; the deterministic fallback | 0 |
| SI7 | After segmenting, before frame extraction | The frozen object is replaced | The `IfMatch` read fails; visuals `unavailable` | 0 from the vision stage |
| SI8 | After frame extraction, between two vision steps | The frozen object is replaced | The remaining steps are denied and `unavailable` | 0 after the replacement, apart from runs already past their check |
| SI9 | Before segmenting reads the transcript | (a) Another job's transcript is put at this job's key; (b) one with no `jobName`; (c) a forged one with the right `jobName` | (a), (b) Deny, `provenance_mismatch`. (c) **Not detected**; recorded as the known limit | (a), (b) 0 |
| SI10 | Deployed roles, every function's role except `start_transcription` | Each tries to put, copy over and delete a `sources/` object; each tries to put to `transcripts/` | `AccessDenied` every time; the object is unchanged | — |
| SI11 | The deployed `start_transcription` role | (a) A copy with `If-None-Match: *` onto an existing key; (b) a delete on `sources/*` | (a) `412`, the object unchanged; (b) `AccessDenied` | — |
| SI12 | An administrator identity, with the bucket policy in place | A put to `sources/*` | `AccessDenied`, until the policy itself is edited | — |

---

## 6. Pipeline stages: the speech path (MVP)

Write the stage logic as plain Python modules that also run locally: `python local_run.py transcript.json [video]`. The Lambda handler is a thin wrapper.

### 6.1 TRANSCRIBING, and the Hinglish validation experiment

**The risk.** Mixing Hindi and English in one sentence is the main technical risk in this project. Choosing Hindi and English options in Transcribe **doesn't guarantee** accurate code-switching. Multi-language identification is designed for language changes between stretches of speech, and how well it handles a switch in the middle of a sentence is unknown **(verify)**.

**Language configuration.** The upload screen asks: *"What language does the cook mostly speak?"*

| UI choice | `language_mode` | Transcribe setting |
|---|---|---|
| Mostly Hindi / Hinglish | `hi_mixed` | **Decided by the experiment below:** `hi-IN`, or multi-language identification with `[hi-IN, en-IN]`, with or without a custom vocabulary |
| Mostly English (Indian) | `en` | `en-IN` |

**Experiment** (planned for the first 2–3 hours of Day 1). External clips go to Transcribe only after the retention checks and the purge rehearsal (§12.10), and the rehearsal needs a deployed stack. So anything run earlier uses synthetic speech, and the setting chosen then is provisional. (3.2.13) An experiment started from the console or the CLI doesn't pass the §5.6 check, so here the rule depends on the operator alone:

| Item | Plan |
|---|---|
| Test clips | 3 clips of 1–2 min each of realistic Hinglish cooking speech, from **authorized external videos** (§12.10), with at least two different speakers or regional accents. Include ingredient names (*haldi, jeera, hing, besan, kasuri methi*), cooking terms (*tadka, bhunao, dum, kadhai*), quantities (*do chammach, aadha cup, thoda sa*) and English words in the middle of sentences ("ab isme **oil** daalo, **medium flame** pe"). Synthetic material covers cases the clips lack and gives repeatable evaluation. Results say nothing about spontaneous home or grandmother-style recordings, which aren't tested. |
| Reference | Type a careful reference transcript of **one** clip by hand (about 150–250 words, 30–45 min of work). This is test data, not project code. It's external-video data (§12.10): never committed, and deleted by that video's deadline. For repeatable evaluation, also write a **synthetic** reference independently. |
| Settings | (A) `hi-IN` (B) `en-IN` (C) multi-language `[hi-IN, en-IN]` (D) the best of A and C plus a custom vocabulary (if supported for `hi-IN`, verify) |
| Measures | (1) mid-sentence English words: correct, transliterated or lost; (2) ingredient names correct out of total; (3) cooking terms correct out of total; (4) **quantities and numbers correct out of total**; (5) regional pronunciations: where the second speaker differs; (6) **script**: Devanagari, Latin, or mixed, and whether it's consistent; (7) **word timestamps**: spot-check 10 words per clip against the video; (8) missing words (deletions) and invented words (insertions) compared with the reference; (9) whether word-level timestamps exist in the multi-language output **(verify)**. |
| Targets (estimate) | Quantities and numbers ≥ 90 % correct, ingredient names ≥ 80 %, no runs of missing speech, spot-checked timestamps within about 0.5 s. These are planning targets for "good enough to demo", not known Transcribe capabilities. |
| Record | Fill in a copy of the results table below and choose the `hi_mixed` setting. Results from external clips stay outside the repository and are deleted by the video's deadline (U5); only results from synthetic material may be kept. Whether the chosen setting's name may stay as configuration is open (O5). **(decision)** |

| Setting | Mid-sentence English | Ingredients | Terms | Quantities | Script | Timestamps | Missing / invented words | Verdict |
|---|---|---|---|---|---|---|---|---|
| A `hi-IN` | | | | | | | | |
| B `en-IN` | | | | | | | | |
| C multi-language | | | | | | | | |
| D best + vocabulary | | | | | | | | |

**If quality isn't good enough** (fallbacks, in order):
1. Use the best setting plus a custom vocabulary.
2. Mark low-confidence utterances (`asr_confidence` below 0.6, estimate) as "may be misheard" in the UI, and add them to *Needs checking*.
3. Choose demo videos that work acceptably, and **say openly in the demo** that mixed-language transcription is imperfect.
4. Optional extra: **user corrections**. The user can type a correction for one utterance. It's stored as `user_correction` next to the original, shown as "Corrected by user", and the job can re-run from `SEGMENTING`. The original text stays.
5. **Never:** let a model "fix" the transcript text, translate it in place, or transliterate it. A model may *suggest* a likely mishearing in *Needs checking*, labeled as a suggestion (optional).

**Keeping the original words:** the raw Transcribe JSON is never changed. Utterance `text` is Transcribe's words exactly as returned, in whatever script Transcribe used. Translations are stored separately with `translation_by: "model"` and always labeled. "Exact" speech timestamps means **copied unchanged from Transcribe**. How accurate those times are is Transcribe's own accuracy, which the experiment spot-checks.

### 6.2 SEGMENTING

**Part 1: utterances (code).** Unchanged from revision 2. Signals: sentence-ending punctuation (whether `hi-IN` output includes punctuation is unknown, **verify**), pauses of 1.5 s or more always split, pauses of 0.6–1.5 s split if the utterance already has at least 6 words, split anything over 30 words or 15 s at its largest gap, and join fragments under 3 words to a neighbor (all estimates). Each utterance gets `id`, `speech_start` (first word's `start_time`), `speech_end` (last word's `end_time`), the exact `text`, `asr_confidence` (lowest word confidence) and any cue words with their times. Cue words are pointing phrases like "like this", "itna", "aisa", "dekhiye".

**Part 2: meaning (one bounded text-agent run, §8.1; changed in 3.2.10).** (3.2.12) Only for a job that passes the eligibility check (§8.2); otherwise the deterministic fallback at once. A fresh Strands agent with no custom tools returns the `SegmentationResult` structured output, the existing Pydantic model without step titles. Within one stage run it makes at most 2 model calls: the first answer and one repair. The model returns:
- utterance classes (`instruction`, `tip`, `context`, `chatter`, `unresolved`)
- optional labeled translations
- steps: `utterance_ids`, `tip_ids`, and **instruction sentences** (3.2.10: no title; code builds titles, §6.6). Changed in 3.1: each sentence is `{text, utterance_ids}`. The text is a simplified rephrasing, and `utterance_ids` are the utterances it rephrases. The prompt (3.2) tells the model to keep each sentence to **1–2 actions**, to keep the cook's order, to use only the cook's actions, and to copy negations, conditions and options **without simplifying** (those sentences will be shown in the cook's words anyway).
- ingredients (`name`, `name_as_spoken`, `utterance_ids`, `quantity_as_spoken`)
- `general_tip_ids` and `unresolved` notes
- (3.2.10) optionally, the dish name the cook says: `dish_name_as_spoken` and the `utterance_ids` it comes from. Code uses it only if it's found exactly (§6.6).

**Only IDs, never times or quotes.** The prompt includes the grounding rules in §6.3 and the examples of acceptable and unacceptable rewrites. **The prompt is guidance, not a safeguard.** Every sentence is still checked in code.

**Checks in code:**
- Every referenced ID exists.
- Utterances without a class become `unresolved`, never dropped.
- An `instruction` utterance outside any step becomes `unresolved`.
- Steps are re-sorted by `speech_start`.
- `quantity_as_spoken` must appear exactly in a referenced utterance, otherwise it's treated as not found. It's then parsed with the spoken-quantity parser (§6.4).
- (3.2.10) `dish_name_as_spoken` must appear exactly in a referenced utterance, otherwise it's dropped. A step title, or any other field the schema doesn't define, is ignored: never stored and never logged.
- (3.2.10) **Repair:** a schema error goes back to the model through Strands' structured-output retry. A semantic error (an ID that doesn't exist) gets one repair call with the error codes, only if the run's 2-call budget isn't used up (§8.1).
- **Every instruction sentence passes the grounding checks in §6.3.**
- **Translation check** (extended in 3.2): every translation goes through the same grounding checks as instruction sentences (§6.3: actions, manner, numbers, durations, heat, completion, ingredients, equipment, polarity, closed vocabulary) against its own original utterance. If it fails, the translation is hidden (only the original is shown) and the utterance is flagged in *Needs checking*.

**Deterministic fallback** (invalid output after one repair attempt, any other outcome §8.1 maps to it, or the final attempt): group utterances at pauses of 3 s or more into rough steps and class every utterance `unresolved`. Each step's instruction sentences are the cook's own utterances (`by: "cook"`). Warn: "Couldn't organize this automatically. Showing the cook's words in order." (3.2.10) Steps are titled "Step 1", "Step 2", …, and the recipe has the neutral title (§6.6).

### 6.3 Instruction grounding: simplify, never add (new in 3.1; tightened in 3.2)

**Rule:** an AI-simplified sentence may change **wording**, but never **facts or meaning**.
- Every instruction sentence must cite the utterances it rephrases (`utterance_ids`, from this step).
- **A citation is necessary but not sufficient** (3.2): it shows *where* a sentence came from, not that every action, ingredient or detail in it was said. Each element is checked separately against the cited words.
- **Instruction sentences only rephrase speech.** They never cite frames. What was *seen* stays as separate **Seen** claims (§7.4), and estimates stay in the ingredient list. So *said*, *seen* and *estimated* are never mixed.
- **Fail-safe direction:** if code can't **confirm** a sentence, it isn't shown as AI wording. The cook's words are shown instead. Not being able to verify is treated the same as failing.

**How code reads the cook's words** (deterministic, in ASSEMBLING): for each cited utterance, the lexicons (§6.5 data files) detect:
- **actions:** canonical action IDs from Hindi, Hinglish and English verb forms;
- **manner cues**, ingredients, equipment, heat, durations, completion cues and order cues;
- quantities (parser, §6.4);
- **polarity, condition and option cues.**

The same lexicons read the AI sentence. Then:

| # | Check | What's detected in the AI sentence | Passes only if |
|---|---|---|---|
| G-A | **Action support** (3.2; lexicon made conservative in 3.2.1) | Every action word, mapped to **exactly one** action ID through the lexicon in §6.3.1 (e.g. *stir* → `stir`; *add / put in* → `add`; *fry* → `fry`). The cook's ambiguous verbs (e.g. *bhuno*) have **no English form** and may only appear as the cook's own word. | **Every** action ID in the AI sentence is detected in the cited utterances. The match must be exact: no generalizing (cook "bhuno" → AI "cook" fails; cook "deep fry" → AI "fry" fails) and no specializing (cook "pakao" → AI "simmer" or "fry" fails; cook "bhuno" → AI "sauté" or "roast" fails). |
| G-B | **No dropped actions** (3.2) | The action IDs detected in the cited `instruction` utterances | Every one appears in the AI sentences that cite those utterances. Leaving out an action changes the instruction ("add milk and cook it" → "add the milk" fails). |
| G-C | **Manner and frequency** (3.2) | *continuously, constantly, keep …ing, gently, slowly, quickly, vigorously, well, thoroughly, occasionally, lightly, completely, evenly* | A matching cue in the cited words: *-te rahiye / -te raho / lagatar* (continuously, keep …ing); *dheere / dheere-dheere* (gently, slowly); *jaldi / tez haath se* (quickly); *achhe se / theek se* (well, thoroughly); *beech-beech mein* (occasionally); *halka* (lightly); *poora* (completely) |
| G-D | **Closed vocabulary** (3.2) | Every word of the AI sentence | Each word is in the **allowed vocabulary**: function words, the allowed action forms, **the cook's own words for `retain` actions, only as the exact token found in the cited utterance or that token's fixed Latin rendering from the §6.3.1 table (3.2.1; Devanagari case added in 3.2.2)**, manner words, ingredient and equipment lexicons, units and numbers, heat, duration, completion and order words, and "it / this / them / they" (*they* added in 3.2.10). (3.2.10) English vague amounts (G-H), vague durations (G-I), English completion words (G-K) and preparation descriptors (G-L) are in the vocabulary only on the terms of those checks. **Any other word fails the sentence.** So an action missing from the lexicon (*whisk*, *temper*, *deglaze*, *rinse*) **can't slip through**. Unknown means unsupported. |
| G-E | **Polarity, condition, option** (3.2) | Negation (*mat, nahi(n), na, मत, नहीं, don't, do not, never, avoid, without, bina*), conditions (*agar, yadi, warna, nahi to, if, unless, अगर*), options (*chahe to, chahein to, pasand ho to, optional, if you like*) in the cited words **or** the AI sentence | **None present.** If there is one, the sentence falls back to the cook's words, because lexical checks can't reliably tell which action is negated or conditional. **Exception:** the Hindi "until" construction *jab tak … na …* ("jab tak gal na jaaye") is a completion cue, not a negation. It's matched as a pattern first. |
| G-F | **Order** (3.2) | The order of actions, and of ingredients when there are two or more | The same order as in the cited words. Sentences within a step follow the time order of their first cited utterance. Order words (*first, then, meanwhile, beforehand, in advance, overnight, at the same time*) need a matching cue (*pehle, phir, tab tak, saath mein, raat bhar…*). |
| G-G | **Sentence size** (3.2) | Action count | At most **2 actions** per AI sentence (estimate). Longer sentences fall back. Short sentences keep the checks reliable. |
| G-H | Numbers and quantities | Any number, number word or fraction (parser, §6.4), and vague amount words (*a little, some, a few, a bit, a lot of, a handful, to taste*; list extended in 3.2.10) | The same normalized value appears in a cited utterance (e.g. AI "1½ cups" ↔ cook "डेढ़ कप"). **(Tightened in 3.2.10)** A vague word passes only if the same English phrase is in a cited utterance, or it's the fixed English rendering (§6.4) of a vague phrase in a cited utterance (*thoda sa* → "a little"). Any other vague word fails (`vague_mismatch`), so "a lot" can't become "a little". Before 3.2.10, any vague expression matched any other. **Estimated quantities and observed counts never appear in instruction text.** They live only in the ingredient list, with their label. |
| G-I | Durations | A number or range plus a time unit (*minute, min, minat, मिनट, second, ghanta, घंटा, hour*), or **pressure-cooker whistles** (*seeti, सीटी, whistle*); (3.2.10) a vague duration phrase (*a few minutes, some time, a while*) | A cited utterance contains a duration with the same normalized value and the same unit (3 whistles ≠ 10 minutes). (3.2.10) A vague duration passes only if the same English phrase is in a cited utterance (`unsupported_duration` otherwise) |
| G-J | Heat and temperature | *low / medium / high* when next to *heat, flame, aanch, gas* (so "a medium onion" doesn't count); *simmer, boil, °, degrees, warm, hot* | A cited utterance contains a matching heat expression (*dheemi* ↔ low, *tez* ↔ high, *medium aanch* ↔ medium; *ubaal* ↔ boil). A numeric temperature needs the same number. |
| G-K | Completion conditions | *until, till, when it / they, once it / they* + a state word; *become* and *turn* are allowed completion verbs (3.2.10) | A cited utterance contains a completion cue (*jab tak, tak, ho jaye, hone tak, aane lage, chhodne lage, जब तक*; 3.2.10 adds the English cues *until, till, when it / they, once it / they*) **and the same state** (*gaadha / thick* ↔ thick, *gal jaye / naram / soft* ↔ soft, *sunehra / brown / golden / golden brown* ↔ golden, *ghee chhodne lage* ↔ ghee separates; English state forms added in 3.2.10). A state word with no cue ("they become golden") isn't a completion condition. If the cook only said *"jab tak aisa na ho jaye"* ("until it's like this"), the only allowed wording is "until it looks the way the cook shows". What it looks like goes in a separate **Seen** claim. |
| G-L | Ingredients | Any ingredient-lexicon word (about 150 common Indian ingredients in English and transliterated Hindi); (3.2.10) a preparation descriptor before an ingredient | **It appears in a cited utterance** (tightened in 3.2: being one of the step's ingredients is no longer enough). Pronouns (*it, this*) are allowed. The AI sentence doesn't resolve "isme" to a named ingredient. **(3.2.10) Preparation descriptors** (*chopped, sliced, diced, minced, crushed, mashed*): one in the AI sentence passes only if the same English token stands before the same ingredient in a cited utterance (`unsupported_descriptor` otherwise). A descriptor the cook put before an ingredient the AI sentence names must be kept (`dropped_descriptor`). A descriptor is never an action, so it doesn't count for G-A, G-B or G-G. Hindi descriptors (*kata hua*) have no English rendering and aren't detected in the MVP (O11). |
| G-M | Equipment | *kadhai, tawa, pressure cooker, cooker, pan, patila, oven, microwave, mixer, blender, whisk, lid, dhakkan…* | It appears in a cited utterance |
| G-N | Transcription confidence (3.2) | The cited utterances' `asr_confidence` | Every cited utterance is at or above 0.6 (estimate). Below that, it falls back, with the ⚠ "may be misheard" mark. AI wording isn't built on words that may have been misheard. |

**What happens when a sentence fails** (any check, or one that can't be evaluated): the sentence is **replaced by the original text of the utterances it rephrased** (`by: "cook"`, `grounding: "replaced"`, with a reason code, e.g. `unsupported_action:stir`, `negation_present`, `out_of_vocabulary`). This is the "stay close to the original" fallback. The cook's words are shown with their **translation only if the translation passes the same checks** (below). Where it applies, the step's `details` show the fact as "not stated". The job never fails because of this.

**Translations are checked the same way** (3.2). A machine translation is also model wording. Each translation goes through G-A to G-N against its own original utterance, with G-B requiring the translation to keep every action and G-G not applied. If it fails, the translation is **hidden**: the original is shown alone, with "translation not shown: it couldn't be checked", and the utterance is listed in *Needs checking*. A hidden translation never gets replaced by a new model translation.

**Per-step details (deterministic):** for each step, code looks in the step's utterances for three things a first-time cook needs: **duration**, **heat** and **done-when**. Each is either `stated` (with the cook's exact words and utterance IDs) or `not_stated`. The UI always shows all three, so a missing detail is visible instead of being quietly filled in.

**Optional grounding verifier** (should-have, time-boxed): one more model call per job (3.2.10: through a bounded text agent, under every §8.1 rule). Given each AI sentence and its cited utterances, it lists any element not supported. It **can only turn a pass into a fail** (more fallbacks), never a fail into a pass. **Correctness never depends on it.** With the verifier off, unavailable, throttled or returning invalid output, the deterministic checks above decide alone, and the output is equally safe, if less polished. Its errors are logged and ignored.

**Limits of these checks, stated plainly:** they're lexical, not real language understanding.
- They **reliably block** added or changed actions, manner words, numbers, durations, heat, completion states, ingredients, equipment and order, **as long as the words involved are in the lexicons**. Anything outside the vocabulary fails safe (G-D).
- They **can't fully prove meaning is preserved** in every case. Examples: which object an action applies to ("add the milk to the carrots" vs "add the carrots to the milk", when both ingredients and the action are present in the same order); a wrong lexicon entry (an allowed English form that doesn't really match the Hindi verb); a transcription error that reads as a valid word; (3.2.10) a Hindi preparation word the lexicon doesn't detect, such as *kata hua*, which an AI sentence can leave out (G71, O11).
- Mitigations: at most 2 actions per sentence, matching ingredient order, curated lexicon entries with tests, the cook's words always one tap away, and the optional verifier. Residual risk is recorded in §17.1.

**Examples**

| Cook said | Acceptable rewrite | Unacceptable rewrite | Why |
|---|---|---|---|
| "Doodh daal ke pakao" (add milk and cook it) | "Add the milk and cook it." | "Add the milk and simmer for 10 minutes until the mixture becomes thick." | Adds a duration, a heat level ("simmer") and a completion condition. The step shows *Time: not stated · Heat: not stated · Done when: not stated*. |
| "Doodh daal ke pakao" | "Add the milk and cook it." | "Add milk, stir continuously, and cook it." | Adds an action (*stir*) and a manner (*continuously*) the cook didn't say (G-A, G-C) |
| "थोड़ा सा घी डाल के गाजर भूनो" | "Add a little ghee and *bhuno* the carrots." (the cook's verb is kept, §6.3.1) | "Add 2 tablespoons of ghee and *bhuno* the carrots." · "Add a little ghee and sauté the carrots." | The first adds a quantity ("a little" keeps the cook's vagueness). The second turns the ambiguous *bhuno* into a specific technique (3.2.1). |
| "धीमी आंच पर चलाते रहिए, जब तक गाजर गल न जाए" | "Keep stirring on low heat until the carrots turn soft." | "Stir on low heat for 15–20 minutes until soft." | Adds a duration. (The *jab tak … na* is "until", not a negation.) |
| "Ab isme doodh daal do" | "Now add the milk." | "Now pour in the warm milk." · "Add the milk to the kadhai." | Adds a temperature; adds equipment that was never mentioned |
| "Elaichi daal do" | "Add the cardamom." | "Add the cardamom and a pinch of saffron." | Adds an ingredient |
| "Pakaate rahiye jab tak aisa na ho jaye" (keep cooking until it's like this), with a frame showing golden color | "Keep cooking until it looks the way the cook shows." plus a separate **Seen** claim: "Light golden at 2:20" | "Cook until golden brown." | Puts something seen into a spoken instruction. The color belongs in a labeled observation. |
| "Teen seeti lagwa do" (let it whistle three times) | "Pressure-cook for 3 whistles." | "Pressure-cook for 10 minutes." | Changes the cook's measure of time |
| "Pehle kaju bhun lo" in step 7 | "First, *bhun* the cashews." (in step 7; the cook's verb is kept) | "Meanwhile, *bhun* the cashews." (moved into step 2) · "First, roast the cashews." | Changes the order; turns *bhun* into a specific technique (3.2.1) |

**Test cases (grounding)** (3.2). Each is a unit test on a fixed cook utterance and a fixed AI sentence. "Fallback" means the cook's words are shown (`by: "cook"`).

| # | Category | Cook said | AI sentence | Expected |
|---|---|---|---|---|
| G1 | Added action | Doodh daal ke pakao | Add milk, stir continuously, and cook it. | Fallback (`unsupported_action:stir`, `unsupported_manner:continuously`) |
| G2 | Added action (mixing) | Pyaaz daal do | Add the onions and mix well. | Fallback (`unsupported_action:mix`) |
| G3 | Added action (washing) | Chawal bhigo do | Wash and soak the rice. | Fallback (`unsupported_action:wash`) |
| G4 | Added action (covering) | Daal ko pakao | Cover and cook the dal. | Fallback (`unsupported_action:cover`) |
| G5 | Added action (resting) | Masala daalo | Add the masala and let it rest. | Fallback (`unsupported_action:rest`) |
| G6 | Action not in the lexicon | Masala daal do | Temper the masala. | Fallback (`out_of_vocabulary:temper`). An unlisted verb is never assumed to be supported. |
| G7 | Changed action | Pyaaz bhuno | Boil the onions. | Fallback (`unsupported_action:boil`) |
| G8 | Changed action (opposite) | Dhakkan hata do (remove the lid) | Cover the pan. | Fallback (`unsupported_action:cover`, `unsupported_equipment:pan`) |
| G9 | Changed action, heat | Doodh ubaal lo | Warm the milk. | Fallback (`unsupported_heat:warm`; `boil` was dropped, G-B) |
| G10 | Negation | Ghee mat daalna | Add the ghee. | Fallback (`negation_present`) |
| G11 | Condition dropped | Agar gaadha ho jaye to paani daalo | Add water. | Fallback (`condition_present`) |
| G12 | Option dropped | Chahein to kishmish bhi daal sakte hain | Add raisins. | Fallback (`option_present`) |
| G13 | Dropped action | Doodh daal ke pakao | Add the milk. | Fallback (`dropped_action:cook`) |
| G14 | Changed order | Pehle jeera daalo, phir pyaaz | Add the onions, then the cumin. | Fallback (`order_mismatch`) |
| G15 | Changed manner | Dheere-dheere chalaiye | Stir quickly. | Fallback (`unsupported_manner:quickly`). "Stir gently." passes. |
| G16 | Added duration | Doodh daal ke pakao | Add the milk and cook for 10 minutes. | Fallback (`unsupported_duration`) |
| G17 | Added heat | Doodh daal ke pakao | Add the milk and cook on high heat. | Fallback (`unsupported_heat`) |
| G18 | Added completion | Doodh daal ke pakao | Add the milk and cook until thick. | Fallback (`unsupported_completion`) |
| G19 | Supported completion | Chalate rahiye jab tak gaadha na ho jaye | Keep stirring until it thickens. | **Pass** (the until-construction isn't negation; the continuous cue and the "thick" state are both present) |
| G20 | Changed completion state | Chalate rahiye jab tak gaadha na ho jaye | Keep stirring until golden. | Fallback (`completion_state_mismatch`) |
| G21 | Vague source | Ab ise aise kar lo (now do this like this) | Now fold the mixture gently. | Fallback (`unsupported_action:fold`, `unsupported_manner:gently`). "Now do it like this." passes (generic `do`). |
| G22 | Misheard words | Utterance with `asr_confidence` 0.45 | Any rewrite | Fallback with ⚠ (`low_asr_confidence`) |
| G23 | Too long | An utterance with 4 actions | One sentence with 4 actions | Fallback (`too_many_actions`). The model is told to split into sentences of 1–2 actions. |
| G24 | Translation adds an action | Doodh daal ke pakao; translation "Add milk and keep stirring while it cooks" | — | Translation hidden; original shown; *Needs checking* entry |
| G25 | Visual mixed into an instruction | Model output sentence cites a frame ID | — | Rejected by schema validation, then fallback. Visual content appears only as a Seen claim. |
| G26 | Verifier unavailable | Run G1–G25 with the verifier off or failing | — | **Identical results** to the deterministic checks alone |
| G27 | Verifier disagrees | G19 with the verifier flagging it | — | Fallback (the verifier can only make the result stricter) |

**English and mixed-language vocabulary tests (3.2.10, R7).** Same format. They check that each word added in 3.2.10 passes only when the cited words support it.

| # | Category | Cook said | AI sentence | Expected |
|---|---|---|---|---|
| G59 | English vague amount, kept | Add some oil to the pan. | Add some oil to the pan. | **Pass** (*some* copied; `add`, oil and pan are in the cited words) |
| G60 | English vague amount, changed | Add some oil to the pan. | Add a little oil to the pan. | Fallback (`vague_mismatch:a little`) |
| G61 | Vague amount made precise | Add some oil to the pan. | Add 2 tablespoons of oil to the pan. | Fallback (`unsupported_quantity`) |
| G62 | Hinglish vague amount, fixed rendering | Thoda sa ghee daalo | Add a little ghee. · Add some ghee. | First: **pass** (*thoda sa* → "a little"). Second: fallback (`vague_mismatch:some`) |
| G63 | Large amount made small | Bahut saara paani daalo | Add a little water. · Add a lot of water. | Both: fallback (`vague_mismatch`). *bahut saara* has no fixed rendering in the MVP, so the cook's words are shown |
| G64 | English completion | Now add the chopped onions and cook until they become golden brown. | Add the chopped onions and cook until golden brown. · Add the chopped onions and cook them until they turn golden. | Both: **pass** (`add`, `cook`; *chopped* before onions in both; cue *until*; state golden; *they* and *turn* allowed) |
| G65 | English completion, state changed | Now add the chopped onions and cook until they become golden brown. | Add the chopped onions and cook until soft. | Fallback (`completion_state_mismatch`) |
| G66 | State without a completion cue | Cook the onions, they become golden. | Cook the onions until golden. | Fallback (`unsupported_completion`). *become golden* without *until / till / when / once* isn't a condition |
| G67 | Descriptor added | Add the onions. | Add the chopped onions. | Fallback (`unsupported_descriptor:chopped`) |
| G68 | Descriptor dropped | Add the chopped onions. | Add the onions. | Fallback (`dropped_descriptor:chopped`) |
| G69 | Descriptor changed | Add the chopped onions. | Add the sliced onions. | Fallback (`unsupported_descriptor:sliced`, `dropped_descriptor:chopped`) |
| G70 | Descriptor turned into an action | Add the chopped onions. | Chop the onions and add them. | Fallback (`out_of_vocabulary:chop`). *chopped* is a descriptor, not an action form, and *chop* isn't an allowed form of `cut` (§6.3.1) |
| G71 | Hindi descriptor | Kata hua pyaaz daalo | Add the chopped onions. · Add the onions. | First: fallback (`unsupported_descriptor:chopped`; a Hindi descriptor has no English rendering). Second: **pass** in the MVP, a stated limitation (O11) |
| G72 | Hinglish with English words | Chopped pyaaz daalo, golden brown hone tak bhuno | Add the chopped onions and *bhuno* them until golden brown. · Add the onions and sauté them until golden. | First: **pass** (*chopped* copied before pyaaz ↔ onions; cue *hone tak*; state golden; *bhuno* verbatim; order kept). Second: fallback (`dropped_descriptor:chopped`, `ambiguous_action_rendered:bhun`) |
| G73 | Vague duration | Thodi der pakao · Cook for a few minutes. | Cook for a few minutes. | With the first: fallback (`unsupported_duration`). With the second: **pass** (the same English phrase) |

**Acceptance criteria (grounding):**
- Every unacceptable example and every "Fallback" test above is replaced **by the deterministic checks alone**, without the verifier.
- Every acceptable example and every "Pass" test passes.
- No sentence in `recipe.json` with `by: "model"` lacks `utterance_ids`, cites a frame, or contains an action, number, manner word, heat word, duration, completion state, ingredient or piece of equipment that wasn't detected in its cited utterances.
- No translation is shown that fails the same checks.
- (3.2.10) G59–G73 give exactly the results above, with the verifier off. No English word added in 3.2.10 passes in an AI sentence unless the cited words support it as the row says.

#### 6.3.1 Action lexicon: cooking techniques are never merged (3.2.1)

**Principle:** one Hindi verb is sometimes translated by several English techniques (*bhunna* may be called sauté, roast, dry-roast or fry). **That doesn't make those techniques the same, and it doesn't make any one of them a safe translation.** So the lexicon follows four rules:

1. **Each cook-side form maps to exactly one action ID.** Each English form maps to exactly one action ID. Two techniques that differ (sauté vs roast, fry vs deep-fry, roast vs bake) are **never the same ID** and never share an English form.
2. **An ambiguous cook-side verb has no English rendering.** Its status is `retain`. An AI sentence or translation may only keep **the cook's own word**, in one of two ways (3.2.2):
   - **(a) verbatim:** the exact listed form found in the cited utterance, in the script the cook's words were transcribed in (Latin "bhuno", or Devanagari "भूनो");
   - **(b) table transliteration:** for a listed Devanagari form found in the cited utterance, **the single Latin rendering fixed for that exact form** in the retained-term table below (भूनो → *bhuno*).

   Anything else falls back to the cook's words. It may not add an English explanation of the technique.
3. **A match must be exact: no generalizing and no specializing.** AI wording may not be *more* specific than the cook (bhuno → sauté; fry → deep-fry; cook → bake) or *less* specific (deep fry → fry; sauté → cook). The listed English forms are complete. Anything not listed fails (G-D).
4. **Uncertain mappings are treated as `retain`** until a test shows they're reliable. The table records them.

**MVP action lexicon** (data file `lexicons/actions`; forms abbreviated; Devanagari forms included in the file):

| Cook-side forms (examples) | Action ID | Status | Allowed English forms in AI text | Notes |
|---|---|---|---|---|
| daal, daalo, daal do, daaliye, डालिए; *add* | `add` | reliable | add, put in | Not "pour" or "sprinkle", which are more specific |
| chala, chalaiye, chalate rahiye, hila; *stir* | `stir` | reliable | stir | |
| mila, milaiye, mix karo; *mix* | `mix` | reliable | mix, combine | |
| dho, dho lo; *wash* | `wash` | reliable | wash | Not "rinse" |
| bhigo, bhigo do; *soak* | `soak` | reliable | soak | |
| kaat, kaat lo; *cut* | `cut` | reliable | cut | Not chop, slice or dice (more specific) |
| kaddukas, ghis; *grate* | `grate` | reliable | grate | |
| pees, pees lo; *grind* | `grind` | reliable | grind | Not "blend" or "make a paste" |
| goondh; *knead* | `knead` | reliable | knead | |
| ubaal, ubaal aane do, उबाल; *boil* | `boil` | reliable | boil, bring to a boil | |
| dhak, dhakkan laga do; *cover* | `cover` | reliable | cover | |
| dhakkan hata do; *uncover* | `uncover` | reliable | uncover, remove the lid | |
| nikaal, nikaal lo; *take out* | `take_out` | reliable | take out, remove | |
| chhaan; *strain* | `strain` | reliable | strain | |
| chheel; *peel* | `peel` | reliable | peel | |
| N seeti lagwa do; *whistles* | `pressure_cook_whistles` | reliable | pressure-cook (only with the whistle count) | |
| pakao, pakaiye, pakne do; *cook* | `cook` | reliable (generic) | cook | Never simmer, fry, boil, bake or roast |
| garam karo; *heat* | `heat` | reliable | heat | "warm" is a temperature word (G-J) |
| tal, talo, tal lo, तलो; *fry* | `fry` | reliable | fry | Says nothing about oil depth. **Never** shallow-fry or deep-fry. |
| *shallow fry* (said in English) | `shallow_fry` | reliable (English only) | shallow-fry | "kam tel mein talo" is **`fry` + a vague oil amount**, not `shallow_fry` (uncertain mapping) |
| *deep fry* (said in English) | `deep_fry` | reliable (English only) | deep-fry | "zyada tel mein / doob ke talo" is **`fry`** (uncertain mapping) |
| *sauté* / *roast* / *bake* / *toast* / *simmer* / *steam* (said in English) | `saute` / `roast` / `bake` / `toast` / `simmer` / `steam` | reliable (English only) | the same word only | Six separate IDs. None is an allowed form of a Hindi verb. |
| bhun, bhuno, bhun lo, bhunte rahiye, भूनो | `bhun` | **retain** | none (keep *bhun/bhuno*) | Can mean sautéing in fat, dry-roasting, or browning. Which one depends on context the lexicon can't see. |
| sek, seko, sek lo, सेंको | `sek` | **retain** | none (keep *sek/seko*) | Toasting on a tawa, roasting over a flame, sometimes baking |
| tadka lagao, chhaunk, baghaar, तड़का | `tadka` | **retain** | none (keep *tadka*) | "temper" isn't listed. It's uncertain and region-dependent. |
| dum pe rakho, dum pe rakh do, dum do | `dum` | **retain** | none (keep *dum*) | Not "steam" or "slow-cook" |
| chadha do, chadhao | `chadha` | **retain** (uncertain) | none | "Put on the heat or stove" adds equipment |
| bana lo | `make` | reliable (generic) | make | |
| kar lo, kar do, aise karo | `do_generic` | reliable (generic) | do (it / this) | Never replaced by a specific action |
| bare *lagao*, *rakh do* with an unclear object | none | not mapped | none | No action is detected, so any AI action fails G-A and the sentence falls back |

**Detection:** a cook-side form counts only as a whole word or a listed multi-word phrase, after the same normalization as the parser (§6.4). If one utterance holds forms of **two different IDs that could be one action** (e.g. "bhun ke tal lo"), each is detected separately, and the AI sentence must keep both, in order (G-B, G-F).

**Retained-term transliteration table (3.2.2).** This is the minimum needed to close the Devanagari gap. It covers **only the Devanagari forms of the five `retain` IDs** (data file `lexicons/actions`, next to the forms). It isn't a general transliteration system: nothing outside this table is ever transliterated.

| Action ID | Devanagari form (exact, after normalization) | Fixed Latin rendering |
|---|---|---|
| `bhun` | भून · भूनो · भून लो · भूनिए · भूनते रहिए · भूनते रहो | bhun · bhuno · bhun lo · bhuniye · bhunte rahiye · bhunte raho |
| `sek` | सेंक / सेक · सेंको / सेको · सेंक लो / सेक लो · सेंकिए / सेकिए | sek · seko · sek lo · sekiye |
| `tadka` | तड़का · छौंक · बघार | tadka · chhaunk · baghaar |
| `dum` | दम पे रखो · दम पे रख दो · दम दो | dum pe rakho · dum pe rakh do · dum do |
| `chadha` | चढ़ा दो · चढ़ाओ | chadha do · chadhao |

Rules:
- **Code decides, not the model.** The model may write a kept word, but code accepts it only if, ignoring case, it **equals** the verbatim token or the table's rendering of a Devanagari token actually detected in the cited utterance. There's no fuzzy matching, and the model gets no credit for a "close" spelling ("bhoono" fails).
- **The exact token, the exact inflection.** The rendering must belong to the very token found. "भूनते रहिए" allows only *bhunte rahiye*, not *bhuno*: the inflection carries meaning (here, "keep doing it").
- **Normalization** is the parser's (§6.4: Unicode NFC, nukta variants equal, so तड़का = तडका). Spelling variants are listed explicitly (सेंको / सेको) rather than handled by rules.
- **No entry means no transliteration.** A Devanagari form not in the table (another inflection, a causative such as "भुनवा लीजिए", a misspelling) isn't detected as a `retain` action, so no AI action or kept word can be supported. The sentence falls back to the cook's complete original words (G-A, G-D).
- **Bare दम isn't listed.** It also means "breath" or "strength" ("dum laga ke"), so only the two cooking phrases are mapped.
- A kept word is **never followed or preceded by an English technique** ("*bhuno* (sauté)" fails), as in rule 2.

**Retained terms in the output:** an AI sentence or translation that keeps a cook's word records it in `retained_terms`, so it can be traced back to the exact source token (3.2.2):
`{"as_written": "bhunte rahiye", "source_token": "भूनते रहिए", "utterance": "u15", "via": "table"}`
`via` is `"verbatim"` or `"table"`. The UI shows `as_written` in italics, labelled "cook's word". No English gloss of the technique is generated.

**Technique regression tests (3.2.1).** Each is a unit test on a fixed cook utterance and a fixed AI sentence or translation. "Fallback" means the cook's own words are shown (or, for a translation, the translation is hidden).

| # | Area | Cook said | AI sentence / translation | Expected |
|---|---|---|---|---|
| G28 | Sauté vs roast | Pyaaz bhuno | Sauté the onions. | Fallback (`ambiguous_action_rendered:bhun`) |
| G29 | Sauté vs roast | Pyaaz bhuno | Roast the onions. | Fallback (`ambiguous_action_rendered:bhun`) |
| G30 | Sauté vs roast | Pyaaz bhuno | *Bhuno* the onions. | **Pass** (cook's word kept; `retained_terms: [{"as_written": "bhuno", "source_token": "bhuno", "via": "verbatim"}]`) |
| G31 | Sauté vs roast | Sauté the onions (said in English) | Roast the onions. · Cook the onions. | Fallback (`action_mismatch:roast`; `action_mismatch:cook`, a generalization). "Sauté the onions." passes. |
| G32 | Sauté vs roast | Kaju bhun lo | Dry-roast the cashews. | Fallback (`out_of_vocabulary:dry-roast`) |
| G33 | Fry family | Pakode tal lo | Fry the pakodas. | **Pass** |
| G34 | Fry family | Pakode tal lo | Deep-fry the pakodas. | Fallback (`more_specific_action:deep_fry`) |
| G35 | Fry family | Kam tel mein tal lo | Shallow-fry them. | Fallback (`more_specific_action:shallow_fry`). "Fry them." passes. |
| G36 | Fry family | Deep fry karna hai | Fry them. | Fallback (`action_mismatch:fry`, a generalization). "Deep-fry them." passes. |
| G37 | Fry family | Shallow fry karo | Deep-fry them. | Fallback (`action_mismatch:deep_fry`) |
| G38 | Fry family | Zyada tel mein talo | Deep-fry them. | Fallback (uncertain mapping → `fry`, so `more_specific_action:deep_fry`) |
| G39 | Roast vs bake | Oven mein pakao | Bake it in the oven. | Fallback (`more_specific_action:bake`). "Cook it in the oven." passes. |
| G40 | Roast vs bake | Roast the chicken in the oven (said in English) | Bake the chicken in the oven. | Fallback (`action_mismatch:bake`) |
| G41 | Roast vs bake | Bake karo | Roast it. | Fallback (`action_mismatch:roast`) |
| G42 | Roast vs bake | Roti seko | Bake the roti. · Toast the roti. | Fallback (`ambiguous_action_rendered:sek`). "*Seko* the roti." passes. |
| G43 | Several meanings | Tadka lagao | Temper the spices. | Fallback (`ambiguous_action_rendered:tadka`, `out_of_vocabulary:temper`) |
| G44 | Several meanings | Dum pe rakh do | Steam it. · Slow-cook it. | Fallback (`ambiguous_action_rendered:dum`) |
| G45 | Several meanings | Kadhai chadha do | Put the kadhai on the stove. | Fallback (`ambiguous_action_rendered:chadha`; `unsupported_equipment:stove`) |
| G46 | Several meanings | Bhun ke tal lo | Fry it. | Fallback (`dropped_action:bhun`) |
| G47 | Ambiguous wording | Ab ise laga do | Spread it. · Apply it. | Fallback (no action detected in the source; `unsupported_action`) |
| G48 | Ambiguous wording | Isko rakh do | Let it rest. · Set it aside. | Fallback (bare *rakh do* isn't mapped) |
| G49 | Translation | गाजर भूनो → translation "Sauté the carrots" | — | Translation **hidden**; original shown; *Needs checking* |
| G50 | Translation | Pakode tal lo → translation "Deep-fry the pakodas" | — | Translation hidden |
| G51 | Translation | Pyaaz bhuno → translation "*Bhuno* the onions" · Oven mein pakao → translation "Bake in the oven" | — | First **shown**; second **hidden** (`more_specific_action:bake`) |
| G52 | Devanagari only (3.2.2) | गाजर भूनो | "*Bhuno* the carrots." (the same for a translation) | **Pass**. Transliteration **permitted** (table: भूनो → *bhuno*); no fallback. Rule tested: a fixed, traceable mapping (`via: "table"`, `source_token: "भूनो"`). |
| G53 | Devanagari, exact inflection (3.2.2) | गाजर को घी में धीमी आंच पर भूनते रहिए | "*Bhuno* the carrots in the ghee on low heat." · "*Bhunte rahiye* the carrots in the ghee on low heat." | First: **fallback**. Transliteration not permitted for *bhuno*: it isn't the rendering of the token found (भूनते रहिए). Second: **pass**. Transliteration permitted; "keep doing it" is kept. Rule tested: the rendering must trace to the exact token and inflection, and meaning is kept, not normalized. |
| G54 | Latin Hinglish, verbatim only (3.2.2) | Pyaaz bhuno | "*Bhoono* the onions." | **Fallback**. No transliteration applies to a Latin source: the word must be copied verbatim (the pass case is G30). Rule tested: the model can't re-spell or normalize the cook's word. |
| G55 | Mixed script (3.2.2) | प्याज़ को bhuno, फिर tal lo | "*Bhuno* the onions, then fry them." · "Sauté the onions, then fry them." | First: **pass**. *bhuno* is verbatim Latin; *tal* → `fry` (reliable); प्याज़ ↔ onions through the ingredient lexicon; order kept. Second: **fallback** (`ambiguous_action_rendered:bhun`). Rule tested: each token is handled in its own script, with no technique made more specific. |
| G56 | Devanagari with no table entry (3.2.2) | गाजर भुनवा लीजिए | "*Bhunwa lijiye* the carrots." · "*Bhuno* the carrots." · "Roast the carrots." | All three: **fallback** to the cook's complete original sentence. Transliteration **not permitted**: the causative form isn't in the table, so no `retain` action is detected. Rule tested: no entry means no transliteration, and no guessing a nearby form. |
| G57 | Transliteration plus an invented technique (3.2.2) | रोटी सेंको | "*Seko* (toast) the roti." · "Toast the roti (*seko*)." · "*Seko* the roti." | First two: **fallback** (`ambiguous_action_rendered:sek`; an English technique sits next to the kept word). Third: **pass**. Transliteration permitted (सेंको → *seko*). Rule tested: a kept word never comes with an English technique. |
| G58 | Devanagari kept verbatim (3.2.2) | गाजर भूनो | "भूनो the carrots." | **Pass**. No transliteration needed (`via: "verbatim"`); no fallback. Rule tested: keeping the cook's own Devanagari token is always allowed when it's a listed form found in the cited utterance. |

**Lexicon checks** (run as tests on the data file):

| # | Check |
|---|---|
| L1 | Every cook-side form maps to exactly one action ID |
| L2 | Every English form maps to exactly one action ID. No two different IDs share an English form. |
| L3 | Every `retain` ID (`bhun`, `sek`, `tadka`, `dum`, `chadha`) has an empty English-forms list |
| L4 | The English technique words *sauté, roast, bake, toast, fry, shallow-fry, deep-fry, simmer, steam, dry-roast, temper, slow-cook* are never allowed forms of a Hindi or Hinglish ID, except *fry* for `tal` |
| L5 | Each technique row in the table above has at least one test in G28–G58 |
| L6 (3.2.2) | Every Devanagari form of a `retain` ID in the lexicon has **exactly one** Latin rendering in the retained-term table, and every table entry is a lexicon form of that same ID. The table has no entries for any other ID. |
| L7 (3.2.2) | No Latin rendering is shared by two different IDs. No rendering equals an English technique word from L4 or any English allowed form. |
| L8 (3.2.10) | No preparation descriptor (*chopped, sliced, diced, minced, crushed, mashed*) is a cook-side form or an allowed English form of any action ID, and no allowed English action form is a descriptor. Participles of listed action verbs (*grated, peeled, boiled, soaked, fried, roasted*) aren't descriptors in the MVP: they stay out of the vocabulary |
| L9 (3.2.10) | The vague-amount rendering table (§6.4) gives each listed cook-side vague form exactly one English phrase. No phrase contains a number or a number word, and *some* isn't the rendering of any Hindi form |
| L10 (3.2.10) | Each English completion cue and English state form maps to exactly one state (*golden brown* → golden), and no state form is an action form |

**Acceptance criteria (techniques):** G28–G58 and L1–L10 (L8–L10 added in 3.2.10) pass using the deterministic checks only, without the verifier. No `recipe.json` sentence or shown translation contains an English technique word whose action ID wasn't detected in its cited utterance.

### 6.4 Spoken quantity parser (new in 3.1)

A deterministic parser in `spoken_quantity.py` reads the cook's own words: `quantity_as_spoken`, or the cited utterance. It's used for recipe quantities (§7.4), the grounding checks (§6.3) and the translation number check (§6.2). It **never rewrites or transliterates** the original. It returns:

```json
{"as_spoken": "डेढ़ कप", "type": "exact", "value": 1.5, "min": null, "max": null,
 "unit_as_said": "कप", "unit": "cup", "unit_kind": "measure", "qualifier": null}
```

| `type` | Meaning | What the recipe does |
|---|---|---|
| `exact` | A definite amount, possibly with a fraction word | `recipe_quantity.kind = spoken` with the normalized value **and** the original phrase |
| `approximate` | A definite amount with a hedge (*lagbhag, about, around, kareeb*) | `spoken`, with qualifier "about" |
| `range` | Two adjacent amounts (*teen-chaar*, *1 se 2*) | `spoken`, shown as a range |
| `vague` | No amount (*thoda sa, swaad anusaar, andaaz se*) | `not_estimable`; **the phrase is kept**; no number |
| `ambiguous` | Could be read in more than one way | `not_estimable`; the phrase is kept; added to *Needs checking* |
| `none` | Not a quantity (a verb, an idiom, a duration or a serving count) | Ignored as a quantity. Durations go to the step's `details` (§6.3). **Serving counts produce no field:** working out servings for the whole recipe is deferred until after the MVP (3.2). The parser returns `none` with `reason: "serving_count"`, so a serving count is never mistaken for an ingredient amount. The utterance stays in the transcript (usually classed `context`), word for word. |

**Unit handling:** the unit is kept as said and never converted. `unit_kind` is `metric` (g, kg, ml, litre), `measure` (cup, teaspoon, tablespoon, said in English or Hindi), `household` (*chammach, katori, glass, mutthi, chutki*: the UI notes "household measure; size not standardized"), or `count` (*do pyaaz*, two onions). For a cup, the existing "Cup as said; size not confirmed" note stays.

**Matching rules:** lowercase; Unicode-normalize Devanagari, treating nukta variants (ढ़/ढ) as equal; hyphens, spaces and "se" between numbers count as range separators. "do", "ek", "saat" and "paav" have **context guards** (see the false positives below).

**English forms (3.2.10, R7).** Only these are added. Any other English form stays unknown and fails safe (`ambiguous`, A10).
- **Vague:** *some, a little, a bit, a little bit, a few, a lot (of), lots of, plenty of, a handful (of), to taste, as needed, as required* → `vague`. The phrase is kept and never becomes a number (Q36–Q40, Q43).
- **"a" or "an" as one:** only directly before a unit word or an ingredient-lexicon word, optionally with a size word (*a cup of milk, an onion, a medium onion*) → `exact` 1 (Q42). Never before *little, bit, few, lot, handful, while, minute(s)* or a heat phrase (*a medium flame*) (Q37–Q40, N11, N12, N14), and never before a word that isn't a unit or an ingredient (*a bunch of*, A7).
- **"a pinch"** is one pinch, the same household unit as *ek chutki* (Q15, Q41). *chutki bhar* stays vague (Q33).

**Vague-amount rendering table (3.2.10).** The only English renderings G-H accepts for a vague phrase the cook said in Hindi or Hinglish. A vague phrase not listed here has no rendering: an AI sentence must copy the cook's own English phrase or fall back.

| Cook-side vague forms | Fixed English rendering |
|---|---|
| thoda, thoda sa, thodi si, thoda-sa, थोड़ा सा, थोड़ी सी | a little |
| thoda aur, aur thoda, थोड़ा और | a little more |
| swaad anusaar, swad anusar, taste ke hisaab se, स्वादानुसार | to taste |

### 6.5 Test cases for the spoken quantity parser

Each row is a required unit test. The variants in a row must all give the same result.

**Fractions and multiples**

| # | Spoken forms (variants) | Expected | Type | Notes |
|---|---|---|---|---|
| Q1 | aadha cup · adha cup · aadhaa cup · आधा कप · half cup · ½ cup · 1/2 cup | 0.5 cup | exact | |
| Q2 | dedh cup · derh cup · dedh kap · डेढ़ कप · डेढ कप | 1.5 cup | exact | Nukta variant |
| Q3 | dhai chammach · dhaai chammach · adhai chammach · ढाई चम्मच | 2.5 chammach (household) | exact | |
| Q4 | sava kilo · sawa kilo · savaa kilo · सवा किलो | 1.25 kg | exact | *sava* alone = 1¼ |
| Q5 | sava do cup · सवा दो कप | 2.25 cup | exact | *sava* + n = n + ¼ |
| Q6 | paune do cup · pone do cup · पौने दो कप | 1.75 cup | exact | *paune* + n = n − ¼ |
| Q7 | paune kilo · पौने किलो | 0.75 kg | exact | *paune* + a unit with no number = ¾ |
| Q8 | saadhe teen cup · sade teen · साढ़े तीन कप | 3.5 cup | exact | *saadhe* + n = n + ½ (n ≥ 3) |
| Q9 | paav kilo · pav kilo · पाव किलो | 0.25 kg | exact | Only with a unit; see N4 |
| Q10 | dhai sau gram · ढाई सौ ग्राम · 250 gram · 250 gm · 250g | 250 g | exact | *sau* = ×100 |
| Q11 | dedh sau ml · डेढ़ सौ एमएल | 150 ml | exact | |

**Whole numbers, units, and Hindi mixed with English**

| # | Spoken forms | Expected | Type | Notes |
|---|---|---|---|---|
| Q12 | do cup doodh · 2 cup milk · दो कप दूध · two cups milk | 2 cup | exact | Ingredient after the unit |
| Q13 | ek chammach haldi · 1 spoon haldi · एक चम्मच हल्दी | 1 chammach (household) | exact | |
| Q14 | half teaspoon jeera · aadha teaspoon jeera · आधा टी-स्पून जीरा | 0.5 teaspoon | exact | |
| Q15 | do pinch hing · ek chutki hing · एक चुटकी हींग | 2 pinch · 1 pinch (household) | exact | A counted pinch is a number of household units |
| Q16 | do pyaaz · teen tamatar · ek nimbu · दो प्याज़ | 2 / 3 / 1 (count) | exact | |
| Q17 | ek medium size pyaaz | 1 (count), size "medium" as said | exact | "medium" here describes size, not heat |
| Q18 | ek inch adrak · एक इंच अदरक | 1 inch | exact | |
| Q19 | ek katori dahi · एक कटोरी दही | 1 katori (household) | exact | |
| Q20 | lagbhag do cup · about 2 cup · करीब दो कप | 2 cup, qualifier "about" | approximate | |

**Ranges**

| # | Spoken forms | Expected | Type | Notes |
|---|---|---|---|---|
| Q21 | teen-chaar mirchi · teen chaar mirchi · 3-4 mirchi · तीन-चार मिर्च | 3–4 (count) | range | |
| Q22 | do-teen chammach · 2-3 spoon | 2–3 chammach | range | |
| Q23 | ek-do · ek do lehsun (in a quantity position) | 1–2 (count) | range | Only when followed by an ingredient or unit; otherwise see A3 |
| Q24 | 1 se 2 cup · do se teen cup · एक से दो कप | 1–2 cup · 2–3 cup | range | "se" = to |
| Q25 | dedh-do cup · डेढ़-दो कप | 1.5–2 cup | range | |
| Q26 | chaar-paanch · paanch-chhe | 4–5 · 5–6 | range | Adjacent numbers only |

**Vague: no number is ever produced**

| # | Spoken forms | Expected | Type |
|---|---|---|---|
| Q27 | thoda sa · thoda · thodi si · thoda-sa · थोड़ा सा · थोड़ी सी | phrase kept | vague |
| Q28 | thoda aur · aur thoda · थोड़ा और | phrase kept; also flags "more added" | vague |
| Q29 | swaad anusaar · swad anusar · taste ke hisaab se · स्वादानुसार · as per taste | phrase kept ("to taste") | vague |
| Q30 | andaaz se · andaze se · अंदाज़ से | phrase kept ("by estimate") | vague |
| Q31 | jitna chahiye · zarurat ke hisaab se | phrase kept | vague |
| Q32 | bahut saara · zyada · kaafi · बहुत सारा | phrase kept | vague |
| Q33 | chutki bhar · mutthi bhar (no number) | phrase kept | vague |
| Q34 | ek-aadh · ek aadh | phrase kept ("one or so") | vague (deliberately not turned into 1–2) |
| Q35 | das-bees | phrase kept ("ten or twenty", meaning "some") | vague (not adjacent numbers) |

**False positives: must return `none`, so they're never read as a quantity**

| # | Spoken form | Expected | Rule |
|---|---|---|---|
| N1 | namak daal do · kar do · rakh do · mila do · chala do · nikaal do | none | *do* straight after a verb stem is the verb "do/give", not "two" |
| N2 | ek baar · ek taraf · ek dum · ek saath · ek din | none | *ek* + these words is an idiom |
| N3 | ke saath · saath mein · sath me | none | *saath/sath* means "with"; only *saat* + a unit or ingredient is 7 |
| N4 | pav bhaji · pav ke saath serve karo | none | *pav/paav* with no following unit is bread |
| N5 | aadha pak jaaye · half boil | none | *aadha/half* + a verb or state is a state |
| N6 | medium flame · tez aanch | none (a heat detail) | Heat words aren't quantities |
| N7 | do minute pakao · 2-3 minute · teen seeti | none (a **duration**, sent to the step's `details`) | Time units and whistles |
| N8 | 4 log ke liye · chaar logon ke liye · चार लोगों के लिए | none, `reason: serving_count`; **no value is stored anywhere in `recipe.json`** (3.2: servings deferred) | *log/logon ke liye* = servings, not an ingredient amount |
| N9 | ek do teen... (counting aloud) | none | A run of numbers with no unit or ingredient |
| N10 | number one recipe · 100% pure | none | No unit or ingredient follows |

**Ambiguous: keep the phrase, flag it, don't guess a number**

| # | Spoken form | Expected | Reason |
|---|---|---|---|
| A1 | aadha-aadha cup | ambiguous | "Half a cup each", which depends on context |
| A2 | do-do chammach | ambiguous | "Two spoons each" |
| A3 | ek do (with no unit or ingredient next to it) | ambiguous | Could be "1–2", counting aloud, or "ek … do" (verb) |
| A4 | paune (with no unit or number) | ambiguous | |
| A5 | ek cup se thoda kam | ambiguous; phrase kept | "A bit less than a cup": an amount plus a vague adjustment |
| A6 | Transcribe output with a number inside an unclear phrase (word confidence below 0.6) | ambiguous + "may be misheard" | Low confidence from the speech recognizer |

**English forms (3.2.10, R7): required rows**

| # | Spoken forms (variants) | Expected | Type | Notes |
|---|---|---|---|---|
| Q36 | some · some oil · some salt | phrase kept | vague | Never 1, and never rewritten as "a little" |
| Q37 | a little · a bit · a little bit · little bit | phrase kept | vague | The *a* guard: never 1 |
| Q38 | a few · a few cloves · few | phrase kept | vague | Never 3 or a range |
| Q39 | a lot · a lot of · lots of · plenty of | phrase kept | vague | |
| Q40 | a handful · a handful of peanuts · handful of | phrase kept | vague | Like *mutthi bhar* (Q33) |
| Q41 | a pinch · a pinch of hing | 1 pinch (household) | exact | Like *ek chutki* (Q15) |
| Q42 | a cup of milk · one cup milk · a teaspoon of salt · an onion · a tomato · a medium onion | 1 cup · 1 teaspoon · 1 (count), size "medium" as said | exact | *a / an* is 1 only before a unit or ingredient word |
| Q43 | to taste · salt to taste · as needed · as required | phrase kept | vague | *as per taste* is Q29 |
| N11 | some time · for some time · a while · for a while · thodi der | none | none | A vague duration, not an amount (G-I) |
| N12 | a minute · a few minutes · one minute | none (a duration, as N7) | none | Time units |
| N13 | one by one · ek-ek karke | none | none | How things are added, not how much |
| N14 | on a medium flame · a high flame · a low heat | none (heat) | none | The *a* guard; N6 |
| A7 | a bunch of coriander · a packet of cream | phrase kept; *Needs checking* | ambiguous | *bunch* and *packet* aren't units, and a packet's size isn't known |

**Acceptance criteria (parser):** every row above passes, with every variant in a row giving the same result. On the hand-typed Hinglish reference transcript (§6.1), every quantity expression is classified as it was labeled by hand, with **zero valid spoken quantities wrongly classed as `vague`, `none` or `ambiguous`** (target, estimate). Any new kind of expression found in a test clip is covered before the demo by an independently authored synthetic row, never by the clip's phrase or an edited version of it (§12.10, D4). A check against a transcript of an external video runs before that video's cutoff, and neither the transcript nor the result is kept (U5). The same check on an independently authored synthetic transcript may be kept. (3.2.10) Q36–Q43, N11–N14 and A7 pass in the same way, and no English form added in 3.2.10 ever gives a number unless its row says `exact`.

### 6.6 ASSEMBLING (code only)

Merges utterances, segments and, when present, the frame manifest and visual results into `recipe.json` (§9). It runs the **grounding checks** (§6.3) and the **spoken-quantity parser** (§6.4), applies the timestamp model (§7.3) and the quantity rules (§7.4), builds the per-step `details` (stated or not stated), `gaps` and `warnings`, and sets `DONE`. All of these are deterministic, so running ASSEMBLING again on the same inputs gives the same `recipe.json`. **With visuals off or degraded, this is the speech-only recipe, which is the MVP.**

**Titles (3.2.10, R6).** Built by code after grounding. The model's wording is never used as a title.
- **Step title:** take the step's first instruction sentence with `by: "model"` and `grounding: "passed"`. Code uses the actions and ingredients grounding already detected in it, with their positions; it doesn't interpret the sentence again. The title is that sentence's **first action**, plus **one ingredient** only if it's in that action's object phrase (tightened in the 3.2.10 review):
  - The action is the action ID's first allowed English form (§6.3.1; `add` → "Add", `take_out` → "Take out"). For a `retain` action, it's the `as_written` value already recorded in that sentence's `retained_terms`, exactly as written there (Latin or Devanagari), shown in italics. It's never translated or replaced by an English technique.
  - The object phrase is the words straight after the action, as long as each one is an article (*the, a, an*), a number or quantity word, a unit, *of*, a preparation descriptor, or part of an ingredient-lexicon entry. Anything else ends it: punctuation, *and*, a preposition (*on, in, to*), a pronoun, a heat, time or completion word, or another action.
  - The ingredient is the first ingredient match in that phrase: the longest lexicon entry G-L matched, exactly as written in the sentence. A compound name (*garam masala*, *green chillies*) is never shortened or split. Quantity words and descriptors are left out.
  - With no ingredient in the object phrase, the title is the action alone ("Stir"). Only one ingredient is used, even when the sentence names several.
  - Examples: "Add some oil to the pan." → "Add oil". "*Bhuno* the onions." → "*Bhuno* onions". "Keep stirring on low heat until the carrots turn soft." → "Stir" (*on* ends the object phrase, so *carrots* isn't used).
- **"Step n"** whenever the title would be uncertain: no sentence in the step passed grounding; the first passed sentence's first action is `do_generic`; it holds a negation, condition or option cue (§6.3; such sentences normally fall back anyway); grounding's record for it has no action positions; and in the deterministic fallback.
- A title never adds an action, ingredient, quantity or cooking condition. It never holds a number, quantity, duration, heat, manner, completion, order word, descriptor or anything seen. It's a label, not evidence; the step's sentences carry the badges.
- **Recipe title:** the model's `dish_name_as_spoken`, exactly as it appears in the cited utterance and in that utterance's script; `title_utterance` records which utterance. If there's none, or it isn't found exactly, the title is **"Recipe from this video"**. It's never a translation or a name the cook didn't say.
- The same inputs give the same titles, so ASSEMBLING stays deterministic.

**Title tests (3.2.10).** Unit tests on fixed `segments.json` and grounding results.

| # | Input | Expected | What it proves |
|---|---|---|---|
| ST1 | The research example: u1 "Add some oil to the pan."; the model output also carries a step title "Heat oil" | Title "Add oil". "Heat" appears nowhere in `segments.json` or `recipe.json` | The model's title is ignored, and a title can't add an action |
| ST2 | Every sentence in step 2 fell back (`by: "cook"`) | "Step 2" | No title without a checked sentence |
| ST3 | First passed sentence "*Bhuno* the onions." (`as_written: "bhuno"`) · "भूनो the carrots." | "*Bhuno* onions" · "भूनो carrots" | A kept cook's word is reused exactly; no English technique appears |
| ST4 | First passed sentence "Add the milk and cook it." | "Add milk" | Only the first action and first ingredient; nothing combined across sentences |
| ST5 | First passed sentence "Now do it like this." | "Step n" | A generic action doesn't make a title |
| ST6 | First passed sentence "Keep stirring on low heat until the carrots turn soft." | "Stir" | No manner, heat or completion words in titles, and no ingredient from outside the action's object phrase (changed in the 3.2.10 review; was "Stir carrots") |
| ST7 | `dish_name_as_spoken` "gajar ka halwa" with u2 "आज हम गाजर का हलवा बनाएंगे" · the same with u2 "aaj gajar ka halwa banayenge" · a dish name found in no utterance ("Carrot pudding") | "Recipe from this video" · "gajar ka halwa" (`title_utterance: "u2"`) · "Recipe from this video" | The recipe title is only the cook's exact phrase, in her script |
| ST8 | ASSEMBLING run twice on the same inputs; and the deterministic fallback | Identical titles; fallback titles "Step 1", "Step 2", … | Determinism; titles need no model |
| ST9 (3.2.10 review) | Several ingredients: "Add the cumin, salt and turmeric." · "Add 2 cups of milk and the sugar." | "Add cumin" · "Add milk" | One ingredient only; no list and no quantity |
| ST10 (3.2.10 review) | Compound names, both entries in the test lexicon: "Add the garam masala." · "Add the chopped green chillies." | "Add garam masala" · "Add green chillies" | The whole entry is used, never "Add masala" or "Add chillies"; the descriptor is left out |
| ST11 (3.2.10 review) | No ingredient in the object phrase: "Stir it." · "Cook until golden brown." · "Stir and add the onions." | "Stir" · "Cook" · "Stir" | The action alone. An ingredient that belongs to another action isn't attached |
| ST12 (3.2.10 review) | Several actions: "Peel the potatoes and boil them." · "Add the onions and *bhuno* them." | "Peel potatoes" · "Add onions" | Only the first action and its own object; nothing from the second action |
| ST13 (3.2.10 review) | Kept Hindi actions: cited "प्याज़ भूनो", sentence "*Bhuno* the onions." (`as_written: "bhuno"`, the fixed Latin rendering, §6.3.1) · sentence "*Bhuno* it." | "*Bhuno* onions" · "*Bhuno*" | The kept word is reused exactly as recorded; never "Sauté", "Roast" or "Fry" |
| ST14 (3.2.10 review) | No usable sentence: (a) every model sentence in step 3 fell back; (b) a fixture marks "Don't add water." as passed (a defensive case); (c) the first passed sentence's grounding record has no action positions | "Step 3" in each case | When the title would be uncertain, it's "Step n" |
| ST15 (3.2.10 review) | Titles for every passing sentence in G1–G73 and E2E1 | Each title's action was detected in its source sentence and is shown as its first allowed English form or the kept cook's word; its ingredient, if any, is a substring of the sentence; it holds no number, unit, quantity word, heat, time, completion, manner, order word, descriptor or seen claim | A title can't add an action, ingredient, quantity or cooking condition |

**End-to-end English test E2E1 (3.2.10 review correction).** One synthetic English video's path through code: transcript → segmenting → grounding → quantity parsing → `recipe.json`. It runs offline with the stub model of §8.1, so it needs no model access. It is specified, not written or run.

- **Input:** an independently authored synthetic Transcribe JSON (language `en`), typed for this test with invented word times (§12.10, D4). Its five utterances, in order: u1 "Add some oil to the pan." · u2 "Add a little salt." · u3 "Add a few chopped onions." · u4 "Cook until golden brown." · u5 "Add a cup of milk."
- **Segmenting:** part 1 (utterances) is real code. Part 2 is the stub, which returns a fixed `SegmentationResult`: step 1 (u1, u2), step 2 (u3, u4), step 3 (u5); ingredients oil (u1, "some"), salt (u2, "a little"), onions (u3, "a few") and milk (u5, "a cup"); no dish name. It runs three times, with the same steps and ingredients and different sentences. Grounding, the parser and ASSEMBLING are real code.

| Sentence | Run A (faithful) | Run B | Run C |
|---|---|---|---|
| Step 1, citing u1 | "Add some oil to the pan." → **pass** | "Add a little oil to the pan." → fallback (`vague_mismatch:a little`) | "Add 1 tablespoon of oil to the pan." → fallback (`unsupported_quantity`) |
| Step 1, citing u2 | "Add a little salt." → **pass** | "Add salt to taste." → fallback (`vague_mismatch:to taste`) | "Add a pinch of salt." → fallback (`unsupported_quantity`) |
| Step 2, citing u3 | "Add a few chopped onions." → **pass** | "Chop the onions and add them." → fallback (`out_of_vocabulary:chop`) | "Add the onions." → fallback (`dropped_descriptor:chopped`) |
| Step 2, second sentence | "Cook until golden brown." citing u4 → **pass** | "Cook until soft." citing u4 → fallback (`completion_state_mismatch`) | "Add the chopped onions and cook until golden brown." citing u3 only → fallback (at least `unsupported_action:cook` and `unsupported_completion`) |
| Step 3, citing u5 | "Add a cup of milk." → **pass** | "Add 1 cup of milk." → **pass** (the same value: *a cup* is 1 cup, Q42) | "Add a cup of milk and cook until thick." → fallback (at least `unsupported_action:cook` and `unsupported_completion`) |

Expected in every run:
- **The cook's words:** every utterance's text and speech times in `recipe.json` equal the fixture's exactly. Every fallback sentence is `by: "cook"` with its utterance's exact text. **The test fails if any sentence marked fallback passes.** A readability problem is never fixed by loosening a check.
- **Quantities** come from the parser and the cook's words, never from the sentences, so they're the same in all three runs. Oil "some", salt "a little" and onions "a few" are each `vague`: the phrase is kept, no number is given, and the recipe quantity is `not_estimable` with the phrase (§7.4). Milk "a cup" is 1 cup, kind `spoken`, with the unit kept as said and not converted.
- **Descriptors:** *chopped* stays a word before onions. No sentence, title or step in `recipe.json` has a `cut` action or the word *chop*, in any run.
- **Completion:** step 2's *Done when* is `stated` from u4 ("golden brown") in every run, because per-step details come from the step's utterances (§6.3), using the English cues added in 3.2.10. Steps 1 and 3 show *Done when: not stated*, Run C included, because "until thick" was never said. *Time* and *Heat* are `not_stated` in every step: the transcript gives no time or heat.
- **Titles** (§6.6): Run A "Add oil", "Add onions", "Add milk". Run B "Step 1", "Step 2", "Add milk". Run C "Step 1", "Step 2", "Step 3". The recipe title is "Recipe from this video".
- **Determinism:** running the same input twice gives the same `recipe.json`, apart from any field that records when it was built.

---

## 7. Pipeline stages: the visual enhancement

Controlled by the `VISUALS_ENABLED` environment variable. When it's off, `SEGMENTING` goes straight to `ASSEMBLING`.

### 7.1 EXTRACTING_FRAMES

1. Download `sources/{id}/video` with `IfMatch=source_etag`. Reuse `probe.json`. (3.2.12) `frames.json` records that `source_etag`, so the vision eligibility check can tie the frames to the object the provenance check hashed (§8.2). (3.2.13) The download response's `Last-Modified` must also equal `source_last_modified` (§5.7); if it doesn't, visuals are `unavailable`.
2. **Search window for each step:** `[speech_start − 6 s, next step's speech_start + 3 s]`, clamped to the video. This is only where frames are taken from; it says nothing about when the action happens.
3. **Frame plan** (estimates): at most 8 frames per step, at most 150 per job, at most 25 steps analyzed. Frames closer than 3 s are merged.

   | Role | Time | Why |
   |---|---|---|
   | `before` | window start | Gives an observation **before** the action, so the start can be bounded |
   | `cue` | each cue word + 1 s | The cook is showing something |
   | `fill` | evenly spaced, gaps of about 10 s or less, widening for long steps up to the cap | Gives boundary observations and catches silent actions |
   | `end` | window end − 2 s | The finished state; gives an observation **after** the action, so the end can be bounded |

4. **Extract** each frame on its own **by time in seconds** (correct for variable frame rate), with automatic rotation:
   `ffmpeg -ss <t> -i video -frames:v 1 -vf scale=768:-2 -q:v 4 -y out.jpg`. Clamp `t` to `[0, duration − 0.25]`. Run 4 at a time, each with a 20 s timeout.
5. **Frame timestamps:** the manifest stores the time that was asked for. With input seeking, FFmpeg returns the frame shown at or just after that time, so the true time is within about one frame interval (roughly 33–42 ms at 24–30 fps) **(verify for variable-frame-rate phone video)**. That's negligible compared with the gaps between frames, and the schema calls these "sampled times".
6. **Check:** the file exists and is larger than about 2 KB. If not, retry once at `t − 0.5 s`. If that also fails, record `status: "missing"` with a reason and carry on. Write `frames.json` last.
7. **Degrade:** if the video can't be decoded at all, `visuals_status = unavailable` and the job advances to `ASSEMBLING`. It never fails.

### 7.2 ANALYZING_VISUALS (one bounded vision agent per step; changed in 3.2.10)

Each step whose `visuals/step-NN.json` doesn't exist yet gets one fresh vision agent (3 at a time, with the continuation check; §8.1). (3.2.12) Before each agent is built, the job's eligibility is verified again, independently of `SEGMENTING` (§8.2). A step that fails the check is `unavailable` and makes no call. The agent has no custom tools and makes at most 2 model calls: the first answer and one structured-output repair. The input is the step's instruction sentences, the original utterances plus translations, the ingredients used in the step with their quantities as spoken, and **only frames with status `ok`**, each labeled with its ID and its time relative to the step. (3.2.10) Nothing else: no other step's content or frames, no job ID, no S3 key, no absolute time.

The output, the agent's structured output, checked with the existing Pydantic model (`StepVisuals`, the fields of the former `record_step_visuals` tool):

```json
{
  "frame_states": [
    {"frame": "s3-f1", "action": "absent"},
    {"frame": "s3-f2", "action": "present"},
    {"frame": "s3-f3", "action": "unclear", "note": "steam hides the pan"}
  ],
  "action_label_confidence": "medium",
  "observations": [
    {"text": "Carrots look softened and darker orange", "frames": ["s3-f6"], "confidence": "high", "unspoken": false},
    {"text": "The flame is turned down", "frames": ["s3-f4"], "confidence": "medium", "unspoken": true}
  ],
  "count_observations": [
    {"item": "cashew pieces", "ingredient": "cashews", "count": 6, "frame": "s7-f3",
     "being_added": true, "all_items_distinct": true, "confidence": "high"}
  ],
  "view_breaks": [
    {"between": ["s7-f3", "s7-f4"], "kind": "camera_cut", "note": "Shot changes from pan to cook's face"}
  ],
  "more_added_signs": [],
  "measurements": [
    {"ingredient": "sugar", "reference_type": "marked_measuring_cup", "reference_frames": ["s3-f5"],
     "reading": "Filled to roughly two-thirds; the top marking is partly hidden by the hand",
     "min": 0.5, "max": 0.75, "unit": "cup", "confidence": "medium"}
  ],
  "not_estimable": [{"ingredient": "ghee", "reason": "Poured straight from the jar; no measuring tool visible"}],
  "not_visible": ["the heat setting on the stove"]
}
```

The model **labels frames and describes them**. It never gives times, interval boundaries, recipe quantities or evidence kinds. Code works all of those out. Any frame in `frame_states` it leaves out counts as `unclear`. Frame IDs it invents are discarded.

New in 3.1:
- **`count_observations`**: **one entry per frame**, and the model counts only what's visible **in that frame**. The prompt says: "Count only what you can see in this frame. Do not estimate a total for the recipe."
- **`view_breaks`**: camera cuts, an obstructed view, or the pan going out of shot between two adjacent frames.
- **`more_added_signs`**: anything suggesting more of the ingredient was added than was counted (a second handful, a container still being emptied in the last frame).

These are the inputs to the conditions in §7.4. If the model leaves `view_breaks` empty, that is **not** proof that nothing was cut. Code adds its own checks, also in §7.4.

### 7.3 Timestamp model: four kinds of time

| Kind | Fields | Meaning | Certainty |
|---|---|---|---|
| **Speech time** | `speech_start`, `speech_end` (step and utterance) | When the words were spoken | **Copied unchanged** from Transcribe's word times. Never adjusted. |
| **Sampled frame time** | `frames[].t`, `frame_states[].t` | When a frame was taken and what the model saw in it | **Observed.** The time is accurate to about one frame (§7.1). The present/absent label is the model's judgment, with its confidence. |
| **Seen span** | `action.first_seen`, `action.last_seen` | Times of the first and last frames labeled `present` | Observed sample times, **not** boundaries |
| **Boundary interval** | `action.start_between: [after, at_or_before]`, `action.end_between: [at_or_after, before]` | The action **started** after the last `absent` frame and at or before the first `present` frame, and **ended** at or after the last `present` frame and before the next `absent` frame | **Estimated interval.** Either side can be `null`, meaning **unknown**. |

**How code computes the boundary intervals** (deterministic, using real frame times, so uneven gaps between frames are handled automatically):
- Only frames labeled `present` or `absent` count as observations. `unclear` and `missing` frames are skipped, so they **widen** the interval rather than inventing a boundary.
- `start_between = [t of the last absent frame before first_seen, first_seen]`. If there's no earlier `absent` frame, the lower bound is `null` ("already happening in the first usable frame; start not observed").
- `end_between = [last_seen, t of the first absent frame after last_seen]`. If there's no later `absent` frame, the upper bound is `null` ("still happening in the last usable frame, or the frame after it is missing").
- `absent` frames *between* `present` ones (a hand leaving the shot while stirring) are kept in `frame_states` and shown as "seen on and off". They aren't treated as boundaries.
- No `present` frames: `action.status = "not_observed"`. Visuals not run or degraded: `action.status = "not_analyzed"`. Either way, no interval.
- The interval says nothing about speech. The ghee can be mentioned at 83.4 s and first seen being poured at 96.0 s.

**Deferred (3.2.10 review correction, B9): tightening a boundary by bisection.** It isn't part of the MVP or the hackathon plan. No midpoint frame is extracted for refinement, no frame has `role: "refine"`, and no vision-model question is asked to refine a boundary. The boundary intervals above, computed from the sampled frames (§7.1), are the MVP approach: an interval is only as narrow as the usable frames on either side of it allow, and the timing block shows it as an estimated interval. Bisection is recorded only as a possible post-MVP enhancement: code would choose each midpoint time and ask one present-or-absent question per round (3 rounds would narrow a boundary by up to 8 times). It would need its own design revision, with its own model-call budget, cutoff checks and tests. It has **no** code, model call, budget, test or schedule item in this plan (§8.1, §15).

### 7.4 Quantity rules (code-enforced, strict)

**Principle:** a frame observation is a fact about **that frame**. A recipe quantity is a claim about **what the recipe requires**. They are kept separate. The first only becomes the second under the strict conditions below. **If the evidence isn't enough, the answer is `not_estimable`.**

Each time an ingredient is used, it gets **one recipe-level quantity**, decided in this order:

| Order | Kind | Required evidence (all must hold) | Shown as |
|---|---|---|---|
| 1 | **`spoken`** | The cook said an amount in an utterance referenced for this ingredient, and the **spoken-quantity parser** (§6.4) classes the cook's original phrase as `exact`, `approximate` or `range`. If it's `vague` or `ambiguous`, the result is `not_estimable` with the phrase kept (ambiguous ones are also added to *Needs checking*). It's **never** forced to a number. Units are kept **as said**: "cup", "katori", "chammach" and "glass" are **not converted**. Household units get a note: "household measure; size not standardized". | "2 cups (दो कप): said by the cook" · "1½ cups (डेढ़ कप): said by the cook" · "3–4 (तीन-चार): said by the cook" |
| 2 | **`observed`** (recipe-level; **off in the MVP**, behind `OBSERVED_QUANTITY_PROMOTION=false`) | **All six promotion conditions P1–P6 below hold.** | "3 green chillies: seen being added; the whole addition was visible (the cook didn't say an amount)" |
| 3 | **`estimated`** | A **calibrated reference** from the allow-list, visible in the cited frame: `marked_measuring_cup`, `marked_measuring_jug`, or a `marked_measuring_spoon` (size printed on it, or clearly part of a labeled set). A reading is given as a **range** (`min < max`) in the reference's unit, with confidence `medium` or `high`. | "≈ ½–¾ cup: estimated from a marked measuring cup (frame at 2:42)" |
| 4 | **`not_estimable`** | **Anything else: this is the default.** The original phrase is kept (`as_spoken`, e.g. "थोड़ा सा / a little"). Any frame observation goes in `seen` without becoming a quantity. | "A little (थोड़ा सा). The amount can't be determined from the video." |

**References that never count as calibration:** ordinary spoons, ladles, katoris, glasses, mugs, hands, pinches, fistfuls, and "looks like about a teaspoon". **Labeled packages** ("200 ml cream") are recorded as observations ("a 200 ml pack is poured in"), not quantities, because whether the whole pack went in usually can't be confirmed.

#### Observed count vs recipe quantity (rewritten in 3.1)

These are two different fields that are **never merged**:

| Field | What it claims | Where it's stored | Example |
|---|---|---|---|
| **`observed_counts[]`** | "In **this frame** (or this bounded span), N items were visible being added." A fact about the evidence. | `ingredients[].uses[].observed_counts` (§9.3) | `{count: 6, scope: "frame", frame: "s7-f3", t: 461.0}` → "6 cashew pieces seen being added at 7:41 (this frame only)" |
| **`quantity`** (the recipe quantity) | "This step **needs** this amount." A claim about the whole addition. | `ingredients[].uses[].quantity` | `{kind: "not_estimable", ...}` → "Amount not determined" |

**By default, an observed count is frame-specific evidence and the recipe quantity is `not_estimable`** (or `spoken`, if the cook said an amount). An observed count is shown **next to** the recipe quantity, never instead of it, and always with its scope and time.

**Promotion conditions.** An observed count becomes the recipe quantity (`kind: "observed"`) **only if all six hold**. Each is checked by code from the frame manifest, the frame labels and the model's per-frame output:

| # | Condition | How code checks it |
|---|---|---|
| **P1** | **The start of the adding action is bounded by visual evidence** | The action's `start_between` has **both** bounds (a usable `absent` frame before the first `present` one) |
| **P2** | **The end is bounded by visual evidence** | `end_between` has **both** bounds (a usable `absent` frame after the last `present` one), and that `absent` frame shows the addition **finished** (hand or container away from the pan), not merely out of shot |
| **P3** | **The whole action is visible: no unexplained gaps or cuts** | Over the span `[start_between.after, end_between.before]`: (a) every frame is `ok` and labeled `present` or `absent`, none `unclear` or `missing`; (b) no gap between consecutive usable frames is over **3 s** (estimate; normally only reached after the bisection frames of §7.3); (c) `view_breaks` is empty for every pair of frames; (d) a deterministic **scene-change check** with FFmpeg over the span finds no cut (threshold to calibrate; **verify** that it works acceptably on phone video); (e) no `present` → `absent` → `present` pattern, so a single continuous addition |
| **P4** | **The count is consistent** | Every `count_observations` entry for this ingredient in the span reports the **same** count, with `being_added` and `all_items_distinct` true and confidence `high`. At least one entry exists. Counts from different frames are **never added together**. |
| **P5** | **No contradiction in speech** | No utterance in this step mentions an amount for this ingredient (a spoken amount takes priority, row 1). No "more" cue for it (*thoda aur, aur daalo, phir se, more*) appears in this step or the next one. The ingredient isn't marked as added again in this step by segmentation. |
| **P6** | **No contradiction in the visuals** | `more_added_signs` is empty for this ingredient. No observation in this step describes the same ingredient being added at another time. |

**If any condition fails**, the count stays frame-specific (`scope: "frame"`) and the recipe quantity is `not_estimable`. The failed conditions are recorded (`promotion_failed: ["P3c"]`) and shown on request ("Why not?"). **Even when all conditions pass**, the label keeps the scope visible ("seen being added; the whole addition was visible"). It's still a visual observation, which is less reliable than the cook's words.

**Why it's off in the MVP:** P3 normally needs dense frames and the scene-change check. Dense frames would come from bisection, which is deferred (3.2.10, §7.3), and the scene-change check is an optional extra. In the MVP, **every count is frame-specific**. That's the conservative default, and it can't show a partial count as a total.

**Examples**

| # | Evidence | Observed count | Recipe quantity |
|---|---|---|---|
| X1 | 3 cashews seen in the hand going into the pan at 7:41; **the camera cuts to the cook's face** at 7:43 and returns at 7:50 with cashews already in the pan | "3 seen being added at 7:41 (this frame only)" | **Not determined.** P2 and P3c fail: more could have been added off camera |
| X2 | Usable frames at 2:07 (absent), 2:08.5 and 2:10 (present, 3 chillies each, high confidence), 2:11.5 (absent, hand away, 3 chillies in pan); no cut; nobody speaks; promotion enabled | "3 seen being added, 2:08–2:10" | **3 green chillies: seen being added** (all of P1–P6 pass) |
| X3 | Same as X2 but the first usable frame already shows the hand adding chillies | "3 seen being added at 2:08 (this frame only)" | Not determined (P1: start not observed) |
| X4 | 4 pieces visible in one frame, 5 in the next | Both listed, each with its time | Not determined (P4: counts differ) |
| X5 | 6 pieces seen; at 8:02 the cook says "thoda aur kaju daal do" | "6 seen being added at 7:41" | Not determined (P5: "more" cue) |
| X6 | 6 pieces seen; the cook says "das kaju" (ten cashews) | "6 seen being added at 7:41" plus *Needs checking*: "the cook said 10; 6 were visible" | **10, said by the cook** (`spoken`) |
| X7 | 8 s gap with no usable frame (steam) in the middle of the addition | Listed for the frames where it's visible | Not determined (P3a/b) |
| X8 | Count at `medium` confidence | Shown as frame-specific with "medium confidence" | Not determined (P4) |
| X9 | Count at `low` confidence | **Not shown** (dropped; kept only in the debug file) | Not determined |

**Acceptance criteria (observed counts):** each example X1–X9 is a unit test on synthetic `frame_states` and `count_observations`, giving exactly the outcome above. With `OBSERVED_QUANTITY_PROMOTION=false`, **no** test produces `kind: "observed"`. No `recipe.json` ever has a `quantity.kind = "observed"` without `promotion_checks` showing P1–P6 all true. The UI never shows an observed count without its time and scope.

**Confidence** (the model's own judgment, not a probability; shown as a word):

| Level | Meaning | Effect |
|---|---|---|
| `high` | Clear in at least one sharp frame: readable markings, distinct countable items | Can support an observation or estimate |
| `medium` | The reference is clear but the reading is approximate, or partly hidden | Can support an observation, an estimate, or a frame-specific count (never a recipe-level count) |
| `low` | Anything else | **Dropped:** observations aren't shown and quantities become `not_estimable`. The model's note is kept in the visuals file for debugging. |

**More rules:**
- A spoken amount always takes priority. If the video seems to disagree, the visual result becomes an observation plus a *Needs checking* note.
- An ingredient used in several steps gets one quantity per step. **Quantities are never added together.**
- An estimate never loses its label anywhere: not in the ingredient list, the step, or an export.
- With visuals off, every quantity is `spoken` or `not_estimable`. With visuals on and promotion off (the MVP setting), quantities can also be `estimated`, but never `observed`.
- Observed counts and quantities **never go into instruction sentences** (§6.3). They appear only in the ingredient list and the step's **Seen** claims, with their label.

### 7.5 What happens if visual analysis fails or takes too long

| Situation | Result |
|---|---|
| One step's agent run ends without valid output: any non-success stop reason or exception (§8.1) | That step gets `visual_analysis: "unavailable"` with a reason. The other steps continue. |
| (3.2.10) The vision model isn't configured, can't be called, or doesn't accept images | Every analyzed step is `unavailable`; the stage degrades to `ASSEMBLING`. The speech recipe is unchanged |
| More than half the frames are missing | Warning: "Visual evidence is limited for this video" |
| The stage runs out of attempts, continuations or `visuals_deadline_at` | Degrade: `ASSEMBLING` with the steps that finished (`partial`) |
| The video can't be decoded | `unavailable` for the whole job; speech recipe |
| The visual feature isn't ready by the Day-4 freeze | Ship with `VISUALS_ENABLED=false`. The MVP doesn't change. |

### 7.6 Strands Agents: the bounded model-calling layer (rewritten in 3.2.10)

**Decided on 2026-12-13 (B1–B5, §18): Option C of `STRANDS_INTEGRATION_RESEARCH.md`.** Strands is used only where the design calls a model (since 3.2.11, the Google Gemini API, B11): `SEGMENTING` (one text agent per stage run) and `ANALYZING_VISUALS` (one vision agent per step). The rules are in §8.1. The event doesn't require Strands (§15); it's the user's choice.

- **Rejected: one agent that runs the pipeline (Option A).** It would take control of order, timing and side effects. That breaks the stage, lease and recovery design (§4) and the rule that code owns facts (§8).
- **Rejected: agents coordinated by an agent layer (Option B in full).** Multi-agent complexity for no benefit. The chosen split already keeps text and vision apart, with code combining their results.
- **What Strands adds here:** the model-call wrapper (since 3.2.11, its Gemini provider), structured output with a bounded repair, lifecycle hooks for the cutoff, and per-call usage numbers. **It doesn't make a recipe more correct.** The deterministic checks do that.
- **What it costs:** package size (unmeasured), a fast-moving SDK, and defaults that must be switched off (§8.1).
- **If Strands fails a Day-1 check:** O10 (§18).

**Deferred, and not part of this plan: `look_closer`.** It would be a tool through which the vision agent asks code for one more frame next to a frame it was shown: the "look again" loop that 3.2.5 described as `look_at(t)`. It's recorded here only as a possible future enhancement. It adds **no** implementation work, model call, environment variable, permission, test or schedule item to the hackathon plan. If it's ever proposed, it needs its own design revision, with code-chosen frame times, a per-step and per-job budget, tools run one at a time, the cutoff checked in the tool, and its own tests. Boundary bisection (§7.3) is deferred in the same way (B9).

---

## 8. Models and code: who owns what

| The model interprets | Code decides (deterministically) |
|---|---|
| Utterance class, step grouping; which phrase is the dish name (`dish_name_as_spoken`, 3.2.10) | Utterance boundaries, IDs, **all speech times**; (3.2.10) **step titles** from checked sentences, and the recipe title from the cook's exact phrase (§6.6) |
| AI-simplified instruction sentences, each citing utterances (always labeled) | **The cook's text, exactly as transcribed**; **grounding checks** on every sentence, **checking each action against the cook's words** (a citation alone is never enough), and replacing any that fail or can't be checked with the cook's words (§6.3); the per-step stated or not-stated details |
| Translations (always labeled) | The **full translation grounding check** (§6.3; hidden if it fails); frame times, files and statuses; which frames were analyzed |
| Which phrase is the quantity (`quantity_as_spoken`) | **Parsing the quantity** (§6.4): exact, approximate, range, vague, ambiguous or none, and its normalized value |
| Present/absent/unclear label for each frame | `first_seen`, `last_seen`, **boundary intervals** |
| Visual descriptions, counts **per frame**, view breaks, readings with reference type and confidence | **Evidence kind** for each claim, the **P1–P6 promotion checks** and quantity resolution (§7.4), the scene-change check, dropping low-confidence results, defaults, ordering, gaps, the final JSON |

**Model calls** (changed in 3.2.10; since 3.2.11 to the Google Gemini API; the rules are in §8.1):
- Only through the bounded agents of §8.1. No other code calls Gemini or any other model. No code uses the Google SDK outside the Strands provider, except to build the client the provider is given.
- (Changed in 3.2.12) Only for a job that passes the job-level eligibility check (§8.2): the kill switch on, the deployment precondition met, **and** the job's frozen source matching a file the operator registered as synthetic, claimed for that job. Deployment settings alone never allow a call. External-video content must never be sent; the check enforces that as far as the operator's registration is right (3.2.13, §8.2).
- (3.2.12) `local_run.py` and every other offline tool never call Gemini. They use saved `segments.json` and `visuals/` fixtures, or a stub model.
- Model IDs come from environment variables, with no defaults. There is no Region setting. The API key comes from Parameter Store and never enters a prompt.
- Structured output through Strands (a schema the model must fill, by tool calling), then Pydantic checks, then semantic checks.
- At most 2 model calls per agent run: the answer and one repair. Ceilings per stage and per job, and what each retry layer adds: the model-call budget (§8.1).
- Then the fallback: deterministic segmenting, or the step marked `unavailable`.
- At most 3 vision agents at once.
- Prompts and responses are **not logged**, only sizes, counts and fixed codes.

### 8.1 Strands model-calling layer (new in 3.2.10)

**Status.** The direction is approved (B1–B6, 2026-12-13). The rules below are proposed with this revision. **Nothing is written, installed or run. No Google API key, Google Cloud project or billing account exists for this project, and no Gemini model has been called** (see "Blocking dependency" below). (3.2.11) The provider is the Google Gemini API through Strands' Gemini provider (B11). The illustrative code in `STRANDS_INTEGRATION_RESEARCH.md` §7 is Bedrock-based and isn't treated as executable or API-accurate: every SDK detail marked **(verify)** here is checked against the pinned release before anything relies on it.

#### What the agents do, and what they never do

| Agent | One per | Input (only this) | Output | Tools |
|---|---|---|---|---|
| Text agent | `SEGMENTING` stage run | The system prompt (the §6.3 rules, "IDs only") and the utterances as `id: text` lines | `SegmentationResult` (§6.2) | **None**, apart from the structured-output mechanism Strands creates |
| Vision agent | Step, in `ANALYZING_VISUALS` | The step's sentences, utterances and translations, its ingredients with quantities as spoken, and its `ok` frames as JPEG, each with its ID and step-relative time | `StepVisuals` (§7.2) | **None** |

**Python application code, not an agent, owns:** upload handling; the demo code, job tokens and every access check; S3 and DynamoDB reads and writes; Transcribe jobs; FFmpeg frame extraction; job states, leases, attempts, continuations, recovery and retries; grounding and every evidence check; quantity parsing; titles; `PURGE_DEADLINE`; retention, purging and deletion; and all infrastructure. An agent:
- gets no AWS client, credentials, keys, job ID, job token, demo code, S3 key, presigned URL or file path in its input. (3.2.11) The Gemini API key exists only inside the HTTP client that code builds and hands to the provider: never in a prompt, a message, the system prompt or anything the model sees, and with no tools nothing can read it back (GEM5);
- has no tool, so it can read or change nothing. Custom tools need a later design revision; if one is ever added, tools run one at a time (`SequentialToolExecutor`, **verify the name**), never concurrently;
- returns data that code checks. Nothing it returns is written until code has validated it and the cutoff check has passed.

The transcript and frames are untrusted input. With no tools, an instruction hidden in the speech can at worst produce wrong labels or wording, which the deterministic checks reject or the evidence labels expose.

#### Configuration: everything explicit, no defaults

(Rewritten in 3.2.11 for the Gemini provider. The sources, read on 2026-12-14, are in "What's verified and what isn't" below. "Source" means the SDK's code was read word for word.)

| Setting | Value | Why |
|---|---|---|
| Provider | `GeminiModel` from `strands.models.gemini`, installed with the `strands-agents[gemini]` extra. Its constructor takes `client` or `client_args` (not both) and a model configuration with a required `model_id` and optional `params` (source) | The provider Strands ships for the Gemini API. No direct Google SDK call outside it (O10) |
| Model | `model_id` from `TEXT_MODEL_ID` or `VISION_MODEL_ID`. No model is committed (O19) | The provider marks `model_id` as required; whether a missing one fails at once is unverified, so code checks it first |
| Model-call eligibility (revised in 3.2.12; O18, O23) | A model call needs all three: (1) the kill switch `MODEL_CALLS_ENABLED` exactly `true`; (2) the deployment precondition `PURGE_DEADLINE` = `none`; (3) **the job-level provenance check** (§8.2), run independently before every agent is built. (1) and (2) are deployment settings and **never evidence that a job is synthetic**. Otherwise: no key read, no agent, no call; segmenting writes the deterministic fallback on its first attempt, and vision steps are `unavailable` (code `model_calls_disabled` or a `provenance_*` code) | U2 must hold for each job, not for a deployment (§12.10). Fails closed: a missing, unexpected or unverifiable value means no call |
| API key | (3.2.12) Read only after the job's eligibility check allows a run, at most once per cold start, from the Parameter Store SecureString named in `GEMINI_API_KEY_PARAM`, with decryption; kept only in module memory; passed as `api_key` when code builds the client. Never in an environment variable, a log, a prompt, the frontend or the repository (§12.5) | Google: "Treat your Gemini API key like a password" (API key page) |
| Environment | `GEMINI_API_KEY` and `GOOGLE_API_KEY` are **never set**. The SDK reads either one when no key is passed, and `GOOGLE_API_KEY` wins (SDK documentation and source) | A key in plain configuration is visible to anyone who can view the function's settings, and a stray variable must not be picked up (GEM5) |
| Client | Code builds a new `genai.Client` for every agent run with `http_options=HttpOptions(timeout=120000, retry_options=HttpRetryOptions(attempts=1))` (timeout in milliseconds; estimate) and hands it to the provider as `client`. Never one client shared across runs | One HTTP attempt per call (below). The provider doesn't close an injected client, and its source says one "should not be shared across different asyncio event loops" |
| Missing or empty model ID or key parameter name; unreadable or empty key | No agent is built and no model call is made; code `model_config_invalid` | Fails closed. `SEGMENTING` takes its normal handled-error path, so the last attempt uses the deterministic fallback; a vision step is `unavailable` |
| Region | **None.** `BEDROCK_REGION` is removed. The Gemini API offers no Region or residency setting in the pages read, and `AWS_REGION` has no effect on Google. Google's terms say paid-tier data "may be stored transiently or cached in any country in which Google or its agents maintain facilities" | An AWS Region doesn't control Google's processing location (§12.12) |
| `VISION_MODEL_ID` | Required only when `VISUALS_ENABLED=true`. Image support is confirmed by GEM-L2, not by the model's name | The model pages read list image input for the candidates, but the deployed combination still needs a test |
| Streaming | Streamed. The provider's agent path calls `generate_content_stream`, and no option to turn streaming off was found (source). Strands assembles the stream; code sees only the finished result | One request per call either way. Streaming changes what cancelling can do ("Time limits" below) |
| Images | JPEG bytes with format `jpeg`, sent inline. The provider looks up the MIME type in Python's `mimetypes` table and falls back to `application/octet-stream` (source). Code checks, on the pinned runtime, that the lookup gives `image/jpeg`; otherwise the run's vision steps are `unavailable` (GEM7) | Gemini accepts `image/jpeg` (image understanding page) |
| Temperature | **Not relied on.** The API reference (seen only as a summary) says `temperature` is ignored on Gemini 3.6 Flash and newer. Output isn't assumed repeatable | 3.2.10 set `temperature=0` for repeatable output. Code's checks never depended on it |
| Thinking | The lowest level the chosen model documents, passed in `params` (field name **verify**). Gemini 3.5 and 3.1 Flash-Lite think by default at `minimal` ("Near-off"), and no "Off" setting is listed for them (thinking page) | Thinking tokens are billed as output tokens (thinking page) and take time |
| Output size | `max_output_tokens` in `params`: 8,192 for the text agent, 2,048 for the vision agent (estimates). Whether the limit includes thinking tokens is **(verify)** | Bounded cost. Truncated output maps to `max_tokens`, which falls back |
| Strands retry strategy | Off: `retry_strategy=None`, which makes Strands build its retry strategy with one attempt (source) | The default retries `ModelThrottledException` up to 6 attempts, with delays of 4–240 s (source). The Gemini provider turns `429`, `503`, `RESOURCE_EXHAUSTED` and `UNAVAILABLE` into that exception (source), so the default would retry them |
| Console output | `callback_handler=None` | The default is a printing handler (documentation). That it prints model text to standard output, which Lambda sends to CloudWatch, is likely **(verify; assume content until checked)** |
| Telemetry, tracing | None: no `otel` extra, no `StrandsTelemetry()`, no OpenTelemetry exporter variables | Spans would carry prompts and responses (documentation summary) |
| Sessions and history | A **new agent object, and a new client, for every stage run** (text) and every step (vision). No session manager. Never an agent or client at module level, reused by warm invocations | History lives in the agent object (documentation summary). A reused agent would carry one job's content into another |
| Library logs | The `strands` logger doesn't propagate to the Lambda root handler and has a null handler. The loggers of `google-genai` and its HTTP library stay at `WARNING` or above, never `DEBUG` (logger names **verify**). `botocore` and `boto3` stay at `WARNING` or above too | Debug logs can include request content **(verify what each library logs at each level)** |
| Version | One exact `strands-agents` release with the `gemini` extra, and one exact `google-genai` release below 3.0.0, both pinned with dependency hashes (O22). No `strands-agents-tools`, no public prebuilt layer | The extra requires `google-genai>=1.68.0,<3.0.0` (Strands `pyproject.toml`). `google-genai` 3.0.0 changed the default API version and HTTP client (changelog), and its PyPI page advises pinning below 3.0.0. The latest 2.x release is 2.34.0 (changelog, 2026-10-29) |

#### Limits for each agent run

| Boundary | Value (estimate) | Enforced by |
|---|---|---|
| Agents | 1 per `SEGMENTING` stage run; 1 per step in `ANALYZING_VISUALS`; at most 3 vision agents at once | Stage code |
| Model calls per agent run | **At most 2**: the answer and one repair | Strands invocation limits: `limits={"structured_output_attempts": 2, "turns": 2}` (names from the source's docstrings, read 2026-12-14; **verify** the signature and how structured-output retries count as turns); plus a code counter in the model-call hook |
| Repair | A schema error goes back to the model through Strands' structured-output retry. A semantic error in segmenting output (an ID that doesn't exist) gets one repair call on the same agent, with the error codes, only if the 2-call budget isn't used up | Stage code |
| Model calls per stage and per job | Set only in "Model-call budget" below | — |
| Retries | SDK: **none** for model requests (3.2.11: `HttpRetryOptions(attempts=1)`). Strands: none. Stage: the existing handled-error backoff and `recover_jobs` (§4.2, §4.4). Manual: one per job (B10, §4.5). Nothing else retries | Configuration |
| Time reserve and cutoff margin | A model call starts only if the invocation has at least **390 s** left (provisional estimate) **and** `PURGE_DEADLINE` is at least 390 s away. What happens otherwise: "Time limits" below | Stage code before the agent is built; the before-call hook before every call |
| Hard run deadline (3.2.12; proposed, O26; replaces "Watchdog: none") | 300 s per agent run (estimate), from the run's start, and never later than 90 s before the invocation's end or the cutoff. Code awaits the run inside `asyncio.timeout()`; at the deadline it stops waiting and discards any output ("What the client timeout bounds, and the hard overall deadline" below). `agent.cancel()` isn't relied on | Stage code. It bounds how long code waits, not what Google does: a sent request can't be recalled |

#### Model-call budget (the authoritative table; 3.2.10 review correction)

This is the only place the model-call ceilings are set; other sections refer to it. Every number is an estimate that follows from the limits above. (3.2.12) **The request ceilings are provisional.** They equal the call ceilings only if integration claims IV2, IV5, IV7 and IV8 hold, which is untested ("Logical calls and HTTP requests" below).

- A **model call** is one request Strands makes to the model: the first answer, a structured-output retry, or a repair. The call counter in the before-call hook counts these.
- A **request** is one HTTP request to the Gemini API (3.2.11; was Bedrock). **With SDK retries off, one model call sends exactly one request.** (Correction: the earlier 3.2.10 text set `max_attempts: 3` and counted it as 3 attempts. In botocore, `max_attempts` counts retries after the first request, so that setting allowed up to 4 requests per call. The 3.2.5 setting, `max_attempts: 5`, allowed up to 6.)
- **Any request may be billable.** (3.2.11) Google's billing page says a request that ends in an HTTP 4xx or 5xx error is not billed but still counts against quota; a prompt blocked with HTTP 200 isn't billed; a response stopped for `SAFETY` bills the input; and a stream cancelled before its first chunk isn't billed, while one cancelled later "May be billed". Nothing found says how a request is billed when the client times out, or when its response is discarded after the cutoff. So the budget still counts every request. Cost is bounded by the request column and the token ceilings below.
- A structured-output retry or a repair re-sends the conversation so far (the prompt, the model's first answer and the error), so it uses more input tokens than the first call.

| Source of calls | In the MVP | Model calls (ceiling) | Requests to the Gemini API (ceiling) |
|---|---|---|---|
| Text agent, one `SEGMENTING` stage run | Always | 2: the answer, then **either** one structured-output retry **or** one semantic repair, never both | 2 |
| `SEGMENTING`, the whole stage | Always. Attempts 1 and 2 may call the model; attempt 3 uses the deterministic fallback with no call (§4.1) | **4** | **4** |
| `SEGMENTING` again, after the job's one manual retry (B10) | Only if the job failed before `segments.json` was written. `attempts` restarts at 0, so attempts 1 and 2 may call the model again | **4** | **4** |
| Vision agent, one analyzed step in one invocation | When `VISUALS_ENABLED=true` | 2: the answer and one structured-output retry (no semantic repair) | 2 |
| Vision steps run again | A step runs again only if the stage run that started it ended without writing its result (a Lambda timeout, a crash or a storage error; §4.6 #1–#3). Each such run uses one of the stage's 3 attempts, so at most 2 re-runs follow, each repeating at most the 3 steps that were in flight | **12** (2 × 3 × 2) | **12** |
| `ANALYZING_VISUALS`, the whole stage | At most 25 analyzed steps (§12.3). A step whose result was written, `unavailable` included, never runs again. A manual retry never re-runs this stage: visual stages never fail, and a retry from a later stage reuses written results | **62** (25 × 2 + 12) | **62** |
| Grounding verifier | Off (`GROUNDING_VERIFIER=false`, §14.2) | **0**. If it's turned on later: one text-agent run of up to 2 calls in each segmenting stage run that produced model sentences, so up to 4 more per segmenting allowance. Recompute the cost ceiling before turning it on | 0 |
| Boundary bisection | **Deferred** (§7.3) | **0** | 0 |
| `look_closer` | **Deferred** (§7.6) | **0** | 0 |
| Translations, the dish name, "may be misheard" suggestions | Part of the segmenting output | **0** extra | 0 |
| **One job, visuals off**, the manual retry included | | **8** | **8** |
| **One job, visuals on**, the manual retry included | | **70** | **70** |

**The manual retry is included above.** `POST /jobs/{id}/retry` is allowed once per job (B10, §4.5). Only a `FAILED` job can be retried; the visual stages never fail, and a retry reuses written outputs. So the retry can add at most one more `SEGMENTING` allowance (4 calls and 4 requests), and only when `segments.json` wasn't written. A job retried from `UPLOADED` may also start a second Transcribe job, which the §12.3 cost ceiling counts.

**How the budget is enforced, so that no retry exceeds it silently:**
- Model calls in one agent run: Strands' `structured_output_attempts=2` and turn limit, **and** the code counter in the before-call hook, which cancels a third call (`model_budget_exhausted`). If the hook can't be verified, structured-output retries are off and stage code makes and counts the second call itself ("The cutoff" below).
- Requests in one model call: exactly one. SDK retries are off (3.2.11: `HttpRetryOptions(attempts=1)` in `google-genai`), so no request leaves without code's checks before it. Strands' own retries are off too (`retry_strategy=None`, source; **verify** in the pinned release).
- Stage runs: the `attempts` counter (§4.2) and the stage rules in §4.1 and §4.4.
- Manual retries: one per job, enforced by a conditional write on the job item (B10, §4.5).
- Vision steps: a written step result is never redone.
- Deferred features (bisection, `look_closer`) have no code path, so they make no call. The verifier makes none while `GROUNDING_VERIFIER=false`.
- The number of model calls in each run is logged (`model_calls`, §12.6). With SDK retries off, it's also the number of requests. SA8 and SA17 count requests at an HTTP-level stub.
- (3.2.12) The per-job reservation counter (below) caps logical calls per job on the job item, whatever path reaches the agents.

#### Logical calls and HTTP requests (3.2.12 review correction)

The budget above counts **logical model calls**: the calls Strands makes to the model provider, each one seen by the before-call hook. Google bills and rate-limits **HTTP requests**. The two are equal only if nothing below the hook sends a request the hook doesn't see. That's untested. Until GEM16–GEM18 pass, the request column is a **provisional** ceiling, not a guarantee.

| What could add requests | Logical calls | HTTP requests | How the design accounts for it | Status |
|---|---|---|---|---|
| The first answer | 1 | 1, if one streamed call is one request (IV2, IV5) | Counted | Researched, untested |
| A structured-output retry | 1 more (the hook sees it, if IV4 holds) | 1 more | Counted in the 2 per run | Unresolved (IV4) |
| A semantic repair (text agent only) | 1 more, made by stage code after its own checks | 1 more | Counted in the 2 per run | Specified |
| `google-genai` retries | 0 | 0 if `HttpRetryOptions(attempts=1)` stops every retry, including the asynchronous path's connection retry (IV8) | Invisible to the hook; measured at the stub (SA8, GEM16) | Unresolved (IV8) |
| Strands retries | 0 | 0 with `retry_strategy=None` (IV7) | Measured at the stub (SA8) | Source read; untested |
| A request made by another structured-output path (IV5: the provider also has a non-streaming `structured_output` method, which calls `generate_content`) | Not seen by the hook | Possibly 1 more per run | Measured at the stub (GEM17) | Unresolved |
| Streaming | — | One request whose response arrives in chunks, not one request per chunk | Counted once | Researched, untested (IV2) |
| A timeout or a failed request (4xx, 5xx, connection error) | 1 | 1. Google doesn't bill 4xx or 5xx responses but counts them against quota (billing page, read 2026-12-14) | Counted; no retry follows | Specified |
| The hard run deadline | The run ends | The request in flight still counts | Counted | Specified |
| A recovery run after a lost invocation | A new run, within the stage's `attempts` | As its calls | Counted ("Vision steps run again" above, and `attempts`) | Specified |
| A duplicate S3 event or re-invocation | 0: it fails the lease claim before any check or call (§4.2, §4.6 #5) | 0 | The lease | Specified |
| The manual retry | At most one more segmenting allowance | As its calls | Counted (B10) | Specified |

**Per-job reservation (proposed, O25).** Structure bounds the calls above, but nothing in it stops a code path the design didn't foresee. So before each agent run, stage code reserves the run's maximum of 2 calls on the job item: `ADD model_calls_reserved :two`, with the condition `attribute_not_exists(model_calls_reserved) OR model_calls_reserved <= :cap_minus_two`. The cap is 8, or 70 when `VISUALS_ENABLED=true` at the time of the reservation (estimates, from the table above). If the condition fails, or the write fails, the run doesn't start (`model_budget_exhausted`; fail closed). Unused reservations aren't returned. The limit of 2 calls per run stays in the hook. The stage ceilings are whole runs of 2 calls, so this caps logical calls at exactly the table's numbers. It can't see requests below the hook; GEM16–GEM18 measure those.

**How actual requests are measured.**
- **Stub tests (GEM16–GEM18).** A stub HTTP endpoint or transport under the `google-genai` client counts every request, to any host, for each outcome in the outcome table and each layer above. How the stub is attached is unresolved (IV18): a caller-supplied HTTP client, or `HttpOptions(base_url=…)` pointing at a local stub server. If neither works in the pinned release, the counts come from a local stub server reached through the network settings of the test process.
- **Live (GEM-L4).** Compare the hook's `model_calls` with the project's request count in AI Studio over a window with only that traffic. Whether AI Studio shows counts at that resolution is unverified.
- If any measurement shows more requests than calls, the request ceilings and the cost estimate are recomputed in a design revision before model calls are turned on.

#### Token ceilings and cost (new in 3.2.11; every number an estimate)

Each request's size has a ceiling, so the request ceilings above become a cost ceiling. Measure on the first synthetic jobs (GEM-L4) and lower the numbers on evidence; never raise them without recomputing.

| Request | Input tokens (ceiling) | Output tokens (ceiling, thinking included) |
|---|---|---|
| Text agent, first call | 20,000: the system prompt with the §6.3 rules and examples, and up to 20 minutes of utterance lines | 8,192 |
| Text agent, second call (structured-output retry or repair) | 30,000: the first call's input, its answer and the error codes | 8,192 |
| Vision agent, first call | 16,000: 8 frames of 768 × 432 px at about 1,548 tokens each, and the step's text | 2,048 |
| Vision agent, second call | 19,000 | 2,048 |

Frame tokens: the image understanding page counts 258 tokens for an image with both sides at most 384 px. A larger one is cut into tiles of 258 tokens each, with a crop unit of the shorter side ÷ 1.5. For 768 × 432 px that gives 6 tiles, about 1,548 tokens. Whether Gemini 3 models count this way, or by their `media_resolution` setting, is **(verify)**.

| Per job (ceilings) | Input tokens | Output tokens |
|---|---|---|
| Visuals off: 2 segmenting allowances, each of 2 runs × 2 calls (8 requests) | 200,000 | 65,536 |
| Visuals on: add 25 steps × 2 calls and 12 re-run requests (62 requests) | + 1,085,000 | + 126,976 |

| Model (price per 1M tokens, Standard paid tier, read 2026-12-14) | Visuals off | Visuals on | Daily ceiling at 30 jobs, visuals on |
|---|---|---|---|
| `gemini-3.5-flash-lite`: $0.30 input, $2.50 output (model page) | about $0.22 | about $0.87 | about $26 |
| `gemini-3.6-flash`: $0.75 input, $3.75 output until 31 Dec 2026; $1.50 and $7.50 from 1 Jan 2027 (pricing page) | about $0.40 | about $1.69 | about $51 (double from January) |

These are worst cases, not expected costs: every call at its ceiling and every allowed retry used. Transcribe is extra (§12.3). Prices change; recheck them on Day 1. **The prepaid balance bounds real spend:** with Prepay billing, all of a project's keys stop when the balance reaches $0, and requests fail with HTTP `402` (billing page). A small balance with no auto-reload is the hard cost bound on Google's side (O17). A `402` is a handled error, so segmenting falls back and vision steps become `unavailable`.

#### Time limits: before, during and after a model call (3.2.10 review correction)

**The reserve is 390 s, a provisional estimate, kept in 3.2.11.** With SDK retries off, one model call is one request. The `google-genai` client gets a 120 s timeout (estimate). The SDK hands that one number to its HTTP library (source). Whether it bounds each phase of a streamed request or the whole request is **(verify)**; if it works per phase, it limits a stall between chunks, not the total time. Gemini's request time hasn't been measured, thinking adds to it, and no server-side deadline was found in Google's pages. So nothing yet justifies a different number: 390 s is still about three times an expected 130 s, leaves time for the work after the call, and fits inside the 600 s timeout and the 660 s lease. It changes only on measured evidence (GEM-L4). (3.2.12) The reserve is now also the 300 s hard run deadline plus 90 s for the work after it ("What the client timeout bounds, and the hard overall deadline" below).

A model call starts only if **both** hold: the invocation has at least 390 s left, and `PURGE_DEADLINE` is at least 390 s away. Code checks both immediately before every request it causes; the agent never decides them. The margin makes it unlikely, **not impossible**, that a request is still in flight at the cutoff ("SDK retries and the cutoff" below).

| Moment | What code checks | Text agent (`SEGMENTING`) | Vision agent (one step) |
|---|---|---|---|
| 1. Before the agent is built | The model configuration; whether the cutoff has passed; whether it's at least 390 s away; whether at least 390 s remain | Configuration invalid: `model_config_invalid` (table above). Cutoff passed: exit and write nothing (§12.11). Cutoff less than 390 s away: no call; the deterministic fallback, written only if the cutoff still hasn't passed (`model_cutoff_margin`). Time short: no agent; handled error `model_time_reserve` (release the lease and back off, §4.2); on the last attempt, the fallback with no call | Configuration invalid: step `unavailable`. Cutoff passed: exit, write nothing, no continuation. Cutoff less than 390 s away: step `unavailable`. Time short: the step isn't started; release the lease and continue in a new invocation (§4.2). No call was made, so the step keeps its full budget |
| 2. Before every model call, in the `BeforeModelCallEvent` hook | The same cutoff and time checks, plus the call counter (fewer than 2 so far). The hook records which check stopped the run | First call: as row 1. Second call with time short: no second call; handled error `model_time_reserve`; the next attempt starts a new run, within the stage ceiling. Counter reached: `model_budget_exhausted`; the deterministic fallback | First call: as row 1. Second call with time short: no second call; step `unavailable`, so a step never makes more than 2 calls in one run. Counter reached: step `unavailable` |
| 3. Before a repair call made by stage code | The same checks, in stage code (cutoff check 3) | As row 2 | Not used: vision has no semantic repair |
| 4. While a call is in flight | (3.2.12) Code stops waiting at the run's hard deadline (below). Nothing can recall the request | (3.2.11) The request is streamed. Stopping the read wouldn't recall it, and `agent.cancel()` isn't relied on. If the request fails, no SDK retry follows (retries are off); the failure goes to the outcome table. If the cutoff passes meanwhile, row 5 discards the result. If the call outlasts the invocation, Lambda ends the invocation at its timeout **(verify)**: nothing more is written, the lease isn't released, and it expires at 660 s (§4.3). `recover_jobs` then re-invokes the stage if `attempts < 3` (§4.4); the lost run used one attempt. Segmenting's third attempt makes no call | The same. Other vision agents running at the same time still check before their own calls. Steps without a written result run again in the next invocation, counted in the budget above; at `attempts ≥ 3` the stage degrades |
| 5. After the call returns, before any write | The cutoff first (cutoff check 4), then code's own checks | Cutoff passed: discard the output, write nothing (the fallback included) and log no content. Otherwise validate, ground and write `segments.json` | Cutoff passed: discard, write nothing. Otherwise clean up and write `visuals/step-NN.json` |

#### What the client timeout bounds, and the hard overall deadline (3.2.12 review correction)

**The client timeout (120 s, estimate).** `google-genai` hands one number to its HTTP library (source, read 2026-12-14). For `httpx`, which the 2.x releases are expected to use (not checked, §8.1 row 15), the documentation (<https://www.python-httpx.org/advanced/timeouts/>, read 2026-12-15) names four timeouts: connect, read, write and pool. Its example shows one number applying to all four. The read timeout is "the maximum duration to wait for a chunk of data to be received". The page documents no total timeout.

| Phase | Bounded by the 120 s client timeout? | Status |
|---|---|---|
| Opening the connection (TCP and TLS) | Yes, as httpx's connect timeout, if `google-genai` passes the number through unchanged | Researched, untested (IV9) |
| Sending the request body (frames included) | Yes, as the write timeout, under the same condition | Researched, untested (IV9) |
| Waiting for the first response bytes | Yes, as the read timeout: no data for 120 s | Researched, untested (IV9) |
| Each later streamed chunk | Yes, per chunk only: a stream that sends a chunk every 100 s never trips it | Researched, untested (IV9) |
| The whole request | **No.** Nothing documented bounds it | — |

**The hard overall deadline (proposed, O26).** Code bounds the whole agent run itself.
- Each run is awaited inside `asyncio.timeout(d)`, with `d = min(300 s, invocation time left − 90 s, time to the cutoff − 90 s)` (estimates). Python's documentation (<https://docs.python.org/3/library/asyncio-task.html>, read 2026-12-15) says that on expiry the context manager cancels the current task and turns the resulting cancellation into a `TimeoutError`. It was added in Python 3.11, so the Lambda runtime is 3.11 or later **(verify which Python runtimes Lambda offers, and pin one)**.
- The agent runs through `invoke_async` **(verify: the name and its `cancel_signal` argument were seen only in a fetch tool's summary of Strands' `agent.py`, 2026-12-15; IV10)**. Strands' documented way to stop a run from outside is a caller-owned `threading.Event` passed as `cancel_signal`, after which the result has `stop_reason="cancelled"` (the `cancel()` docstring, read word for word). Code also sets that event at the deadline, but doesn't rely on it.
- Each run gets its own event loop (`asyncio.run`) in its own thread, with its own client, because a client isn't shared across event loops (§8.1). The three concurrent vision runs are three such threads (IV14).
- **Guaranteed, once IV10 and IV11 hold:** code stops waiting at the deadline and uses nothing the run produced: no partial text, no partial tool input, and no structured output that arrives later. The run is a non-success (`model_deadline`), handled like a timeout in the outcome table.
- **Not guaranteed:** that the HTTP stream is closed when the task is cancelled (unverified for Strands, `google-genai` and httpx); that Google stops processing; or how the request is billed (a stream cancelled after its first chunk "May be billed", billing page). The deadline also works only if nothing blocks the event loop: a blocking call inside a library would delay it until the call returns **(verify, IV11, A19)**. The Lambda timeout and the lease stay the last protection.
- **Why 300 s and 390 s.** The 390 s reserve above is the 300 s run deadline plus 90 s for validation, grounding, writes and the lease release (estimates). Both change only on measured evidence (GEM-L4).

**Partial and incomplete output.** Only a run that ends with a success stop reason **and** a complete structured output that passes code's validation ("Validating model output" below) is used. These are non-successes, even when some of the text would parse: a stream that ends early, a cancelled or timed-out run, a `max_tokens` stop, and a tool call whose input didn't finish. Code never parses streamed text itself.

#### SDK retries and the cutoff: what is and isn't guaranteed (3.2.10 final correction)

The earlier 3.2.10 text said the 390 s margin meant no SDK retry would be sent after the cutoff. That didn't follow. The margin rests on an unproven time estimate, and the before-call hook is a Strands hook: it runs before Strands calls the model, and nothing shows it sees retries made inside the SDK below it. The design doesn't assume it does.

| Part of a model call | Who controls it | What the design relies on |
|---|---|---|
| The first request of a call | Stage code and the before-call hook decide whether it's sent | The cutoff, the 390 s margin, the remaining-time reserve and the call counter are checked immediately before. If any check fails, nothing is sent |
| SDK-internal retries | `google-genai`, below Strands (3.2.11; was botocore). The hook doesn't see them | **None:** `HttpRetryOptions(attempts=1)` on the client code builds. In the SDK's current source, `attempts` includes the first request and 1 means no retry. With no retry options, the synchronous path already makes one attempt, but the asynchronous path may retry a connection error once (seen only as a summary). Verify both in the pinned 2.x release (SA8) |
| Strands-level retries | Strands | Off (`retry_strategy=None`, **verify**). A structured-output retry is a new model call, with the hook before it (**verify** that the hook fires for it; if it doesn't, stage code makes that call after its own checks, §8.1 "The cutoff") |
| Back-off delays | `google-genai`, only between retries | None, because there are no SDK retries. The stage's own back-off (§4.2) falls between invocations, and each new invocation checks again |
| Request timeout | `google-genai`: `HttpOptions(timeout=120000)`, in milliseconds (3.2.11; was botocore's connect and read timeouts) | One number handed to the HTTP library (source). **Not verified** as a bound on a request's total time; for a streamed response it may bound only the wait between chunks. No total-deadline setting was found |
| A request in flight when the cutoff passes | Nobody can recall it. (3.2.11) Strands can stop reading a stream between chunks, but Google may still process the request, and a stream cancelled after its first chunk "May be billed" (billing page) | **Accepted.** Google may receive or process it after the cutoff. Only synthetic material can reach Google (§12.10), so no external-video content is involved |
| The response | Stage code | Checked against the cutoff before anything is validated, written or logged (cutoff check 4). After the cutoff it's discarded: nothing persisted, no fallback, no content logged |

**Approaches considered:**
- **A. Turn SDK retries off for model requests: chosen.** It's a documented setting (3.2.11: `HttpRetryOptions(attempts=1)` in `google-genai`; was `total_max_attempts=1` in botocore), and it means every request the application sends has code's checks immediately before it. The cost: throttling and transient errors are no longer retried within a call. They become the stage's handled error (segmenting) or an `unavailable` step (vision), so with tight quotas more fallbacks are likely (§17.1).
- **B. A verified total deadline covering connection, read and back-off: not chosen.** Neither botocore nor `google-genai` documents one. (3.2.11) With streaming, a watchdog thread calling `agent.cancel()` could stop the wait between chunks, but it couldn't recall a request already sent, and a cancelled stream may still be billed. So it would add a thread without strengthening the guarantee. (3.2.12) A code-side deadline is now added without a thread ("What the client timeout bounds, and the hard overall deadline" above). It bounds how long code waits; it still can't recall a request.
- **C. Accept that a started request can outlive the cutoff: chosen, with A.** It's true anyway; the design now says so instead of implying otherwise.

**Guaranteed** (code behavior, provable with stubs once the **(verify)** items hold):
1. No request is sent if, at the check just before it, the cutoff has passed or is less than 390 s away. So every request leaves at least about 390 s before the cutoff, less the milliseconds between check and send.
2. No SDK retry is ever sent, so none can be sent after the cutoff.
3. Once the cutoff has passed, no output of a call is written, used for a fallback, or logged as content. Only the lease release is written (§12.11).

**Not guaranteed:**
- That a request sent before the cutoff finishes before it. The 390 s margin is about three times the expected 130 s, so a request in flight at the cutoff is unlikely, but nothing makes it impossible: the timeouts aren't verified as total bounds, and Google's processing time is outside the application's control. (3.2.12) Code now stops waiting at the hard run deadline, at least 90 s before the cutoff, but a request already sent may still be processed.
- What Google does with such a request after the cutoff. That depends on Google, not on this design (§12.10, §12.12).
- That a write started just before the cutoff finishes before it. This was already the case (§12.11).

#### How each outcome is handled

Code reads the run's stop reason and output. **Only a run that ends with valid structured output and a stop reason in the success set counts as success.** The success set is confirmed for the pinned release: expected `end_turn`, possibly `tool_use` when the structured output comes back through its tool **(verify)**. Everything else is a non-success, including a stop reason this table doesn't list.

| Outcome | Text agent (`SEGMENTING`) | Vision agent (one step) |
|---|---|---|
| Success, and code's checks pass | Write `segments.json` (if the cutoff hasn't passed) | Clean up (drop invented frame IDs, omitted frames → `unclear`, drop low confidence), then write `visuals/step-NN.json` |
| `limit_structured_output_attempts`, `limit_turns`, `StructuredOutputException` | Invalid output after repair → **deterministic fallback** (§6.2) | Step `unavailable` |
| `max_tokens`, `limit_output_tokens`, `limit_total_tokens`, `MaxTokensReachedException` | Truncated output → deterministic fallback | Step `unavailable` |
| `content_filtered`, `guardrail_intervened` (3.2.11: the provider maps Gemini's `SAFETY` finish reason to `guardrail_intervened` and other block reasons to `content_filtered`; source) | Deterministic fallback | Step `unavailable` |
| `stop_sequence`, `checkpoint`, `tool_use` without output, any unlisted reason | Unexpected → deterministic fallback | Step `unavailable` |
| `cancelled` by the cutoff hook | Exit without writing anything, fallback included (§12.11) | Exit without writing; no continuation |
| `cancelled` by the hook for time (`model_time_reserve`) | Handled error: release the lease and back off (§4.2); the last attempt uses the fallback | Before the step's first call: continuation, and the step runs later with its full budget. Before its second call: step `unavailable` |
| `cancelled` by the hook's call counter (`model_budget_exhausted`) | Deterministic fallback | Step `unavailable` |
| No call, because the cutoff is less than 390 s away (`model_cutoff_margin`) | Deterministic fallback, written only if the cutoff hasn't passed | Step `unavailable` |
| `ModelThrottledException` (Gemini `429` or `503`), SDK timeouts, connection errors, `ServerError` (`5xx`), `ClientError` `401` or `403` (key rejected, restricted or disabled), `402` (prepaid balance used up), `404` (unknown model ID), `model_config_invalid` | Handled error; the last allowed attempt uses the deterministic fallback with no model call (§4.1) | Step `unavailable` |
| `ContextWindowOverflowException` | Deterministic fallback (a retry would fail the same way) | Step `unavailable` |
| (3.2.11) `ClientError` `400`, for example a schema or image the API rejects | Deterministic fallback (a retry would fail the same way) | Step `unavailable` |
| (3.2.11) `model_calls_disabled`: the kill switch or the deployment precondition is off (3.2.12 wording) | Deterministic fallback on the first attempt, with no key read and no call | Step `unavailable` |
| (3.2.12) A `provenance_*` denial (§8.2) | Deterministic fallback on the first attempt, with no key read and no call | Step `unavailable` |
| (3.2.12) `model_deadline`: the hard run deadline passed | Handled error, as a timeout; the last attempt uses the deterministic fallback | Step `unavailable` |
| (3.2.12) `model_budget_exhausted` at the per-job reservation | Deterministic fallback | Step `unavailable` |
| Any other exception from Strands or the SDK | Handled error | Step `unavailable` |

The stage logs one fixed code per outcome: `model_stop:<reason>` from a closed list (`model_stop:other` for anything unlisted) or `model_error:<exception type>` (3.2.11: for a Google SDK error, with its HTTP status, as in `model_error:ClientError:403`), or one of the stage's own codes (`model_config_invalid`, `model_time_reserve`, `model_budget_exhausted`, `model_cutoff_margin`, since 3.2.11 `model_calls_disabled`, and since 3.2.12 `model_deadline` and the `provenance_*` codes of §8.2). Never a message or traceback text (§12.6, §12.11 C2). A `google-genai` error's text includes the whole response body (SDK source), so it's never logged. In the visual stages every failure degrades; none fails the job (§4.1, §7.5).

#### Validating model output before it enters application state (3.2.12 review correction)

The model's output is a value that code checks. The model never writes anything: the agents have no tools, and only stage code writes to S3 or DynamoDB, after these checks and the cutoff check ("The cutoff" below).

| Step | What code does | On failure |
|---|---|---|
| 1. Stop reason | Only the success set (above) continues | Non-success: the outcome table |
| 2. Presence | A structured output object exists and isn't empty | Invalid output |
| 3. Strict schema, in code | Code converts the output to plain data and validates it again with its own Pydantic models, `SegmentationResult` and `StepVisuals`, set to forbid unknown fields and not to coerce types (strict mode). It doesn't rely on Strands' parsing, or on Gemini enforcing the schema (Gemini drops some JSON Schema keywords, row 4 of "What's verified and what isn't") | Invalid output |
| 4. Missing fields | Every required field is present; optional fields only where the schema allows them | Invalid output |
| 5. Unexpected fields | Rejected at any depth | Invalid output |
| 6. Wrong types, malformed JSON | Rejected. Code repairs nothing | Invalid output |
| 7. Truncation | A `max_tokens` stop, or a run that ended before its tool input finished, is never parsed, even if the text would parse | Non-success (`max_tokens`) |
| 8. Semantic checks | The existing rules: every utterance and frame ID exists in the input, coverage and order (§6.2, §7.2), then grounding (§6.3) and the quantity rules (§6.4, §7.4) | Text: one repair if the 2-call budget allows, otherwise the fallback. Vision: invented frame IDs dropped, as before |

- **Retry limit.** At most one more call per run: a structured-output retry or a repair (text), or a structured-output retry (vision). Never more than 2 calls per run (the hook and the reservation counter).
- **Fallback.** Text: the deterministic fallback (§6.2), the cook's words. Vision: the step `unavailable`. Neither fails the job.
- **Wire schema and code schema.** If Gemini rejects a schema that forbids extra properties (HTTP 400), the tool schema sent to Gemini may leave that rule out. Code's own strict check still rejects unknown fields **(verify, GEM8)**.
- Validation errors are logged as fixed codes and field paths only, never values (§12.6, §12.11 C2).

#### The cutoff (`PURGE_DEADLINE`)

Code checks it at four points, and each fails closed (§12.11):
1. Before the agent is built. At checks 1–3, a call also needs the cutoff to be at least 390 s away ("Time limits" above).
2. In a `BeforeModelCallEvent` hook before **every** model call, including a structured-output retry. The hook cancels the call **(verify that cancelling there ends the run without calling the model, and the attribute's name)**.
3. Before a repair call made by stage code.
4. After the agent returns and before any write. Past the cutoff, the output is discarded without being written or logged, and no fallback is written either.

If the hook can't be verified, structured-output retries are turned off (`structured_output_attempts=1`), and the one retry becomes a second agent call that stage code makes after check 3. A request already in flight at the cutoff can't be recalled and may still be processed on Google's side; that is accepted ("SDK retries and the cutoff" above). Its result is discarded (check 4), as §12.11 already says for calls in flight.

#### Data, retention and the U2 gate (rewritten in 3.2.11)

- No new data store in AWS for content. Strands keeps nothing after the run (no session manager), and the agent and client objects are dropped when the stage run ends.
- **Google is an external processor outside AWS** (§12.12). It receives utterance IDs and text and the system prompt, and, for visuals, one step's text and JPEG frames. Never the API key as content, a job ID, token, demo code, S3 key, URL, IP address or speech times (SA10, SA11, GEM5, GEM6).
- **U2 applies to Google, and on the pages read it fails for external-video content.** Paid-tier prompts and responses are logged for abuse monitoring (55 days), may be cached in any country, and can't be deleted by the project. The free tier may use content to improve Google's products, with human review. (3.2.12) So every model call needs the job-level provenance check (§8.2); deployment settings alone never allow one. Details in §12.10.
- Cost: the token ceilings and estimates above. Strands and `google-genai` have no charge.

#### Blocking dependency: Gemini setup (rewritten in 3.2.11)

**No model can be called yet.** The Bedrock blocker that 3.2.10 recorded (applied quotas of zero for Nova Lite and Nova Micro, and a pending AWS Support request) no longer affects this design; whether to withdraw that request is the user's choice. A live Gemini call needs all of these first. Each is the user's own action, and none has been taken:
1. Approval of this revision (O16–O19 at least).
2. A Google account and the user's acceptance of the Gemini API terms. The terms require users to be 18 or older and describe the API as for professional or business purposes, not consumer use.
3. A Google Cloud project on the paid tier with Prepay billing and a small balance with no auto-reload (O17). The free tier isn't used (§12.10).
4. An API key restricted to the Gemini API (AI Studio's "Restrict to Gemini API only"; the API key page says keys created in AI Studio since 28 May 2026 are restricted to the Generative Language API by default), stored only as the Parameter Store SecureString (§12.5).
5. AI Studio logging off for the project, or its retention at the shortest option, and no dataset shared with Google. The logs page says logging is on by default for `generateContent` calls in projects created on or after 26 October 2026.
6. The Google record for synthetic material completed (§12.10).
7. Model IDs chosen (O19) and checked with GEM-L1 and GEM-L2.
8. (3.2.12) The job-level provenance check (§8.2) built, with PV1–PV23, SI1–SI12 (§5.7) and GEM16–GEM20 passing, and the registry parameter created by hand, holding entries only for synthetic files.

So:
- `TEXT_MODEL_ID` and `VISION_MODEL_ID` stay configurable, and **no model is committed** (§18 item 5).
- No Google account upgrade, purchase or key is part of this revision. It's a plan for after approval.
- **Without a model, the speech MVP still works.** `SEGMENTING` reaches the deterministic fallback (the cook's words, in order) and visuals degrade to `unavailable`. AI-simplified wording, the dish-name title and visual evidence need a model, so they only ever come from synthetic material.

#### What's verified and what isn't

**Strands findings carried from 3.2.10** (documentation read on 2026-12-13, `STRANDS_INTEGRATION_RESEARCH.md` §2.1 and §13): the default console handler and that `None` disables it; no default loop limits, with opt-in limits; `agent.cancel()`; the hook events named here. The Bedrock-specific findings (Converse with `streaming=False`, the botocore `Config` settings) no longer apply. Nothing has been run.

**Read on 2026-12-14 for 3.2.11 (documentation and source; nothing run, nothing installed).** "Source" means the file was read word for word. "Summary" means only a fetch tool's summary of that part was seen. Google's `ai.google.dev` documentation pages now redirect to the same paths under `aistudio.google.com/docs/`; the addresses below are where the pages were read.

| # | Item | Source (accessed 2026-12-14) | Finding | Status |
|---|---|---|---|---|
| 1 | A Strands Gemini provider exists | <https://strandsagents.com/docs/user-guide/sdk/model-providers/google/>; <https://raw.githubusercontent.com/strands-agents/harness-sdk/main/strands-py/src/strands/models/gemini.py> | `GeminiModel`, a built-in provider; no experimental label seen. The Python SDK now lives in `strands-agents/harness-sdk` (`strands-py/`); the old `sdk-python` paths return 404 | Verified (source); the label from a summary |
| 2 | Package, import, class, arguments, version | Same; <https://raw.githubusercontent.com/strands-agents/harness-sdk/main/strands-py/pyproject.toml>; <https://github.com/strands-agents/harness-sdk/releases> | Extra `gemini = ["google-genai>=1.68.0,<3.0.0"]`; import `strands.models.gemini` (summary); `__init__(*, client=None, client_args=None, **model_config)` with `model_id` required and `params`; latest Python release tag `python/v1.69.0` (its year isn't shown) | Signature and extra verified (source); release to be checked on PyPI before pinning |
| 3 | Text and image input | gemini.py; <https://aistudio.google.com/docs/image-understanding> | Images go inline as bytes with a MIME type from `mimetypes`; Gemini accepts JPEG, at most 3,600 images and 20 MB of inline request per call | Verified (source, documentation); the `jpeg` lookup on Lambda **(verify)** |
| 4 | Structured output for `SegmentationResult` and `StepVisuals` | <https://strandsagents.com/docs/user-guide/sdk/agents/structured-output-behavior/>; Strands `tools/structured_output/_structured_output_context.py`; <https://aistudio.google.com/docs/structured-output> | Strands turns the schema into a tool and forces it (`tool_choice` "any") through the normal streamed call. Gemini strips some JSON Schema keywords (`maxLength` and others), keeps `minItems` and `maxItems`, and doesn't guarantee values | Mechanism verified (source); behavior with these schemas **(verify, GEM8)**. Code's Pydantic checks enforce every constraint anyway |
| 5 | Retry controls, hooks, callbacks and limits | Strands `retry/model_retry_strategy.py`, `hooks/events.py`, `types/agent.py`, `agent/agent.py`; <https://strandsagents.com/docs/user-guide/sdk/agents/retry-strategies/> | `retry_strategy=None` gives one attempt; the default retries only `ModelThrottledException` (6 attempts, 4–240 s); `BeforeModelCallEvent.cancel` "ends the turn without calling the model"; invocation `limits` with `turns` and `structured_output_attempts` | Verified (source), except whether the hook fires before a forced structured-output retry, and whether reaching the attempt limit raises or returns `limit_structured_output_attempts` (the documentation says both) **(verify)** |
| 6 | Authentication from Lambda | <https://googleapis.github.io/python-genai/>; `google/genai/_api_client.py` | `genai.Client(api_key=…)`; otherwise `GOOGLE_API_KEY` or `GEMINI_API_KEY` from the environment, `GOOGLE_API_KEY` first | Verified (documentation, source) |
| 7 | Secure key storage | <https://aistudio.google.com/docs/api-key>; the AWS pages in row 15 | Never in Git or client-side code; restrict the key; after a leak, create and deploy a new key, then disable the old one | Verified (documentation) |
| 8 | Limits and pricing | <https://aistudio.google.com/docs/rate-limits>; <https://aistudio.google.com/docs/pricing>; <https://aistudio.google.com/docs/billing>; <https://aistudio.google.com/docs/models/gemini-3.5-flash-lite>; <https://aistudio.google.com/docs/models/gemini-3.6-flash> | Limits are requests per minute, input tokens per minute and requests per day, per project, not per key; the numbers are shown only in AI Studio; Tier 1 needs billing and at least $5 prepaid. Both models: 1,048,576 input and 65,536 output tokens; prices in "Token ceilings and cost" | Structure and prices verified (documentation; the Flash-Lite price from its model page); this project's limits unknown **(verify in AI Studio)** |
| 9 | English, Hindi and Hinglish | <https://aistudio.google.com/docs/troubleshooting> | No list of supported languages was found (the languages page returns 404). The troubleshooting page says the API "supports only a number of select languages" | **Not verified.** GEM-L1 with synthetic Hinglish; the grounding checks still decide every sentence |
| 10 | JPEG analysis | Image understanding page; <https://aistudio.google.com/docs/tokens> | JPEG is supported; tokens are counted in 258-token tiles | Verified (documentation); quality on cooking frames unknown |
| 11 | Data handling, retention, training use, deletion | <https://aistudio.google.com/docs/terms> (effective 23 March 2026); <https://aistudio.google.com/docs/usage-policies>; <https://aistudio.google.com/docs/logs-policy>; <https://aistudio.google.com/docs/zero-data-retention>; <https://aistudio.google.com/docs/files> | Summarized in §12.10 | Verified as documentation; Google's practice can't be checked by the project |
| 12 | Regional processing or residency | Terms; <https://aistudio.google.com/docs/available-regions> | No residency option found; data "may be stored transiently or cached in any country"; India and Australia are available regions | Verified (documentation) |
| 13 | Free tier | Terms; pricing page | Content used to improve Google's products; human reviewers may read it; "Do not submit sensitive, confidential, or personal information" | Verified (documentation): **unsuitable for external-video content** |
| 14 | Network and timeout behavior from Lambda | <https://docs.aws.amazon.com/lambda/latest/dg/configuration-vpc-internet.html>; `_api_client.py`; <https://aistudio.google.com/docs/api-errors> | A function without a VPC configuration has internet access by default; the timeout is in milliseconds and handed to the HTTP library as one number; nothing found on server-side processing after a client timeout or disconnect | Internet access verified (documentation); timeout semantics and the endpoint's host name **(verify)** |
| 15 | Package size and cold start; AWS key storage | <https://raw.githubusercontent.com/googleapis/python-genai/main/pyproject.toml>; <https://aws.amazon.com/systems-manager/pricing/>; <https://docs.aws.amazon.com/systems-manager/latest/userguide/sysman-paramstore-access.html>; <https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/dynamic-references-ssm-secure-strings.html>; <https://aws.amazon.com/secrets-manager/pricing/>; <https://docs.aws.amazon.com/lambda/latest/dg/configuration-envvars-encryption.html> | `google-genai` 3.x needs `anyio`, `google-auth[requests]`, `httpx2`, `pydantic`, `requests`, `tenacity`, `websockets` and more (2.x is expected to use `httpx` instead, not checked); standard parameters and standard-throughput API calls have no additional charge; the default `aws/ssm` key grants `Decrypt` to all principals in the account; `ssm-secure` references aren't supported in Lambda environment variables; Secrets Manager is $0.40 per secret per month (from the page's examples) | Size and cold start **unmeasured**; the storage facts verified (documentation); whether the role also needs `kms:Decrypt` **(verify)** |

**Still unverified (§17.3):** every row marked (verify) above, in the pinned releases; whether the hook fires before a forced structured-output retry; the success stop reason with forced structured output; whether exception messages can carry prompt text (assume they can; `google-genai` errors carry the response body); whether separate agents in separate threads are safe; whether the timeout bounds a streamed request; how a client-side timeout is billed; this project's rate limits; Hindi and Hinglish quality; package size and cold start.

#### Integration claims register (new in 3.2.12)

Every claim the design makes about Strands, `google-genai`, httpx or asyncio, with a test that would settle it. Statuses: **verified (source)** or **verified (documentation)** means the code or page was read word for word on the date given, and nothing has been run; **researched, untested** means it rests on a summary or an inference; **assumed** means the design treats it as true without evidence; **unresolved** means unknown. No claim here has been tested.

| # | Claim | Package, API or behavior | Reproducible test | Expected | Status |
|---|---|---|---|---|---|
| IV1 | `GeminiModel` exists and takes an injected client and a model ID | `strands.models.gemini.GeminiModel(client=…, model_id=…, params=…)`, pinned `strands-agents[gemini]` | In a clean environment with the pinned wheels: import it and build it with a `genai.Client` pointed at the stub (GEM1) | Builds; no network until a run | Verified (source, 2026-12-14) |
| IV2 | The agent path streams through the async client: one call, one streamed request | `gemini.py`: `client = self._get_client().aio` and `await client.models.generate_content_stream(**request)` | One text-agent call against the stub; count the requests and their paths | 1 request, to the streaming method | Verified (source, 2026-12-15) |
| IV3 | Cancelling in `BeforeModelCallEvent` ends the turn without a model call | Strands hooks | Set the cancel in the hook; count stub requests | 0 requests; a non-success stop reason | Verified (source, 2026-12-14) |
| IV4 | The hook fires before a forced structured-output retry | Strands structured-output loop | The stub returns invalid tool input once; record hook events and requests | 2 hook events, 2 requests | Unresolved |
| IV5 | Which path structured output takes: the forced tool over the stream, or the provider's non-streaming `structured_output` (which calls `client.models.generate_content` on the async client; source, 2026-12-15) | `Agent` with a structured-output model | Inspect the stub's request paths for one run | Only streaming requests, one per call. Anything else is recorded and counted | Unresolved |
| IV6 | Invocation `limits` (`structured_output_attempts`, `turns`) exist, and how retries count as turns | `Agent` call and `invoke_async` signatures | Limits of 2; a stub that always returns invalid output (SA5) | Exactly 2 calls; a documented stop reason | Researched, untested (docstrings) |
| IV7 | `retry_strategy=None` means one attempt | Strands retry module | The stub returns `429` (SA8) | 1 request | Verified (source, 2026-12-14) |
| IV8 | `HttpRetryOptions(attempts=1)` stops every SDK retry, synchronous and asynchronous, connection errors included | `google-genai` 2.x | The stub returns `429`, `503`, `500` and a reset connection, on both paths (SA8, GEM16) | 1 request each | Unresolved (the asynchronous retry seen only in a summary) |
| IV9 | `HttpOptions(timeout=120000)` becomes a 120 s httpx timeout for connect, read, write and pool | `google-genai` 2.x and httpx | The stub delays the connection, the first byte and a middle chunk by 121 s; separately it sends one chunk every 100 s for 400 s | The first three end at about 120 s; the fourth isn't stopped by the client timeout, only by the hard deadline | Researched, untested (httpx documentation 2026-12-15; SDK source 2026-12-14) |
| IV10 | `Agent.invoke_async` exists and accepts `cancel_signal` | Strands `agent.py` | Call it with an event set after 1 s, against a slow stub | Returns with `stop_reason="cancelled"` | Researched, untested (the signature from a summary; the `cancel()` docstring read word for word) |
| IV11 | Cancelling the task with `asyncio.timeout` ends the run promptly, and closes the stream | Python 3.11+ asyncio; Strands; `google-genai`; httpx | The stub streams slowly; a 5 s deadline; measure the elapsed time and whether the stub sees the connection close | `TimeoutError` within about 1 s of the deadline. If the connection stays open, record it; the design doesn't depend on it | `asyncio.timeout` behavior verified (documentation, 2026-12-15); the rest unresolved |
| IV12 | Stop-reason mapping: `SAFETY` → `guardrail_intervened`; other block reasons → `content_filtered`; `MAX_TOKENS` → `max_tokens`; and the success reason with forced structured output | `gemini.py`; Strands event loop | The stub returns each finish reason (SA6, GEM9) | The mapping above; anything unknown handled as unexpected | `SAFETY` and block mapping verified (source, 2026-12-14); `MAX_TOKENS` and the success reason unresolved |
| IV13 | Exception text can carry prompt or response content | Strands and `google-genai` exceptions | Marker text in the stub's error body (GEM13) | Never logged | Assumed that it can (the design logs no message text) |
| IV14 | Separate agents in separate threads, each with its own event loop and client, don't interfere | Strands, `google-genai` | 3 concurrent vision runs against the stub, 50 times | Each result matches its own step | Unresolved |
| IV15 | `callback_handler=None` prints nothing | Strands | Capture standard output during a run (PL3) | Nothing printed | Verified (documentation, 2026-12-13) |
| IV16 | The JPEG MIME lookup gives `image/jpeg` on the Lambda runtime | Python `mimetypes` | On the pinned runtime image (GEM7) | `image/jpeg` | Unresolved |
| IV17 | An explicit `api_key` wins over environment variables | `google-genai` | A decoy `GOOGLE_API_KEY` (GEM5) | The Parameter Store key is used | Verified (documentation and source, 2026-12-14) |
| IV18 | A request-counting stub can be attached: a caller-supplied HTTP client, or `HttpOptions(base_url=…)` | `google-genai` 2.x | Build a client both ways against a local stub server | At least one works, and the count is exact | Unresolved |

(3.2.13) No status in this register has changed, and no test has been run. The 8 and 70 **request** ceilings stay provisional until GEM16–GEM18 count real HTTP requests. Revocation (§8.2) doesn't rely on IV3 or IV4.

If IV2, IV3, IV5, IV7, IV8 or IV10 fails in the pinned releases, O10 applies: model calls stay off unless the user approves another path.

#### Tests (specified; not written or run)

Most tests use a stub in place of Gemini, so they need no model access, no key and no network: either a stub Strands model or, for SA8, SA17 and the GEM tests, a stub HTTP transport under the `google-genai` client. The live tests (GEM-L1–GEM-L4) are separate and never part of an ordinary run. The cutoff and logging tests are PD10, PD11 and PL3 (§12.11).

**Classification (3.2.11).** Provider-independent, unchanged: SA3–SA7, SA9–SA13 and SA15–SA17 (SA17 counts at the stub HTTP transport, as GEM14 does). Gemini-specific, rewritten: SA1, SA2 and SA8. SA14 is replaced by GEM-L1 and GEM-L2. New: GEM1–GEM15 (stub) and GEM-L1–GEM-L4 (live). (3.2.12) New: GEM16–GEM20 (stub) and PV1–PV21 (§8.2); (3.2.13) AG1–AG17 (§5.6), SI1–SI12 (§5.7), PV22 and PV23. Every stub test that expects a model call starts from an eligible job: a registered synthetic stub job, as in PV19. The grounding, quantity, title, transcript and evidence tests don't depend on the provider and are unchanged (SA12 proves it).

| # | What it proves | Setup | Expected |
|---|---|---|---|
| SA1 (rewritten in 3.2.11) | The model comes only from configuration | Build both agents with the variables set, for an eligible job (§8.2); then with each model ID, the key parameter's name and the key value missing or empty | Set: exactly those IDs, a `GeminiModel` holding the client code built, and no Region setting anywhere. Otherwise: no agent, no model call, code `model_config_invalid`, and the stage's normal failure path |
| SA2 (rewritten in 3.2.11) | Unsafe defaults are off | Inspect the built agents, their clients and the package | No console handler, Strands retries off, SDK retries off (`HttpRetryOptions(attempts=1)` and the 120 s timeout on the client the provider holds), no session manager, no telemetry set up, the pinned `strands-agents` and `google-genai` releases installed |
| SA3 | No custom tools in the MVP | Inspect both agents; the stub asks for a tool named `read_file` | Only Strands' structured-output mechanism is registered. The requested tool isn't run, and the run ends as a non-success (fallback, or `unavailable`) |
| SA4 | No history crosses runs | Two stage runs and two vision steps in one warm process, with marker text in the first | The stub sees nothing from the first run in the second. No agent object exists at module level |
| SA5 | Structured-output attempts are bounded | The stub always returns invalid output | Exactly 2 model calls. Then the deterministic fallback (text) or `unavailable` (vision). No third call |
| SA6 | Every stop reason is handled | One case for each stop reason in the outcome table, plus an invented one | Each gives the table's outcome. Only the success set counts as success; the invented reason is handled as unexpected |
| SA7 | Exceptions are handled | The stub raises each exception in the table | The table's outcome. On the third segmenting attempt, no model call and the fallback |
| SA8 (rewritten in 3.2.11) | No SDK or Strands retries | A stub HTTP transport under the `google-genai` client returns, in separate cases, `429 RESOURCE_EXHAUSTED`, `503 UNAVAILABLE`, a `500`, a connection error and a timeout, on each of the synchronous and asynchronous paths the provider uses | Exactly 1 HTTP request in each case: no SDK retry, no back-off delay, no Strands retry. Then the outcome table's result (a handled error, or `unavailable`) |
| SA9 | Not enough time before the first call | A fake Lambda context with less than 390 s left, for each agent; then the same on segmenting's last attempt | No agent built and no call. Text: handled error `model_time_reserve`, the lease released, `next_attempt_at` set; on the last attempt, the deterministic fallback with no call. Vision: no step file; a continuation invoked; the step later runs with its full 2-call budget |
| SA10 | The text agent sees only IDs and text | Capture what the stub receives | Utterance IDs and texts only. No speech times, job ID, S3 key, token or URL |
| SA11 | The vision agent sees only its step | Capture what the stub receives for step 2 | Only step 2's sentences, utterances, translations, ingredients and `ok` frames. No other step's content, no job ID, key or absolute time |
| SA12 | Grounding doesn't depend on the calling layer | A static import check; then G1–G73 and the §6.5 rows with the Strands layer present; then a stub run that returns a fixed `SegmentationResult` | `grounding.py`, `spoken_quantity.py`, `quantities.py`, `intervals.py` and `titles.py` import nothing from Strands or `agents.py`. Every G and Q/N/A result is as specified. The stub run's `recipe.json` is byte-identical to one built from the same `segments.json` fixture |
| SA13 | Vision failures degrade | The stub fails step 2 in each way the table lists; then every step | Step 2 `unavailable`, other steps analyzed, the job `DONE` with `partial`. With every step failing: `unavailable`, the same speech recipe, never `FAILED` |
| SA14 | **Replaced in 3.2.11 by GEM-L1 and GEM-L2.** The number isn't reused | — | — |
| SA15 (3.2.10 review) | Not enough time before the second call | The stub returns invalid output on the first call, and the fake clock leaves less than 390 s after it; once for a structured-output retry (in the hook) and once before a stage-code repair | Exactly 1 call. Text: handled error `model_time_reserve` (the fallback only on the last attempt). Vision: step `unavailable`, with no second call; the other steps still check the reserve before their own calls |
| SA16 (3.2.10 review) | A call takes longer than expected | The stub blocks past the fake context's remaining time; the harness then ends the run as a Lambda timeout would | Nothing written for that call and the lease not released. Once the lease expires, a simulated `recover_jobs` re-invokes with `attempts` + 1. Vision: only steps without a written result run again. Segmenting's third attempt makes no call. The test passes without `agent.cancel()` |
| SA17 (3.2.10 review; changed in the final correction) | The model-call budget is never exceeded | The stub always returns invalid output; separately, every request is throttled. A whole `SEGMENTING` stage through its 3 attempts, failed by a storage stub and retried once; and a whole `ANALYZING_VISUALS` stage of 25 steps with 2 simulated lost invocations; with `GROUNDING_VERIFIER=false` | Counted at the HTTP stub: `SEGMENTING` at most 4 calls and 4 requests per allowance, 8 for the job, none on any attempt 3; `ANALYZING_VISUALS` at most 62 and 62. No call for the verifier, bisection or `look_closer`; no frame with `role: "refine"` |

**Gemini-specific tests (new in 3.2.11; specified, not written or run).** A stub HTTP transport, no key and no network.

| # | What it proves | Setup | Expected |
|---|---|---|---|
| GEM1 | Provider set-up | Build each agent for an eligible job (§8.2) with fake configuration | A `GeminiModel` holding the client code built (one HTTP attempt, the 120 s timeout), the configured model ID, and `max_output_tokens` and the thinking level in `params`; no `client_args`; a new client for each run |
| GEM2 | A missing or bad key fails closed | The parameter missing, access denied, decryption refused, an empty value | No agent, no HTTP request, `model_config_invalid`. The log holds no parameter value and no key bytes |
| GEM3 | A missing model ID fails closed | `TEXT_MODEL_ID` empty; `VISION_MODEL_ID` empty with visuals on | As SA1, for each |
| GEM4 | The kill switch and the deployment precondition (3.2.12: deployment settings only; the job-level check is PV1–PV23) | `MODEL_CALLS_ENABLED` missing, `false`, `TRUE`, `1`; then `true` with `PURGE_DEADLINE` set to a time instead of `none` | No key read, no agent, 0 HTTP requests. Segmenting writes the deterministic fallback on its **first** attempt with `model_calls_disabled`; every vision step `unavailable`; the job `DONE` |
| GEM5 | The key stays out of reach | A marker key in the stub Parameter Store. Capture every request, the system prompt, the messages and all log lines; inspect the function's environment and the template; then set a decoy `GOOGLE_API_KEY` in the test process | The marker appears only where the SDK sends credentials (a request header, **verify**), never in a body, prompt, message or log line. No `GEMINI_API_KEY` or `GOOGLE_API_KEY` in the environment or template. With the decoy set, requests still carry the Parameter Store key |
| GEM6 | Text input as specified | Capture the stub request for one segmenting run | The system instruction and `id: text` lines only (with SA10); the forced structured-output tool declared; no image part |
| GEM7 | Image input | One `ok` frame; then a runtime whose `mimetypes` table lacks `.jpeg` | First: an inline part with `image/jpeg`. Second: the check fails before any request, and the run's vision steps are `unavailable`; nothing is sent as `application/octet-stream` |
| GEM8 | Structured output | The stub returns a valid forced tool call for each schema; then one that breaks a constraint Gemini doesn't enforce (a string over its maximum length, an unknown field) | Valid: the parsed `SegmentationResult` or `StepVisuals`. Broken: rejected by code's Pydantic check and handled as invalid output (the SA5 path) |
| GEM9 | Malformed output | Non-JSON text; no tool call; truncated JSON with finish reason `MAX_TOKENS` | At most 2 requests; then the deterministic fallback (text) or `unavailable` (vision). `MAX_TOKENS` maps to `max_tokens` |
| GEM10 | Rate limiting | `429` and `503` on the first request; separately on the second | Exactly 1 request per call, no back-off sleep, no Strands retry; handled error (text) or `unavailable` (vision); the budget counts each request |
| GEM11 | Authentication and billing failures | `400` with an invalid-key message, `401`, `403`, `402`, `404` | 1 request each; the outcome table's result. The log holds `model_error:ClientError:<status>` and nothing from the response body |
| GEM12 | Network failure and timeout | A connection error; a stream that sends one chunk and then stalls past the timeout | 1 request; handled error or `unavailable`. With SA16, a stall past the invocation's time loses the run safely |
| GEM13 | No content in logs | Marker text in the transcript, in the stub's error body and in its streamed chunks; run GEM9–GEM12 with the library loggers at the configured levels | The marker appears in no log line from the application, Strands, `google-genai`, the HTTP library or the runtime (with PL3) |
| GEM14 | The budget with Gemini's wire format | SA17's two cases through the stub HTTP transport | The same ceilings: 8 requests per job with visuals off, 70 with them on |
| GEM15 | The cutoff during a stream | The cutoff passes after the first chunk; the stream then completes with valid output | Output discarded; nothing written, the fallback included; no further request (with PD11) |
| GEM16 (3.2.12) | No hidden SDK requests | The stub returns `429`, `503`, `500`, a reset connection and a read timeout, on the synchronous and asynchronous paths; it counts requests to every host | Exactly 1 request per model call, in every case (IV8) |
| GEM17 (3.2.12) | No hidden structured-output requests | Valid forced output; invalid once; invalid twice | 1, 2 and 2 requests, all to the streaming method (IV5) |
| GEM18 (3.2.12) | The hard deadline and partial output | A stream that sends a chunk every 100 s; a stream that stops in the middle of the tool input; a 5 s deadline on a fake clock | The run ends at the deadline with `model_deadline` (or as a non-success for the stopped stream). Nothing parsed or written; the request counted once; no further request (IV9–IV11) |
| GEM19 (3.2.12) | The per-job reservation | `model_calls_reserved` at the cap minus 1; separately, the reservation write fails | No run and 0 requests; `model_budget_exhausted`; text falls back, the vision step is `unavailable` |
| GEM20 (3.2.12) | Strict output validation | Valid output with an extra nested field; a number given as a string; a required field missing; an empty object; a valid object after a `MAX_TOKENS` stop | Each one invalid or non-success; the SA5 path; nothing written |

**Live tests (only after approval and the Gemini setup above; synthetic material only, as registered synthetic jobs that pass §8.2; each request counts against the budget and costs money).**

| # | What it proves | Setup | Expected |
|---|---|---|---|
| GEM-L1 | The text model works on Hinglish | The synthetic Hinglish reference transcript (§6.1) through the deployed role | Valid `SegmentationResult`; every ID exists; the grounding results recorded (how many sentences fall back); the logs hold only fixed codes and numbers |
| GEM-L2 | The vision model accepts a frame | One synthetic JPEG frame with `VISUALS_ENABLED=true` | Valid `StepVisuals` naming that frame |
| GEM-L3 | A rejected key fails safely | A disabled test key in the parameter; then the working key restored | Handled error or `unavailable`; no key, body or message in the logs |
| GEM-L4 | The estimates hold | Request times and token counts from GEM-L1 and GEM-L2 | Request time well under the 300 s run deadline; tokens under the ceilings; (3.2.12) the hook's `model_calls` matches the request count wherever it can be observed ("Logical calls and HTTP requests"). If not, change the reserve or the ceilings in a design revision |

### 8.2 Job-level model-call eligibility: synthetic provenance (new in 3.2.12; proposed, O23, O24)

**Status.** Proposed. Not written, not tested, not run anywhere. **Until PV1–PV23, SI1–SI12 (§5.7) and GEM16–GEM20 are written and pass, model calls stay off** (`MODEL_CALLS_ENABLED=false`) on every deployment, and every job gets the speech-only recipe.

**Why.** Google keeps what it receives (§12.10), so external-video content must never reach Gemini. (3.2.13) This check protects Gemini only. Transcribe has already run by then, and the AWS retention gate (§5.6) protects it. 3.2.11 decided that from two deployment settings. A setting describes the deployment, not the video: it can be wrong, and an external upload can arrive on a deployment set up for synthetic material. The decision has to rest on evidence about the specific job.

#### What counts as synthetic, and who says so

- **A synthetic test video** is a file the developer made for this project: independently authored or generated, not derived from any recording, with no external video, no recording of a real person (the developer included) and nothing private in it. This is the existing definition (§12.10, "Two kinds of test input"). How such media is produced is still open (O9).
- **Who classifies:** only the developer, acting as the operator, by hand, before the upload. Never the frontend; never a request field, header or upload form field; never object metadata or tags; never a Lambda or a model; and **never automated video analysis**. No automated check can reliably tell synthetic material from a real recording, and none is used.
- **What the classification is:** the operator's statement that one exact file, identified by its SHA-256, is synthetic. It's a trust anchor, not a proof. The design proves only that a job's bytes are the bytes the operator registered.

#### What is verified, and what is only stated (3.2.13)

| | |
|---|---|
| **The system verifies** (once built and tested) | The SHA-256 of the job's frozen source equals a hash in the registry; the entry is valid, unexpired and claimed by this job alone; the frozen object hasn't been written again since the freeze (§5.7) |
| **The operator states** | That the registered file is synthetic as defined above, and that they inspected that exact file before registering it |
| **The system can't establish** | Where the file came from; whether a real person, someone else's footage or music is in it; whether the operator inspected it; whether the right file was hashed. No hash, signature or analysis in this design changes that |
| **If the wrong file is registered** | Both gates let it through. Its audio goes to Transcribe even while the AWS gate is closed, and its transcript and frames go to Google, which may keep them for up to 55 days with no way for the project to delete them. Nothing raises an alarm |

**Why an operator allowlist is still the choice.** A stronger guarantee would need evidence of origin that the developer can't simply assert, such as content credentials signed by the tool that generated the media. That wasn't researched for this revision. It would depend on how synthetic media is produced, which is still open (O9), and it would add key and certificate handling. No materially stronger mechanism that fits four days has been established.

**If a wrong registration is found:**
1. Stop all Google traffic: disable the Gemini key in AI Studio and set `ModelCallsEnabled=false` ("Revocation" below).
2. Remove the entry. Set `JOBS_ENABLED=false`, and wait out the leases and any running Transcribe job.
3. Run the §12.10 purge for that file's jobs, its Transcribe jobs included.
4. Record a **miss**: what was sent, to whom and when. Google's copy can't be deleted. Content Transcribe may have stored can be raised with AWS Support (§12.10).
5. If the file came from a creator, check what the permission requires, and tell them.

#### Registering a file: the procedure (3.2.13; not yet performed)

One person does every step, so no second reviewer catches a mistake. The steps are there to make a mix-up unlikely.

1. **Make it** in a folder used only for synthetic material, never a folder that has held an external video. Note how it was made: the tool, the script, and each input.
2. **Export the final file**, and don't edit, rename or convert it afterwards.
3. **Inspect that exported file.** Play it from start to end with sound. Every answer must be "no": a real person's voice, face or hands; someone else's footage, audio, music or images; anything private on screen; personal details in the file's metadata (`ffprobe` shows it). If any answer is "yes" or "not sure", stop and don't register it.
4. **Hash it twice**, with two different tools, and check that the two results agree:

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath "<file>").Hash.ToLower()
certutil -hashfile "<file>" SHA256
```

5. **Check it against the external videos.** Hash any external file held at that moment, and confirm that none matches. Don't write those hashes down.
6. **Add the entry** in the AWS console: a new `id`, the 64-character hash pasted rather than typed, and an `expires_at` as short as the test needs. Save it, reopen it, copy the saved hash back out, and compare it with the output of step 4 by machine, not by eye.
7. **Upload that same file** from that same folder. A job that's allowed shows that the bytes match the entry. It doesn't show that step 3 was done properly.
8. **Remove the entry** when the job has finished.

Keep a short registration log outside the repository: the entry ID, the date, how the file was made, and "inspected: yes". The log supports the operator's statement. It isn't evidence the system checks.

#### The synthetic registry

One **standard String parameter** in Parameter Store (not secret, so not a SecureString), named by `SYNTHETIC_REGISTRY_PARAM`. The operator creates and edits it **by hand in the AWS console**. No Lambda role has any SSM write permission on it. Only `build_recipe` and (3.2.13) `start_transcription`, for the AWS gate (§5.6), can read it (§12.5). The template holds only its name.

```json
{"v": 1, "entries": [
  {"id": "syn-03", "sha256": "<64 lowercase hex characters>", "expires_at": 1797638400}
]}
```

- **Strict format.** `v` is 1. Every entry has exactly `id` (`syn-` and then 1–32 characters from `a–z`, `0–9` and `-`), `sha256` (64 lowercase hex characters) and `expires_at` (UTC epoch seconds), and entry IDs are unique. Anything else makes **the whole registry invalid**, and every check denies (`provenance_invalid`): an unknown field, a bad value, malformed JSON.
- **Short-lived (estimate, O24).** An entry is valid only while `now < expires_at ≤ now + 7 days`. An entry set further ahead is invalid, so a forgotten entry can't stay usable.
- **Size.** A standard parameter holds at most 4 KB (<https://docs.aws.amazon.com/systems-manager/latest/userguide/parameter-store-advanced-parameters.html>, read 2026-12-15): about 30 entries, enough for the event.
- **History.** Each edit creates a new version, and up to 100 versions are kept (<https://docs.aws.amazon.com/systems-manager/latest/userguide/sysman-paramstore-versions.html>, read 2026-12-15). The version a decision used is recorded on the job item, so the registry content that allowed a job can be traced.
- **Revocation.** Removing an entry stops every later check that relies on it, so no **new** agent run starts (PV16). A run already past its check may finish (3.2.13, "Revocation" below, PV22).
- **Content.** Hashes, entry IDs and times of synthetic files only. Never a hash of an external video.

#### Establishing the decision (once per job, in `SEGMENTING`)

`build_recipe` runs these steps in `SEGMENTING`, after it has claimed the lease and before any key read or agent. Only `SEGMENTING` can establish a decision. The vision path only verifies one.

1. **Deployment conditions.** If the kill switch isn't exactly `true`, or `PURGE_DEADLINE` isn't `none`: deny, `model_calls_disabled`. Nothing is hashed.
2. **An earlier decision stands.** Read the job item with a strongly consistent read. If `provenance` exists, go to "Verifying before every agent run". A deny is final for the job (`provenance_denied`).
3. **The freeze is complete.** `source_etag` and `source_checksum` must be present (§5.2). Otherwise deny, `provenance_unavailable`.
4. **Hash the frozen source.** Stream `sources/{jobId}/video` with `IfMatch=source_etag` and compute its SHA-256 in memory. S3 answers `412 Precondition Failed` when the ETag doesn't match (GetObject API reference, read 2026-12-15): deny, `provenance_mismatch`. Any other error: deny, `provenance_unavailable`. (3.2.13) The same response's `Last-Modified` must equal `source_last_modified`, and the transcript's `jobName` must equal the job's `transcribe_job`; otherwise deny, `provenance_mismatch`. Together these show that Transcribe read the bytes being hashed, within the limits in §5.7. The hash stays in memory unless the decision is allow.
5. **Look it up.** Read the registry (`GetParameter`: its value and version). Unreadable: `provenance_unavailable`. Invalid: `provenance_invalid`. Only an expired entry with this hash: `provenance_expired`. No entry with this hash: `provenance_missing`.
6. **Claim the entry for this job.** Conditional put of `prov#{entry_id}` with `job_id`, `source_etag` and `claimed_at`, on the condition `attribute_not_exists(pk)`. If the item already exists with this job's ID and `source_etag` (a re-run of the same job), go on. If it exists for another job or another object: deny, `provenance_already_used`. Any other error: `provenance_unavailable`. One entry allows one job; to run the same file again, the operator adds a new entry with a new ID. That two concurrent claims can't both succeed rests on DynamoDB's conditional writes **(verify: the page read on 2026-12-15 describes the condition for one write and doesn't discuss concurrent writers; PV15 tests it; A18)**.
7. **Record the decision.** Conditional update of the job item: `SET provenance = :p` if `attribute_not_exists(provenance) AND source_etag = :etag AND lease_owner = :me`. An allow record holds the entry ID, the hash, `source_etag`, the source checksum value, the registry version, `valid_until` (the entry's `expires_at`) and `decided_at`. A deny record holds only the reason and `decided_at`, never a hash. If the write fails, this run makes no call.
8. Only after an **allow** record is written does the run go on to "Verifying before every agent run", then the reservation, the key read and the agent.

**A denied job** continues with no model call. `SEGMENTING` writes the deterministic fallback on its first attempt, the visual stages mark every analyzed step `unavailable`, and the job ends `DONE` with the speech-only recipe and the warning "AI wording and visual analysis weren't used for this video". **A denial never switches to another provider.** The code has no other provider; the only alternative is the deterministic path.

#### Verifying before every agent run (both agents, independently)

The agent module has only two entry points, `run_text_agent(job_id, …)` and `run_vision_agent(job_id, step, …)`. **Each begins by calling `require_eligibility(job_id, kind)` itself**, before the reservation, the key read, the client and the agent. Stage code also checks before it calls them, but the entry points don't trust their caller: a test harness, a recovery path, a future code path or a direct call all get the same check. `require_eligibility` returns a grant or raises `EligibilityDenied`. Only the eligibility module creates grants (PV18), and the agent builders accept nothing else.

| Check | Text agent | Vision agent |
|---|---|---|
| Kill switch exactly `true`; `PURGE_DEADLINE` = `none` | Yes | Yes |
| Job item, strongly consistent read: `provenance.decision` is `allow` | Yes (written in step 7 above) | Yes. A missing record is `provenance_missing`: the vision path never creates one |
| The record's `source_etag` and checksum value equal the job item's current `source_etag` and `source_checksum` | Yes | Yes |
| `HeadObject` on `sources/{jobId}/video` returns the same ETag and (3.2.13) the recorded `source_last_modified` | Yes | Yes, so an object replaced after the decision is caught, even if the original was put back (PV7, SI5, SI8) |
| The claim item `prov#{entry_id}` names this job and this `source_etag` | Yes | Yes |
| The registry, read again, still holds the entry with the same hash, valid; and `now < valid_until` | Yes | Yes |
| `frames.json` records the same `source_etag` (§7.1) | — | Yes |

Any failed check, and any error while checking, denies with its reason code. Nothing is retried within the run. The grant carries the job ID, `source_etag` and `valid_until`. The before-call hook (§8.1) also refuses a call once `valid_until` has passed, or if the grant's job ID differs from the run's. (3.2.13) That is an extra, not a guarantee: whether the hook runs before a structured-output retry is unresolved (IV4). The checks cost a few reads per agent run, and a job has at most about 26 runs.

**Every way into `build_recipe` passes the same code.** S3 events, the self hand-off, `recover_jobs` re-invocations (the scheduled EventBridge path), manual retries and duplicate events all reach stage code, and stage code reaches Gemini only through the two entry points. A duplicate event that loses the lease claim exits before any check (§4.6 #5). A manual retry keeps `provenance` (§4.5). `recover_jobs` itself has no key, no registry access and no Google client. The grounding verifier, if it's ever turned on, is a text-agent run through `run_text_agent`, so it gets the same check; the deferred features (bisection, `look_closer`) have no code path.

**Offline tools.** `local_run.py` and any other local script never call Gemini, with or without a key. They use saved `segments.json` and `visuals/` fixtures, or a stub model. A key on a developer machine would bypass this check, so none is kept there (§12.5).

#### Revocation (3.2.13; proposed, O30)

**Chosen: revocation prevents new agent runs. A run that already passed its check may finish.**

| | What happens after the operator removes the entry |
|---|---|
| A run that hasn't done its check yet | Denied, `provenance_revoked`. No request |
| A run already past its check | May finish: at most 2 model calls, a structured-output retry or repair included, and at most the 300 s run deadline (an estimate; IV11 is unresolved). Up to 3 vision runs can be in this state at once |
| A job that hasn't reached Transcribe, when the AWS gate is closed | Refused at admission (§5.6, AG11) |
| A Transcribe job already running | Not stopped |

**Why not check before every HTTP request.** The design can't promise that today. The before-call hook sees Strands' model calls, not HTTP requests. Whether it runs before a structured-output retry is unresolved (IV4), and it can't see a retry made inside the Google SDK (IV8). Claiming more would rest on untested behavior.

**What that means for security.** Within one run, the second request sends the same transcript or frames again, with the model's first answer and the error. So letting a run finish discloses no **new** source content to Google, but it does send that content a second time. Up to 3 vision runs may each still be sending their first request, for a step Google hasn't seen yet. Revocation is therefore a way to stop further use, **not an emergency stop**.

**Emergency stop.** Disable the Gemini key in AI Studio. That is the only control that acts on each HTTP request, because Google then refuses it, and it doesn't depend on this application. A refused request has still been sent, with its content. How quickly a disabled key stops working, and what Google keeps from a refused request, are **(verify)**. Also set `ModelCallsEnabled=false` and redeploy; invocations already running keep their old value.

**Delay.** The GetParameter reference (read 2026-12-16) doesn't say whether a read straight after an edit returns the new value **(verify)**. A run that starts within moments of the edit might still see the entry.

#### Reason codes and logging

Codes: `model_calls_disabled`, `provenance_missing`, `provenance_invalid`, `provenance_expired`, `provenance_mismatch`, `provenance_already_used`, `provenance_revoked`, `provenance_unavailable` and `provenance_denied` (an earlier deny on the job). Logs hold only `eligibility:<decision>:<code>`, the agent kind and step, and the registry version number. **Never** the hash, the entry ID, the registry's value, transcript text, frame contents or the key (§12.6).

#### What this does and doesn't establish

- **It does establish** (by design; nothing is built or tested) that a model call happens only for a job whose frozen source bytes equal a file the operator registered, claimed for that job alone, and unchanged since the freeze. A missing, invalid, expired, mismatched, reused or unverifiable classification gives zero requests. Deployment settings alone can never allow a call. Both agents check on their own.
- **It doesn't prove** that the registered file really is synthetic, and it isn't independent verification of anything about the file's origin: the operator's statement is the trust anchor, and registering the wrong file is an operator error the design can't detect (A17). It doesn't protect against someone who controls the operator's AWS console identity, who could edit the registry. And it doesn't protect against a compromised `build_recipe` role, which holds the key, has internet access and could already send data anywhere (§12.12). Nor does it make Google's retention acceptable for external-video content; it keeps that content away as long as the operator doesn't register it. (3.2.13) And it doesn't protect Transcribe (§5.6).
- **Bound to the source, and through it to the transcript (rewritten in 3.2.13).** The hash covers the frozen object. Transcribe can't pin its input, so the link to the transcript rests on showing that the object wasn't written between the freeze and this check. §5.7 gives the argument, the conditions it needs, and the cases it can't cover: a compromised `start_transcription` or `build_recipe` role, or an administrator.
- **Cost and time.** Hashing up to 500 MB takes an estimated 10–30 s (estimate; measure on Day 2), once per job, and only when the deployment conditions hold.

#### Alternatives considered

| Option | Why not |
|---|---|
| A frontend checkbox, a request field, an upload form field, object metadata or tags | Client-controlled: any client can set them. `POST /jobs` already rejects unknown fields |
| A deployment setting (3.2.11) | Describes the deployment, not the job. Kept only as a precondition |
| A second, "synthetic" demo code | A bearer secret: it says who uploads, not what is uploaded, and works for any file |
| Automated detection of synthetic video | Not reliable. Never used as a reason to allow |
| A signed manifest (HMAC or a signature) | Adds key management. A parameter only the operator can write gives the same guarantee here |
| A registry in DynamoDB | `build_recipe` can write the table, so a buggy or compromised role could add entries. It can't write the parameter |
| A new state that waits for manual approval of each job | A new state and route; more than the hackathon needs |

#### Tests (specified; not written or run)

All of these run with stubs: a stub Parameter Store, DynamoDB Local or a stub, a stub S3, and a stub HTTP transport that records **every outbound request to any host**, so a silent switch to another provider would show. "Gemini requests" is that count. Unless a row says otherwise, the kill switch is `true` and `PURGE_DEADLINE` is `none`, so only the job-level check is under test. (3.2.13) An unregistered job can no longer reach `SEGMENTING` with these settings, because admission refuses it before Transcribe (§5.6). So in PV1–PV3 and PV6–PV11, **a test fixture places the job directly in its stage** whenever the row needs an unregistered or otherwise inadmissible one. That shows the Gemini gate holds on its own, even if the AWS gate failed.

**Negative tests.** The expected Gemini request count is 0 in every row.

| # | Initial state | Trigger | Expected decision | Expected job state or error | Gemini requests |
|---|---|---|---|---|---|
| PV1 | An ordinary external (unregistered) video's job, placed in `SEGMENTING` with a transcript (3.2.13); a valid registry with no matching hash | `SEGMENTING` runs | Deny, `provenance_missing` | Fallback on attempt 1; visuals `unavailable`; `DONE`, speech-only, with the warning; `provenance` is a deny record with no hash | 0 |
| PV2 | A valid registry with no entry for the file | (a) `POST /jobs` with `"synthetic": true` in the body; (b) a valid `POST /jobs`, then an upload whose form adds a `synthetic` metadata or tag field; (c) an `X-Synthetic: true` header on every request | (a) no job; (b), (c) (3.2.13) refused at admission (§5.6, AG10); placed directly in `SEGMENTING`: deny, `provenance_missing` | (a) `400 INVALID_REQUEST`. (b) The upload rejected by the POST policy **(verify)**, or, if accepted, the field ignored. (c) The header ignored. Then `FAILED / SOURCE_NOT_ALLOWED`, or the PV1 outcome for the job placed directly | 0 |
| PV3 | A job reaches `ANALYZING_VISUALS` with no `provenance` attribute (removed for the test) | The vision stage runs | Deny, `provenance_missing` | Every step `unavailable`; `DONE`; the vision path creates no record | 0 |
| PV4 | An allow record whose `source_etag` differs from the job's `source_etag`; separately, one whose checksum value differs | The next agent run (text on a re-run; vision) | Deny, `provenance_mismatch` | Text: fallback. Vision: steps `unavailable`. `DONE` | 0 |
| PV5 | (a) The claim item `prov#{entry_id}` holds another job's ID; (b) an allow record copied from job A's item into job B's | (a) `SEGMENTING`; (b) the vision stage for job B | Deny: (a) `provenance_already_used`; (b) `provenance_mismatch` (the claim item names job A) | Fallback, or steps `unavailable`; `DONE` | 0 |
| PV6 | (a) Malformed registry JSON; (b) an entry with an unknown field; (c) a 63-character `sha256`; (d) `expires_at` in the past; (e) `expires_at` 8 days ahead; (f) `valid_until` passes between `SEGMENTING` and a vision step | (a)–(e) `SEGMENTING`; (f) the vision stage | Deny: `provenance_invalid` for (a)–(c) and (e); `provenance_expired` for (d) and (f) | Fallback, or steps `unavailable`; `DONE` | 0 |
| PV7 | (a) An allow record exists, then the `sources/` object is replaced with different bytes; (b) the object is replaced before hashing | (a) The vision stage; (b) `SEGMENTING` | Deny, `provenance_mismatch` (the `HeadObject` ETag differs; `IfMatch` gives `412`) | (a) Steps `unavailable`; (b) fallback. The existing freeze checks also apply. (3.2.13) Every other stage, and a swap that's put back, is in SI1–SI9 (§5.7) | 0 |
| PV8 | A job with a deny record, later `FAILED` in `ASSEMBLING` (a storage stub) | (a) `POST /retry`; (b) a test that tries to overwrite the deny with an allow record; (c) `recover_jobs` re-invokes `SEGMENTING` after a lost run | Deny, `provenance_denied`, every time. (b) The conditional write fails | The retry is accepted (`202`) but `provenance` is unchanged; the job reaches `DONE`, speech-only | 0 |
| PV9 | An external video's job in `SEGMENTING` with an expired lease | The scheduled `recover_jobs` run (the EventBridge Scheduler path, simulated) re-invokes `build_recipe` | Deny, `provenance_missing` | Fallback; `DONE` | 0 |
| PV10 | An ineligible job (the PV1 state) | A test harness calls `run_text_agent(job_id, …)` directly, with no stage code; separately, with a grant object built outside the eligibility module | Deny, `provenance_missing`; the forged grant refused (`provenance_denied`) | `EligibilityDenied` before the reservation, the key read or the client; no state change | 0 |
| PV11 | An ineligible job | A test harness calls `run_vision_agent(job_id, step, …)` directly | Deny, `provenance_missing` | `EligibilityDenied` before any key read; no step file written | 0 |
| PV12 | A registered synthetic job | In separate runs: Parameter Store throttles or denies; a DynamoDB read, claim or record write fails; the S3 hash read fails mid-stream or times out; `HeadObject` fails | Deny, `provenance_unavailable` | Fallback (if writing it also fails: the normal storage-error path, and a fresh check on the next attempt); steps `unavailable`; never `FAILED` for this reason alone | 0 |
| PV13 | A registered synthetic job | `MODEL_CALLS_ENABLED` missing, `false`, `TRUE` or `1` | Deny, `model_calls_disabled` | Fallback on attempt 1; `DONE` | 0 |
| PV14 | A registered synthetic job | `PURGE_DEADLINE` set to a time, not `none` | Deny, `model_calls_disabled` | Fallback on attempt 1; `DONE` | 0 |
| PV15 | Two jobs uploaded from the same registered file, one entry | Both reach `SEGMENTING` at the same moment (DynamoDB Local; later the deployed table) | One allow; the other `provenance_already_used` | Both `DONE` | 0 for the denied job (the allowed job's requests are within its budget) |
| PV16 | An allow record exists; the operator then removes the entry from the registry, before any vision run starts | The vision stage | Deny, `provenance_revoked` | Steps `unavailable`; `DONE` | 0 for the vision stage |

**Revocation and expiry during a run (3.2.13).** These two rows don't expect 0.

| # | Initial state | Trigger | Expected decision | Expected job state | Gemini requests |
|---|---|---|---|---|---|
| PV22 | A registered job; (a) a text run, (b) 3 vision runs at once, all past their check. The stub's first answer in each is invalid, so each needs a second request | The operator removes the entry **between the first and second request** | The running runs may finish (choice A). Every run that starts its check afterwards: deny, `provenance_revoked` | (a) `segments.json` from the second answer if it's valid, then the visual steps `unavailable`; (b) the 3 running steps may finish, the others `unavailable`; `DONE` | At most 2 for each run already past its check. 0 for every later run |
| PV23 | As PV22 (a), but `valid_until` passes between the two requests | The second call | If the hook runs before the retry (IV4): the call is cancelled, `provenance_expired`. If not, the second request is sent. Record which one happens | The fallback, or the second answer; `DONE` | 1 or 2; never more |

**Supporting checks.**

| # | Setup | Expected |
|---|---|---|
| PV17 | Marker values as the hash, the entry ID and the registry text; run PV1–PV16, PV22 and PV23 | No marker in any log line; only `eligibility:<decision>:<code>` and the registry version |
| PV18 | A static check of the source tree | Only the eligibility module constructs a grant. `run_text_agent` and `run_vision_agent` call `require_eligibility` first. No module outside `agents.py` imports `google.genai` or `strands.models.gemini`, except to build the client. `local_run.py` imports neither |

**Positive tests** (stub HTTP transport; synthetic data).

| # | Initial state | Trigger | Expected decision | Expected job state | Gemini requests |
|---|---|---|---|---|---|
| PV19 | A registered synthetic file, entry unexpired; visuals off | Upload; the pipeline runs | Allow; the claim item and the allow record each written once | `DONE`, with AI wording that passed grounding (the cook's words where it didn't) | 1–2 for the segmenting run; at most 8 for the job |
| PV20 | As PV19, visuals on | The pipeline runs | Allow in `SEGMENTING`; then one independent verification before every vision run (eligibility checks = text runs + vision runs) | `DONE`; `visuals_status` `ok` or `partial` | At most 2 per step; at most 70 for the job |
| PV21 | PV19's job, whose `SEGMENTING` fails after its model call (a storage stub fails every write), entry still valid | `POST /retry` | Allow, from the existing record and claim; no second claim | `DONE` | Within the job's reservation; at most 8 for the job |

---

## 9. Recipe JSON schema (version 4; changed in 3.1)

Changes from version 3 (made in 3.1; version 4 is unchanged in 3.2 apart from the gaps example and the servings note below):
- `instruction` (a single string) becomes `instruction_sentences[]`, each with its support (§6.3).
- New per-step `details` for duration, heat and done-when.
- Quantities gain `parse` (§6.4).
- Ingredient uses gain `observed_counts[]`, kept separate from `quantity` (§7.4).

Stored at `work/{jobId}/recipe.json`. Quotes and frames each live in **one list**. Everything else refers to them by ID.

### 9.1 Top level

```json
{
  "schema_version": 4,
  "job_id": "3f9c2e1a-…",
  "title": "गाजर का हलवा",
  "title_utterance": "u2",
  "source": {"duration_s": 612.4, "video_etag": "9b2c…", "language_mode": "hi_mixed", "transcribe_setting": "hi-IN"},
  "visuals_status": "partial",
  "utterances":  [ /* 9.2 */ ],
  "frames":      [ /* 9.2: every planned frame, including missing ones */ ],
  "ingredients": [ /* 9.3 */ ],
  "steps":       [ /* 9.4 */ ],
  "tips":        [{"utterance": "u41", "step": null}],
  "context":     ["u2", "u3"],
  "unresolved":  [{"utterance": "u18", "note": "'That one' is not identified"}],
  "gaps":        ["Cooking time for step 3 not stated", "Amount of ghee can't be determined"],
  "warnings":    ["Visual analysis unavailable for step 5"]
}
```

**Top-level rules (3.2):**
- **There is no `servings` field.** Working out servings for the whole recipe is **deferred until after the MVP**. The parser never produces a servings value (§6.4, N8). A serving count the cook says stays visible in the transcript and in *Story and context*, in her own words. The UI shows no servings line and never claims a number of servings.
- `gaps` lists only things code actually checks for. Example: "Cooking time for step 3 not stated" comes from `details.duration.status = not_stated`. The 3.1 example "Number of servings never mentioned" was removed, because the system doesn't look for servings and so can't claim they were never mentioned.
- (3.2.10) `title` is the cook's exact phrase from `title_utterance` (here u2, a `context` utterance), or "Recipe from this video" with `title_utterance: null` (§6.6). It's never a translation. `title_utterance` is a new optional field; schema version 4 is otherwise unchanged.
- Adding servings later (post-MVP) would mean a `servings` object with `status` (`stated` / `ambiguous` / `not_extracted`), the cook's phrase, a value or range, and `utterances`, following the same rules as spoken quantities. It isn't part of schema version 4.

### 9.2 Utterances and frames

```json
"utterances": [
  {"id": "u14", "speech_start": 83.42, "speech_end": 86.91, "text": "अब इसमें थोड़ा सा घी डालिए",
   "translation": "Now add a little ghee to this", "translation_by": "model",
   "class": "instruction", "asr_confidence": 0.91, "step": 3},
  {"id": "u15", "speech_start": 87.30, "speech_end": 93.85, "text": "गाजर को घी में धीमी आंच पर भूनते रहिए",
   "translation": null, "translation_by": "model", "translation_status": "hidden",
   "translation_hidden_reason": "ambiguous_action_rendered:bhun",
   "class": "instruction", "asr_confidence": 0.88, "step": 3},
  {"id": "u16", "speech_start": 118.20, "speech_end": 123.40, "text": "फिर दो कप दूध और चीनी डाल दीजिए",
   "translation": "Then add two cups of milk and the sugar", "translation_by": "model",
   "class": "instruction", "asr_confidence": 0.93, "step": 3}
],
"frames": [
  {"id": "s3-f1", "t": 77.4,  "role": "before", "status": "ok", "key": "work/3f9c…/frames/s3-f1.jpg"},
  {"id": "s3-f8", "t": 214.5, "role": "end",    "status": "missing", "reason": "extraction failed twice"}
]
```

### 9.3 Ingredients (recipe-level quantities, one per use)

```json
[
  {"name": "milk", "name_as_spoken": "दूध", "uses": [
    {"step": 3, "quantity": {"kind": "spoken", "text": "2 cups", "as_spoken": "दो कप", "utterances": ["u16"],
                             "parse": {"type": "exact", "value": 2, "unit_as_said": "कप", "unit": "cup", "unit_kind": "measure"},
                             "unit_note": "Cup as said by the cook; size not confirmed"},
     "observed_counts": []}]},
  {"name": "sugar", "name_as_spoken": "चीनी", "uses": [
    {"step": 3, "quantity": {"kind": "estimated", "min": 0.5, "max": 0.75, "unit": "cup", "confidence": "medium",
                             "reference": "marked_measuring_cup",
                             "basis": "Printed markings visible; filled to roughly two-thirds; top marking partly hidden",
                             "frames": ["s3-f5"]},
     "observed_counts": []}]},
  {"name": "ghee", "name_as_spoken": "घी", "uses": [
    {"step": 3, "quantity": {"kind": "not_estimable", "as_spoken": "थोड़ा सा", "as_spoken_translation": "a little",
                             "parse": {"type": "vague"},
                             "reason": "The cook gave no amount ('a little'); poured straight from the jar; no measuring tool visible",
                             "utterances": ["u14"], "frames": ["s3-f2"]},
     "observed_counts": []}]},
  {"name": "cashews", "uses": [
    {"step": 7, "quantity": {"kind": "not_estimable", "as_spoken": null,
                             "reason": "Amount not said; the whole addition wasn't visible"},
     "observed_counts": [
       {"count": 6, "item": "cashew pieces", "scope": "frame", "frame": "s7-f3", "t": 461.0, "confidence": "high",
        "promotion_failed": ["P2", "P3c"],
        "label": "6 pieces seen being added at 7:41 (this frame only; total not determined)"}]}]}
]
```

`observed_counts[].scope` is `"frame"`, or `"interval"` when the count holds across a bounded span (`interval: [a, b]`). A use whose quantity is `kind: "observed"` must have `promotion_checks: {P1..P6: true}` and refer to the count it was promoted from. That can only happen with `OBSERVED_QUANTITY_PROMOTION=true`. The P1–P6 checks are worked out and recorded (`promotion_failed`) even when promotion is off, so the UI can explain "why not a total". `parse.type` comes from §6.4.

### 9.4 One step showing every distinction

```json
{
  "n": 3,
  "title": "Add ghee",
  "instruction_sentences": [
    {"text": "Now add a little ghee.", "by": "model", "utterances": ["u14"], "grounding": "passed"},
    {"text": "गाजर को घी में धीमी आंच पर भूनते रहिए", "by": "cook", "utterances": ["u15"], "grounding": "replaced",
     "replaced_reason": "The simplified wording added a completion condition ('until soft') that the cook didn't say"},
    {"text": "Then add 2 cups of milk and the sugar.", "by": "model", "utterances": ["u16"], "grounding": "passed"}
  ],
  "details": {
    "duration": {"status": "not_stated"},
    "heat":     {"status": "stated", "as_spoken": "धीमी आंच पर", "utterances": ["u15"]},
    "done_when":{"status": "not_stated"}
  },

  "utterances": ["u14", "u15", "u16", "u17"],
  "speech_start": 83.42,
  "speech_end": 131.06,

  "visual_analysis": "partial",
  "frame_states": [
    {"frame": "s3-f1", "t": 77.4,  "action": "absent"},
    {"frame": "s3-f2", "t": 96.0,  "action": "present"},
    {"frame": "s3-f3", "t": 118.0, "action": "unclear"},
    {"frame": "s3-f4", "t": 140.0, "action": "present"},
    {"frame": "s3-f5", "t": 162.0, "action": "present"},
    {"frame": "s3-f6", "t": 184.0, "action": "present"},
    {"frame": "s3-f7", "t": 204.0, "action": "present"}
  ],
  "action": {
    "status": "observed",
    "first_seen": 96.0,
    "last_seen": 204.0,
    "start_between": [77.4, 96.0],
    "end_between": [204.0, null],
    "end_unknown_reason": "The next planned frame (214.5 s) could not be extracted",
    "label_confidence": "medium"
  },

  "claims": [
    {"kind": "spoken", "text": "Add 2 cups of milk", "utterances": ["u16"]},
    {"kind": "observed", "text": "Carrots look softened and darker orange", "frames": ["s3-f6"], "confidence": "high"},
    {"kind": "observed", "text": "The flame looks low", "frames": ["s3-f4"], "confidence": "medium", "unspoken": false},
    {"kind": "estimated", "text": "Sugar: about ½–¾ cup, read from a marked measuring cup", "ingredient": "sugar", "frames": ["s3-f5"], "confidence": "medium"},
    {"kind": "not_estimable", "text": "Ghee: a little (थोड़ा सा). The amount can't be determined from the video", "ingredient": "ghee",
     "utterances": ["u14"], "frames": ["s3-f2"]}
  ],
  "tips": ["u17"]
}
```

**Field rules:**
- `speech_*` are copied from Transcribe. `frames[].t` and `frame_states[].t` are sampled times. `action.first_seen` and `last_seen` are sampled times of `present` frames. `start_between` and `end_between` are **estimated intervals**; a `null` side means **unknown**. There is no single "action start" number.
- In the example, `s3-f3` is `unclear` and doesn't affect the bounds. `s3-f8` is missing, so the end has no upper bound. `visual_analysis` is `partial` because a frame is missing.
- `spoken` claims need `utterances`. `observed` claims need `frames` and `confidence` (`medium` or higher). Estimated and not-estimable quantity claims point to an ingredient, whose `uses[].quantity` holds the full evidence (§9.3).
- Each entry in `instruction_sentences` is either `by: "model"` (an AI simplification that **passed every grounding check**, G-A to G-N, and has non-empty `utterances`) or `by: "cook"` (the original text, used when grounding failed, couldn't be evaluated, or the fallback ran). An instruction sentence has no `frames` field. Schema validation rejects one that does. There's no third option: an AI sentence that fails is never shown. The rejected text isn't stored in the recipe. Only the reason is kept.
- Instruction sentences contain **only spoken content**. What was seen stays in `claims` (`observed`) and quantities stay in `ingredients`, so the evidence kinds never blur.
- `details.*.status` is `stated` (with the cook's words and utterance IDs) or `not_stated`. It's **never** inferred from visuals or filled in by the model.
- (3.2.1) An instruction sentence or utterance translation that keeps one of the cook's ambiguous verbs lists it in `retained_terms` (§6.3.1). Since 3.2.2, each entry is an object `{as_written, source_token, utterance, via: "verbatim" | "table"}`, so every kept word can be traced to the exact token in the cook's words. A translation that fails the checks has `translation: null`, `translation_status: "hidden"` and a reason code, as for `u15` in §9.2: its machine translation "Keep sautéing…" turned the cook's *bhunte rahiye* into a specific technique.
- In the example, "until soft" (once in revision 3's example instruction) is gone. Neither u15 nor any other utterance supports it. The softened carrots appear only as an `observed` claim (frame `s3-f6`), and `done_when` is `not_stated`.
- (3.2.10) The step `title` is built by code from the first sentence that passed grounding: "Now add a little ghee." → "Add ghee" (§6.6): no quantity, heat, time or condition is carried into a title (ST1–ST15). The earlier example title, "Cook the carrots in ghee, then add milk and sugar", was the kind of unchecked wording this removes: *cook* generalizes the cook's *bhunte rahiye* (§6.3.1).

---

## 10. API contracts

All responses use JSON, `Cache-Control: no-store`, and CORS from the Function URL configuration (the Amplify domain plus `localhost`). Error bodies look like `{"error": {"code": "…", "message": "…"}}`.

### `POST /jobs` (`create_job`)

| | |
|---|---|
| Headers | `Content-Type: application/json`, `X-Demo-Code: <code>` |
| Body (≤ 2 KB) | `{"file_size": 412337152, "content_type": "video/mp4", "language_mode": "hi_mixed"}` |
| Validation | `file_size` is an integer from 1 to 524 288 000; `content_type` is `video/mp4` or `video/quicktime`; `language_mode` is `hi_mixed` or `en`; **no other fields**; demo code 20–64 characters from a fixed set |
| 201 | `{"job_id": "<uuid>", "job_token": "<43-char base64url>", "upload": {"url": "…", "fields": {…}, "expires_in": 600}, "limits": {"max_mb": 500, "max_minutes": 20}}`. `expires_in` is shorter close to `PURGE_DEADLINE` (§12.11) |
| Errors | `400 INVALID_REQUEST`, `401 BAD_DEMO_CODE`, `413 FILE_TOO_LARGE`, `415 UNSUPPORTED_TYPE`, `429 RATE_LIMITED` (with `Retry-After`), `429 DAILY_LIMIT_REACHED`, `503 JOBS_DISABLED` (also at or after `PURGE_DEADLINE`) |

### `GET /jobs/{job_id}` (`job_api`)

| | |
|---|---|
| Headers | `Authorization: Bearer <job_token>` |
| 200 | `{"job_id", "status", "stage_label", "visuals_status", "updated_at", "recovery": {"status": "healthy" \| "delayed" \| "unknown", "reason": null \| "stale" \| "heartbeat_missing" \| "heartbeat_unreadable" \| "heartbeat_invalid", "last_completed_at": <epoch> \| null}, "warnings": [], "error": null \| {"code", "message", "retryable"}, "recipe": null \| {…}, "media": null \| {"video_url", "frame_urls": {"s3-f2": "…"}, "expires_in": 3600}}` (`expires_in` is at most 3600, capped as in §12.11). `recipe` and `media` are only included when the status is `DONE`. **`recovery` (3.2; replaces the historical 3.1 boolean `recovery_delayed`, which this API no longer returns)** is the **only** public recovery representation (3.2.1). The frontend reads `recovery.status`. It follows the rules in §4.7: `healthy` only on a successful read of a fresh, valid heartbeat; **`unknown` whenever the heartbeat can't be read or evaluated, never `healthy`**. It's for display only. A heartbeat failure never turns the response into an error. `last_completed_at` is `null` unless it was read and is valid. |
| Errors | `404 NOT_FOUND` for a malformed ID, malformed token, missing job, wrong token, expired job or a passed `PURGE_DEADLINE` (**all the same**); `429 RATE_LIMITED` |

### `POST /jobs/{job_id}/retry` (`job_api`)

| | |
|---|---|
| Headers | `Authorization: Bearer <job_token>` |
| 202 | `{"status": "<failed stage>", "message": "Retry scheduled; it will start within about a minute."}` |
| Errors | `404 NOT_FOUND`, `409 NOT_RETRYABLE` (not `FAILED`, or `retryable = false`), `409 RETRY_LIMIT_REACHED` (3.2.10: the job's one manual retry has been used, §4.5), `429 RATE_LIMITED` |

(3.2.10, B10) In `GET /jobs/{id}`, `error.retryable` is `true` only if the job is retryable **and** its one manual retry hasn't been used.

**Error codes** (`error.code` on a `FAILED` job). (3.2.13; proposed, O27) `SOURCE_NOT_ALLOWED` (not retryable: "This video can't be processed on this deployment."; §5.6). Added in 3.1: `SOURCE_MISMATCH` (not retryable: "Something went wrong preparing your video. Please start again."); `RECOVERY_ERROR` (retryable). Unchanged: `UPLOAD_CHANGED`, `VIDEO_TOO_LONG`, `NO_AUDIO`, `VIDEO_UNREADABLE` (permanent), and `TRANSCRIBE_FAILED`, `TIMED_OUT`, `INTERNAL` (retryable).

**Internal events** (no public access): `start_transcription` accepts an S3 event or `{"job_id"}` from `recover_jobs`. `build_recipe` accepts an S3 event or `{"job_id", "stage", "continuation"}`. Both check the job ID format and that the job is in the expected state.

---

## 11. Frontend (React + Vite on Amplify Hosting)

1. **Upload:** enter the demo code (first visit; kept in `sessionStorage`), choose a file, answer the language question, see the limits. Browser checks are only for convenience. Uses the presigned POST, with progress.
2. **Processing:** poll every 5 s. Stage labels: *Uploaded → Listening to the cook → Finding the steps → Picking key moments → Watching the video → Writing the recipe*. If visuals degrade, show "Video analysis was partial; the recipe uses speech for some steps". **Recovery status** (3.2; read from `recovery.status` in the `GET /jobs/{id}` response; shown only while the job isn't terminal):
   - `healthy`: no notice. The UI never shows a "recovery is healthy" message.
   - `delayed`: amber notice: "Background recovery is delayed. Your job's progress is saved and should continue when recovery resumes, but it may take longer than usual."
   - `unknown`: neutral grey notice: "We can't confirm that background recovery is running right now. Your job's progress is saved. If nothing changes for a while, check back later."

   `unknown` is **never** shown as `healthy` or hidden as if it were. If `recovery` or `recovery.status` is missing, `null` or an unexpected value, the UI treats it as `unknown`. Any other recovery field (such as the historical `recovery_delayed`) is ignored (tests R11, R12). On `FAILED`: the plain message, plus **Retry** if `error.retryable` (3.2.10: false once the job's one retry is used). On `409 RETRY_LIMIT_REACHED`: "This job has already been retried once. Please start a new job."
3. **Recipe:**
   - **Legend (five evidence categories, kept separate everywhere):** 🗣 **Said by the cook** · 👁 **Seen in the video** (in a specific frame or span) · ≈ **Estimated** (from a measuring tool) · ✎ **AI-simplified wording** (rephrases the cited words only; adds no facts) · ? **Not stated / couldn't determine**. Additional markers: 🌐 Machine translation · ⚠ May be misheard.
   - **Ingredients:** one line per use, with the kind badge. Spoken amounts show the normalized form **and the cook's original phrase**: "1½ cups (डेढ़ कप) 🗣". Ranges stay ranges ("3–4 (तीन-चार) 🗣"). Vague amounts show only the phrase, with no number ("थोड़ा सा / a little 🗣 · amount not given"). Ambiguous ones add "?" and appear in *Needs checking*. Estimates always show the range and the reference ("≈ ½–¾ cup, from a marked measuring cup"). **Observed counts appear on their own muted line under the quantity, always with their time and scope**: "👁 6 pieces seen being added at 7:41 (this frame only; total not determined)". A "Why not a total?" tooltip lists the failed P-conditions in plain words ("the camera cut away", "the start wasn't visible").
   - **Step card:** the **instruction sentences**, each with its badge: ✎ for AI-simplified (tap to show the cited original words), or 🗣 for the cook's own words where the simplification failed or couldn't be checked (with a small note: "Shown in the cook's words: a simpler version couldn't be confirmed against what she said"). A 🗣 sentence shows its translation only if the translation passed the same checks. Otherwise: "translation not shown: it couldn't be checked". Words in `retained_terms` are shown in italics, labelled "cook's word", with no English technique substituted (3.2.1). An ✎ sentence never shows a 👁 or ≈ fact inside it. Below the sentences, a **details row that always shows all three**: *Time: 🗣 "…" / ? not stated* · *Heat: 🗣 "धीमी आंच पर" / ? not stated* · *Done when: 🗣 "…" / ? not stated*. Then *In the cook's words* (original text, labeled translation, ⚠ marks), **Seen** claims with 👁 badges (kept apart from the instructions), thumbnails (missing frames show a grey "Frame unavailable" tile; every thumbnail shows its sampled time), and the **timing block**:
     - **🗣 Said 1:23–2:11** [▶ Hear it]: "from the transcript"
     - **👁 First seen 1:36 · last seen 3:24** [▶ See it]: "times of video frames"
     - **Started between 1:17 and 1:36 · ended after 3:24 (end not observed)**: "estimated from frames; exact moment unknown"
     - Not observed: "The action wasn't identified in the analyzed frames." Not analyzed: "Video not analyzed for this step."
     - Optional: a small timeline with a solid bar for the speech, dots for frames (filled = present, hollow = absent, grey = unclear or missing), and hatched bands for the boundary intervals.
   - **Hear it** seeks to `speech_start − 1 s`. **See it** seeks to `first_seen`, an observed frame time, never an estimated boundary.
   - Panels: *Andaaz tips*, *Story and context*, *Needs checking*, *What the video didn't tell us*, a warnings banner, and the full transcript tab.
   - If a presigned URL gives a media error, fetch fresh URLs from `GET /jobs/{id}`. After the cutoff that returns `404`; show the not-found state.
   - **Display rules the frontend never breaks (3.1):** an ✎ sentence is never shown without a way to see its cited words. A number is never shown without its evidence badge. An observed count is never shown in the quantity position. A `not_stated` detail is never hidden.

---

## 12. Security, abuse protection and logging

### 12.1 Who can do what

| Action | Protection |
|---|---|
| Create a job (this costs money) | **Demo access code** typed by the user. The Lambda stores only `DEMO_CODE_SHA256` (a NoEcho SAM parameter put into an environment variable), so the code itself isn't readable even in the console. Constant-time comparison. Per-IP lockout. Per-IP and **global daily** caps. |
| Read a job or recipe, get media URLs, retry | **Job token** (256-bit random, returned once, stored as a SHA-256 hash). Constant-time comparison. Every failure returns the same 404. Per-IP limit on failed attempts. |
| Upload | A presigned POST tied to one key, with a size range, type, and 10-minute expiry, one per job. The freeze ignores everything after the first accepted upload. |
| Read media | Presigned GET URLs (at most 1 hour, never past the cutoff, §12.11), only issued after the token check |
| Write `sources/`, `transcripts/`, `work/` | Only the pipeline functions' IAM roles |

### 12.2 Defense against tampering

- **Job ID and token tampering:** strict format checks (UUIDv4, and 43-character base64url) **before** any database access. Lookups are by job ID only. The token is compared by hash. Wrong or malformed input gets the same 404 as a missing job, so there's nothing to learn. A 256-bit token can't be guessed. The job ID on its own grants nothing.
- **Request checks:** reject bodies over 2 KB, unknown fields, wrong types or out-of-range values. File names are never used; all keys are generated by the server. Path parameters are matched against exact patterns.
- **Source IP** comes from the Function URL's `requestContext.http.sourceIp` **(verify: taken from the connection, not a client header)**. `X-Forwarded-For` is never trusted.

### 12.3 Rate limits and caps (counters in DynamoDB)

Each check is one conditional `UpdateItem`: `ADD count :1` with `ConditionExpression: attribute_not_exists(count) OR count < :limit`, and a TTL on the item. Fixed windows (estimates; tune):

| Limit | Value (estimate) | When exceeded |
|---|---|---|
| Wrong demo codes per IP | 5 per 15 min | `429` for the rest of the window (lockout), checked **before** the code is compared |
| Jobs created per IP | 5 per hour | `429 RATE_LIMITED` |
| **Jobs created globally** | **30 per UTC day** | `429 DAILY_LIMIT_REACHED`. **This is the real cost bound.** |
| `job_api` requests per IP | 120 per min (one tab polling every 5 s uses 12) | `429` |
| Failed token checks per IP | 20 per 10 min | `429` |

**Limits on cost per job:** at most 20 minutes of audio (checked by ffprobe before Transcribe), at most 25 steps analyzed, 8 frames per step, 150 frames per job, no refine frames (3.2.10: bisection is deferred, §7.3). **Daily spend ≤ daily job cap × cost ceiling per job.** (3.2.10) The per-job ceiling counts every possibly billable request in the §8.1 model-call budget, the one manual retry allowed per job included (B10): with SDK retries off, at most 8 model requests per job with visuals off and 70 with visuals on. It also counts a second Transcribe job, which a retry from `UPLOADED` can start. No IP limit is part of this bound. Work out the per-job ceiling from current Transcribe and Gemini prices on Day 1 **(estimate)**. (3.2.11) §8.1 gives the Gemini part as a worst case: about $0.22 per job with visuals off and $0.87 with them on for `gemini-3.5-flash-lite` at its price on 2026-12-14. Google's prepaid balance is a hard bound on Google's side (§8.1).

**Honest limits of this approach:** per-IP limits can be dodged by many IPs, and a shared NAT can throttle legitimate users together. Every request, even a rejected one, still invokes a Lambda and writes a counter. A flood therefore costs Lambda and DynamoDB request charges, which are small per request but not zero. Reserved concurrency limits how fast that can happen, but it isn't rate limiting. The **global daily cap** is what prevents expensive Transcribe and Gemini usage. An AWS Budget alert is a backstop, not a real-time guard, because billing data arrives with a delay **(verify)**.

### 12.4 Kill switch (runbook)

- **Immediate:** set `create_job`'s reserved concurrency to 0 in the console. Every request is throttled.
- **Clean:** `JOBS_ENABLED=false` (SAM parameter → environment variable) → `503 JOBS_DISABLED`.
- Change the demo code by redeploying with a new hash. Turn off the Scheduler schedule only after all jobs have reached a terminal state.

### 12.5 Bucket and IAM

- Block Public Access, SSE-S3, a bucket policy that denies non-TLS requests, and CORS on the bucket for presigned POST and GET from the allowed origins only.
- One role per function. Least privilege is the aim, but **this is not a least-privilege configuration** while the `s3:ListBucket` grant described below is in place:
  - `create_job`: the table, and a presigned POST for `uploads/*`.
  - `start_transcription`: the table; get and delete on `uploads/*`; get and put on `sources/*` (HeadObject comes under get); put on `work/*/probe.json` (3.2.3); `s3:ListBucket` on the bucket (3.2.3); put on `transcripts/*`, because Transcribe writes using the caller's permissions **(verify)**; `transcribe:StartTranscriptionJob` (3.2.13: the only role that has it, AG17); (3.2.13; proposed, O27) `ssm:GetParameter` on the synthetic registry parameter's ARN, and not on the Gemini key's. It is **the only role with put on `sources/*`**, which is part of the freeze guarantee (§5.2). It has no delete there. Reading checksums with `HeadObject` and the fallback streaming read use the same get permissions **(verify: checksum mode needs no extra permission for SSE-S3 objects)**.
  - `build_recipe`: the table; get on `sources/*` and `transcripts/*`; get and put on `work/*`; `s3:ListBucket` on the bucket (3.2.3); (3.2.11) `ssm:GetParameter` on the one Gemini key parameter's ARN, and (3.2.12) on the one synthetic registry parameter's ARN (a String, so no decryption), and `kms:Decrypt` only if the Day-1 check shows the AWS managed `aws/ssm` key needs it **(verify)**; invoke itself. (3.2.11) No Bedrock permission. No IAM permission controls the call to Google: it is outbound HTTPS with the API key (§12.12).
  - `job_api`: the table (including reading the heartbeat item); get on `work/*`, and presigned GETs for `sources/*` and `work/*`. **No invoke permission and no Transcribe access.**
  - `recover_jobs`: the table (including writing the heartbeat item); `s3:GetObject` (HEAD) on `uploads/*` and `transcripts/*` (3.2.3); `s3:ListBucket` on the bucket (3.2.3); `transcribe:GetTranscriptionJob`; invoke `start_transcription` and `build_recipe`. Its metrics go out as log lines (EMF), so it needs **no `cloudwatch:PutMetricData`**.
  - **Why `s3:ListBucket` (3.2.3):** with it, S3 answers `404` for a missing object; without it, `403` **(verified for `HeadObject` in the S3 API reference, 2026-12-12; verify `GetObject` and the deployed roles)**. Code treats **only `404` as "missing"**. Any other error, including `403`, is a handled error. The grant is on the bucket ARN with no `s3:prefix` condition, because such a condition may stop the `404` **(verify)**. **Security trade-off:** see below.
  - **Bucket policy on `sources/*` (3.2.13; proposed, O29):** deny `s3:PutObject` to every principal whose `aws:PrincipalArn` isn't `start_transcription`'s role ARN. For an assumed role, that key holds the role's ARN (IAM reference, read 2026-12-16). So a permission added to another role by mistake, or a stray write by an administrator, still fails. It doesn't bind an administrator who edits the policy. Deletes stay possible for the operator's purge. It doesn't require `If-None-Match`, because such a policy makes `CopyObject` fail with `501` (§5.7). Transcribe writes only to `transcripts/`, which this statement doesn't touch. Tests: SI10–SI12.
  - **SNS topic** (alarms only): its access policy allows CloudWatch alarms in this account to publish **(verify the exact principal and conditions)**. No Lambda publishes to it. The subscription is the developer's email, given as a NoEcho parameter, so it's not in the repository.

**The Gemini API key (3.2.11; proposed, O16).**
- **Where it lives:** one **standard SecureString parameter** in AWS Systems Manager Parameter Store, encrypted with the AWS managed key `aws/ssm`. Standard parameters, and their API calls at standard throughput, have "No additional charge" (pricing page, read 2026-12-14). Whether `aws/ssm` adds a KMS charge wasn't found **(verify)**.
- **How it gets there:** the user creates the key in Google AI Studio and pastes it into the parameter **by hand in the AWS console**. It's never typed into a shell command, a SAM parameter, `samconfig.toml`, a `.env` file, the repository, a chat, an issue or a screenshot. The template holds only the parameter's **name**. CloudFormation's `ssm-secure` dynamic references aren't supported in Lambda environment variables (read 2026-12-14). Whether CloudFormation can create a SecureString parameter is **(verify)**, and it isn't needed.
- **Who can read it:** only `build_recipe`'s role, through `ssm:GetParameter` on that one ARN. No other function, and never the frontend. Parameter Store's access page says the default key "has `Decrypt` permission for all IAM principals within the AWS account", so the IAM grant on the parameter is what limits access.
- **How it's used:** read only after the job's eligibility check allows a run (3.2.12, §8.2), at most once per cold start, kept in module memory, given to the `google-genai` client (§8.1). Never logged, never in an error report, never in an agent's input.
- **On Google's side:** restrict the key to the Gemini API, and use a project with Prepay billing and a small balance (O17). If the key may have leaked: create a new key, put it in the parameter, check that it works, then disable the old one (API key page), and look at the project's usage.
- **Rejected:** a Lambda environment variable from a NoEcho parameter (the value would sit in the function's configuration, visible to anyone allowed to view it, and pass through deploy inputs); Secrets Manager (it works, but costs about $0.40 a month per secret and adds nothing needed here); any key in source code or the frontend.

**The synthetic registry (3.2.12; proposed, O23).**
- **Who reads it:** `build_recipe` and (3.2.13) `start_transcription`.
- **Who writes it:** only the operator, by hand in the AWS console, following the §8.2 procedure. No Lambda role has any SSM write permission (`ssm:PutParameter`, `ssm:DeleteParameter`, `ssm:LabelParameterVersion`, `ssm:AddTagsToResource`). The deployed-role smoke test checks this (§14.4).
- **The trust anchor** is the operator's own AWS console identity. Protecting it is part of the guarantee (§8.2, A17).
- **Claim items.** `build_recipe` writes `prov#…` items through its existing table permission. A role that wrote them wrongly could only block jobs, because a claim restricts and never allows: allowing also needs the registry. Restricting the role's table writes to `job#` and `prov#` keys with `dynamodb:LeadingKeys` (a `StringLike` prefix match under `ForAllValues`; <https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/specifying-conditions.html>, read 2026-12-15) is possible later hardening, not proposed now.
- **KMS:** not involved, because the registry is a String. The key's KMS question is unchanged **(verify)**.
- **No key on developer machines.** Offline tools never call Gemini (§8.2).

**Unrestricted `s3:ListBucket`: the risk (3.2.3; wording 3.2.4, clarified in 3.2.5).**
- `start_transcription`, `build_recipe` and `recover_jobs` can list objects in the project's S3 bucket with **no restrictive prefix condition**. `create_job` and `job_api`, the public functions, don't have the permission.
- **A compromised one of these roles could enumerate object keys far beyond the job it is processing.** Keys contain job IDs. Through the public API an ID grants nothing without the job token (§12.2), but that protection doesn't apply to someone holding a role's credentials.
- **Listing alone doesn't allow reading or changing any listed object.** The practical impact comes from combining it with the object permissions the role already has:

  | Role | Could read (`s3:GetObject`) | Could write or delete |
  |---|---|---|
  | `start_transcription` | `uploads/*`, `sources/*` | put on `sources/*`, `transcripts/*`, `work/*/probe.json`; delete on `uploads/*` |
  | `build_recipe` | `sources/*`, `transcripts/*`, `work/*` | put on `work/*` |
  | `recover_jobs` | `uploads/*`, `transcripts/*` | none |

  So other jobs' videos, transcripts, frames and recipes could be read, and some objects overwritten or deleted. The never-overwrite rule for `sources/` (§5.2) is enforced by the code, not by these IAM permissions.
- `recover_jobs` only needs `HEAD`, but IAM has no HEAD-only permission, so its `s3:GetObject` grant also allows download (inferred). It also scans the job items (§4.4), so `ListBucket` isn't its only way to learn job IDs.
- A prefix condition on `ListBucket` isn't proven to keep the `404`, and wouldn't hide job IDs, which repeat across prefixes (`A13-IAM-SECURITY-FOLLOWUP.md`).

**Temporary demo trade-off (3.2.5).** Unrestricted listing is **consciously accepted for the current demo implementation only**. It is a temporary compromise, **not the final production security architecture**, and must not be described as least privilege. A more restrictive IAM design is a future security improvement. This decision doesn't mean the IAM configuration has been independently verified or security-audited. **It hasn't.** The tests are outstanding (§17.4).

**Mandatory demo-data conditions (3.2.5).** These are conditions of the demo, not recommendations:
1. Use **authorized external videos** (used with the creator's permission or applicable reuse rights, within the platform's terms) and **synthetic material** only (§12.10).
2. **No recordings collected from family members or non-family participants, and no private personal recordings.**
3. **Delete each external video and its associated data within seven days of the day and time its file was obtained**, or sooner if the permission or licence says so. The only exceptions are the permission record and the closed list in §12.10.

What these terms mean, and how condition 3 is to be met, is in §12.10.

**What condition 3 does and doesn't establish (3.2.5 correction).**
- It is a **mandatory condition for demo data**. Nothing below weakens it.
- **No deletion has been implemented or verified.** Don't assume automatic deletion works.
- **The clock starts when the video file is obtained** (U1), one clock per video. That time is the developer's own record; nothing validates it (§12.10).
- **S3 lifecycle rules and DynamoDB TTL (§12.9) don't prove that all associated data is deleted.** They are only the designed mechanisms for bucket objects and table items, and TTL deletion can be late. The manual purge is mandatory.
- **Everything outside those rules must be accounted for**, as listed in §12.10.

### 12.6 Logging without secrets

- **Never log the raw event.** Function URL events include `Authorization` and `X-Demo-Code`.
- Log only a fixed set of fields: request ID, route, HTTP status, `job_id`, `hmac(ip)`, stage, attempt, duration, `error_code`; (3.2.10) for model calls also `agent`, `step`, `model_calls`, `tokens_in`, `tokens_out`, `model_outcome`.
- Never log tokens, the demo code, presigned URLs, transcript text, translations, prompts or model responses. Log sizes and validation error codes instead. Never log traceback or error-message contents that could be sensitive; log the error type and a fixed code (§12.11 C2). **Grounding failures** log only the category that failed (`duration`, `heat`, ...) and the sentence index, never the sentence. **Freeze** logs show only the job ID, the outcome code (`accepted`, `duplicate`, `stale_event`, `overwrite_ignored`, `lease_busy`, `checksum_fallback_hashed`, `reused_verified`, `copied_verified`, `source_mismatch:<reason>`), the checksum algorithm, and ETag or checksum prefixes. **Recovery status** logs from `job_api` show only the log keys `recovery_status` and `recovery_reason`, which mirror the API's `recovery.status` and `recovery.reason` (3.2.1 naming, §4.7) (3.2). **Grounding** logs show only the reason codes (e.g. `unsupported_action:stir`), never the text.
- **(3.2.10) Model calls** log only the agent kind (`text` or `vision`), the step number, the number of model calls, input and output token counts, duration, and one fixed outcome code (§8.1). Never messages, prompts, outputs, exception messages or tracebacks from Strands or the SDK. Strands' console handler and telemetry are off, and its logger doesn't reach CloudWatch (§8.1). (3.2.11) A `google-genai` error's text includes the whole response body (SDK source), so only its type and HTTP status are logged. The API key, the parameter's value and request headers are never logged. (3.2.12) Eligibility decisions log only `eligibility:<decision>:<code>`, the agent kind, the step and the registry version number: never a hash, an entry ID, the registry's value or anything read from S3 (§8.2). (3.2.13) Admission decisions follow the same rule: `admission:<decision>:<code>` and the registry version only (§5.6). Run deadlines log `model_deadline`, and reservations `model_budget_exhausted`, with no content.
- CloudWatch log retention is 3 days (approved backstop; was 14). This is a backstop: deletion can lag expiry by up to about 72 hours, or longer, so the purge (§12.10) deletes the log groups.
- Logs hold job IDs, `hmac(ip)`, ETag or checksum prefixes and reason codes that name actions from the video. **All application log groups are in scope for deletion; none is exempt.**
- No job ID or IP hash is used as a CloudWatch metric dimension (§12.11 C2).
- **To verify:** whether unhandled Lambda exceptions can still write sensitive tracebacks to logs (§12.11 C2).

### 12.7 Rejected or deferred options

| Option | Why not, for now |
|---|---|
| **AWS WAF rate-based rules** | WAF can't be attached directly to Lambda Function URLs **(verify)**. It would need CloudFront in front, with origin access control for the Function URL. That's a monthly charge per web ACL plus per rule and per request **(verify current pricing)**, and half a day of setup and debugging. Not justified while there's a global cap. |
| **API Gateway REST API usage plans** | Their API keys would sit in the browser, so they wouldn't be secret. Limits apply per key, not per person. |
| **API Gateway HTTP API throttling** | Route-level throttling applies to everyone together, not per client **(verify)**. It stays the **fallback if Function URLs are blocked**, and then its throttling is a free extra global limit. |
| **Cognito** (§12.8) | About half a day. Deferred. |

### 12.8 The trade-off, stated plainly

This is **not user authentication**. The demo code is shared and identifies nobody. A job token is a bearer secret. Anyone who gets it, for example from `localStorage` or through a script injected into the site, can see the job until it expires. There's no revocation except deleting the job. That's acceptable for a single-person demo with authorized external videos and synthetic material. **It's not good enough for real family recordings from many users.** The upgrade path is a Cognito user pool through the Amplify Authenticator, a JWT check in Lambda, and an `owner_sub` on each job. That replaces the demo code and job tokens.

### 12.9 Data lifecycle

- `CREATED` jobs expire 2 hours after creation (estimate); when the upload is accepted, `expires_at` becomes the earlier of acceptance + 5 days and `PURGE_DEADLINE` (§12.11). Only the cutoff is tied to when a video was obtained.
- DynamoDB TTL deletion is delayed **(verify: can take a few days)**, so `job_api` treats anything past `expires_at` as not found.
- S3 lifecycle rules: `uploads/` after 1 day; `sources/`, `transcripts/` and `work/` after 5 days (approved backstop; was 7); abort incomplete multipart uploads after 1 day.
- **Deletion within seven days is a mandatory condition for demo data (§12.5), not an open decision.** It runs per video from when the file is obtained, or ends earlier if the permission says so. The scope and the purge are in §12.10.
- **The lifecycle rules, TTL and log retention are backstops only. They don't prove complete deletion.** S3 rounds an expiry up to the next midnight UTC and removes objects asynchronously; DynamoDB deletes expired items within a few days; CloudWatch Logs typically takes up to 72 hours (AWS documentation, read 2026-12-12; not tested).
- Optional: delete the Transcribe job record after `SEGMENTING`, and a "Delete this recipe" button.

### 12.10 External test videos, retention and deletion (revised in 3.2.9)

**Status.** Revision 3.2.9 is **proposed**. §18 lists the decisions and what is still open. Text marked *(proposed)* isn't approved. **Nothing here is implemented, rehearsed or verified.** These are project rules, not a claim of legal compliance. No legal review has been done.

**No cooking recordings are collected from anyone:** not from family members, not from non-family participants, and there are no private personal recordings. So there are no participant consent forms, no participant recording log and no participant data.

The product is still meant for a family's own recipes: a grandmother cooking. **The hackathon demo doesn't use one.** Nothing here permits real use with family recordings. **The project has not been validated on spontaneous, grandmother-style home recordings**, and must not say it has. Published cooking videos are usually better lit, better recorded and more deliberately spoken.

#### Two kinds of test input

| Input | What it is | Use | Committed to the repository? | In the public video? |
|---|---|---|---|---|
| **Authorized external video** | A real cooking video made by someone else, such as a published tutorial, whose intended use is permitted | **Primary real-world test input** | Never, nor anything derived from it | **Never** (decided, O2) |
| **Synthetic material** | Independently authored or generated; not derived from any recording | Development, regression tests, repeatable evaluation, smoke tests, rehearsal, the public video | **The only committable kind** | Yes |

How synthetic speech or footage is produced isn't decided (O9). A recording of a real person, including the developer, isn't synthetic. A new AWS service for it would need approval.

#### Authorized external videos

**Do not download, store, process or redistribute an online video unless its intended use is permitted** by the creator's permission or the applicable licence, **and** by the platform's terms.

**Status on 2026-12-12: no external video has been obtained, and no permission has been asked for or received** from any creator or channel. None is approved.

**What the public pages say** (read 2026-12-12; the fetched text of some pages was cut off; not legal advice):
- YouTube's Terms of Service (effective 5 January 2022) don't allow reproducing or downloading content except as the Service expressly authorizes, or with YouTube's prior written permission and, if applicable, the rights holders'. They also restrict automated access. <https://www.youtube.com/static?template=terms>
- A creator can download their own uploads from YouTube Studio (MP4, 720p or 360p, with limits) or through Google Takeout. <https://support.google.com/youtube/answer/56100>
- YouTube's Creative Commons option (CC BY) allows reuse under the licence, with credit (title, author, source URL, licence). The help page says nothing about downloading the file. <https://support.google.com/youtube/answer/2797468>
- A CC BY licence doesn't necessarily cover publicity, privacy or moral rights. <https://creativecommons.org/licenses/by/4.0/>

**A publicly viewable video isn't permission to download, store, process or republish it.**

**Ways to get a file that the project may use:**

| Route | Condition |
|---|---|
| **A. From the creator** *(preferred)* | Written permission first; the creator sends the file (their original, or their own download) |
| **B. From a source that itself offers the download**, outside YouTube | Its licence or terms permit this use; keep a record of both |
| **C. From YouTube** | Only with a download feature YouTube expressly provides for this use, or YouTube's prior written permission plus the rights holder's where needed |

**Not used:** download tools, stream rippers, browser extensions or screen recording of YouTube videos, including CC BY ones. A CC BY label gives rights in the work, not a way to download it from YouTube.

**The permission or licence must cover:** obtaining the file; upload to AWS; processing by Amazon Transcribe (3.2.11: Bedrock is no longer used; 3.2.13: external-video content must never go to Google, §12.12, and if it did, Google's copy couldn't be deleted); how long it may be stored; derived transcripts, frames and recipes; whether anything may be published and with what credit; how permission is withdrawn. If it doesn't clearly cover a use, that use doesn't happen.

**Licence limits:** a CC BY label covers only what the uploader has the right to license. Music, clips or other people inside the video may not be covered.

**Storage:** the file and everything derived from it stay in one folder per video, outside the repository, with no sync or backup. Nothing from it is committed (footage, transcript, phrases, frames, recipe) or pasted into AI tools or chat apps.

#### Permission and attribution record (U3)

A minimal record, **kept apart from the video and everything derived from it**.

| Item | Rule |
|---|---|
| Contents | Title, source URL, creator, permission or licence basis, date confirmed, permitted use, attribution requirements. Only what's necessary. **No video content, transcript, phrases, recipe, results or job IDs** |
| Where | *(proposed)* One file or paper sheet outside the repository, not beside any video file |
| Access | *(proposed)* The developer only; organizers only if a claim requires it |
| Retention period | Until **30 days after the winners are published** (day 1 is the day after publication; it ends at the end of day 30), or longer if the official rules require |
| Long-stop | If judging or a dispute has **no defined end date**, **31 March 2027**, unless the official rules require longer |
| Deletion | Delete it when its period ends. *(proposed)* Set a calendar reminder and note the deletion in the deletion-verification record |

The official rules read on 2026-12-12 state **no** announcement date, claim window or retention period (§15), so the long-stop may well be what applies (O8). Whether the creator's original permission message is also kept, as evidence, isn't decided (O6).

**Attribution:** wherever a test video is reported as used, give title, author, URL and licence or "used with permission", as the permission or licence requires. A credit in published material stays published after the private record is deleted. Don't imply that the creator endorses the project.

The record is the **only** thing about an external video that outlives its deadline by design. It doesn't extend the video's deadline.

#### The acquisition record and each video's deadline (U1)

Every video has **its own clock**. Videos can be obtained at different times.

- **Start (`T0`):** the moment the actual video file is obtained (the download completes, or the creator's file is received). Not the publication date, permission date, upload or job creation. Copying, re-uploading or reprocessing never restarts it, and everything derived inherits it.
- **Deadline:** the **earlier** of `T0` + 7 × 24 hours and any deadline set by the creator's permission or the licence. By then nothing in scope can be retrieved through our account or devices. That is what "deleted" means here; it isn't a claim of physical erasure.
- **Cutoff:** the deadline minus 24 hours (`T0` + 6 days in the normal case). The purge starts then.
- *(proposed)* Getting another copy of the same video doesn't restart its clock.

**Acquisition record** *(proposed form)*, one entry per video, written when the file arrives:

| Field | Note |
|---|---|
| A short label (for example "video 1") | Used in all deletion records instead of the title or creator |
| Obtained: date, time, **UTC offset** | From a network-synced clock, then converted to UTC epoch seconds |
| Permission's earlier deadline, if any | |
| Computed deadline and cutoff | |
| Job IDs made from this video | A temporary working list, needed to delete selectively. It's removed by that video's purge |

The entry is removed once the video's purge is verified; the label, deadline and result go into the deletion-verification record. `T0` is the developer's own statement; the application can't check it.

| If | Then |
|---|---|
| The time obtained is doubtful | Use the earliest it could have been |
| The day can't be established | Don't upload it. Delete it now |
| Less than 24 hours would remain before the deadline | Don't upload it |
| Permission is withdrawn or shortened | Set the new deadline and cutoff, redeploy, and purge by then (at once if withdrawn) |
| The deadline has passed | Don't upload. Purge at once. If data was stored, record a **missed deadline** |
| Upload is delayed | The deadline doesn't move. After the cutoff, no upload is accepted |

*(proposed)* Upload within 24 hours of `T0`, so that lifecycle backstop also falls inside the deadline; otherwise the manual purge is the only thing that can meet it.

**One cutoff for several videos.** The application has a single `PURGE_DEADLINE` (§12.11). It is always set to **the earliest cutoff of any external video whose data is currently in the system**. So no video is processed past its own cutoff. The cost: when the first video reaches its cutoff, **all** processing and access stop until that video's purge is verified and the value is raised to the next earliest cutoff. Jobs of the other videos keep the earlier `expires_at` they were given, so they aren't readable afterwards and must be processed again. A separate deadline per job would avoid this, but needs a new field and a way to set it, which needs approval (O3).

#### What stops access, and what doesn't

| Mechanism | What it does | What it doesn't do |
|---|---|---|
| `PURGE_DEADLINE` (§12.11) | Refuses new jobs and uploads; stops the workers; `404` for every job; media URLs never outlive it | Delete anything; block someone with access to the AWS account; recall a file already downloaded or cached |
| `expires_at` = the earlier of acceptance + 5 days and `PURGE_DEADLINE` | Ends access per job; TTL removal later | TTL is days late |
| Presigned URL lifetime cap | A URL can't be first used after the cutoff | A download already started may finish **(verify)** |
| Lifecycle and log retention | Backstops | Can run past the deadline |
| **Manual purge** | **The only thing that removes the data** | — |

**No setting guarantees removal. Only a verified purge meets the deadline.** The cutoff is not a substitute for the purge.

#### Backstops

| Backstop | What it does | Why it isn't proof |
|---|---|---|
| S3 lifecycle, 5 days (`sources/`, `transcripts/`, `work/`), 1 day (`uploads/`) | Expires objects | Counted from each **object's creation**, not from `T0`, rounded up to the next midnight UTC, removed asynchronously. Rewriting an object restarts its age |
| CloudWatch Logs retention, 3 days | Expires log events | Deletion typically takes up to 72 hours more, sometimes longer |
| DynamoDB TTL on `expires_at` | Removes job items | Days late |

(AWS documentation, read 2026-12-12; not tested.) The purge doesn't wait for any of them.

#### AWS-side and Google-side retention (D6 and U2; Google added in 3.2.11)

**No external-video content is sent to an AWS service, or to Google, until that service's data-retention settings have been verified for the specific service, model and Region, and recorded.** Prefer the opt-out and no-retention settings. **If a setting can't be verified, the video and its content don't go to that service.** Testing continues with synthetic material. A different service would need design approval. Check also that the permission allows AWS processing.

**How the gate is enforced (3.2.13; proposed, O27).** Making and recording these checks is manual. The result is one setting, `AWS_RETENTION_GATE`, `closed` by default. While it's closed:
- **External videos must not be uploaded.** This is a rule for the operator: no code can look at a file before S3 has it (§5.6).
- **External videos can't be processed.** `start_transcription` refuses every file that isn't registered as synthetic, before the freeze, ffprobe and Transcribe (§5.6, AG1–AG13).
- **Synthetic testing continues** with registered files. Transcribe may store that content too (below), which breaks no project rule, because synthetic material is publishable by design. Google's conditions below still apply before any Gemini call.

**The gate is closed today: every AWS row below is NOT VERIFIED.** If the Transcribe row can't be verified on the account used for the event, the gate stays closed for the whole event, and the demo runs on synthetic material only. The Gemini provenance check (§8.2) is a separate gate. It runs after Transcribe and doesn't protect it.

**Requirement:** the service keeps no external-video content past the deadline. Preferred: it keeps none.

| Service | What it gets | Verify before the first external-video upload | Status |
|---|---|---|---|
| Amazon Transcribe | Audio; writes the transcript to our bucket | AI services **opt-out policy** applied to the account (AWS says content may otherwise be stored and used for service improvement); how long job records are kept (not found). (3.2.13, read 2026-12-16) Transcribe's guide says it "may temporarily store your content" to improve its models, and that deletion of stored content is requested through AWS Support (<https://docs.aws.amazon.com/transcribe/latest/dg/how-input.html>). The opt-out page presents the opt-out as an AWS Organizations policy (<https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_ai-opt-out.html>). Whether the event's account can apply it, and whether it covers Transcribe, are **(verify)** | **NOT VERIFIED: the gate is closed** |
| Google Gemini API (external; 3.2.11) | Text and frames, only from files the operator registered as synthetic | Below | **Documentation read 2026-12-14: FAILS the requirement for external-video content.** Not sent; (3.2.12) the job-level provenance check enforces it (§8.2) |
| Amazon S3 | Video and all derived files | Versioning and replication off; no backup plan | **NOT VERIFIED** |
| Amazon DynamoDB | Job items (no transcripts or recipes) | Point-in-time recovery and backups off | **NOT VERIFIED** |
| AWS Lambda | Events with keys and job IDs; `/tmp` scratch | What unhandled errors write to logs (§12.6) | **NOT VERIFIED** |
| CloudWatch Logs | Application logs | 3-day retention set on every log group | **NOT VERIFIED** |
| Amplify, SNS | No video data by design | None in the build or alarm text | **NOT VERIFIED** |

**Bedrock (historical).** 3.2.10 listed four Bedrock layers to check: application storage, invocation logging, the retention mode and each model's policy. Bedrock is no longer used (B11), so they don't apply.

**Google Gemini API: what the documentation says** (read 2026-12-14). These are Google's own statements, which the project can't check.

| Topic | Paid tier | Free tier ("Unpaid Services") | Source |
|---|---|---|---|
| Use to improve Google's products | Google "doesn't use your prompts ... or responses to improve our products" | Content is used "to provide, improve, and develop Google products"; "human reviewers may read, annotate, and process your API input and output" | Terms; pricing page ("Used to improve our products": free Yes, paid No) |
| Retention for abuse monitoring | Prompts and responses logged "for a limited period of time" for policy violations and legal disclosures. The usage-policies page names fifty-five (55) days, without saying whether that applies to one tier or both | The usage-policies page doesn't split by tier; no deletion described | Terms; usage policies |
| Human access | Abuse-monitoring data: "authorized Google employees" only | Reviewers, after Google disconnects the data from the account, key and project | Terms |
| Location | "may be stored transiently or cached in any country in which Google or its agents maintain facilities"; no residency option found | Not stated separately | Terms |
| AI Studio logs | On by default for `generateContent` in projects created on or after 26 October 2026; default maximum 55 days, settable to 7, 14, 28 or 55; not used for improvement unless shared as a dataset; datasets have no set retention | — | Logs policy |
| Zero data retention | Not offered for the Gemini API: "use Vertex AI" for guaranteed zero retention | — | Zero data retention page |
| Files API | Kept 48 hours. **Not used:** frames go inline | — | Files page |
| Deletion by the project | AI Studio logs expire with their retention setting; no way found to delete Google's abuse-monitoring copy | None found | Logs policy; terms |
| Sensitive data | Processing under Google's Data Processing Addendum | "Do not submit sensitive, confidential, or personal information to the Unpaid Services" | Terms |
| Age and purpose | 18 or older; "for professional or business purposes, not for consumer use" | The same | Terms |

**Result for U2.** The requirement is that a service keeps no external-video content past the video's deadline. Google keeps paid-tier prompts and responses for up to 55 days for abuse monitoring, may cache them in any country, and offers neither a zero-retention option nor a deletion the project can perform. **So the Gemini API fails U2 for external-video content on both tiers. The free tier is unsuitable for a second reason: it may use content to improve Google's products, with human review.** External-video content must never be sent to Gemini. This isn't left to a manual rule or to deployment settings: (3.2.12) every model call needs the job-level provenance check (§8.2), which allows only a job whose frozen source matches a file the operator registered as synthetic. (3.2.13) That holds only if the registration is right: the system doesn't verify that a file is synthetic (§8.2). The deployment settings (`MODEL_CALLS_ENABLED`, and `PURGE_DEADLINE` = `none`) stay as extra conditions, never as evidence (O18, O23).

**Synthetic material and Google (proposed, O17).** Synthetic material is publishable by design (above), so Google's retention breaks no project rule for it. Before the first live call, record, with no content: the paid tier is in use; AI Studio logging is off or at 7 days; no dataset is shared; the key is restricted; (3.2.12) the registry holds entries only for synthetic files; the date. The free tier isn't proposed even for synthetic material (O17).

#### Public submission video

The published submission video uses **synthetic material only** (decided by the user on 2026-12-12, narrowing U8; O2). It contains no participant footage, voice or identifying information, and nothing from an external video: no footage, audio, transcript text, recipe, frame or result.

**Why:** a published video is a copy the project controls. It stays on YouTube, and the event's terms give the organizers a licence to show submissions with no stated end date, so external material in it would outlive the seven-day deadline. A creator's publication permission doesn't change that. The same rule covers the README, slides, screenshots and repository.

Check before publishing (all must be "no"): content from an external video; a result or metric from one; a job ID, token, URL or demo code; a browser tab, download list, notification or file name that shows any of these.

#### Classes of data

| Class | What's in it | Rule |
|---|---|---|
| **External video and derived data** | The file and every copy; audio; transcripts (Transcribe JSON and hand-typed, including a §6.1 reference made from it); frames, thumbnails, `probe.json`, segment and visual files, `recipe.json`; output of local runs; screenshots, screen recordings or notes showing any of these; a custom vocabulary made from its speech; phrases copied or adapted from it; **results, metrics and evaluation records from it** | Deleted by that video's deadline. Never committed. Never kept in the repository folder. Never pasted into, or opened by, AI coding tools or chat apps |
| **Permission record** | The U3 fields only | Its own retention, above |
| **Synthetic material** | Text, fake Transcribe JSON and media authored independently or generated; results from running on it | **The only material that may be committed to `samples/`.** Label each as synthetic |

**Results (U5).** Nothing derived from an external video is kept after its deadline, including counts, percentages and verdicts, and they don't go into the repository, README, writeup or video. Deleting the video doesn't make its results exempt. Whether the **name of the chosen Transcribe setting** may stay as configuration isn't decided (O5).

**Tests and vocabulary (D4, U6).** No source-specific speech is kept as a permanent fixture. When a clip shows a gap, note the **kind** of gap (for example "a fraction form isn't handled") and write a new test sentence independently. **Editing a source sentence doesn't make it synthetic.** Common, non-identifying cooking words may be added to the general lexicon.

**`samples/` today:** the folder doesn't exist (checked 2026-12-12).

#### CloudTrail and what outlives the purge

This is **unavoidable operational metadata**, separate from deleting video data.

| Category | Examples | Can the project delete it? |
|---|---|---|
| **1. Video content and identifiable application data we control** | The first class above; job items; logs; browser and device copies | **Yes. All of it is in the purge** |
| **2. Metadata AWS keeps that we can't delete** | CloudTrail Event history: 90 days of management events. Transcribe calls (job name, language code, time; S3 URIs blanked); (3.2.11) Parameter Store `GetParameter` calls (parameter name, time; **verify** that they're recorded). Gemini calls go to Google, not through AWS, so CloudTrail doesn't see them | **No** (no way was found) |
| **3. Data that could be indirectly linked to a video** | A job name `andaaz-{jobId}-{n}`; event times, Region and account; the permission record's dates; any leftover copy of a job ID | Partly: delete every copy we hold |

**Not every trace is gone after seven days.** Say so in the project documentation, and tell a creator when asking permission. Check that no CloudTrail trail or organization trail copies events to storage **(verify)**.

#### The purge (manual runbook; no new service)

**Never run. Not operationally verified.** It's run **separately for each video**, starting at that video's cutoff. Each step has a check with a pass condition. API names show what to look at; no command here has been executed. "The video's data" below means everything found through the acquisition record's job IDs and the video's folder. Where a store can't be split by video (log groups), delete the whole store.

| # | Delete | Check | Passes when |
|---|---|---|---|
| 1 | Stop work: `JOBS_ENABLED=false`; disable the schedule; wait out the longest lease and any running Transcribe job | `ListTranscriptionJobs` with status in progress | 0 running |
| 2 | S3: the video's objects under `uploads/`, `sources/`, `transcripts/`, `work/`; abort multipart uploads | `ListObjectsV2`, `ListMultipartUploads`; `GetBucketVersioning` | 0 for its job IDs, 0 multipart; versioning never enabled |
| 3 | DynamoDB: first confirm recovery and backups are off (deleting a table with point-in-time recovery on keeps a system backup 35 days), then delete its job items and (3.2.12) any `prov#…` claim item naming them (there should be none) | `DescribeContinuousBackups`, `ListBackups`, `GetItem`/`Scan` | Recovery off, 0 backups, 0 items for its job IDs |
| 4 | The stack, if no longer needed | Stack and resources listing | Gone, or steps 2–3 still pass |
| 5 | Its Transcribe jobs (`andaaz-{jobId}-…`); vocabularies made from its speech | `ListTranscriptionJobs`, `ListVocabularies`, every Region used | 0 |
| 6 | Every application log group, after the functions can't run | `DescribeLogGroups`, every Region used | 0 |
| 7 | (3.2.11, revised 3.2.12) Google: no delete is possible. Check that nothing from this video was sent | Before steps 3 and 6: (3.2.13) hash the video's file on the computer, before row 8 deletes it, and confirm that the hash appears in no current or earlier version of the registry (this catches a wrong registration); don't write the hash down; none of the video's job items has a `provenance` allow record; no `prov#…` claim item names its job IDs; the logs show no `eligibility:allow` and no `model_calls` above 0 for its job IDs | All hold. If any fails, record a miss: content may stay at Google for up to 55 days, and the project can't delete it |
| 8 | Computer: the video's folder, local run output, frames, temporary folders, downloads, recent lists, thumbnail cache, Recycle Bin | Look in each | Nothing left |
| 9 | Browsers: cache, history of the media, downloads, site storage (app and AWS console) | Look in each | Nothing left |
| 10 | The way the file arrived: email or message attachment and its trash, a shared-drive copy, any other device used | Look in each | Nothing left |
| 11 | Sync and backup copies, versions and trash (OneDrive, File History or other) | Confirm the folder was never covered, or look in each | Never covered, or nothing left |
| 12 | Repository folder, Git history, hosted repository, `HANDOFF.md`, README, slides, submission, screenshots | Search for its files, phrases, results and job IDs | None found |
| 13 | AI coding tool session files | Search for transcript text or job IDs | None found |
| 14 | The job-ID list and the acquisition entry; then raise or reset `PURGE_DEADLINE` (§12.11) | Read the deployed value | Entry gone; value = the next earliest cutoff, or `none` if no external data remains |

| Kind | Stores | What that means |
|---|---|---|
| **A. Deleted directly** | S3 objects, DynamoDB items, local files, browser data | Gone from our view once the delete succeeds |
| **B. Deleted asynchronously by AWS** | Lifecycle, TTL, log retention | Backstops; never counted as done |
| **C. Needs its own delete operation** | Multipart uploads, Transcribe jobs, vocabularies, log groups, DynamoDB backups, invocation logs, mail and cloud trash, sync versions | Not removed with the bucket, table or stack |
| **D. Can't be deleted by this project** | CloudTrail history; copies third parties hold independently; (3.2.11) whatever Google keeps from a model call (3.2.13: only files registered as synthetic should reach it) | Disclosed; exempt |

**Timing:** purge at the cutoff (normally `T0` + 6 days); **verify every row before the deadline.**

**Evidence.** The **deletion-verification record** holds: date and time of the check, the video's label and deadline, each row's result and count, the rehearsal date and any exception. **No personal identifiers (no names, titles, URLs or creator), no job IDs, no content and no screenshots showing them.** **The purge is successful only if every row is checked and passes.** Otherwise fix and repeat. If the deadline passes first, record the miss.

**Rehearsal (required before any external-video content is sent to AWS):** run the whole runbook on **synthetic** data with two "videos" so the selective delete is tested, an unfinished multipart upload, a Transcribe job and a log group, and check the cutoff: set `PURGE_DEADLINE` a few minutes ahead and confirm `503` for new jobs, `404` for existing ones, capped media URLs, and that the workers make no calls. Re-run after changing the stack. It needs a deployed stack, so it can only happen after the event starts.

#### Documented, rehearsed and verified (3.2.12 review correction)

Three different things, kept apart:
- **Documented:** the procedure is written here. Every purge row is documented. That proves nothing about deletion.
- **Rehearsed (tested):** the procedure has been run on synthetic data, each check performed and its result recorded. **No row has been rehearsed.**
- **Verified deletion:** for one store, evidence that the data is gone, of whatever kind that store allows. For some stores only "no longer visible to the project" can be shown; for some, nothing can.

| Location | What can be evidenced | Documented | Rehearsed | Verified |
|---|---|---|---|---|
| S3 objects under `uploads/`, `sources/`, `transcripts/`, `work/`; multipart uploads | `ListObjectsV2` and `ListMultipartUploads` return none for the job IDs; `GetBucketVersioning` shows versioning never enabled | Yes | No | No. Deletion inside S3's storage isn't observable; "not listed, versioning off" is the evidence available |
| DynamoDB job items and `prov#…` items | `GetItem` returns nothing; recovery and backups off | Yes | No | No |
| Transcribe jobs and vocabularies | `GetTranscriptionJob` and the list calls don't return them | Yes | No | No. How long Transcribe keeps records internally isn't documented (§17.3) |
| CloudWatch log groups | `DescribeLogGroups` returns none | Yes | No | No |
| CloudTrail | Can't be deleted (kind D) | Disclosed | — | — |
| Google (Gemini) | Row 7: nothing should be there. Google's copy of synthetic content can't be deleted | Yes | No | Not possible |
| Computer, browsers, sync, repository, AI tool sessions | Searches find nothing | Yes | No | No |

Nothing in this design claims that deletion from every service is guaranteed. A store's row says "verified" only after its check has been run and its result recorded.

**Purge rehearsal: a practical form.** After the first deploy, with synthetic data only, before any external-video content is sent to AWS:
1. Make two synthetic "videos", A and B, each with a job. (3.2.13) The AWS gate is still closed at this point, so register both first (§8.2), or they're refused before Transcribe (§5.6). Leave one multipart upload unfinished for A. Let A reach `DONE` and B reach `TRANSCRIBING`. If the Gemini setup is done, register a third, C, and let it reach `DONE` with model calls, to exercise the `prov#…` and `provenance` rows.
2. Record what A and C should have left behind: objects, items, Transcribe jobs and log groups, as counts only.
3. Run rows 1–14 for A, then for C. (3.2.13) In row 7, A and C are registered stand-ins, so their hashes **should** be found in the registry, and C's allow record too. Finding them shows that the check works. For a real external video, finding either is a miss.
4. For each row, record the call used, the count returned (0 where it should be), the time, and that B's data is still there (the delete was selective). The deletion-verification record holds only counts, times and pass or fail: no job IDs, no content.
5. The rehearsal passes only if every row passes. The record then says "rehearsed on <date>", never "deletion verified" for a store that row 4 can't evidence.

It needs a deployed stack, so it can only happen after the event starts (Day 1, §15).

#### Exemptions from the seven-day deletion (this list is complete)

| Exemption | Limit |
|---|---|
| Unavoidable AWS operational metadata, such as CloudTrail records | Disclosed. It doesn't include content retained by a service (that's D6) |
| CloudWatch metrics and alarms | **Only when they contain no identifiers of a person, no job IDs and no sensitive data** (C2; verify) |
| Minimal deletion-verification records | No personal identifiers or job IDs |
| Genuinely synthetic, non-personal test fixtures and results from them | Not derived from any recording |
| Copies third parties hold independently, such as the creator's original or the platform's copy | Outside the project's control |

The permission record is kept under U3, as above. **Nothing else is exempt.** Adding an exemption needs approval.

### 12.11 Backend cutoff and safe logging (C1 and C2, approved; new in 3.2.8)

Approved as design, including the worker rules and the fail-closed parameter (U4). **Not written or tested.**

#### C1. `PURGE_DEADLINE`
A **mandatory** deployment parameter in UTC epoch seconds, given to the Lambdas as an environment variable. The developer sets it to the **earliest cutoff of any external video whose data is in the system** (normally that video's `T0` + 6 days, §12.10). It never comes from a request. No new route, state, schema field, permission or service.

| Where | Behavior |
|---|---|
| `create_job` | At or after the cutoff: `503 JOBS_DISABLED`, no job, no presigned POST. Before it: the POST expires after `min(600, PURGE_DEADLINE − now)` seconds, and `expires_at = min(now + 2 h, PURGE_DEADLINE)` |
| `start_transcription` | At or after the cutoff: don't accept the upload, don't freeze, don't start Transcribe. (3.2.13) With the value `none`, only a file registered as synthetic is processed; any other is refused before Transcribe (§5.6). At acceptance: `expires_at = min(now + 5 days, PURGE_DEADLINE)` |
| `job_api` | At or after the cutoff, or past `expires_at`: the same `404 NOT_FOUND` for reading and retry, whatever the stored `expires_at` says |
| Media URLs | Presigned GET lifetime = `min(3600, expires_at − now, PURGE_DEADLINE − now)`; `media.expires_in` reports it. No URL if that isn't positive |
| `build_recipe`, `recover_jobs` (U4) | At or after the cutoff: no Transcribe or Gemini call and no new object. Check immediately before each such call and write, not only when the invocation starts. (3.2.10) For model calls: before the agent is built, in a hook before every model call, before any repair call, and after the agent returns, before any write (§8.1). A model call also needs the cutoff to be at least 390 s away (estimate). SDK retries are off for model requests, so no request is sent without a check just before it. A request already in flight at the cutoff can't be recalled; that is accepted, and its response is discarded (§8.1, "SDK retries and the cutoff"). `recover_jobs` doesn't re-invoke such jobs or count them as past deadline |
| Configuration (U4) | The parameter has no default. The word `none` is typed for a synthetic-only deployment (3.2.12: a label for the deployment, never evidence about any job's content; §8.2). A missing, empty or unreadable value is treated as passed |

- **Why the worker rules matter:** without them, work already queued could create new data from a video after its purge.
- A deployment with the value `none` still sets `expires_at = now + 5 days`. **Never use `none` while data from an external video exists.** Raise or reset the value only after the earlier purge is verified. Keeping the `none` word at all is worth confirming (O4). (3.2.11, revised 3.2.12) `none` is also a **precondition** for model calls, together with `MODEL_CALLS_ENABLED=true` (§8.1). It's never evidence that a job is synthetic: the job-level provenance check decides that (§8.2). `none` still must never be set while external-video data exists. If O4 drops `none`, the precondition goes with it and the job-level check stays (O18).
- A lower value takes effect for existing jobs after redeploy, because `job_api` checks it directly. Before uploading a video whose cutoff is earlier than the current value, lower the value first.
- The cutoff affects every job, synthetic ones too. To run a demo after it, finish the verified purge first. If a live link is shared for judging, purge and set `none` before the judges use it.
- A call already in flight at the cutoff may still finish, and a Transcribe job started earlier may still write its transcript. The purge's first step waits for these.
- **Manual purge is still mandatory.** The cutoff deletes nothing, and `T0` is still unvalidated.

**Tests (specified; not written or run):**

| # | Case | Expected |
|---|---|---|
| PD1 | Cutoff far ahead; upload accepted | `expires_at` = acceptance + 5 days |
| PD2 | Cutoff 3 days ahead; upload accepted | `expires_at` = the cutoff |
| PD3 | `POST /jobs` one second before / at the cutoff | `201` with a POST lifetime of at most 1 s / `503 JOBS_DISABLED` |
| PD4 | Upload event after the cutoff | Not accepted; no copy, no Transcribe job |
| PD5 | Cutoff lowered and redeployed, then `GET` on a `DONE` job | `404`, no media URLs |
| PD6 | `GET` 120 s before the cutoff | URL lifetime ≤ 120 s |
| PD7 | Retry after the cutoff | `404` |
| PD8 (U4) | `build_recipe` or `recover_jobs` runs after the cutoff | No service call, no new object |
| PD9 (U4) | Parameter missing or not a number | Refuses, as if passed |
| PD10 (3.2.10) | The cutoff passes after the agent is built but before its first model call; separately, it passes between a first invalid answer and its structured-output retry | First case: no model call. Second: exactly one. Nothing is written, the deterministic fallback included |
| PD11 (3.2.10) | The cutoff passes while a (stub) request is in flight; the response then arrives after the deadline, once with valid output and once with invalid output | The output is discarded: no `segments.json`, no `visuals/step-NN.json`, no fallback output, no content in the logs. No further request: no repair, no structured-output retry, no SDK retry. Only the lease is released |
| PD12 (3.2.10 review) | The cutoff is 300 s away (less than the 390 s margin) and the invocation has 590 s left | No model call. `SEGMENTING` writes the deterministic fallback, because the cutoff hasn't passed; a vision step is `unavailable`. If the cutoff passes before the write, nothing is written |
| PD13 (3.2.10 final) | Just inside and just outside the margin, at a fake clock: the cutoff 391 s away, then 389 s away, with 590 s of invocation time left; then a first call that returns invalid output when the cutoff is 389 s away | 391 s: exactly one request is sent. 389 s: none (`model_cutoff_margin`). After the invalid answer: no second call (`model_cutoff_margin`) |
| PD14 (3.2.10 final) | A request that crosses the deadline and then fails: the stub holds it past the cutoff, then returns a throttling error; separately, a read timeout | No SDK retry, no Strands retry and no repair: exactly 1 request. Nothing is written, the fallback included. Only fixed codes are logged |
| PD15 (3.2.10 final) | Nothing is persisted after the deadline: after each of PD10–PD14, inspect the stub S3 bucket, the job item and the logs | No object under `work/{jobId}/` is written or replaced after the cutoff time; the job's status doesn't advance; the item's only change is the lease release; log lines hold only allowed fields and fixed codes |

#### C2. Safe logging
1. **Sensitive traceback or error-message contents are never logged.** An error whose message or traceback could carry speech from a video, model output, a presigned URL or a token is logged as its type and a fixed code. Validation errors are a known risk: they can quote the input.
2. **No job ID and no IP hash in CloudWatch metric dimensions.** (`job_id` stays an allowed log field, §12.6.)

**Verify before any external-video content is sent (outstanding):** whether an **unhandled** exception, timeout or start-up error can still make the Lambda runtime or a library write a sensitive traceback. *(proposed)* Catch at the top of each handler and raise a new, content-free error without the original chained, so retries and error alarms keep working.

| # | Case (specified; not run) | Expected |
|---|---|---|
| PL1 | Force an unhandled error whose message holds marker text | The marker appears in no log line, including the runtime's own |
| PL2 | Inspect the emitted metric definitions | No `job_id` or IP hash dimension |
| PL3 (3.2.10) | Marker text in the transcript and in the stub model's output; force each failure in the §8.1 outcome table (invalid output, each stop reason, throttling, an exception whose message holds the marker, a cancel) | The marker appears in no log line from the application, Strands, the SDK or the runtime; log lines hold only allowed fields and fixed codes |

### 12.12 Google as an external processor (new in 3.2.11)

**Status: proposed.** Google is the first processor outside AWS in this design. Nothing here is implemented or tested.

**Data flow.**

| From → to | What | Never |
|---|---|---|
| Parameter Store → `build_recipe` | The API key, after an allowed eligibility check (3.2.12), at most once per cold start | Into logs, environment variables or agent input |
| Operator (AWS console) → Parameter Store (3.2.12) | The synthetic registry: hashes, entry IDs, expiry times | Any content; any write by a Lambda |
| Parameter Store → `build_recipe` (3.2.12) | The registry, read before every agent run | Into logs or agent input |
| `build_recipe` ↔ DynamoDB (3.2.12) | The `provenance` record and the `prov#…` claim | A hash of an external video |
| `build_recipe` → Google (HTTPS) | (3.2.12) Only for a job that passed the provenance check (§8.2): utterance IDs and text, the system prompt, one step's text and JPEG frames; the key as the SDK's credential | External-video content (§8.2); speech times, job IDs, tokens, the demo code, S3 keys, URLs, IP addresses |
| Google → `build_recipe` | Structured output, token counts, finish reasons, errors | Used before code's checks; logged as content |

**Threats added, and what limits them.**

| Threat | Limit | What remains |
|---|---|---|
| The key leaks (repository, logs, environment, screenshots, chat) | Parameter Store only; no logging of keys, headers or error bodies (§12.6, GEM5, GEM13); a key restricted to the Gemini API | Someone with the key can spend the prepaid balance and send their own content under the project's Google account. The balance bounds the spend; rotation ends the access |
| A role that can read the parameter is compromised | Only `build_recipe` has `ssm:GetParameter`, on one ARN | That role can read the key |
| External-video content reaches Google | (3.2.12) The job-level provenance check before every agent run (§8.2, PV1–PV18); the kill switch and the deployment precondition as extra conditions | The operator registers a file that isn't synthetic; a compromised operator console identity; a compromised `build_recipe` or `start_transcription` role (below, §5.7). The purge's row 7 checks afterwards |
| (3.2.12) A client claims its video is synthetic | Nothing the client sends is read for eligibility (§8.2, PV2) | None |
| (3.2.12) Someone else uploads a registered synthetic file | The bytes are the ones the operator registered, so nothing new is exposed if that registration was right. Each entry allows one job | The operator's own job is then denied; add a new entry |
| (3.2.13) The frozen source is swapped while Transcribe reads it | Prevention: IAM, the bucket policy, a create-only copy. Detection before Gemini: ETag, `Last-Modified`, SHA-256 (§5.7, SI4, SI5) | Transcribe may have processed the swapped file. A compromised `start_transcription` role could hide the swap |
| (3.2.13) The operator needs to stop Google traffic at once | Disable the key in AI Studio (§8.2, "Revocation") | Requests already sent; the time the key takes to stop working **(verify)** |
| (3.2.12) The registry is misconfigured | An invalid registry denies every job | Model calls off until it's fixed: safe |
| Google keeps, caches or reviews what it receives | Synthetic material only; paid tier; AI Studio logging off; no datasets | Up to 55 days at Google, in any country; can't be deleted (kind D, §12.10) |
| Instructions hidden in the speech or frames | No tools; every output checked (§8.1) | Wrong labels or wording, which the checks reject or label |
| Google is down, slow, rate-limited or out of balance | One request per call; handled errors; fallbacks; the reserve and the lease | More cook's-words fallbacks and `unavailable` steps |
| A compromised `build_recipe` sends data anywhere | Nothing new: a Lambda function with no VPC configuration already had internet access by default (AWS documentation, read 2026-12-14) | Unchanged from 3.2.10. Restricting egress would need a VPC and NAT, which isn't proposed |

**Trust boundaries (3.2.12).**
- **Untrusted:** the browser and everything it sends (requests, upload form fields, object metadata, headers); the video's content, transcript text and frames, as model input; all model output.
- **Trusted for provenance:** the operator's statement about each file (3.2.13: stated, never verified) and their console identity, which writes the registry; `start_transcription`'s code and role, which write the frozen source and start Transcribe (3.2.13, §5.7); `build_recipe`'s code and role, which hash, claim, record and verify; S3's `IfMatch` and ETags; DynamoDB's conditional writes **(verify for concurrent writers, PV15)**.
- **External, and untrusted for retention:** Google.

**Not claimed:** that Google deletes data on any schedule, never stores it, never uses it for training, or processes it in any particular country, beyond the documentation quoted in §12.10.

---

## 13. Repository layout

```
andaaz-se/
├─ DESIGN.md
├─ backend/
│  ├─ template.yaml                 # SAM: bucket, table (TTL), 5 Lambdas, schedule, IAM, log retention, 3 alarms + SNS topic, the key parameter's name (never its value)
│  ├─ layers/ffmpeg/bin/            # static ffmpeg + ffprobe
│  ├─ src/
│  │  ├─ common/
│  │  │  ├─ jobstate.py             # claim / advance / fail_attempt / degrade / release
│  │  │  ├─ ratelimit.py            # conditional counters, quotas
│  │  │  ├─ auth.py                 # demo-code hash, token hash, format checks
│  │  │  ├─ validate.py             # request schemas
│  │  │  ├─ logsafe.py              # allow-listed structured logging
│  │  │  ├─ registry.py             # (3.2.13) the one synthetic-registry parser and lookup, used by admission.py and eligibility.py
│  │  │  ├─ admission.py            # (3.2.13) the AWS retention gate, before the freeze and Transcribe (§5.6)
│  │  │  └─ s3keys.py               # key patterns
│  │  ├─ create_job.py
│  │  ├─ start_transcription.py     # accept, lease, freeze + checksum integrity check, ffprobe, Transcribe (§5.2)
│  │  ├─ job_api.py                 # GET status (+ recovery status: healthy/delayed/unknown), POST retry (no invokes)
│  │  ├─ recover_jobs.py            # scheduled recovery, per-job isolation, heartbeat, EMF metrics
│  │  └─ build_recipe/
│  │     ├─ handler.py
│  │     ├─ stages/segmenting.py, extracting_frames.py, analyzing_visuals.py, assembling.py
│  │     ├─ utterances.py
│  │     ├─ agents.py               # bounded Strands agents (Gemini provider, 3.2.11): gate, key read, client, config checks, limits, outcome mapping, cutoff hook (§8.1); (3.2.12) the two entry points, which call require_eligibility first, the reservation and the run deadline
│  │     ├─ eligibility.py          # (3.2.12) job-level synthetic provenance: hash, registry, claim, record, require_eligibility (§8.2)
│  │     ├─ intervals.py            # boundary intervals from frame states
│  │     ├─ spoken_quantity.py      # §6.4 parser (exact/approximate/range/vague/ambiguous/none)
│  │     ├─ grounding.py            # §6.3 sentence checks, replacement, per-step details
│  │     ├─ lexicons/               # actions (cook forms → IDs → allowed English forms), manner, ingredients, equipment, heat,
│  │     │                          # duration, completion states and cues, order, negation/condition/option cues, descriptors and vague renderings (3.2.10),
│  │     │                          # allowed vocabulary (data files)
│  │     ├─ quantities.py           # §7.4 rules, P1–P6 promotion checks, unit notes
│  │     ├─ scenecheck.py           # optional FFmpeg scene-change check for P3d
│  │     ├─ titles.py               # §6.6 step titles from checked sentences; recipe title from the cook's phrase
│  │     ├─ schema.py               # Pydantic models (model outputs + recipe v4)
│  │     └─ prompts/segment.md, visuals.md, verify_grounding.md (optional)
│  ├─ tests/                        # parser table §6.5, grounding examples §6.3, X1–X9 §7.4, freeze F1–F12 §5.5, Strands SA1–SA13 and SA15–SA17, Gemini GEM1–GEM15 (stub model or stub HTTP; no network), titles ST1–ST15, end-to-end E2E1
│  └─ local_run.py
├─ frontend/                        # Vite + React
│  └─ src/{Upload,Processing,Recipe,StepCard,TimingBlock,Ingredients,Transcript,Legend}.jsx
└─ samples/                         # synthetic fixtures only (§12.10); external videos and their data stay outside the repository
```

---

## 14. Deployment

### 14.1 SAM template contents (described here; not written yet)

- **Bucket:** notifications for `uploads/` → `start_transcription`, and `transcripts/` + `.json` → `build_recipe`; lifecycle rules (§12.9); CORS; Block Public Access; encryption; TLS-only policy.
- **Table:** on-demand, `pk` string, TTL on `expires_at`.
- **Five functions** with the settings in §2.2, the ffmpeg layer on `start_transcription` and `build_recipe`, and `EventInvokeConfig` (`build_recipe` MaximumRetryAttempts 0; `start_transcription` 2).
- **Function URLs** (`AuthType NONE`) with CORS on `create_job` and `job_api`.
- **Schedule:** `rate(1 minute)` → `recover_jobs`. SAM's schedule event types **(verify which one supports EventBridge Scheduler)**.
- **Log groups** with 3-day retention (backstop, §12.10).
- **Monitoring (new in 3.1):** one SNS topic plus an email subscription, and the three alarms from §4.7 (`RecoveryNotRunning` with missing data treated as breaching, `RecoveryErrors`, `JobsPastDeadline`). The metric namespace and dimensions match what `recover_jobs` writes **(verify the EMF format and how the alarm treats missing data)**. The schedule is declared with state `ENABLED`.
- **Parameters:** `DemoCodeSha256` (NoEcho), `IpHashKey` (NoEcho), `AlarmEmail` (NoEcho), `JobsEnabled`, `VisualsEnabled`, `ObservedQuantityPromotion` (default `false`), `TextModelId`, `VisionModelId`, `TranscribeHiMixedSetting`, `AllowedOrigins`, `PurgeDeadline` (§12.11), and (3.2.11) `ModelCallsEnabled` (default `false`) and `GeminiApiKeyParameterName` (the name only; not NoEcho, because it isn't secret), (3.2.12) `SyntheticRegistryParameterName` (the name only), and (3.2.13) `AwsRetentionGate` (default `closed`). `TextModelId` and `VisionModelId` have no default value. (3.2.11) No Bedrock Region. The template never holds the key and doesn't create its parameter, or (3.2.12) the registry parameter (§12.5, §8.2). (3.2.12) The functions use a Python 3.11 or later runtime (§8.1).
- **Circular-dependency traps:** build the bucket name and function ARNs with `!Sub` from fixed names, instead of `!Ref`/`!GetAtt` in IAM policies, for the bucket ↔ notification and self-invoke cases. This is a common CloudFormation pitfall **(verify while building)**.

### 14.2 Environment variables

| Function | Variables |
|---|---|
| `create_job` | `TABLE`, `BUCKET`, `DEMO_CODE_SHA256`, `IP_HASH_KEY`, `JOBS_ENABLED`, `DAILY_JOB_CAP`, `MAX_UPLOAD_BYTES`, `PURGE_DEADLINE` |
| `start_transcription` | `TABLE`, `BUCKET`, `MAX_DURATION_S`, `TRANSCRIBE_HI_MIXED_SETTING`, `CUSTOM_VOCABULARY` (optional), `PURGE_DEADLINE`, (3.2.13) `AWS_RETENTION_GATE` (only `open` opens it; default `closed`) and `SYNTHETIC_REGISTRY_PARAM` (the registry parameter's name) |
| `build_recipe` | `TABLE`, `BUCKET`, `TEXT_MODEL_ID`, `VISION_MODEL_ID`, `VISUALS_ENABLED`, `OBSERVED_QUANTITY_PROMOTION` (default `false`), `GROUNDING_VERIFIER` (default `false`), `MAX_STEPS`, `MAX_FRAMES`, `PURGE_DEADLINE` (U4), (3.2.11) `MODEL_CALLS_ENABLED` (default `false`) and `GEMINI_API_KEY_PARAM` (the parameter's name), and (3.2.12) `SYNTHETIC_REGISTRY_PARAM` (the registry parameter's name). `TEXT_MODEL_ID` is required when model calls are on, and `VISION_MODEL_ID` when visuals are on too; neither has a default (§8.1). **Never set:** `BEDROCK_REGION` (removed in 3.2.11), `GEMINI_API_KEY`, `GOOGLE_API_KEY` |
| `job_api` | `TABLE`, `BUCKET`, `IP_HASH_KEY`, `RECOVERY_STALE_S` (300), `HEARTBEAT_READ_TIMEOUT_MS` (1000), `PURGE_DEADLINE` |
| `recover_jobs` | `TABLE`, `BUCKET`, `START_TRANSCRIPTION_FN`, `BUILD_RECIPE_FN`, `METRICS_NAMESPACE`, `RUN_BUDGET_S` (45), `PURGE_DEADLINE` (U4) |

### 14.3 Deploy steps

1. `sam build` and `sam deploy --guided` (the first time sets the parameters).
2. Amplify Hosting: connect the repository, or upload the `frontend` build manually. Set the API URLs as build-time environment variables.
3. Put the Amplify domain into `AllowedOrigins` and redeploy.
4. **Confirm the SNS email subscription** using the link in the confirmation email. Until it's confirmed, alarms send nothing.
5. **Check that the schedule is enabled** (after every deploy): `aws scheduler get-schedule --name <schedule-name>` shows `State: ENABLED` and the right target ARN **(verify the command and its output fields)**. Then wait about 2 minutes and check that the heartbeat item's `last_completed_at` is recent.
6. **(3.2.11, revised 3.2.12 and 3.2.13) Before turning model calls on**: PV1–PV23, SI1–SI12 and GEM16–GEM20 pass; the deployment precondition holds (`PURGE_DEADLINE` = `none`, which is not evidence about any job); the registry parameter exists, created by hand, with entries only for files registered by the §8.2 procedure; and the Gemini setup in §8.1 ("Blocking dependency") is done and recorded (§12.10), and the key is in the parameter, entered by hand in the console. Then set `ModelCallsEnabled=true` and redeploy. To stop all Google traffic at once: `ModelCallsEnabled=false`, or disable the key in AI Studio. (3.2.12) Emptying the registry stops new allows; (3.2.13, corrected) it also stops every new agent run of jobs already allowed, because each run reads the registry again. Runs already past their check may finish (§8.2, "Revocation").
7. **(3.2.13; proposed, O27) Before any external video is uploaded**, in this order: every AWS row of the §12.10 table is verified and recorded, with its date; the purge rehearsal has passed (§12.10); AG1–AG17 pass; the creator's permission covers AWS processing; `PurgeDeadline` is set to the earliest cutoff; then `AwsRetentionGate=open`, and redeploy. If any item is missing, the gate stays `closed` and no external video is uploaded. The first deploy is always `closed`.

### 14.4 Smoke tests after every deploy

- [ ] Create a job with the correct code → 201. With a wrong code six times → lockout 429.
- [ ] Upload → `TRANSCRIBING` → … → `DONE`. (3.2.13) While the AWS gate is closed, every smoke-test upload must be a file registered as synthetic.
- [ ] **(3.2.13) AWS gate with the deployed roles:** with the gate closed, an unregistered synthetic stand-in ends `SOURCE_NOT_ALLOWED`, its upload object is gone, and `ListTranscriptionJobs` shows no job for it. Repeat with a re-sent S3 event and with a run started by `recover_jobs`.
- [ ] **(3.2.13) Source checks with the deployed roles:** SI10–SI12; and on a normal job, `source_last_modified` is the same before Transcribe starts and after the transcript arrives.
- [ ] **Re-send the same upload S3 event** → still only one Transcribe job.
- [ ] **Two `start_transcription` invocations at the same moment** with the same event → one copy, one Transcribe job (§5.5 F1).
- [ ] **Upload again with the same presigned POST after it's been accepted** → `source_etag` doesn't change.
- [ ] **Crash after the copy** (test environment variable) → recovery reuses the checked copy, with the same `source_etag` (§5.5 F7).
- [ ] **(3.2) Integrity:** on a real upload, `upload_checksum` is recorded at acceptance (note whether it's CRC64NVME or the SHA-256 fallback), and `source_checksum` equals it. A same-size, same-metadata object with different bytes placed at `sources/` in a test stack → `SOURCE_MISMATCH (checksum_mismatch)` (§5.5 F13).
- [ ] **(3.2.3) Permissions, with the deployed roles:** a first-time freeze copies the video (a missing `sources/` object gave `404`), `probe.json` is written, and `recover_jobs` can check for a transcript. No `AccessDenied` in the logs.
- [ ] **Recovery:** cause a crash during `SEGMENTING` (a test environment variable that makes it exit) → the job recovers **without the app open**, within about 12 minutes.
- [ ] Schedule `State: ENABLED`. The heartbeat's `last_completed_at` is under 2 minutes old. CloudWatch shows `RecoveryRunCompleted` about once a minute. All 3 alarms reach `OK`.
- [ ] **Alarm drill (once, before the demo day):** disable the schedule → `RecoveryNotRunning` email arrives within about 10 minutes and the UI shows the `delayed` notice → re-enable → the alarm returns to `OK`, the status returns to `healthy`, and a stalled test job finishes.
- [ ] **(3.2) Unknown-status check:** in a test stack, temporarily remove `job_api`'s read permission on the heartbeat item (or rename the item) → `GET /jobs/{id}` still returns 200 with `recovery.status = "unknown"`, and the UI shows the neutral "can't confirm" notice, **not** nothing and not `healthy`. Restore it afterwards.
- [ ] **Grounding:** `local_run.py` with a saved segmentation output whose sentence adds "for 10 minutes" → that sentence is shown in the cook's words, and Time is "not stated".
- [ ] Wrong token → 404. Expired job → 404.
- [ ] **(3.2.8)** Cutoff and logging checks PD1–PD9 and PL1–PL2 (§12.11), with synthetic data.
- [ ] **(3.2.10)** Strands checks SA1–SA13, SA15–SA17, (3.2.11) GEM1–GEM15, (3.2.12) GEM16–GEM20 and PV1–PV21, (3.2.13) AG1–AG17, SI1–SI12, PV22 and PV23, PD10–PD15 and PL3; retry checks MR1–MR6 (MR3 against the deployed table), with a stub model and synthetic data.
- [ ] **(3.2.11) Gemini live tests GEM-L1–GEM-L4, only for registered synthetic jobs (§8.2), after the Gemini setup (§8.1):** synthetic text and, with visuals on, one synthetic frame through the deployed role; then the log check below.
- [ ] **(3.2.11, revised 3.2.12) Eligibility checks with the deployed roles:** (3.2.13) an unregistered synthetic upload is refused before Transcribe, and the same job placed in `SEGMENTING` by the test makes no model call (`eligibility:deny:provenance_missing`); with `PURGE_DEADLINE` set to a time, a registered one makes none either (`model_calls_disabled`); with both conditions on, a registered one is allowed once, and a second upload of the same file is denied (`provenance_already_used`). No Lambda role has an SSM write permission. The function's configuration holds no `GEMINI_API_KEY`, `GOOGLE_API_KEY` or key value.
- [ ] Logs contain no tokens, codes or URLs (search for `Bearer`, `X-Amz-Signature`, the demo code, and (3.2.11) the first characters of the Gemini key).

---

## 15. Four-day plan (Thu 17 – Sun 20 Dec 2026)

### Official event rules (read 2026-12-12; re-read before 17 Dec)

Sources: <https://www.wemakedevs.org/aws/winter>, <https://www.wemakedevs.org/aws/winter/rules> and <https://www.wemakedevs.org/aws/rules> (both rules pages "last updated December 8, 2026" or covered by it), and <https://www.wemakedevs.org/terms> and <https://www.wemakedevs.org/privacy> (last updated December 1, 2026). Read through a page-fetch tool that returned quotations.

| Topic | What the pages state |
|---|---|
| Start and end | Starts **Thu 17 Dec, 8 AM IST**; the form closes **at midnight IST, Sun 20 Dec** |
| Who can enter | **University students in India, 18 or older**, with enrollment **verified on AWS Builder Center before the start**; a WeMakeDevs account. Solo or up to 4 |
| Earlier work | "Learning, planning and practice before it starts are fine". "If you began the project before the hackathon opened, it does not qualify, even if you rewrote it" |
| Submission | A **public repository**, a **demo video** of up to three minutes, and a short writeup (problem, build, where AWS fits) |
| Repository history | A history that doesn't match the event dates disqualifies |
| Video | On **YouTube**, public or unlisted, under three minutes; it must **show** where AWS is used |
| AI coding tools | Allowed; list them in the writeup |
| Third-party material | Anything you didn't write needs a credit and a licence that allows the use |
| AWS | Required. No particular service or framework is stated as required (Strands is one listed option). Free-tier credits are described, with more on request |
| Judging | Judges score the submission; "There is no live demo and no call" |
| Organizers' rights | A licence to display and demonstrate submissions; no end date is stated |
| **Not stated** | Judging and winner dates, prize claim or dispute windows, any retention duty, whether the repository or deployment must stay up, AWS account ownership, whether pre-event design documents may be in the repository |

**What this means for the design:** no stated rule requires keeping data longer than §12.10 does. A published video and repository are effectively permanent, so external-video material stays out of them (decided, §12.10). This planning folder already holds design documents made before the start; whether they may go into the public repository isn't stated (O7). (3.2.11) The rules require AWS but, in the text read, name no required AI service, so a model provider outside AWS isn't excluded. The submission must still show where AWS is used, and must describe Google's part as Google's (§19, O21).

### Before the event: planning, checks and test data only. No project code.

- Student verification on AWS Builder Center is confirmed (O1). Register for the tour with a WeMakeDevs account and check in when the event opens. Ask the organizers about pre-event design documents (O7).
- Work through the §17 checks: model access, quotas, Function URLs, concurrency. **(3.2.11)** Model access no longer depends on Bedrock. The Gemini setup (§8.1) waits for approval of this revision: no Google key, project or billing is created before then. Read the documentation of the Strands and `google-genai` releases to be pinned, for the §17.3 items. **Documentation only: nothing is installed before 17 Dec.**
- Install the tools. Choose test videos (§12.10) and ask creators for permission early. **Don't obtain the files yet:** each file's seven-day clock starts on arrival, so obtain them on or after 17 Dec. Author synthetic test material and a synthetic Hinglish reference transcript.
- If allowed: run the Hinglish experiment in the Transcribe console, **with synthetic speech only** (O9). External clips wait for the retention checks and the purge rehearsal (§12.10).

### Day by day

| Day | Goal | Work | Done when |
|---|---|---|---|
| **1 · Thu 17** | **Video in, transcript out, nothing lost** | SAM base (bucket, lifecycle, table, TTL). `create_job` with demo-code hash, job token, presigned POST and the **global daily cap**. `start_transcription` with accept (recording the upload's checksum), **freeze lease, checksum integrity check** (and a test of the SHA-256 fallback), (3.2.13) **the AWS retention gate before Transcribe (§5.6)**, ffprobe and Transcribe (§5.2). **Check early whether S3 returns full-object checksums for POST uploads.** That decides the primary path versus the fallback. `job_api` GET with the token check. Safe logging from the start, including §12.11 C2. **`PURGE_DEADLINE` checks (§12.11 C1), set before any external-video upload. Record the AWS retention checks and rehearse the purge on synthetic data before any external-video content goes to AWS.** Hinglish experiment (if not done) → choose the setting; external clips join it only after those checks and the rehearsal, so it may finish late on Day 1 or on Day 2. `utterances.py` against a real transcript. Measure Lambda package size **with the pinned Strands release, `google-genai` and their dependencies next to the ffmpeg layer**, and one cold start including the key read (3.2.10, 3.2.11); record the Gemini setup status; decide O10 by the end of the day. | A `curl` flow reaches `TRANSCRIBING` and a transcript appears. The duplicate-event, concurrent-invocation (F1), overwrite and crash-after-copy (F7) tests pass. Samples saved: synthetic ones in `samples/`, external-video output outside the repository (§12.10). |
| **2 · Fri 18** | **Speech recipe backend, grounded, plus recovery** | `jobstate.py` (claim, advance, fail_attempt, degrade). **`spoken_quantity.py` and the §6.5 table tests first** (pure code, fast to test). `SEGMENTING` through the **bounded text agent** (§8.1: configuration checks, limits, outcome mapping, cutoff hook; prompt with sentence citations, checks, repair, deterministic fallback; SA1–SA10, SA15–SA17, GEM1–GEM6 and GEM9–GEM15 with a stub model or stub HTTP transport). **`grounding.py`** (lexicons including **actions, manner, negation/condition/option cues and the allowed vocabulary**; checks G-A to G-N; replacement; translation checks; per-step details) with the §6.3 examples and **tests G1–G27**; then (3.2.10) titles (§6.6, ST1–ST15) and the English rows (G59–G73, Q36–Q43, N11–N14, A7, L8–L10), with E2E1, if time allows. Lexicons start with common cooking verbs and ingredients (U6). Speech-only `ASSEMBLING`. **`recover_jobs` + schedule + heartbeat + per-job isolation; 3 alarms + SNS topic.** Recovery smoke test; check the schedule is enabled. | Upload → `DONE` with a speech-only `recipe.json` that passes grounding. A crashed stage recovers with nobody watching. The heartbeat is fresh, and the alarms are `OK`. |
| **3 · Sat 19** | **MVP in the browser by about 14:00**, then the visual groundwork | Morning: Upload, Processing (plus the three-state recovery notice: none / delayed / unknown), Recipe (quotes, speech times, Hear it, **sentence badges with cited words, details row: time, heat, done-when**, classes, panels, gaps, legend with five categories, quantities with original phrase), Amplify deploy. **← MVP complete.** Afternoon: `EXTRACTING_FRAMES` and `ANALYZING_VISUALS` (**one bounded vision agent per step**, §8.1, SA11, SA13, GEM7 and GEM8; frame states, observations, per-frame counts, view breaks) behind `VISUALS_ENABLED`, with degradation. | The browser shows a grounded recipe built from speech, with source evidence. Visual stages run on one sample. |
| **4 · Sun 20** | **Visual evidence, done honestly; demo** | Morning: `intervals.py`, `quantities.py` (strict rules; **P1–P6 worked out and recorded; promotion stays off**; X1–X9 tests), timing block and thumbnails, ingredient badges with frame-specific count lines. Per-IP limits and lockouts. Retry button. **Re-run the Strands, cutoff and logging tests (SA1–SA13, SA15–SA17, GEM1–GEM15, PD10–PD15, PL3), MR1–MR6, G1–G73 and E2E1 on the final build; GEM-L1–GEM-L4 if model calls are approved and set up (synthetic material only).** **Feature freeze 13:00** (earlier if the deadline is earlier). Afternoon: smoke tests **including the alarm drill**, pre-process the demo job, record the submission video from synthetic material (§12.10), under three minutes, showing AWS, and upload it to YouTube; check it; README with diagrams; writeup listing the AI tools used; submit well before midnight IST. If visuals aren't solid by the freeze: **ship with `VISUALS_ENABLED=false`.** | The demo works 3 times in a row. Submitted. |

**Work added in 3.2.10 (every time here is an estimate).** In priority order. Live model calls wait for model access (3.2.11: approval and the Gemini setup); everything else uses a stub and synthetic data.

| Priority | Work | When | Estimate |
|---|---|---|---|
| 1 | (3.2.11) Verify the SDKs: the §17.3 Strands and `google-genai` items in the pinned releases' documentation and source; the Gemini setup status (paid tier, key in Parameter Store, logging off, the record for synthetic material) | Before 17 Dec (documentation only), then Day 1 morning | 0.5 h + 1.5–2 h |
| 2 | Measure the package size and one cold start with Strands, `google-genai` and the ffmpeg layer; decide O10 | Day 1 | 1 h |
| 3 | Bounded text agent: the `agents.py` base (configuration checks, limits, outcome mapping, the before-call hook for the cutoff, the time reserve and the call counter) and SA1–SA10, SA15–SA17 | Day 2 | 3.5–4.5 h, of which about 1–1.5 h replaces the direct model-call wrapper of the 3.2.5 plan |
| 4 | Bounded vision agent per step; SA11 and SA13 | Day 3 afternoon | 1.5–2 h |
| 5 | Deterministic validation: titles (ST1–ST15), the English rows (G59–G73, Q36–Q43, N11–N14, A7, L8–L10) and the end-to-end English test E2E1 | Day 2, with the parser and grounding work | 3–4 h |
| 6 | Security, retention and regression: PD10–PD15, PL3, SA12, and G1–G73 and E2E1 again; GEM-L1–GEM-L4 if model calls are set up | Day 4 morning | 1.5–2 h, plus 0.5 h for the live tests |
| 7 | The one-retry cap (B10): the counter and condition in `job_api`, the error code, the UI state, MR1–MR6 | Day 3, with the Retry button | 0.5–1 h |
| 8 | (3.2.11) Gemini-specific work: the gate (3.2.12: the kill switch and the precondition; the job-level check is item 9), the key read, the client settings, and GEM1–GEM15 with a stub HTTP transport | Day 2, with item 3 | 1.5–2 h |
| 9 | (3.2.12) The provenance check (§8.2): hashing, registry parsing, claim, record, `require_eligibility` in both entry points; the reservation counter, the hard run deadline and strict output validation (§8.1); PV1–PV21 and GEM16–GEM20 with stubs | Day 2 afternoon or Day 3 morning, only after the speech path reaches `DONE` | 2.5–3.5 h |
| 10 | (3.2.13) The AWS retention gate: the registry parser, the hash read, the refusal path, AG1–AG17. **Part of the MVP**, because no upload reaches Transcribe without it | Day 1, with the freeze | 1.5–2 h |
| 11 | (3.2.13) Source integrity: `source_last_modified`, the create-only copy, the check before Transcribe, the bucket-policy statement, SI1–SI3 and SI10–SI12 | Day 1, with the freeze | 0.5–1 h |
| 12 | (3.2.13) The `Last-Modified` and `jobName` checks in the Gemini gate; SI4–SI9, PV22, PV23 | With item 9, and deferred with it | 0.5 h |

**In total about 17.5–23 h (3.2.11: the Gemini-specific work adds about 1.5–2 h; 3.2.12: the provenance check and the review corrections add about 2.5–3.5 h; 3.2.13: the AWS gate and source integrity add about 2.5–3.5 h, for a new total of about 20–26.5 h), roughly 14–17.5 h more than the 3.2.9 plan** (3.2.10 review: the budget, timing, title and end-to-end tests add about 1 h; final correction: the retry cap and the cutoff tests add about 1–1.5 h; bisection was never scheduled in a day row, so deferring it saves no planned time). That's a large addition for one person in four days (§17.1). If it doesn't fit, the cut list applies, and the deterministic fallbacks keep every cut safe.

**(3.2.12) Model calls can be deferred as a whole.** The MVP is the speech recipe with the deterministic fallback, and it needs none of items 1–4, 8, 9 or 12. (3.2.13) It does need item 10. The rules:
1. Build and test the speech path first (Days 1–2, unchanged).
2. Model-call work starts only once a job reaches `DONE` speech-only.
3. **Model calls stay off on every deployment unless PV1–PV23, SI1–SI12 and GEM16–GEM20 pass**, whatever else is ready.
4. If items 3, 4, 8 and 9 don't fit, ship with `MODEL_CALLS_ENABLED=false`. Every job gets the cook's words, and the demo says so.

Defer in this order if time runs short: the live tests GEM-L1–GEM-L4; the vision agent (item 4, with `VISUALS_ENABLED=false`); request counting beyond a local stub server (IV18); then the text agent and items 8–9 together. Never ship the agents without item 9.

**Priority changes in 3.1:** the freeze lease, grounding checks, the quantity parser and recovery monitoring are all **must-haves**. They protect the central principle, or make it possible to notice that the reliability argument has broken down. The time for them comes from moving the parser and grounding tests ahead of other work on Day 2, and from **dropping observed-count promotion from the MVP entirely**. The lexicons start small (the demo clips plus the most common items) and grow only when a test needs them.

### Must-have, should-have, optional

| Must-have (MVP) | Should-have | Optional extras |
|---|---|---|
| Demo code, job token, global daily cap, request checks, safe logging | Visual analysis through the bounded vision agent (§8.1), with degradation | — |
| Presigned POST upload, **freeze with lease and checksum integrity check**, ffprobe duration check | Boundary intervals and timing block | — (3.2.10: bisection boundary refinement is deferred, not planned; §7.3) |
| Transcription with the setting chosen by experiment | Strict visual quantity rules, with **frame-specific counts and recorded P1–P6** (**if visual quantities ship at all, these rules ship with them**) | **Observed-count promotion** (`OBSERVED_QUANTITY_PROMOTION=true`) and the scene-change check |
| Utterances with speech times, five classes, nothing dropped | Per-IP limits and lockouts | User transcript corrections |
| Segmenting through the bounded text agent (§8.1), with sentence citations, checks and deterministic fallback; step titles of at least "Step n" | Retry button, always with its one-retry cap (B10, §4.5); (3.2.10) template step titles (§6.6) and the English vocabulary additions (§6.3–§6.5) | Cognito |
| **Grounding checks** with replacement; details row (time, heat, done-when) | **Grounding verifier** (one extra call) | Visual-only mode (no speech) |
| **Spoken-quantity parser** and its test table | Translations with the number check, "may be misheard" marks | Export, delete button, sparse GSI |
| Staged pipeline, leases, **`recover_jobs`, heartbeat, 3 alarms, schedule-enabled check, three-state `recovery` status with its UI notices** | Full transcript tab; custom vocabulary | Mini timeline; Scheduler dead-letter queue; dashboard |
| Speech-only recipe with source evidence and five-category labels; Hear it; panels; gaps | | |

### If time gets tight, cut in this order

1. (3.2.10) Template step titles (every step becomes "Step n") and any 3.2.10 English vocabulary not yet tested (those words keep falling back to the cook's words, and unknown quantity forms stay `ambiguous`).
2. The scene-change check (promotion is already off). (3.2.10) Bisection is no longer in the plan, so it isn't a cut item (§7.3).
3. The grounding verifier. The deterministic checks stay.
4. Translations.
5. **Visual quantity estimates.** Every non-spoken quantity becomes `not_estimable`; observations and frame-specific counts stay.
6. Boundary intervals. Keep observations with their frame times and `first_seen`/`last_seen`.
7. Visual analysis entirely (`VISUALS_ENABLED=false`).
8. Per-IP limits. Keep the demo code and the global daily cap.

(3.2.10) The Strands layer isn't a cut item: it's how the model is called. If it fails a Day-1 check, O10 (§18) decides the fallback. (3.2.12) Model calls as a whole can be left off (above); while they're on, the provenance check can't be cut. A failing model call never needs a cut, because the deterministic fallbacks already handle it.

**Never cut:** the speech recipe, exact quotes and speech times, evidence labels, the freeze (lease plus checksum integrity check), `recover_jobs` with its heartbeat and alarms, the three-state recovery status (never shown as `healthy` when `unknown`), **the grounding checks**, **the spoken-quantity parser**, the demo code with the daily cap, safe logging, and (3.2.10) the §8.1 safety settings whenever a model is called, (3.2.11) including the key handling, (3.2.12) the job-level provenance check (§8.2), and (3.2.13) the AWS retention gate before Transcribe (§5.6), whether or not a model is called. If the grounding lexicons aren't ready, the safe fallback is to **show the cook's words for every sentence** (`by: "cook"`), never unchecked AI wording.

---

## 16. Architectural decisions and rejected alternatives

| # | Decision | Chosen | Rejected alternatives and why |
|---|---|---|---|
| D1 | Stage orchestration | One stage per `build_recipe` invocation, with outputs in S3 and self hand-off | **Step Functions:** the most robust option, with built-in retries and timeouts, but a new service and new language to learn in four days, and earlier scoped out. **One invocation for the whole pipeline:** timeout risk. |
| D2 | Recovering stuck jobs | **Scheduled `recover_jobs`** plus leases that can't expire while running, and async retries off | **Lambda async retries alone:** the used-up-retry bug. **`job_api` watchdog:** only works while a user polls (removed). **SQS with visibility timeouts:** guaranteed redelivery, but re-plumbs every hand-off, needs visibility tuning and a dead-letter queue, and still needs something to mark jobs `FAILED` after the dead-letter queue. More moving parts for the same result. **DynamoDB Streams:** only fire when an item is written, so they can't notice time passing. TTL deletions arrive days late. **Heartbeat leases plus fencing:** faster crash recovery, but more code and subtle bugs (§4.3). |
| D3 | Where recovery runs | A separate fifth Lambda | **Inside `job_api`:** would give a public function permission to scan and invoke. **Inside `build_recipe`:** uses up its reserved concurrency and blurs responsibilities. |
| D4 | Source consistency | Accept once by ETag (DynamoDB conditional write), then freeze **under a lease** to an ETag-pinned copy whose **full-object checksum must equal the accepted upload's recorded checksum** before reuse (3.2; metadata is only a label), never overwritten | **Versioning:** Transcribe can't target a version **(verify)**. **Conditional presigned PUT:** unverified, and loses the size range (deferred). **Checking only that the destination exists:** can't tell a good copy from a stray one. **A separate lock table:** the job item's lease already does this. |
| D5 | Duration check | ffprobe before Transcribe | **After Transcribe:** pays for transcribing videos that are too long. Size doesn't limit duration. |
| D6 | Abuse control | DynamoDB counters, a global daily cap, a code lockout, per-job cost limits, a kill switch | **WAF + CloudFront:** cost and setup. **REST API keys:** not secret in a browser. **HTTP API throttling:** applies to everyone together (kept as a fallback). |
| D7 | Action timing | Boundary intervals from neighboring definite observations; `null` = unknown | **A single start/end with ± precision:** implied the boundary was at a frame. **A vision model guessing times:** made-up precision. |
| D8 | Quantities | Strict order, calibrated references only, **`observed_counts` kept separate from `quantity`**, promotion only under P1–P6 and **off in the MVP**, `not_estimable` by default (revised in 3.1) | **Generic utensils as references:** sizes vary too much. **Counts as recipe totals:** a frame shows what was there at that moment, not the recipe. **Revision 3's "bounded on both sides" rule:** it checked only the start bounds, and ignored camera cuts and gaps. |
| D9 | MVP scope | A speech-only recipe; visuals degrade and never fail a job | **Visuals in the MVP:** the riskiest part could block the whole product. |
| D10 | Agent framework (reversed in 3.2.10) | **Strands Agents as a bounded model-calling layer** inside `SEGMENTING` (one text agent) and `ANALYZING_VISUALS` (one vision agent per step), with no custom tools and every fact and side effect in code (Option C, §7.6, §8.1) | **One agent running the pipeline (Option A):** hands order, timing and side effects to a model, which breaks the stage, lease and recovery design. **Agents coordinated by an agent layer (Option B in full):** complexity for no benefit. **Direct Converse only (the 3.2.5 choice):** less to verify and a smaller package; (3.2.11) no longer applicable, because Bedrock is replaced; the Day-1 fallback is now O10. **`look_closer` in the MVP:** deferred (§7.6). |
| D11 | Video understanding | Keyframes chosen by code | **Sending raw video to a multimodal model:** less control over which moments are seen, and weaker evidence links. |
| D12 | Recipe storage | S3 (`recipe.json`) | **DynamoDB:** item size limits and cost. Job state is small; the recipe isn't. |
| D13 | Shorter `build_recipe` timeout (600 s) | Faster crash recovery; continuations cover long stages | **900 s:** about 15.5 minutes of waiting after a crash. **About 300 s:** more continuations and more risk to the segmenting call. |
| D14 | Watching recovery (3.1) | Heartbeat item, three CloudWatch alarms (one treating missing data as breaching), SNS email, a deploy check that the schedule is enabled, and a display-only **three-state** status in the UI (`healthy`/`delayed`/`unknown`; 3.2) |  **Smoke test only (revision 3):** misses an outage after deploy. **A second schedule watching the first:** the same failure modes, plus complexity. **A dashboard:** nobody watches it; deferred. **Scheduler dead-letter queue:** useful, deferred. |
| D15 | Instruction grounding (3.1; tightened in 3.2) | Sentence-level citations **plus matching every action and manner word against the cook's words**, a closed vocabulary, falling back on negation, conditions and options, the same checks on translations, **deterministic** checks by category, replacing failures with the cook's own words, and stated or not-stated details. The verifier is optional and can only make results stricter. | **Trusting the prompt alone:** models add plausible details. **A model-only verifier:** a judgment, not proof (kept as an optional extra layer that can only make results stricter). **Citation alone as proof (3.1):** didn't check the actions inside the sentence. **The model outputting structured actions that code renders as text:** checkable, but stilted, and a bigger change. Deferred. **No AI wording at all:** safest, but hard to read for first-time cooks. Kept as the fallback. |
| D16 | Spoken quantities (3.1) | A deterministic parser with six result types (exact, approximate, range, vague, ambiguous, none), and the original phrase always kept | **The model normalizing quantities:** it might invent precision ("thoda sa" → "1 tsp"). **Revision 3's number-token check:** too coarse: "do" (the verb) passed, and "sava" or "paune" weren't understood. |
| D17 | Step titles (3.2.10) | Built by code from the first sentence that passed grounding; the recipe title only from the cook's exact phrase (§6.6) | **Model-written titles:** unchecked text that can add actions ("Heat oil"). **A grounding check for titles:** possible, but more rules for a label; a title built from a checked sentence can't hold anything unchecked. |
| D18 | Model provider (3.2.11, B11) | **The Google Gemini API through Strands' Gemini provider**, with model calls only for jobs that pass the job-level provenance check (3.2.12, §8.2) | **Amazon Bedrock (3.2.5–3.2.10):** replaced at the user's direction; no model was callable in the project's account. **Vertex AI:** offers zero data retention, but means Google Cloud service-account credentials, a location choice and more set-up; not proposed for the hackathon (O20). **Direct `google-genai` calls without Strands:** less to verify, but outside the agreed layer; only with approval (O10). **Google's Interactions API:** Google's recommended interface, but the Strands provider uses `generateContent`, which Google calls legacy and still supports |
| D19 | Gemini key storage (3.2.11, O16) | One standard SecureString parameter in Parameter Store, entered by hand, readable by one role | **A Lambda environment variable:** the key would be plain in the function's configuration. **Secrets Manager:** about $0.40 a month for nothing needed here. **A template or deploy parameter:** the key would pass through deploy inputs |
| D20 | Synthetic eligibility (3.2.12, O23) | Job-level: an operator-written registry of SHA-256 values in a Parameter Store String; the frozen source hashed by `build_recipe`; a single-use claim; a write-once record with a final deny; independent checks in both agent entry points | **Deployment settings (3.2.11):** say nothing about a job. **A client flag, metadata or tags:** client-controlled. **A second demo code:** says who uploads, not what. **Automated detection:** not reliable. **A signed manifest:** key management for no gain here. **A DynamoDB registry:** writable by `build_recipe`. **A manual-approval state:** a new state and route |
| D21 | The AWS retention gate (3.2.13, O27) | In `start_transcription`, before the freeze and Transcribe; closed by default; every unregistered file treated as external; run again in every invocation | **A manual rule only (3.2.8–3.2.12):** nothing stopped a mistake before Transcribe. **Reusing the Gemini check:** it runs after Transcribe. **A check in `create_job`:** it can't see the file (O28). **Trusting a stored admission record:** a retry after the gate closed would pass |
| D22 | Showing that Transcribe read the checked source (3.2.13, O29) | A create-only copy and a bucket policy to prevent a swap; ETag, `Last-Modified` and SHA-256 after the transcript to detect one | **ETag alone:** misses a swap that's put back. **S3 versioning:** Transcribe can't pin a version, and old versions are kept (§5.4). **A bucket policy requiring `If-None-Match`:** makes `CopyObject` fail with `501`. **Hashing only before Transcribe:** says nothing about what Transcribe read |
| D23 | Revocation (3.2.13, O30) | Stops new agent runs; a running one may finish | **A check before every HTTP request:** can't be promised while IV4 and IV8 are unresolved, and within a run it would save only a repeat of the same content |

---

## 17. Unresolved risks, assumptions, and things to verify

### 17.1 Risks that could threaten the four-day build

| Risk | Likelihood (estimate) | Impact | Mitigation |
|---|---|---|---|
| Hinglish transcription not good enough | Medium–high | High (the core input) | Experiment, choose the setting, mark low confidence, choose demo clips carefully, disclose honestly, optional user corrections |
| Event account blocks public Function URLs, or creating IAM roles | Medium | High | Check before the event. Fallback: API Gateway HTTP API. Ask the organizers about IAM. |
| Low Lambda concurrency quota blocks reserved concurrency | Medium on new accounts | Medium | Remove reserved concurrency; rely on caps |
| (3.2.11) Gemini rate limits too low for vision calls (limits are per project and shown only in AI Studio) | Medium | Medium | Concurrency 3, degradation; no SDK retries for model requests, so a throttled step is `unavailable` (§8.1); the speech MVP doesn't need vision |
| ffprobe over HTTPS fails on some MP4/MOV files | Low–medium | Medium | Download to `/tmp` in `start_transcription` instead |
| Lambda package too big (ffmpeg + ffprobe, plus Strands and its dependencies, 3.2.10) | Medium | Medium | Measure on Day 1. A container image (ECR), or O10's no-model option. |
| Scheduler not running (misconfiguration, or disabled later) | Low | High (jobs stall until fixed) | Deploy check that it's enabled; heartbeat; `RecoveryNotRunning` alarm (missing data counts as breaching); UI notice; alarm drill. **Detection is about 5–10 min; the fix is manual.** |
| Alarm emails not delivered (subscription not confirmed, spam folder) | Medium | Medium | A deploy step to confirm the subscription; the alarm drill shows whether delivery works |
| The vision model mislabels present/absent | Medium | Medium | Confidence shown; intervals use only definite labels; low confidence dropped; frames available to check |
| Grounding lexicons are wrong, or the checks miss a change in meaning | Medium | Medium (a changed meaning could get through) | Since 3.2: every action and manner word must match one the cook said, and the **closed vocabulary means unknown words fail**. So *missing* lexicon entries cause fallbacks, not wrong output. **What remains:** a *wrong* lexicon entry (an English form that doesn't really match the Hindi verb; since 3.2.1 ambiguous verbs have **no** English form and uncertain ones are treated as `retain`, which narrows this to the entries marked reliable in §6.3.1), which object an action applies to, and transcription errors that read as valid words. Mitigations: curated entries with tests, at most 2 actions per sentence, matching ingredient order, confidence threshold G-N, optional verifier (stricter only), and the cook's words always one tap away. **Lexical checks can't prove meaning is preserved. They make additions fail safe.** |
| Strict grounding sends many sentences back to the cook's words | Medium–high (3.2 is stricter) | Low (still correct, less readable) | Accepted. Tune the lexicons and vocabulary on the demo clips. Never relax a check just to reduce fallbacks. |
| Parser misreads a Hinglish form not in the table | Medium | Medium | Unknown forms come out as `ambiguous`, with the phrase kept and flagged. They're never turned into numbers. Add a test for each new form. |
| Clock skew between Lambda hosts breaking the freeze lease's 60 s margin | Very low | Low (the copy is the same either way) | The copy is deterministic and checked; the advance is conditional on the lease owner |
| No creator gives permission in time | Medium–high | High (no real-world test input) | Ask early; look for sources that offer a licensed download; fall back to synthetic material and say so |
| External tutorials don't resemble home recordings | High | Medium (claims would overreach) | State that spontaneous home cooking wasn't tested (§12.10) |
| Repository history judged not to match the event | Unknown | High | Ask the organizers before 17 Dec (O7) |
| (3.2.11) No model can be called yet: the Gemini setup waits for approval (§8.1) | High today | High for AI wording and visuals; the speech MVP still works through the deterministic fallback | Keep model IDs configurable; build and test with stubs; set up only after approval |
| (3.2.10) The pinned Strands release differs from the documentation read (signatures, limits, hooks, image format, stop reasons, logging) | Medium | Medium | Pin one release; check each §17.3 item on Day 1; O10 |
| (3.2.10) A Strands default slips through (console printing, retries, telemetry, a reused agent) | Low–medium | High (content in logs, or stacked retries) | Explicit configuration (§8.1); SA2, SA4, SA8, PL3 |
| (3.2.10) The Strands work doesn't fit the four days | Medium–high | Medium | Estimates in §15; cut item 1; O10. The speech MVP doesn't depend on any of it |
| (3.2.10 review) A model request runs past its expected time, or across the cutoff | Low–medium | Low: one lost run (the lease expires, `recover_jobs` re-invokes, and the budget counts the re-run); at the cutoff, the response is discarded and the request itself is accepted as unrecallable | Measure request times once a model can be called; change the reserve only on evidence; SA16, PD11, PD14 |
| (3.2.10 final) One manual retry per job: a second failure, even one unrelated to the model, needs a new job | Low | Low: a new upload and transcription, within the daily cap | B10; the UI says so (§11) |
| (3.2.10 final) With SDK retries off, throttling and transient errors aren't retried within a call | Medium (quotas unknown) | Medium: more segmenting fallbacks to the cook's words, more `unavailable` vision steps | Segmenting retries on its next stage attempt after the back-off (§4.2); lower vision concurrency from 3 if throttling is seen (estimate); measure quotas once a model can be called |
| (3.2.10 review) Boundary intervals are only as narrow as the sampled frames allow, because bisection is deferred | High (by design) | Low: the timing block shows each interval as estimated, and nothing is claimed more precisely | §7.3; B9 |
| (3.2.11) External-video jobs get no AI wording or visual evidence, because Google's retention fails U2 | Certain (by design) | Medium: real-world tests show only the speech path; AI wording and visuals are shown only on synthetic material | Say so plainly; never present synthetic results as real-world ones; Vertex AI later (O20) |
| (3.2.11) Gemini's Hindi and Hinglish quality is unknown (no language list found) | Medium | Medium: more fallbacks to the cook's words | GEM-L1 with synthetic Hinglish; the grounding checks decide every sentence anyway |
| (3.2.11) The API key leaks | Low–medium | Medium: misuse of the Google account up to the prepaid balance | Parameter Store, no logging of keys or error bodies, a restricted key, a small prepaid balance, rotation (§12.5, §12.12) |
| (3.2.11) The SDKs change under the pin: `google-genai` 3.x changed defaults, Google calls `generateContent` legacy, and Strands' extra allows only `google-genai` below 3.0.0 | Medium | Medium | Pin exact releases with hashes; check §17.3 on Day 1; O10, O22 |
| (3.2.11) Output isn't repeatable: `temperature` is ignored on newer models, and thinking can't be switched off on Flash-Lite | High | Low: the checks don't depend on repeatability, but demo runs may differ | Pre-process the demo job and keep its saved output |
| (3.2.11) The PRD's technology table lists Amazon Bedrock | Certain | Low to medium: a reader may expect Bedrock | O21; describe Google's part plainly (§19) |
| (3.2.12) The provenance check isn't built or tested in time | Medium–high | Low for the MVP: model calls stay off and every job gets the cook's words | The rules in §15; the MVP first |
| (3.2.12, extended 3.2.13) The operator registers a file that isn't synthetic | Low | High: that file's audio reaches Transcribe even with the AWS gate closed, and its content reaches Google. **The system can't detect it** | The registration procedure (§8.2); short expiry; purge row 7 (A17). This can't be solved in software here |
| (3.2.13) The AWS retention settings can't be verified on the event's account | Medium–high | Medium: no external video can be tested at all, so there's no real-world evidence | The gate stays closed; synthetic material only; say so plainly in the demo |
| (3.2.13) An external video is uploaded while the gate is closed | Low | Medium: S3 holds it, and Lambda reads it, before it's refused and deleted | A rule for the operator; the demo code isn't shared; refusal and deletion (§5.6); O28 |
| (3.2.13) The hash read doesn't fit `start_transcription`'s 180 s | Low–medium | High: uploads fail, speech path included | Measure on Day 1 with a 500 MB file; use short synthetic files for the demo |
| (3.2.12) Hashing a large source takes too long | Low–medium | Low: once per eligible job, inside the 600 s stage | Measure on Day 2; it runs only when the deployment conditions hold |
| (3.2.12) Requests below the hook exceed the logical calls (SDK, another structured-output path) | Low–medium | Medium: cost and quota above the ceilings | GEM16–GEM18; the ceilings stay provisional until measured |
| (3.2.12) The hard deadline doesn't end a run promptly (a blocked event loop) | Low–medium | Low: the Lambda timeout and the lease remain | IV11, GEM18 |
| (3.2.12) The plan grows again (about 17.5–23 h added in total since 3.2.9) | High | Medium | Model calls are deferrable as a whole (§15) |
| Running out of time | High (solo, 4 days) | High | MVP by Saturday midday; visuals behind a flag; cut list |

### 17.2 Assumptions

- A1. The demo is for a single presenter using authorized external videos and synthetic material, not anyone's private recordings (§12.10).
- A2. Videos are at most 20 minutes, at most 500 MB, MP4 or MOV, with audio.
- A3. Lambda stops invocations at their configured timeout, and host clocks are within the 60 s lease margin.
- A4. S3 events can be duplicated or delayed, and very rarely lost. The design handles all three: idempotency, plus `recover_jobs` checks.
- A5. Fewer than about 30 jobs a day, so a full table Scan every minute is fine.
- A6. Present/absent labels and confidence are the model's judgment, not calibrated probabilities.
- A7. "Exact" speech times means copied unchanged from Transcribe, not that the speech recognizer's timing is perfectly accurate.
- A8 (3.1). A single-part S3 upload's ETag is stable for identical bytes under SSE-S3, and `CopyObject` writes the destination atomically, so a partial copy is never visible **(verify both)**. Correctness doesn't depend on the destination's ETag equalling the source's. **Since 3.2, the check compares full-object checksums (A13).**
- A9 (3.1). The developer reads the alarm email during the event and can redeploy. Outside the event window, nobody responds.
- A10 (3.1, extended in 3.2). The grounding lexicons (including the action, manner and cue lists and the allowed vocabulary) and the parser forms cover the test clips. Wider coverage is a best effort, and unknown words or forms fail safe (cook's words, a hidden translation, or `ambiguous`). Lexicon entries are assumed correct only to the extent their tests cover them.
- A11 (3.1). The scene-change score from FFmpeg can detect hard camera cuts on phone video with a threshold that can be tuned. This is only needed if promotion is ever turned on **(verify on sample clips)**.
- A12 (3.1). For a hackathon, roughly 5–10 minutes to detect a stopped recovery is acceptable.
- A13 (3.2). S3 computes a **full-object CRC64NVME checksum** for new uploads, including presigned-POST ones, returns it from `HeadObject` with checksum mode enabled, and stores a full-object checksum of the requested algorithm on a single-request `CopyObject` **(verify all three)**. If the first part fails, the streamed SHA-256 fallback applies. If the last part fails, the integrity check can't be evaluated, and **every freeze fails as `SOURCE_MISMATCH`**. That's safe but blocks progress, so check this on Day 1.
- A14 (3.2). Within this design's threat model, nobody can write a deliberately colliding object into `sources/`. CRC64NVME isn't collision-resistant against an attacker who can (§5.2).
- A15 (3.2.10). Strands, configured as §8.1 says, makes no model call it isn't asked to, keeps no history between runs, prints nothing and retries nothing beyond the configured SDK retries **(verify each, §17.3)**.
- A16 (3.2.11). `build_recipe` reaches Google's Gemini endpoint over the internet with no VPC or NAT (AWS: a function without a VPC configuration has internet access by default, read 2026-12-14) **(verify the endpoint and TLS from Lambda on Day 1)**.
- A17 (3.2.12). The operator registers only files that meet the synthetic definition (§8.2), and the operator's AWS console identity isn't compromised. The design can't check either. (3.2.13) Both gates depend on this.
- A18 (3.2.12). Of several concurrent DynamoDB conditional puts of one item, at most one succeeds **(verify; PV15)**.
- A19 (3.2.12). Nothing in Strands, `google-genai` or httpx blocks the event loop for long during a model call, so `asyncio.timeout` ends a run near its deadline **(verify, IV11)**.
- A20 (3.2.13). S3 gives an object a new `Last-Modified` on every write, and no caller can set it; reads are strongly consistent (documentation read 2026-12-16; **untested, SI3, SI5**).
- A21 (3.2.13). A Transcribe job reads only its `MediaFileUri`, only between its start and its completion, and writes its own job name into the transcript's `jobName` **(verify; the pages read don't say when it reads, and show `jobName` only in an example)**.
- A22 (3.2.13). Neither the `start_transcription` role nor the `build_recipe` role is compromised. The source-integrity argument fails without this (§5.7).

### 17.3 AWS details to verify against current official documentation

| Area | Item |
|---|---|
| Lambda | Default async retry count and delays; that `MaximumRetryAttempts = 0` still lets Lambda retry throttled async invocations; timeout enforcement; requirements on unreserved concurrency; the account concurrency quota; that Function URLs with `AuthType NONE` are allowed (no service control policy blocking them); `sourceIp` taken from the connection; Function URL payload limits; the 250 MB unzipped limit with layers; (3.2.12) which Python runtimes are offered (3.11 or later is needed for `asyncio.timeout`) |
| S3 | That the S3 event includes `eTag` (and its quote format); `CopySourceIfMatch` behavior and its error code; single-request `CopyObject` size limit; **that `CopyObject` is atomic (the destination never appears partly written)**; **that `MetadataDirective=REPLACE` with user metadata works as described, and that HeadObject returns it**; **(3.2) full-object CRC64NVME default checksums on presigned-POST uploads; `HeadObject` with `ChecksumMode=ENABLED` and the `ChecksumType` field; `CopyObject` with `ChecksumAlgorithm` storing a full-object checksum; Lambda streaming-hash throughput for 500 MB**; **whether S3 conditional writes (`If-None-Match`) apply to `CopyObject`** (optional hardening); single-part ETag = MD5 under SSE-S3; whether presigned POST expiry is checked at the start of the request; behavior of conditional writes in presigned URLs (for the optional PUT hardening); **(3.2.3) that `HeadObject` and `GetObject` return `404` for a missing key with the deployed roles; whether `CopyObject`'s default annotation copy needs `s3:GetObjectAnnotation` / `s3:PutObjectAnnotation` for our objects (if so, send the annotation directive `EXCLUDE`)**; (3.2.12) `GetObject` with `IfMatch` returns `412 Precondition Failed` on a mismatch (API reference read 2026-12-15: verified as documentation, untested); whether the presigned POST policy rejects extra form fields such as metadata or tags (PV2); (3.2.13) `CopyObject` with `If-None-Match: *` and `CopySourceIfMatch` in one request (SI11; documented, but another S3 page says such copies fail with `501` where a bucket policy enforces the header); the `sources/*` bucket-policy statement (SI10, SI12); whether a POST policy can bind an upload's SHA-256 (O28; the two S3 pages returned no text on 2026-12-16) |
| Transcribe | `hi-IN` and `en-IN` batch support in your region; multi-language identification with `[hi-IN, en-IN]` and its word-level timestamps; custom vocabulary for `hi-IN`; punctuation in `hi-IN` output; that `MediaFileUri` can't pin an object version (3.2.13: confirmed in the API reference, 2026-12-16); (3.2.13) when a job reads its input, that the transcript's `jobName` is always present, and which identity reads the input; the write-access test file; that output is written with the caller's permissions; `ConflictException` for duplicate job names |
| Gemini API and `google-genai` (not AWS; 3.2.11; replaces the Bedrock row) | The chosen models' current IDs, stability and prices; this project's request and token limits in AI Studio; image limits against 8 frames of 768 px per request, and the token count per frame; structured output with `SegmentationResult` and `StepVisuals` through the forced tool, including the keywords Gemini strips; the thinking field's name and lowest level; whether `max_output_tokens` includes thinking; that `HttpRetryOptions(attempts=1)` stops every retry, including the asynchronous path's connection retry, in the pinned 2.x release; what `HttpOptions.timeout` bounds for a streamed request; how a client-side timeout or a discarded response is billed; Hindi and Hinglish quality; the endpoint's host name; which loggers `google-genai` and its HTTP library use and what they emit; that an explicit `api_key` wins over environment variables; (3.2.12) the integration claims register IV1–IV18 (§8.1), including `invoke_async` and `cancel_signal`, whether cancelling closes the stream, the stop reason for `MAX_TOKENS`, the structured-output request path, and attaching a request-counting stub |
| EventBridge Scheduler | `rate(1 minute)` minimum; delivery guarantees and retry behavior; which SAM event type to use; **the `get-schedule` command and its `State` field**; whether the Scheduler publishes its own CloudWatch metrics (post-MVP alarms) |
| CloudWatch, SNS (3.1) | **Embedded Metric Format** log lines producing custom metrics from Lambda; how alarms treat missing data (`breaching`); the minimum alarm period for custom metrics; current alarm and custom-metric pricing; the **SNS topic access policy** that lets CloudWatch alarms publish; that email subscriptions need confirmation |
| DynamoDB | How long TTL deletion takes; (3.2.10 final) that a conditional `UpdateItem` on one item is applied as one operation, so concurrent retry requests can't both pass its condition (MR3); (3.2.12) the same for the conditional put of a `prov#…` claim (PV15, A18) |
| Parameter Store (3.2.11) | That `GetParameter` with decryption on an `aws/ssm` SecureString needs no `kms:Decrypt` in the role's policy; any KMS charge for `aws/ssm`; whether CloudTrail records `GetParameter`; (3.2.12) read 2026-12-15 and verified as documentation: a standard parameter holds at most 4 KB, and up to 100 versions are kept; still open: whether reading the registry before every agent run (about 26 reads per job) stays within the standard throughput; (3.2.13) whether a read straight after an edit returns the new value (not stated in the API reference, 2026-12-16) |
| WAF, API Gateway | That WAF can't attach directly to Function URLs; WAF pricing; HTTP API throttling scope (only relevant if those options are reconsidered) |
| Billing | How delayed Budget alerts are |
| FFmpeg (not AWS) | ffprobe reading MP4/MOV over HTTPS with range requests; input-seek frame accuracy on variable-frame-rate phone video; scene-change detection reliability for P3d (only if promotion is enabled) |
| Strands (3.2.10) | The pinned release's exact signatures and import paths; the per-call `limits` argument, how structured-output retries count as turns, and the success stop reason with structured output; that `retry_strategy=None` disables Strands retries; that `callback_handler=None` prints nothing, and what the `strands` logger emits at each level; whether exception messages can carry prompt or response text; that cancelling in `BeforeModelCallEvent` ends the run without a model call; (3.2.11) the Gemini provider's behavior in the pinned release (streaming only, the `params` it passes, its error mapping, the image MIME lookup); whether `agent.cancel()` stops a streamed call between chunks (not relied on); the image block's format in a prompt; that separate agents in separate threads are safe; that no telemetry is set up unless asked for; package size and cold start with the ffmpeg layer, against the 250 MB unzipped limit |
| Event rules | Read on 2026-12-12 (§15). Still open: the items listed there as not stated; re-read before 17 Dec |
| Deletion and retention (3.2.6, extended 3.2.7) | That the AI opt-out policy can be applied to this account; (3.2.11) for Google: the AI Studio logging setting and no shared datasets for the project, the paid tier, and whether the 55-day abuse retention covers both tiers; how long Transcribe keeps job records; which log groups survive stack deletion; how the Lambda runtime logs unhandled errors; point-in-time recovery and backups off; no CloudTrail trail copying events; who else can see an event-provided account; (3.2.8) S3 versioning and replication off; whether unhandled Lambda errors log sensitive tracebacks; when S3 checks presigned URL expiry |

### 17.4 Verification status (3.2.5)

**Status: OUTSTANDING / NOT VERIFIED.** No AWS test in this design has been executed. Documentation research and the proposed procedures aren't test results. A row leaves this status only when the test has been run and its result recorded. The requirements stay where they are; this table only collects the ones that matter for the upload, freeze and IAM path, and for demo-data deletion.

| To verify by running it | Where the requirement is | Status |
|---|---|---|
| A browser presigned-POST upload gets a full-object CRC64NVME checksum | §5.2 A.2, §17.2 A13 | Outstanding (A13) |
| `HeadObject` with checksum mode returns the checksum, `ChecksumType` and `ContentLength`, with the deployed role | §5.2, §17.3 | Outstanding |
| A missing key gives `404` to `HeadObject` and `GetObject` with the deployed roles; a `403` is never treated as missing | §12.5, §17.3; F18 | Outstanding |
| `CopyObject` stores a full-object checksum of the requested algorithm, for CRC64NVME and the SHA-256 fallback | §5.2 C, §17.2 A13 | Outstanding (A13) |
| The copy is atomic; a failed `CopySourceIfMatch` behaves as expected | §17.2 A8, §17.3 | Outstanding |
| `MetadataDirective=REPLACE` metadata is returned; whether the annotation copy needs extra permissions | §17.3 | Outstanding |
| Freeze acceptance tests and F1–F18 | §5.5 | Specified; not written or run |
| Deployed-role permission smoke test, and the other smoke tests | §14.4 | Outstanding |
| Every external video's data, inside and outside the bucket and table, is deleted by that video's deadline | §12.5, §12.9, §12.10 | Outstanding; procedure proposed (§12.10), not rehearsed |
| The purge runbook rehearsed on synthetic data, with its evidence recorded | §12.10 | Outstanding |
| Transcribe opt-out; (3.2.11) the Google record for synthetic material (paid tier, logging off, no datasets) | §12.10 | Outstanding / NOT VERIFIED. Google fails U2 for external-video content on its own documentation (§12.10) |
| `PURGE_DEADLINE` behavior, PD1–PD9 | §12.11 | Specified; not written or run |
| Unhandled errors leak nothing to logs; metric dimensions, PL1–PL2 | §12.11 | Specified; not written or run |
| (3.2.11) The Gemini setup and the model choice | §8.1, §18 item 5 | **Blocking** for live calls; waits for approval |
| (3.2.10, 3.2.11) The Strands and `google-genai` verification items | §8.1, §17.3 | Outstanding |
| (3.2.10, 3.2.11) SA1–SA13, SA15–SA17, GEM1–GEM15, ST1–ST15, E2E1, G59–G73, Q36–Q43, N11–N14, A7, L8–L10, PD10–PD15, PL3, MR1–MR6 | §6.3–§6.6, §8.1, §12.11 | Specified; not written or run |
| (3.2.11) Live tests GEM-L1–GEM-L4 (replacing SA14) | §8.1, §14.4 | Blocked by the Gemini setup |
| (3.2.12) Provenance tests PV1–PV21; GEM16–GEM20 | §8.1, §8.2 | Specified; not written or run. **Model calls stay off until they pass** |
| (3.2.13) AWS retention gate tests AG1–AG17 | §5.6 | Specified; not written or run. **No external video is uploaded until they pass and the §12.10 checks are recorded** |
| (3.2.13) Source-integrity tests SI1–SI12; PV22, PV23 | §5.7, §8.2 | Specified; not written or run. **Model calls stay off until they pass** |
| (3.2.13) The registration procedure | §8.2 | Written; never performed |
| (3.2.12) Integration claims IV1–IV18 | §8.1 | Outstanding: none tested; statuses in the register |
| (3.2.12) The purge rehearsal in its practical form | §12.10 | Outstanding; needs a deployed stack |

Other items in §17.3 are unchanged and still open. Suggested procedures are in `A13-S3-CHECKSUM-VERIFICATION.md` §9 and `A13-IAM-SECURITY-FOLLOWUP.md` §5.

---

## 18. Decisions awaiting approval

1. **Recovery:** add `recover_jobs` (a fifth Lambda) and one EventBridge Scheduler schedule (every minute), and turn off async retries for `build_recipe`. *(Recommended.)*
2. **`build_recipe` timeout of 600 s / lease of 660 s:** accept up to about 12 minutes of recovery after a hard crash. *(Recommended.)*
3. **Security limits:** demo code (hashed) plus job token, a global cap of **30 jobs per day**, 5 jobs per IP per hour, lockout after 5 wrong codes. Change any of these numbers if you like.
4. **Hinglish setting**, chosen from the experiment results, and whether to build **user transcript corrections** if quality is weak.
5. **Models:** which text model and vision model, depending on what's enabled in the event account. **(3.2.11) Now Gemini models (O19), still open and blocking for live calls** (§8.1). No model is committed until the Gemini setup, rate limits, cost, image support and the live tests are done. Retention is settled by documentation: synthetic material only.
6. **Visual quantity scope:** allow estimates only from marked measuring tools *(recommended)*, or skip visual estimates entirely, so every non-spoken quantity is `not_estimable`. That's simpler and safer, and cut item 4 already allows it.
7. **Visual stages degrade instead of failing the job.** *(Recommended.)*
8. **Instruction language:** English instructions plus the original quotes *(recommended)*.
9. **Retention:** settled in part (below). The seven-day deletion itself is mandatory (§12.5).

**Current decisions (2026-12-12).** U1–U9 refer to this revision's decision register.

| ID | Decision | Status |
|---|---|---|
| U1 | The seven days start when the video file is obtained; an earlier permission or licence deadline wins | **Approved** |
| U2 | The D6 retention checks apply to external-video content; unverified means it isn't sent | **Approved** (checks not done) |
| U3 | Minimal permission record, kept 30 days after winners are published, with a 31 March 2027 long-stop, then deleted | **Approved** |
| U4 | Workers stop at `PURGE_DEADLINE`; the parameter is mandatory and fails closed; PD8, PD9 | **Approved** (not written or tested) |
| U5 | No source-derived results or records kept after the deadline; only synthetic ones | **Approved** |
| U6 | Common, non-identifying cooking words may enter the lexicon; no source speech | **Approved** |
| U7 | Destroying consent forms | **Not applicable**: no forms exist |
| U8 | Participant data in a live demonstration | **Not applicable**: no participants. Public video: **synthetic material only** (narrowed on 2026-12-12) |
| U9 | The §12.10 procedures, with participant ones removed: no non-family definition, consent text, recording log, batch date or 24-hour participant upload; an acquisition record; permission records; purge at six days per video, rehearsed on synthetic data | **Approved** as adjusted |
| U10 | Read and check the official rules | **Read** (§15). Unstated items stay **unresolved** |

**Earlier decisions.** Kept: **P4** (5-day and 3-day backstops; manual purge mandatory), **D1** and **D2** (now applied to permission records), **D3** as amended by the synthetic-only decision, **D4** (now covering source speech), **D5** (the list in §12.10), **D6**, **C1**, **C2**. Superseded: **P1** (non-family participants) and **P3** (consent evidence). **P2** (no participant footage in the public video) holds trivially.

**Open** (O-labels are new in 3.2.9):

| ID | Question |
|---|---|
| O1 | **Answered 2026-12-12:** the builder confirms being a university student in India, verified on AWS Builder Center. The other entry conditions (18 or older, WeMakeDevs account, check-in at the opening) weren't asked about |
| O2 | **Decided 2026-12-12:** synthetic material only in the public video and other published items |
| O3 | One cutoff for all videos (as written), or a deadline per job, which needs a new field and approval? |
| O4 | Keep the `none` value for synthetic-only deployments? (It was part of the U4 text as proposed.) (3.2.12) If kept, it's a deployment precondition for model calls, never evidence about a job (§8.2) |
| O5 | May the name of the chosen Transcribe setting, decided from external clips, stay as configuration? |
| O6 | Is the creator's permission message kept with the permission record? |
| O7 | May pre-event design documents be in the public repository without breaking the earlier-work and history rules? |
| O8 | Judging and winner dates aren't stated, and neither is whether a deployed app must stay up |
| O9 | How synthetic speech and footage are produced |

10. **Strands: decided on 2026-12-13** (Option C; B1–B8 below). The event doesn't require it (§15); the user chose it.

**Decisions of 2026-12-13 (the Strands direction, B1–B8, and the review corrections, B9–B10), and of 2026-12-14 (B11, the provider).** The user's direction is approved. The detailed rules written for it in 3.2.10 are proposed until this revision is reviewed.

| ID | Decision | Status |
|---|---|---|
| B1 | Option C: Strands as the model-calling layer inside `SEGMENTING` and `ANALYZING_VISUALS` only | **Approved** (direction) |
| B2 | Text agent: one per stage run, no custom tools, structured output with the existing schema, explicit turn and attempt limits; validation, grounding, retries and fallback stay in code | **Approved** (direction); the §8.1 rules are proposed |
| B3 | Vision agent: one per step, only that step's context and frames, structured output with the existing schema, no custom tools | **Approved** (direction); the §8.1 rules are proposed |
| B4 | `look_closer` deferred: not in the MVP, the plan, the permissions or the tests | **Approved** |
| B5 | Deterministic responsibilities stay in code; agents get no AWS tools, credentials, tokens or write capability | **Approved** |
| B6 | Configuration and safety requirements: explicit model and Region, no console printing or telemetry, fresh agents, bounded calls and retries, every stop reason handled, a time reserve, cutoff checks, fixed log codes | **Approved** (requirements); the §8.1 values and mechanisms are proposed, many **(verify)** |
| B7 | Step titles aren't trusted without grounding; deterministic titles preferred (R6) | **Approved** (direction); the §6.6 rules are proposed |
| B8 | English vocabulary only where the meaning is clear; unknown stays unknown; the fallback stays; no weaker grounding (R7) | **Approved** (direction); the §6.3–§6.5 additions are proposed |
| B9 | Visual bisection deferred: no midpoint frames, no refinement questions, and no model-call budget, tests or schedule for it in the MVP; a possible post-MVP enhancement only (§7.3) | **Approved** (the user's review corrections, 2026-12-13) |
| B10 | One manual retry per job in the MVP, enforced atomically on the job item, not by IP limits; a fixed error code when it's used; counted in the model-call budget (final correction) | **Approved** (direction, 2026-12-13); the attribute name `manual_retries` and the code `RETRY_LIMIT_REACHED` are proposed |
| B11 | Replace Amazon Bedrock with the Google Gemini API as the model provider; keep Strands as the model-calling layer and AWS as the infrastructure; keep the two bounded agents and every deterministic responsibility; no direct Google SDK call outside Strands without approval | **Approved** (direction, 2026-12-14); the 3.2.11 rules are proposed |

**Open, added in 3.2.10:**

| ID | Question |
|---|---|
| O10 | (Revised in 3.2.11) If Strands' Gemini provider fails a Day-1 check (package size, logging, hook, limit or retry behavior): (a) run with model calls off, so every job gets the speech-only recipe *(recommended for the hackathon)*; or (b) a direct `google-genai` call behind the same `agents.py` functions, keeping every other §8.1 rule, which needs explicit approval and a design revision. Direct Converse no longer applies |
| O11 | Hindi preparation words (*kata hua*): detect them and force a fallback when an AI sentence names the ingredient, or accept that an AI sentence may leave them out (G71)? |
| O12 | **Closed in 3.2.11 (no longer applicable):** it asked about Bedrock inference profiles. The Gemini API has no Region setting; where Google processes data is covered in §12.10 and §12.12 |
| O13 | The changes the project rules reserve for the user: (3.2.11) removing Bedrock and adding Google as an external model provider, Parameter Store (O16), the IAM change, `MODEL_CALLS_ENABLED` and `GEMINI_API_KEY_PARAM` with their template parameters, and the code `model_calls_disabled`; (3.2.12) the registry parameter and its read permission, `SYNTHETIC_REGISTRY_PARAM` and its template parameter, the `provenance` and `model_calls_reserved` attributes, the `prov#…` item type, the `source_etag` field in `frames.json`, the hard run deadline with a Python 3.11 or later runtime, and the eligibility reason codes; (3.2.13) registry read access for `start_transcription`, `AWS_RETENTION_GATE` and its template parameter, the `admission` and `source_last_modified` attributes, the code `SOURCE_NOT_ALLOWED`, `If-None-Match` on the freeze copy, and the `sources/*` bucket-policy statement; (3.2.10) the `BEDROCK_REGION` variable (removed in 3.2.11), the `title_utterance` field, SDK retries for model calls off (was `max_attempts: 5`, up to 6 requests per call; final correction), the continuation reserve 120 s → 390 s, the 390 s cutoff margin before model calls (3.2.10 review), and the stricter vague-amount rule in G-H |
| O14 | `CLAUDE.md` §4 still says "Strands only if the event requires it", the `project-guardrails` skill lists Strands as an open §18 decision, and the `recipe-evidence-pipeline` skill describes segmenting as "one Bedrock call". Update them once this revision is approved. (3.2.11) `CLAUDE.md`, both `.claude` agents and the `aws-serverless`, `recipe-evidence-pipeline`, `security-hardening` and `testing-and-debugging` skills name Bedrock; update them too, once 3.2.11 is approved. Nothing in them was changed by this revision. (3.2.12) None of them mentions the job-level eligibility check either; they're unchanged here too |
| O15 | Manual retries: **decided 2026-12-13 as B10** (one per job). Kept here so the number isn't reused |

**Open, added in 3.2.11:**

| ID | Question |
|---|---|
| O16 | Add AWS Systems Manager Parameter Store (one standard SecureString parameter, entered by hand) for the Gemini key, with `ssm:GetParameter` on its ARN for `build_recipe` only? *(Recommended; D19.)* |
| O17 | Gemini tier: the paid tier with Prepay billing and a small balance, no auto-reload, for every call, synthetic material included *(recommended)*; or the free tier for synthetic-only development, accepting product-improvement use and human review? Neither tier is acceptable for external-video content |
| O18 | (Revised in 3.2.12) Keep `MODEL_CALLS_ENABLED=true` as a kill switch **and** `PURGE_DEADLINE` = `none` as a deployment precondition, both required, **neither treated as evidence about a job**, in addition to the job-level check (O23)? *(Recommended.)* If O4 drops `none`, the precondition goes and O23 stays |
| O19 | Model IDs: `gemini-3.5-flash-lite` (stable; $0.30 input and $2.50 output per 1M tokens) for both agents *(suggested)*, or `gemini-3.6-flash` (stable, "previous-generation" Flash; a higher price that doubles on 1 January 2027)? Decide after GEM-L1 and GEM-L2 |
| O20 | After the hackathon: Vertex AI, which offers zero data retention, for external-video content? It would need its own design revision; not proposed now |
| O21 | The PRD's technology table lists Amazon Bedrock. Accept the departure (the PRD isn't edited), and describe Google's part plainly in the README and writeup? |
| O22 | Pin a `google-genai` 2.x release (Strands' extra allows only releases below 3.0.0; the latest 2.x is 2.34.0)? *(Recommended.)* |

**Open, added in 3.2.12:**

| ID | Question |
|---|---|
| O23 | Job-level eligibility (§8.2): an operator-written synthetic registry in a Parameter Store String parameter, the SHA-256 of the frozen source, a single-use claim item (`prov#…`), a write-once `provenance` record with a final deny, independent checks in both agent entry points, and its reason codes? *(Recommended. Without it, model calls stay off.)* |
| O24 | Registry entry rules: one job per entry, and an expiry at most 7 days ahead (estimates)? *(Recommended.)* |
| O25 | The per-job reservation counter `model_calls_reserved` (two per run; cap 8, or 70 with visuals on)? *(Recommended.)* Without it, the ceilings rest on structure alone |
| O26 | The hard run deadline: 300 s per agent run with `asyncio.timeout`, 90 s kept for the work after it, and a Lambda Python runtime of 3.11 or later? *(Recommended.)* |

**Open, added in 3.2.13:**

| ID | Question |
|---|---|
| O27 | The AWS retention gate (§5.6): `AWS_RETENTION_GATE`, closed by default; every unregistered file treated as external and refused before the freeze and Transcribe, while the gate is closed or `PURGE_DEADLINE` is `none`; registry read access for `start_transcription`; the `admission` attribute; the code `SOURCE_NOT_ALLOWED`? *(Recommended. Without it, nothing in code keeps an external video from Transcribe.)* |
| O28 | Also block an unregistered file **before** S3 stores it, by having the browser send the file's SHA-256, `create_job` check it against the registry, and the presigned POST bind it? *(Not recommended for the MVP.)* It would close the gap in §5.6, but it adds an API field, registry access for a public function and hashing in the browser, and the S3 behavior it needs is unverified |
| O29 | Source integrity (§5.7): `source_last_modified`, the create-only copy, the check just before Transcribe, the `jobName` check, and the bucket-policy statement on `sources/*`? *(Recommended. Without it, model calls stay off.)* |
| O30 | Revocation stops new agent runs and lets a running one finish; disabling the Google key is the emergency stop? *(Recommended.)* |

11. **(3.1) Alarm emails:** add one SNS topic plus an email subscription, and three CloudWatch alarms *(recommended)*. The alternative is watching the console by hand: no extra service, but nothing notices an outage.
12. **(3.1) Observed-count promotion off for the MVP** *(recommended)*. Every count is frame-specific.
13. **(3.1) Grounding policy:** a sentence that fails is replaced with the cook's words *(recommended)*. The alternative is dropping AI wording completely.
14. **(3.1) Grounding verifier** (one extra model call per job): should-have, or skip. Since 3.2, it can only make results stricter, so skipping it doesn't weaken correctness.
15. **(3.2) Grounding strictness:** accept that more sentences will show in the cook's words (closed vocabulary, falling back on negation and conditions) *(recommended)*.
16. **(3.2) Servings:** leave out working out servings for the whole recipe in the MVP *(recommended)*.

---

## 19. How the design maps to the PRD

| PRD item | Where it's handled |
|---|---|
| FR-01 video input | Presigned POST, accept once, freeze, ffprobe (§5) |
| FR-02 spoken info | Transcribe setting chosen by experiment; utterances with speech times (§6.1, §6.2) |
| FR-03 visual info | Frame plan, per-frame labels, frame-scoped observations (§7) |
| FR-04 speech ↔ visual link | Speech times, sampled frame times and boundary intervals kept separate; Hear it and See it (§7.3, §11) |
| FR-05 preserve tips | `tip` and `context` classes, original text, never rewritten (§6.2) |
| FR-06 ambiguity | Strict quantity order, the spoken-quantity parser that keeps vague phrases vague, frame-specific counts, `not_estimable` default, unknown boundaries, "not stated" details, *Needs checking*, gaps (§6.3–§6.5, §7.3, §7.4) |
| FR-07 structured output | Recipe schema v4 (§9) with grounded instruction sentences (§6.3) |
| FR-08 link to source | Every claim refers to utterance and frame IDs with their times; `video_etag` (§9) |
| NFR 8.1 accuracy | Code owns quotes, times, intervals, evidence kinds, quantity parsing and grounding checks |
| NFR 8.2 reliability | Leases, freeze lease (§5.2), `recover_jobs`, heartbeat and alarms (§4.7), degradation, failure scenarios (§4.6, §5.5) |
| NFR 8.6 security | Demo code, tokens, limits, freeze, safe logging (§12) |
| NFR 8.7 cost | Duration check before Transcribe, per-job limits, global daily cap (§12.3) |
| Success criterion 7, AWS use | S3, Transcribe, Lambda, DynamoDB, Amplify, EventBridge Scheduler, CloudWatch alarms + SNS, and (3.2.11, proposed) Parameter Store. The Strands Agents SDK is the bounded model-calling layer (3.2.10). (3.2.11) The models are Google's Gemini API, outside AWS; Bedrock is no longer used |
| PRD §9.1 technology list (Amazon Bedrock) | (3.2.11) Not followed: replaced by the Gemini API (B11, O21). The other listed services, and Strands (PRD §9.2), are used |

### Suggested demo (under 3 minutes)

*(3.2.9)* In the published video this script uses synthetic material only (§12.10), runs **under** three minutes and shows where AWS is used. Don't present a synthetic speaker as a real grandmother, and don't claim testing on home recordings.

1. Play 15 seconds of the raw video: *"She says 'thoda sa ghee' and 'cook until it looks like this'. A plain transcript loses this."*
2. Show the pre-processed job's stages. Mention that crashed stages recover by themselves.
3. Open step 3. **Hear it** lands on the exact words. **See it** lands on the first frame where the action was seen. The timing block reads *"started between 1:17 and 1:36; end not observed"*. Point out the badges: *2 cups of milk* (said; cup size not confirmed), *carrots softened* (seen in a frame), *sugar ½–¾ cup* (estimated from a marked measuring cup), *ghee: a little, couldn't determine*. **"We don't invent a number she never gave, or a moment we never saw."**
4. Show the cashews line: *"6 pieces seen being added at 7:41 (this frame only; total not determined)"*, and open "Why not a total?": *the camera cut away*. A frame isn't the recipe.
5. Point at the details row: *Time: not stated · Heat: "धीमी आंच पर" · Done when: not stated*. Tap the second sentence to show it's in the cook's own words, because the simplified version had added "until soft". **"Simpler wording, never new facts."**
6. If the demo clip has a *dedh*, *sava* or *paune* amount, show it in the ingredients (for example *1½ cups (डेढ़ कप)*) next to *a little (थोड़ा सा): amount not given*.
7. End on the architecture diagram, the recovery sequence and the alarm that watches it. (3.2.10) If a model could be called for the demo, point at the two bounded agent calls on the diagram; don't claim the agents decide anything that code checks. (3.2.11) Say that the model is Google's Gemini API, outside AWS, and (3.2.13) that it only receives files the developer registered as synthetic (§8.2). Say "registered by me as synthetic", not "verified synthetic".

---

## 20. Revision 3.1 summary (historical)

*This section records what revision 3.1 changed. Where 3.2 replaced a 3.1 mechanism, the line is marked **[superseded in 3.2]** and points to §21.*

### 20.1 The five issues and how each was fixed

1. **Observed counts could be shown as recipe totals.** Revision 3's rule only checked the start of the adding action, and ignored camera cuts and gaps.
   - **Fix:** `observed_counts[]` (frame-specific or interval-specific evidence) is now a separate field from the recipe `quantity`.
   - A count becomes the recipe quantity only if all six conditions hold: start bounded (P1), end bounded and finished (P2), whole action visible with no gaps or cuts (P3), consistent count (P4), no contradiction in speech (P5), and no sign in the video that more was added (P6). Code checks all six.
   - Promotion is **off in the MVP**, so every count is frame-specific.
   - Examples X1–X9 serve as acceptance tests (§7.4, §9.3, §11).
2. **Freezing the upload wasn't fully safe when runs overlapped or repeated.**
   - **Fix:**
     - Acceptance is decided by the existing conditional write.
     - The freeze then runs under a **DynamoDB lease** on the job item (240 s = timeout + 60 s).
     - The copy is pinned to `upload_etag` and carries **`andaaz-upload-etag` / `andaaz-job-id` metadata**.
     - An existing destination is **checked by metadata and size**, then reused or failed as `SOURCE_MISMATCH`. It is **never overwritten**. **[superseded in 3.2: reuse now requires a full-object checksum match; metadata and size alone are not proof. §5.2, §21]**
     - `source_etag` is recorded only after the check, on condition that this run holds the lease.
   - Losers, duplicates, stale events and overwrites exit without changing anything.
   - Every crash point recovers through `recover_jobs`.
   - Twelve failure scenarios (F1–F12) and their acceptance tests are in §5.2 and §5.5.
3. **Recovery depended on the schedule silently continuing to run.**
   - **Fix:**
     - a heartbeat item written on every run;
     - per-job error isolation, with a `RECOVERY_ERROR` cap;
     - EMF metrics and three CloudWatch alarms (`RecoveryNotRunning` treats missing data as breaching; `RecoveryErrors`; `JobsPastDeadline`), emailed through one SNS topic;
     - a deploy-time check that the schedule is enabled, and a check that the heartbeat is fresh;
     - a one-time alarm drill;
     - a display-only `recovery_delayed` flag in the UI. **[superseded in 3.2: a three-state `recovery.status`, where `unknown` is never treated as `healthy`. §4.7, §21]**
   - The reliability limits are now stated plainly. Detection takes about 5–10 minutes, and the fix is manual (§4.4, §4.7).
4. **AI-simplified instructions could add facts.**
   - **Fix:**
     - Instructions are now **sentences that each cite utterances**.
     - Deterministic checks cover numbers, durations, heat, completion conditions, ingredients, equipment and order.
     - A failing sentence is **replaced by the cook's own words**.
     - Instruction sentences contain only spoken content. What was seen stays a separate claim.
     - The per-step details (time, heat, done when) are always shown as "stated" or "not stated".
     - The UI uses five evidence categories that are never mixed.
     - The acceptable and unacceptable examples double as tests (§6.3, §9.4, §11).
5. **Hinglish quantity parsing was barely specified.**
   - **Fix:** a deterministic parser that returns `exact`, `approximate`, `range`, `vague`, `ambiguous` or `none`, and always keeps the original phrase.
   - Vague amounts are never turned into numbers. Ambiguous ones are flagged.
   - 51 specified test rows, each with its spelling and script variants, cover:
     - fractions and multiples: dedh, dhai, sava, paune, saadhe, paav, aadha;
     - Hindi mixed with English, and Devanagari forms;
     - spelling variants;
     - ranges: teen-chaar, do se teen;
     - vague expressions: thoda sa, swaad anusaar;
     - **false positives (N1–N10)**: the verb "do", "ek baar", "saath", "pav bhaji", durations, servings;
     - **ambiguous cases (A1–A6)** (§6.4, §6.5).

### 20.2 Sections modified

- **Opening material:** header, §0.3 (new), §1
- **Architecture:** §2 diagram, §2.1, §2.2, §2.3, §2.4
- **Main flows:** §3.1, §3.3
- **Job lifecycle:** §4.1 table, §4.3, §4.4, §4.5, §4.6 (scenarios 6, 7, 13, 14, plus new 15 and 16), §4.7 (new)
- **Upload integrity:** §5.2 (rewritten), §5.4, §5.5 (new)
- **Speech path:** §6.2, §6.3–§6.5 (new), §6.6 (renumbered from §6.3)
- **Visual enhancement:** §7.2, §7.4
- **Ownership and schema:** §8, §9 (schema version 4; §9.2 adds u15 and u16, §9.3, §9.4 step 3 rewritten without "until soft")
- **API and frontend:** §10, §11
- **Security and layout:** §12.5, §12.6, §13
- **Deployment:** §14.1–§14.4
- **Four-day plan:** §15
- **Decisions and risks:** §16 (D4 and D8 revised; D14–D16 new), §17, §18 (items 11–14), §19

### 20.3 New assumptions

A8–A12 in §17.2:
- **A8:** S3 copies are atomic, and single-part ETags are stable.
- **A9:** the developer reads alarm emails during the event.
- **A10:** the lexicons and parser forms cover the demo clips.
- **A11:** scene-change detection works on phone video (only needed if promotion is enabled).
- **A12:** about 5–10 minutes to detect a stopped recovery is acceptable.

### 20.4 Unresolved technical risks

- **Grounding lexicons are incomplete.** Unsupported actions or unusual wording can get past the deterministic checks. **[Partly addressed in 3.2: action matching and the closed vocabulary make unknown words fail safe. The remaining risk is in §17.1 and §21.]** The optional verifier and the always-visible cited words reduce this risk but don't remove it.
- **Strict grounding may make many sentences fall back to the cook's words.** That's correct, but less readable.
- **The parser can't cover every regional form.** Unknown forms fail safe, as `ambiguous`.
- **Recovery outages are detected but not fixed automatically.** Alerts depend on email delivery and a person reading it.
- **The freeze relies on S3 copy atomicity and the metadata behaving as described.** This hasn't been checked against AWS documentation. **[3.2: now relies on S3 full-object checksums instead (A13).]**
- **Promotion (P3) is too strict to fire on typical cooking videos.** Accepted: it's off in the MVP.
- **Day 2 is now the heaviest day.** The cut list and the "cook's words for every sentence" fallback protect it.

### 20.5 AWS details still to verify (added in 3.1; full list in §17.3)

- **S3:**
  - atomicity of `CopyObject`;
  - `MetadataDirective=REPLACE` and user metadata returned by `HeadObject`;
  - the `CopySourceIfMatch` error code;
  - whether `If-None-Match` is supported on `CopyObject`;
  - single-part ETag equals MD5 under SSE-S3;
  - the event `eTag` format.
- **EventBridge Scheduler:** the `get-schedule` `State` field; whether the Scheduler publishes its own metrics.
- **CloudWatch:**
  - EMF custom metrics from Lambda;
  - how alarms treat missing data (`breaching`);
  - alarm periods;
  - alarm and metric pricing.
- **SNS:** the topic access policy for CloudWatch alarms; email subscription confirmation.
- **FFmpeg (not AWS):** reliability of scene-change detection.

### 20.6 Deferred until after the hackathon MVP

- **Observed-count promotion** and the FFmpeg scene-change check (`OBSERVED_QUANTITY_PROMOTION=false`).
- **Grounding verifier:** should-have, cut early if short of time.
- **Monitoring extras:** a Scheduler dead-letter queue, alarms on the Scheduler's own metrics, an hourly synthetic test job, and a dashboard.
- **Automatic recovery** from a disabled schedule. It stays manual.
- **Conditional create (`If-None-Match`) on the freeze copy:** optional hardening, not required for correctness.
- **Growing the lexicons and parser** beyond the demo clips, and user corrections to transcripts and quantities.
- Unchanged from revision 3: Cognito, Step Functions, WAF/CloudFront, and a sparse GSI.

### 20.7 Self-review checklist

| Check | Result |
|---|---|
| No partial count is shown as a recipe total | Promotion is off in the MVP. When enabled, it needs all of P1–P6. Counts always show their scope and time (§7.4, §11). |
| Concurrent acceptance can't produce an inconsistent source | One conditional acceptance, one pinned ETag, a lease, a metadata check, and no overwrites (§5.2, F1, F5). **[3.2: the metadata check is replaced by a checksum integrity check.]** |
| Duplicates and retries are idempotent | F2, F3, F7, F8 and F10; a deterministic Transcribe name; conditional advance; retries never clear the ETags (§4.5, §5.5) |
| Recovery failures can be detected | Heartbeat, 3 alarms, UI notice, deploy checks, alarm drill (§4.7, §14). **[3.2: the UI notice is now three-state.]** |
| AI instructions can't add unsupported facts | **[3.2: citations were not enough on their own; actions are now checked too, see §21.]** Citations required. Category checks replace failing sentences with the cook's words. Instruction sentences hold only spoken content. Remaining limit: lexicons can be incomplete (§20.4). |
| Hinglish tests are meaningful | Variants for each row, Devanagari forms, false positives and ambiguous cases, plus a test against the reference transcript (§6.5) |
| No architecture replaced unnecessarily | Same five Lambdas, bucket, table and schedule. The only additions are three alarms and one SNS topic. |
| No application code | Only design descriptions and condition expressions. No code, templates or config files were created. |
| No contradictions | Checked stale references: the "instruction" string field, the "counts" output, the number-token check, schema version 3, "until soft", the "optional alarm" risk, the visual-stage `RECOVERY_ERROR` (now degrades instead) |

---

## 21. Revision 3.2 summary

Four targeted corrections. The architecture, services and scope are unchanged. The same summary, with trade-offs, is in `REVISION_3.2_CHANGELOG.md`.

### 21.1 The corrections

1. **Frozen-object integrity** (§5.2, §5.5). Revision 3.1 reused an existing frozen copy if its metadata and size matched, which doesn't prove its bytes match.
   - **3.2:** S3 computes the accepted upload's **full-object checksum** (CRC64NVME), which is recorded at acceptance and pinned with `IfMatch`. The copy asks S3 for a checksum of the same algorithm.
   - A frozen copy is reused or recorded **only if its full-object checksum and its size equal the reference**. Metadata is a label only.
   - A copy that doesn't match, or that can't be checked, fails as `SOURCE_MISMATCH`. It's never reused and never overwritten.
   - In the primary path no video bytes are downloaded. If S3 provides no checksum for the upload, one streaming SHA-256 read is the fallback.
   - **Limits:** CRC64 isn't cryptographic (handled by the threat model, A14). Transcribe reads by key without a precondition. The design trusts S3's checksums.
2. **Three-state recovery status** (§4.7, §10, §11, §14). `recovery.status` is `healthy`, `delayed` or `unknown`, with a reason.
   - `healthy` needs a successful read of a fresh, valid heartbeat. A failed read, a missing item or an invalid timestamp give **`unknown`, never `healthy`**.
   - A heartbeat problem never fails the request.
   - A run counts as completed only after its heartbeat write succeeds, so the alarms and the UI agree.
   - The alarms don't depend on the heartbeat being readable.
   - Tests R1–R9 and an unknown-status smoke test were added.
3. **Instruction grounding** (§6.2, §6.3, §9.4, §11). A citation is necessary but no longer sufficient.
   - Every **action** and **manner** word must match one detected in the cited words, exactly. No action the cook said may be dropped.
   - AI wording uses a **closed vocabulary**: unknown words fail.
   - **Negation, conditions and options** force the fallback to the cook's words.
   - Order is checked for actions and ingredients, with at most 2 actions per sentence.
   - Ingredients must appear in the cited words, and completion states must match.
   - Low-confidence transcriptions fall back.
   - **Translations go through the same checks**, and are hidden if they fail.
   - The verifier is optional and can only make results stricter.
   - Tests G1–G27 cover added actions, changed actions, stirring, mixing, washing, covering and resting, timing, heat and completion, and the fallback for vague sources.
4. **Servings** (§6.4, §6.5, §9.1). The simpler option was taken: **working out servings for the whole recipe is deferred until after the MVP.**
   - The parser returns `none` with `reason: serving_count` and produces no field.
   - The schema has no `servings` field.
   - The example gap "Number of servings never mentioned" was replaced by a gap the system actually checks for.

### 21.2 Sections modified

- **Opening material:** header, §0.3 (annotated), §0.4 (new), §1
- **Architecture and flows:** §2.3, §2.4, §3.1, §3.3
- **Job lifecycle:** §4.1 table, §4.6 (scenario 14), §4.7
- **Upload integrity:** §5.2, §5.4, §5.5
- **Speech path:** §6.2, §6.3 (rewritten), §6.4, §6.5 (N8)
- **Ownership and schema:** §8, §9 (top-level rules; field rules)
- **API and frontend:** §10, §11
- **Security and layout:** §12.5, §12.6, §13
- **Deployment and plan:** §14.2, §14.4, §15
- **Decisions and risks:** §16 (D4, D14, D15), §17 (risks, A8, A10, new A13–A14, the verify table), §18 (items 14–16)
- **Summaries:** §20 (marked historical, with superseded lines flagged), §21 (new)

### 21.3 What still needs outside verification

- **S3 checksums:**
  - whether the default full-object CRC64NVME checksum is applied to presigned-POST uploads;
  - whether `HeadObject` with checksum mode returns it, along with `ChecksumType`;
  - whether a single-request `CopyObject` stores a full-object checksum of the requested algorithm.
- **S3 copy behaviour:** that `CopyObject` is atomic, and how ETags and MD5 relate.
- **Timing:** how fast a Lambda can stream 500 MB through SHA-256 (measure).
- **Everything already in §17.3:** EventBridge Scheduler, CloudWatch EMF and missing-data handling, the SNS access policy, Transcribe, Bedrock and Lambda details.

**If A13 turns out false** (S3 can't provide comparable full-object checksums on the copy), every freeze fails safely as `SOURCE_MISMATCH`. The design would then need the post-MVP "verify mode" (streaming both objects through SHA-256). **Check this on Day 1 before relying on the freeze.**

### 21.4 Is it ready to freeze for implementation planning?

**Not yet, and honestly so.** The four corrections are made, and a search for conflicting statements found none left, outside the clearly marked historical §20. Freezing the design still depends on three things:
1. **A Day-1 check of the S3 checksum behaviour (A13).** The integrity design depends on it, and if it doesn't hold, the freeze blocks every job.
2. **The event rules and account checks** in §17.3 (Function URLs, Bedrock model access, quotas), which haven't been done.
3. **Your decisions in §18**, especially items 11–16.

It becomes ready to freeze once A13 is confirmed (or the verify mode is adopted instead) and the §18 decisions are made. The other (verify) items affect fallbacks and configuration, not the structure.

---

## 22. Revision 3.2.1 summary

Two narrow corrections. Nothing else changed. The record, with reasons for each change, is in `REVISION_3.2.1_CHANGELOG.md`.

1. **Cooking techniques are never merged** (§6.3 G-A and G-D, the examples, new §6.3.1, §9.2, §9.4, §11, §17.1).
   - Each cook-side verb maps to one action ID.
   - Ambiguous verbs (*bhun, sek, tadka, dum, chadha*) have no English form, so they're kept as the cook's word or the sentence falls back.
   - English technique words are separate IDs that must match exactly.
   - There's no generalizing or specializing, and translations follow the same rules.
   - Uncertain mappings are listed and treated as `retain`.
   - Tests G28–G51 and L1–L5 were added.
2. **Recovery status naming** (§0.4, §2.4, §3.3, §4.6, §4.7, §10, §11, §12.6, §14.4).
   - The only public representation is `recovery.status`, with `recovery.reason` and `recovery.last_completed_at`.
   - `recovery_status` and `recovery_reason` are documented as log keys only.
   - `recovery_delayed` appears only as history.
   - Tests R10–R12 were added.

**Open questions (not decided in this pass):**
- Should a later revision allow selected *listed* generalizations, such as *bhun* → "cook (*bhuno*)"? That trades faithfulness for readability, so it's a product decision. It's left out for now.
- Is it acceptable in the UI to keep Hindi verbs (e.g. "*Bhuno* the onions") inside English sentences? It's faithful, but may read oddly to non-Hindi speakers. It needs your call or a quick check with users.

The readiness assessment in §21.4 is unchanged. The design still waits on the S3 checksum check (A13), the checks in §17.3 and the decisions in §18.

---

## 23. Revision 3.2.2 summary

One correction (§6.3.1): a kept technique word may now come from a Devanagari utterance, but **only** through the fixed retained-term table for the five `retain` verbs, traced to the exact source token (`retained_terms[].source_token`, `via: "table"`). Verbatim tokens in either script are still allowed. Anything else, including model-made spellings, other inflections and unlisted forms, falls back to the cook's words. Tests G52–G58 and checks L6–L7 were added. As a consistency fix, the form *dum pe rakh do* / दम पे रख दो, which test G44 already relied on, was added to the `dum` row. Everything else is unchanged from 3.2.1.

---

## 24. Revision 3.2.3 summary

One correction, approved on 2026-12-12: S3 permissions. `s3:ListBucket` for `start_transcription`, `build_recipe` and `recover_jobs`, so a missing object returns `404`; put on `work/*/probe.json` for `start_transcription`; get on `transcripts/*` for `recover_jobs`. Only `404` means "missing" (§5.2, §12.5, F18). The annotation-permission question and the A13 checksum checks are still open (§17.3); the research is in `A13-S3-CHECKSUM-VERIFICATION.md`.

---

## 25. Revision 3.2.4 summary

One wording correction, approved on 2026-12-12: §12.5 now states the risk of the `s3:ListBucket` grant accurately (a compromised role can find and read other jobs' objects). The grant itself, and everything else, is unchanged from 3.2.3.

---

## 26. Revision 3.2.5 summary

Wording-only security clarification. §12.5 states the `s3:ListBucket` risk, records it as a temporary demo trade-off and sets mandatory demo-data conditions; §12.9 and §18 item 9 match them, with the deletion unverified and the clock's starting point still to be decided; §17.4 records the AWS tests as outstanding. §2.1 no longer calls the roles least privilege. No permission, architecture, behavior or test changed.

---

## 27. Revision 3.2.6 summary (proposed; superseded in part by 3.2.7)

Proposal only: non-family recordings, data classes, a seven-day clock that starts at recording, a manual purge, shorter backstops, named exemptions and the gaps that remain. Nothing is approved, implemented or verified.

---

## 28. Revision 3.2.7 summary (proposed; superseded in part by 3.2.8)

Proposal for review. It records the approved decisions P1–P4, completes the retention and deletion rules, corrects the Bedrock statement, separates what CloudTrail keeps, and moves behavior changes to §12.11 for separate approval. D1 (30-day dispute period) is approved. Open: D2–D6, C1, C2. AWS behavior relied on here comes from documentation at most; nothing has been run.

---

## 29. Revision 3.2.8 summary (proposed; superseded in part by 3.2.9)

Applies D2–D6, C1 and C2: a test-video policy, independently authored test phrases, a closed exemption list, a retention gate for AWS services, a consent long-stop, the `PURGE_DEADLINE` cutoff and two logging rules. Open: U1–U10. Nothing has been implemented, run or verified, and this document doesn't authorize implementation.

---

## 30. Revision 3.2.9 summary (PROPOSED; carried forward in 3.2.10)

Removes participant recordings and everything that existed only for them. Test inputs are authorized external videos and synthetic material. Each video has its own seven-day clock from when its file is obtained. Adds the permission record, approves the worker cutoff rules, forbids keeping source-derived results, and records the official event rules as read on 2026-12-12. Open: O1–O9 and the earlier §18 items. Nothing has been implemented, run or verified, and this document doesn't authorize implementation.

---

## 31. Revision 3.2.10 summary (PROPOSED)

Makes Strands Agents the bounded model-calling layer inside `SEGMENTING` (one text agent per stage run) and `ANALYZING_VISUALS` (one vision agent per step). The agents have no custom tools, explicit configuration, at most 2 model calls per run, every stop reason mapped to an existing path, a time reserve, and the cutoff checked before, inside and after each call. `look_closer` is deferred. Step titles are now built by code from checked sentences, and the recipe title is the cook's exact phrase or a neutral one. English vague amounts, completion cues and preparation descriptors are accepted only on the cook's terms, and vague-amount matching is stricter. The 3.2.9 text is carried forward because its requirement changes trace to approved decisions; its own proposed items stay proposed. Model access is blocking. Review corrections the same day: visual bisection is deferred; one model-call budget counts calls and possibly billable requests; the time rules before, during and after a call are explicit, with no watchdog and a cutoff margin; a final pass caps manual retries at one per job (B10), turns SDK retries off so each call is one request (at most 8 requests per job with visuals off and 70 with them on, the retry included), and states that a request already in flight at the cutoff can't be recalled, though its response is never kept; titles have stricter rules and more tests; an end-to-end English test is specified. Open: O3–O14 (O15 is decided as B10), and the earlier §18 items. Nothing has been implemented, installed, invoked, run or verified, and this document doesn't authorize implementation.

---

## 32. Revision 3.2.11 summary (PROPOSED)

Replaces Amazon Bedrock with the Google Gemini API, called through Strands' Gemini provider (B11). The two bounded agents, their inputs and outputs, the schemas, every deterministic responsibility, the evidence rules and the model-call budget (8 requests per job with visuals off, 70 with them on) are unchanged. `BEDROCK_REGION` and `bedrock:InvokeModel` are removed. The API key is proposed to live in one Parameter Store SecureString that only `build_recipe` reads (O16). Google's documentation fails the U2 retention requirement for external-video content, so a proposed model-call gate allows calls only on synthetic-only deployments (O18), and the free tier is marked unsuitable. Token ceilings and a cost estimate are added; the 390 s reserve is kept, with its reason restated for streamed requests. The SA tests are classified; GEM1–GEM15 (stub) and GEM-L1–GEM-L4 (live) are new. Open: O16–O22, the revised O10, O13 and O14, and the earlier items (O12 is closed). Nothing has been implemented, installed, created or invoked, and this document doesn't authorize implementation.

---

## 33. Revision 3.2.12 summary (PROPOSED)

Corrects review findings on 3.2.11. The critical one: 3.2.11 let two deployment settings decide whether a job's content could go to Gemini, and a setting says nothing about a job. 3.2.12 adds a job-level, fail-closed eligibility check (§8.2, O23, O24). The operator registers a synthetic file's SHA-256 by hand in a Parameter Store String that no Lambda can write. `build_recipe` hashes the frozen source with `IfMatch`, claims the matching entry once for that job, and records a write-once decision whose deny is final. Both agent entry points verify it again on their own before every run. The deployment settings stay as a kill switch and a precondition, never as evidence. Also: an integration claims register (IV1–IV18); logical calls and HTTP requests told apart, with the request ceilings provisional until measured and a per-job reservation counter (O25); what the client timeout bounds, and a hard run deadline in code (O26); strict output validation; documented, rehearsed and verified deletion kept apart, with a practical rehearsal; model calls deferrable as a whole and off until PV1–PV21 pass. Open: O23–O26, the revised O18, the extended O4, O13 and O14, and the earlier items. Nothing has been implemented, installed, created or invoked, and this document doesn't authorize implementation.

---

## 34. Revision 3.2.13 summary (PROPOSED)

Four targeted corrections to 3.2.12. (1) The registry shows that a job's bytes match a file the operator registered. It doesn't show that the file is synthetic, and the design now says so wherever it matters, with a registration procedure and what to do after a wrong registration (§8.2). (2) The Gemini check runs after Transcribe and can't protect it. A separate AWS retention gate in `start_transcription` now comes before the freeze, ffprobe and Transcribe. It's closed by default, treats every unregistered file as external, and runs again on every retry and recovery (§5.6, O27). It can't stop the upload to S3 itself (O28). (3) The argument that Transcribe read the source that was checked now rests on S3's ETag and `Last-Modified`, before and after the job, plus SHA-256, a create-only copy and a bucket policy, with its conditions and limits stated (§5.7, O29). (4) Revocation stops new agent runs, not one already running (O30). The integration register is unchanged, and the request ceilings stay provisional. New tests: AG1–AG17, SI1–SI12, PV22, PV23. Model calls stay off until PV1–PV23, SI1–SI12 and GEM16–GEM20 pass, and no external video is uploaded while the AWS gate is closed. Open: O27–O30 and the earlier items. Nothing has been implemented, installed, created, deployed, invoked or tested, and this document doesn't authorize implementation.
