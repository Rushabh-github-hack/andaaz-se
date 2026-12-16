# Revision 3.2.13 changelog: targeted review corrections

**File:** `DESIGN(3.2.13).md` · **Based on:** `DESIGN(3.2.12).md` (proposed, not approved) · **Date:** 2026-12-16

**Status: PROPOSED — NOT APPROVED.** `DESIGN(3.2.5).md` remains the authoritative design. Nothing described here has been implemented, installed, created, deployed, invoked or tested. Every test listed is specified only.

## 1. Summary

| # | Review finding | Correction | Sections |
|---|---|---|---|
| 1 | The registry's guarantee was overstated | "Registered synthetic" means *registered by the operator as synthetic*. The design separates what is verified, what is stated and what can't be established. It adds a registration procedure and steps for a wrong registration | §0.17, §8.2, §12.10, §12.12, §19 |
| 2 | Nothing in code kept an external video from Amazon Transcribe. The Gemini check runs after it | A separate AWS retention gate in `start_transcription`, before the freeze, ffprobe and Transcribe. Closed by default | §5.6 (new), §5.2, §12.10, §14.3 |
| 3 | "The checked object is the one Transcribe read" rested on an unproven assumption | A chain of checks before and after the Transcribe job, with its conditions and limits stated | §5.7 (new), §5.2, §7.1, §8.2, §12.5 |
| 4 | Revocation was unclear for a run in progress | Option A: no new agent runs; a run already past its check may finish. The emergency stop is defined separately | §8.2 |
| 5 | The verification register must stay as it was | IV1–IV18 are unchanged. The 8 and 70 request ceilings stay provisional | §8.1 |

## 2. Corrections to wording in 3.2.12

Earlier files aren't edited. These statements should no longer be relied on:

| Where | What it said or implied | Correct statement |
|---|---|---|
| 3.2.12 changelog, security implications | The app can no longer send an external video's content to Gemini | It sends nothing **unless the operator registers that file**. If an external file is registered by mistake, its content goes to both Transcribe and Gemini |
| 3.2.12 changelog and design, "synthetic provenance" | A check of synthetic origin | A check that the bytes equal a file the operator registered. The file's origin is the operator's statement and is never verified |
| 3.2.12 §2 diagram and §8 | "Registered synthetic jobs only"; "a synthetic file the operator registered" | "Operator-registered files only"; "a file the operator registered as synthetic" |
| 3.2.12 §8.2, transcript link | The freeze guarantee *excludes* a change to `sources/` between transcription and hashing | It made one unlikely. The never-overwrite rule lived in code, not in IAM. §5.7 replaces the claim |
| 3.2.12 §12.10 | The AWS retention rule is a manual gate with no code behind it | Processing is now gated in code. **The upload itself is still a manual rule** |
| 3.2.12 §14.3 | Removing a registry entry doesn't stop jobs that were already allowed | It stops all their later agent runs. Only a run already past its check may finish |

## 3. The AWS retention gate (proposed, O27)

- **Setting:** `AWS_RETENTION_GATE`. Only the exact value `open` opens it. It's closed today, because every AWS row in §12.10 is NOT VERIFIED.
- **While it's closed:** only a file whose SHA-256 is in the operator's registry is processed. Every other file is treated as external and ends `FAILED / SOURCE_NOT_ALLOWED`, with its upload object deleted and no Transcribe job.
- **With `PURGE_DEADLINE` = `none`:** unregistered files are refused even if the gate is open.
- **Retries, recovery and duplicates:** all of them start Transcribe from one place in `start_transcription`, and the check runs again in every invocation. A stored admission record is never read as permission.
- **What it doesn't do:** stop the upload to S3. The browser uploads directly, so S3 holds the file, and Lambda reads it to hash it, before it can be refused. So the rule while the gate is closed is that external videos **must not be uploaded**. O28 describes an optional check before the upload.
- **Outside the app:** the §6.1 experiment, if run from the console, isn't covered by code. The same rule applies by hand.

## 4. Source integrity (proposed, O29)

**What the documentation says (read 2026-12-16, not tested):** Transcribe's `Media` and `StartTranscriptionJob` have no version, ETag or checksum field. S3 sets `Last-Modified` on every write, and users can't change it. S3 reads are strongly consistent and updates to one key are atomic. `CopyObject` accepts `If-None-Match: *`, but a bucket policy that *requires* it makes copies fail with `501`.

**The design:**
- A create-only copy, and a bucket policy that lets only `start_transcription`'s role write `sources/*`.
- `ETag` and `Last-Modified` recorded at the freeze, checked just before Transcribe starts, and checked again after the transcript arrives, together with SHA-256 and the transcript's `jobName`.
- `Last-Modified` catches a swap that is put back, which the ETag alone misses.

**Limits that remain:**
- A swap during Transcribe's read is found **afterwards**. Gemini is protected; Transcribe isn't.
- A compromised `start_transcription` or `build_recipe` role, or an administrator, can defeat the check.
- It depends on when Transcribe reads its input, which the pages read don't state, and on `jobName`, which they show only in an example.

## 5. Revocation (proposed, O30)

**Option A was chosen.** Removing a registry entry denies every later agent run. A run already past its check may make its remaining call (at most 2 per run, and up to 3 vision runs at once).

Option B, a check before every HTTP request, can't be promised. It isn't known whether the Strands hook runs before a structured-output retry (IV4), and the hook can't see a retry inside the Google SDK (IV8).

**Security effect:** revocation isn't an emergency stop. The emergency stop is disabling the Gemini key in AI Studio. How quickly that takes effect is unverified.

## 6. Tests

| Tests | Covers | Status |
|---|---|---|
| AG1–AG13 (new) | Unregistered video, gate closed: event, duplicates, concurrent runs, Lambda retry, lost event, recovery, manual retry, unreadable registry, client claims, expired entry, overwritten upload, forged admission record. **0 Transcribe starts** (AG6: 0 after the gate closes) | Specified; not written or run |
| AG14–AG17 (new) | The allowed cases, idempotency, the single call site and the IAM permission | Specified; not written or run |
| SI1–SI9 (new) | Replacing the source at each stage, including a swap that's put back, and a wrong or forged transcript. SI9 (c) records a forgery that **isn't** detected | Specified; not written or run |
| SI10–SI12 (new) | Unauthorized writes with the deployed roles, the create-only copy, the bucket policy | Specified; not written or run |
| PV22 (new) | Revocation between two requests of one run | Specified; not written or run |
| PV23 (new) | Expiry between two requests of one run | Specified; not written or run |
| PV1, PV2, PV7, PV16, PV17 (revised) | PV1–PV3 and PV6–PV11 place the job directly in its stage where needed, so they still test the Gemini gate on its own | Specified; not written or run |
| §14.4 smoke tests (revised) | The AWS gate and the source checks with the deployed roles | Specified; not written or run |

## 7. Other sections updated to match

- Diagrams in §2 and §3; data model §2.4; failure scenarios 18 and 19 (§4.6); error codes (§10); logging (§12.6); cutoff rules (§12.11); trust boundaries (§12.12).
- The purge runbook's row 7 now compares the video's hash with every version of the registry, to catch a wrong registration. The rehearsal registers its stand-ins.
- Layout (§13): `registry.py` (one parser, used by both gates) and `admission.py`.
- Plan (§15): work items 10–12. The estimate rises by 2.5–3.5 h to about 20–26.5 h. The AWS gate is part of the MVP, because nothing reaches Transcribe without it.

## 8. Not verified

- Every AWS retention row in §12.10. For Transcribe: whether the event's account can apply the AI-services opt-out (AWS presents it as an Organizations policy), and whether it covers Transcribe.
- IV1–IV18 as they stood in 3.2.12, including real HTTP request counts, structured-output retries, SDK retries, streaming cancellation, the run deadline, strict validation and budget enforcement.
- When Transcribe reads its input, which identity reads it, and whether `jobName` is always present.
- The create-only copy together with `CopySourceIfMatch`; the bucket-policy statement; how fine `Last-Modified` is.
- Whether a Parameter Store read straight after an edit returns the new value.
- Whether a presigned POST can bind an upload's SHA-256. The two S3 pages returned no text on 2026-12-16.
- Whether the extra hash read fits the 180 s timeout with a 500 MB file.

## 9. What documentation and code can't solve

1. Nobody but the operator can say whether a registered file is synthetic. A wrong registration opens both gates, and Google's copy can't be deleted.
2. S3 receives a file before any check can see it.
3. Transcribe can't pin its input, so a swap during its read can only be detected later.
4. The `AWS_RETENTION_GATE` value is the operator's statement that the checks were done.

## 10. Unchanged

The architecture (5 Lambdas, one bucket, one table, no new service, trigger, route or state), the two agents and their budgets, the evidence rules, the retention commitments, the privacy decisions, the one manual retry, and everything 3.2.12 left open.

## 11. Approval status

- **New and open:** O27, O28 (not recommended for the MVP), O29, O30.
- **Extended:** O13, the list of changes that need approval. It now includes registry read access for `start_transcription`, one setting, two job attributes, one error code, the create-only copy and one bucket-policy statement.
- **Still open:** O16–O26 and the earlier items.
- **Model calls stay disabled** until PV1–PV23, SI1–SI12 and GEM16–GEM20 pass, in addition to the conditions already in §8.1 and §14.3.
- **No external video may be uploaded** until the §12.10 checks are recorded, the purge rehearsal and AG1–AG17 pass, and the gate is opened (§14.3 step 7).
