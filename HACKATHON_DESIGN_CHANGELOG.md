# Andaaz Se: from 3.2.16 to the hackathon design

**Date:** 17 December 2026 · **Status:** the design was **approved** on 17 December (§12) and replaces `DESIGN(3.2.5).md`. Nothing has been built or deployed. §1–§11 are the record from before the approval.

**Files created:** `DESIGN_HACKATHON.md`, `HACKATHON_TEST_CHECKLIST.md`, and this file. **No other file was changed**, including `CLAUDE.md`, the agents, the skills and every earlier design.

**Corrected in place** later on 17 December: see §11. No new file or version was made.

**About the name:** `CLAUDE.md` says a design change goes into `DESIGN(<next>).md`. You asked for this file name, so it's used.

**About 3.2.16:** it was still being repaired when this redesign started. That work is unfinished, and this design makes most of it unnecessary. If you reject this design, the repair has to be finished before anyone builds from 3.2.16.

---

## 1. Why a smaller design

3.2.16 needed about 46 hours of work, or about 50 with debugging, for 40 to 44 available hours. It had 52 blocking tests and five Lambda functions, and **no generative AI in the plan**. Most of its parts protect a system that runs unattended for strangers. This one runs for one developer, for four days, with someone watching.

| | 3.2.16 | Hackathon design |
|---|---|---|
| Lambda functions | 5 | 2 |
| Job states | 7, plus 3 purge states | 5 |
| API routes | 3 | 3 |
| S3 prefixes / event triggers | 4 / 2 | 2 / 0 |
| Schedules, alarms, email topics | 1 / 4 / 1 | 0 / 0 / 0 |
| IAM roles | 6, or 7 with one for Transcribe | 2, or 3 if Transcribe needs its own. Made by the administrator, not by the template |
| Generative AI in the four days | None | Steps, ingredients, details and tips, every run |
| Tests that must pass | 52 | 32, plus 2 for Hinglish |
| Planned hours | 41.75 of 44, with no time for debugging | 31.6 of 36, with 4.4 hours of buffer (before §11: 28.8, with 7.2) |
| Hours a day | 11 | 9 |

---

## 2. What was kept

| Kept | Why |
|---|---|
| The main rule: nothing is invented; *not stated* is shown | It's the product |
| Sentences with fixed IDs; code copies text and times | The base of all evidence |
| The model points at sentence IDs, and code looks them up | Your requirement, and it can be tested |
| The amount rules and Appendix A of 3.2.16 | Good work, and ready to use as test data |
| "Don't", "if" and "or" sentences never give a normal ingredient or detail | Prevents "add water" from "paani mat daalo" |
| *Bhun, sek, tadka, dum, chadha* are never translated | Only O1 could do it, and its check forbids it |
| Low-confidence words get no number | Transcribe's mistakes stay visible, where Transcribe itself was unsure |
| Gemini, its key in Parameter Store, safe logs | Already decided or proposed |
| Demo code, job token, private bucket, one identical `404` | Cheap and important |
| Synthetic or licensed videos only | Your rule |
| No Lambda role that Transcribe can assume | The right lesson from 3.2.15 |
| A result even when the AI fails | Now a fallback in the same function |

## 3. What was simplified

| Before | Now | What made it possible |
|---|---|---|
| A recovery function, leases, attempts, deadlines, a schedule | One rule in `GET`: after 120 s, a second run takes over the job, without AI. A late first run can't save any more | The page already polls every 5 s |
| S3 events that start Transcribe and the build | The page calls `start`; polling starts the build | The same |
| A frozen copy of the video, with checksums before and after | Transcribe reads the uploaded file. `api` notices if it was replaced while Transcribe worked | Only the uploader can overwrite it, for 10 minutes |
| A registry of allowed files by hash | Demo code, a tick box, and a private note per clip | One person has the code |
| A word list of 40 ingredients and all actions | The model finds them; code checks that the words are really there | An exact copy is easy to check, and no list limits what's found |
| All 64 rows of the amount parser required | 39 required; the rest may say "unclear" but never a wrong number | "Unclear" is an honest answer |
| Strands, two SDKs, package limits | One HTTPS request with Python's own library | One call, no tools |
| Purge function, ledger, 12-row runbook, escalation | 3-day expiry and one manual cleanup on 22 December | Little data, one owner |
| SAM CLI and Docker | The AWS CLI that's already installed | No packages to build |

## 4. What was removed

`start_transcription`, `recover_jobs` and `purge`; EventBridge Scheduler; SNS; CloudWatch alarms and custom metrics; `sources/` and `work/`; the manual retry route; the file registry and switches in Parameter Store; `/tmp` handling; FFmpeg; Strands.

## 5. What was postponed

Vision comes first on the list. The others are recovery with no page open, deletion with proof, the hash registry, Bedrock, accounts, sharing and export. Design §19 says what each would need.

## 6. Why each major decision was made

| Decision | Reason | What was rejected |
|---|---|---|
| **Polling moves the job forward** | One mechanism for "finished", "failed" and "died" | EventBridge or S3 triggers: more parts, and lost events still need a second mechanism |
| **Two functions, not one** | The model call can take longer than the API's 30 seconds, and only one function should see the key | One function that calls itself |
| **DynamoDB stays** | "Only once" writes and a daily counter. It also stores the recipe | Status files in S3 |
| **API Gateway stays** | CORS, routes and a request limit in a few lines | A Function URL: one part fewer, but no request limit. It's the fallback |
| **Gemini, not Bedrock** | Bedrock isn't usable in this account. Gemini needs a key | Waiting for a quota answer |
| **The model also extracts, not only groups** | 3.2.16's "IDs only" would hide most of the AI's value. Exact-copy checks keep it safe | Free text from the model |
| **The AI sentence is optional (O1)** | It's the only place where the model writes new wording, so it's the main risk of invention | Making it part of the MVP |
| **No third-party Python packages** | Removes build, size and version problems on a computer without Docker | The Google SDK |
| **`us-east-1`** | Already configured, and avoids an S3 upload redirect | `ap-south-1`, proposed in 3.2.16. It's closer, with one more thing to go wrong |
| **Hinglish uses multi-language identification** | AWS documents that a single language setting transcribes the other language wrongly | `hi-IN` only. AI-07 compares both |

## 7. What's lost

Plainly, compared with 3.2.16 on paper. Nothing of 3.2.16 was ever built.

1. **A job stops if nobody has the page open**, and closing the tab loses it.
2. **Nobody is told when something breaks.** There are no alarms.
3. **The system can't refuse an unapproved video.** The rule depends on you.
4. **Deletion isn't proven or automatic** beyond expiry rules.
5. **It can't prevent a replaced video.** It notices one that was replaced between `start` and the end of the transcription, and not after that.
6. **No retry.** A failed job is started again from the upload.
7. **Without Gemini there's no ingredient list**, only timed steps. 3.2.16's code could find some ingredients alone.
8. **The AI's choices can differ between two runs** of the same video.
9. **No vision**, so the PRD's "multimodal" goal (FR-03, most of FR-04) isn't met. 3.2.16's plan didn't include it either.
10. **Video length isn't checked on the server.** Cost is bounded by file size and jobs a day only.

---

## 8. Earlier approvals this would change

Approving H1 also approves these.

| Approved earlier | Here |
|---|---|
| 3.2.5 as the authoritative design | Replaced by `DESIGN_HACKATHON.md` |
| Strands as a thin layer around the model calls (B1) | Not used |
| One manual retry per job (B10) | No retry route |
| 3.2.5's *Never cut* list: the freeze, `recover_jobs`, heartbeat, alarms, recovery status | All cut. A shorter list is in design §18 |
| AI-written sentences and translations with checks G-A to G-N | Not in the MVP. O1 is a small version |
| Visual enhancement as a should-have | Postponed |
| 500 MB, 20 minutes, MP4 or MOV | 100 MB, 5 minutes, MP4 |
| Seven-day deletion of test videos and data | Kept as a duty, with one manual cleanup. The public video needs an exception (H6) |

Gemini in place of Bedrock (B11), no extra agent tools, and code in control of the facts are unchanged.

The open decisions O31 to O51 of 3.2.16 were never answered. If you approve this design, they fall away, apart from those asked again in its Appendix B.

---

## 9. Instruction files that conflict

**None has been changed.** After approval they must be, **before building**: they would otherwise steer the work back to the old design. If you reject the design, leave them.

| File | Conflict | Change needed | Size |
|---|---|---|---|
| `CLAUDE.md` §1 | Names 3.2.5 as the source of truth, and Bedrock as the model service | Name the new design; Gemini as an outside provider | Small |
| `CLAUDE.md` §2 | Phase gate | Keep. Add the confirmed start, 17 December 8 AM IST, and your go-ahead | Small |
| `CLAUDE.md` §3 | 500 MB, 20 minutes, MOV, recovery notice, *Seen* claims, estimated times | The scope in design §3 and §7 | Medium |
| `CLAUDE.md` §4 | Five Lambdas, Scheduler, SNS, Function URLs; API Gateway "not used" | The architecture in design §4 to §6 | **Rewrite** |
| `CLAUDE.md` §5 | Checks G-A to G-N, `by: "cook"`, visual kinds | V1 to V11 and the five statuses. Rules 1, 2, 4, 6 and 8 stay as they are | Medium |
| `CLAUDE.md` §6 | 30 jobs, five roles, unrestricted listing, 14-day logs, "consenting test videos" | Design §14. Keep "never print secrets" | Medium |
| `CLAUDE.md` §8, §9 | Old test IDs, old cut order; event rules "not yet confirmed" | New checklist and cut order; the rules are now known | Medium |
| `.claude/skills/project-guardrails` | Section index of 3.2.5, old *Never cut* list | New index and list | Medium |
| `.claude/skills/aws-serverless` | Built around leases, freeze, recovery and Bedrock | Two functions and the rules in design §8 | **Rewrite**, much shorter |
| `.claude/skills/recipe-evidence-pipeline` | Lexicons, G-A to G-N, translations, keyframes | Design §9 | **Rewrite**, much shorter |
| `.claude/skills/security-hardening` | Old roles, limits and alarms | Design §14 and §15.1, and tests SP-01 to SP-09 | Medium |
| `.claude/skills/testing-and-debugging` | Q, G, L, F, R and X test IDs | The new test IDs. Keep its honesty rules | Medium |
| `.claude/skills/frontend-quality` | Stage labels, recovery notice, retry, visual evidence; the demo code in `sessionStorage` | Design §7. The demo code is typed in each time | Medium |
| `.claude/skills/session-handoff` | Refers to 3.2.5 by section | Change the references | Small |
| `.claude/agents/aws-architecture-researcher` | Checks against 3.2.5 and its mechanisms | Point at the new design, or don't use it this week | Small |
| `.claude/agents/aws-security-specialist` | Checks five roles and old limits | The same | Small |
| `HANDOFF.md` | Describes 3.2.14 as the newest proposal | Update at the next handoff | Small |

**Recommendation:** rewrite `CLAUDE.md` first, in about 30 minutes of D1.1. For the skills, the cheapest safe step is to add one line at the top of each: "`DESIGN_HACKATHON.md` wins over this file." The two full rewrites can wait, or those two skills can be removed. A wrong skill is worse than none.

---

## 10. What was checked, and what wasn't

**Done on 17 December**
- Read the PRD, all of 3.2.16, `CLAUDE.md`, `HANDOFF.md` and the project guardrails, and searched the other skills and agents for conflicts. There's no source code or infrastructure file in the repository.
- Asked AWS read-only questions with the existing `andaaz-dev` user. **Every service refused.** Nothing was created.
- Read the official AWS, Google and event pages listed in the design's Appendix A.
- Compared the three new files with each other by script: section references, test IDs, counts, and schedule sums.

**Not done**
- No deployment, no Transcribe job, no Gemini request, and no application code.
- No test has passed. One, AW-01, has a first result: FAIL.

**The biggest open risks**
1. `andaaz-dev` has no rights. Only you can fix that.
2. Transcribe's access to the bucket is unproven, and AWS's pages conflict. There's no second way to get the transcript.
3. No test clip exists, so nothing can be transcribed yet.
4. Whether this account and project get usable Gemini limits is unknown.
5. Hinglish quality is unknown. The demo may have to lead with English.

---

## 11. Corrections of 17 December 2026

A review found mistakes and gaps in the three files. They were corrected in place. **Only documents changed.** The architecture is the same: two functions, one bucket, one table, one API, no new AWS service, the same five states and three routes. The design is still a proposal.

### 11.1 What changed, and why

| | Correction | Why | Design | Tests |
|---|---|---|---|---|
| A | Transcribe must write to `transcripts/{id}.json`. The step that let Transcribe keep the transcript and hand out a temporary link is gone; the old step D is now C. `COMPLETED` isn't taken as proof of a file | `build_recipe` reads only that key, so the old step C led nowhere | §8.2, §8.5, §13, §14.4 | AW-06 new; AW-02, AW-03 changed |
| B | No `PowerUserAccess`, and no IAM rights by name prefix. The administrator makes the roles by hand; `andaaz-dev` may only pass two exact roles to Lambda. The template has no roles | Whoever can create a role, attach any policy and pass it on can become administrator | §6, §14.3, §15.1, §15.2, H4 | SP-06 changed |
| C | A replaced video is noticed by comparing ETag and write time. The text says plainly that nothing prevents it | The risk was only "accepted" before | §8.4, §14.2, §20 | SP-09 new |
| D | Every build run owns the job through `run` and `run_owner`, and can save only while it does | A late run could have saved after a newer one. AWS documents that an event can also arrive twice | §4, §8.2, §8.6, §12.1 | FH-06 new; FH-03, FH-04 changed |
| E | The MP4 check names its bytes: `ftyp` at offset 4, a sensible box size, no MOV | "Its first bytes must be those of an MP4" was vague, and wrong if read as offset 0 | §8.4, §20 | SP-03, FH-02 changed |
| F | A failed *request* to AWS is kept apart from a failed *job*. Polling ends after 20 minutes. `TIMED_OUT` means that we stopped waiting | An error in our question could have been read as a failed transcription | §7.2, §8.1, §8.3, §8.7, §11, §13 | FH-07 new |
| G | Short pieces, long pauses and missing punctuation are defined. The source transcript is never changed | Splitting was described too simply | §9.2, §20 | CF-02 changed |
| H | The "don't" check is called what it is, a word list. Its known gaps are named, and the page says that it can miss something | The text sounded as if it always worked | §7.3, §9.4 (V6), §9.9, §20 | AI-09 new; CF-03 changed |
| I | The cook's word, the AI's tidied name, the AI's translation, the amount and what's missing are five separate things. New check V11 keeps numbers out of names | An exact copy proves the word, not its translation | §7.3, §9.4 (V11), §9.5, §9.10, §12.2, §20 | AI-10 new; AI-05 changed |
| J | A table says who deletes what, with which rights, and how it's checked. It's the administrator | The steps didn't say who, and the runtime roles can't delete | §14.6 | SP-08 changed |
| K | `store: false` is described as one setting, not as "nothing is kept" | Google says it keeps prompts and answers for 55 days for abuse monitoring | §9.3, §14.6 | AI-01 changed; a claim is ruled out in the checklist, §11 |
| L | Gemini counts as unproven until a gate on Day 1 passes. Nobody switches the model without your approval | A page in the documentation isn't a test with our key | §9.1, §9.3 | AI-01, AI-03 changed |

**New error codes:** `VIDEO_CHANGED`, `TRANSCRIPT_UNAVAILABLE`, `TRY_AGAIN`. **New fields:** `video_etag`, `video_written_at`, `run_owner` on the job; `name_kind` on an ingredient. Design §5, §10, §17, §18, §21 and the appendices were brought in line.

**Tests:** 37 before, 43 now. New: AW-06, AI-09, AI-10, SP-09, FH-06, FH-07, all required before the demo. Changed: CF-02, CF-03, AW-02, AW-03, AI-01, AI-03, AI-05, SP-03, SP-06, SP-08, FH-01, FH-02, FH-03, FH-04. None was removed, and no status changed. In the table of old 3.2.16 tests, the rows for IT-01, IT-03, IT-04, UT-15, UT-16 and FR-02 now point to new tests.

### 11.2 The price: less buffer
The corrections add 165 minutes, so the buffer falls from 7.2 to 4.4 hours. Saturday has only 35 minutes left. The review asked for tests, not for a smaller scope, so nothing was cut. **Dropping O1 now would give one hour back. That's your decision (H9).**

### 11.3 What these corrections don't settle

| State | What |
|---|---|
| **Documentation corrected** | The points A to L above |
| **Not implemented** | Everything. There's no code, template, role or policy |
| **Not tested** | Everything but AW-01, which failed before these corrections and hasn't been run again |
| **AWS behavior not verified** | Whether Transcribe can write to our bucket at all, and by which step of §14.4; what `TranscriptFileUri` looks like; whether the file is readable at once; whether the limited rights are enough to deploy; what the upload form does on a second upload |
| **Google behavior not verified** | Whether the model answers our key; whether our schema is accepted; whether `store: false` keeps requests out of the project's logs |

**Needs a person**
1. You, as administrator: choose the names, create the roles and the deploy policy (H4). The policies themselves aren't written yet. §15.1 says what must be in them.
2. You: decide on O1 (H9), and answer H1 to H8, which are still open.

**Risks that stay, and are accepted**
- A video replaced after the transcription doesn't change the recipe, but the play buttons would play the wrong one.
- Whoever holds `andaaz-dev`'s key can change the functions, and through them read the Gemini key.
- The "don't" check misses some warnings. English names can be wrong. Sentences can be split wrongly.
- A cut-off video passes the upload check, and only Transcribe finds out.
- AWS and Google may keep copies that we can't see or delete.

These corrections follow the request of 17 December and official pages saved on 16 and 17 December. No AWS or Google service was called for them.

---

## 12. Approval and update of 17 December 2026

**Approved by the user** ("Approve all"): (1) `DESIGN_HACKATHON.md` replaces `DESIGN(3.2.5).md`; (2) the five decisions of `RESEARCH_ISSUES_1-4.md`; (3) the amount fields `value_max`, `size`, `reason`; (4) dropping O1; (5) updating the design and checklist in place, with no new design version. The research copy named `RESEARCH_ISSUES_1-4(2).md` in the request is the repository's `RESEARCH_ISSUES_1-4.md`.

| Change | Was | Now | Design | Tests |
|---|---|---|---|---|
| Video integrity | Transcribe read the upload; a swap was noticed by ETag and write time | `start` copies to `videos/{id}.mp4` and checks, transcribes and plays only the copy. `VIDEO_CHANGED`, `video_etag`, `video_written_at` removed | §8.1, §8.4, §14.2 | SP-09 rewritten; SP-03, FH-03, FH-07 |
| Transcribe access | Steps A, B, then a separate role (C) | `api`'s rights. Step B adds only `s3:ListBucket`; otherwise stop and ask. No `iam:GetRole` for `andaaz-dev`. Deploy policy detached only after submission | §14.3, §14.4, §15.1 | AW-03, SP-06 |
| MP4 check | 12 bytes of the upload | 32 bytes of the copy, `ftyp` size a multiple of 4 and 8 bytes after it; the browser opens the file first | §7.1, §8.4 | SP-03, AW-04, FH-02 |
| Late runs | 120 s after dispatch | Claim within 75 s; replaced after 180 s; consistent read after a lost answer; page polls 22 minutes | §8.3, §8.6 | FH-04, FH-06, FH-07 |
| Amounts | Appendix A of 3.2.16 | Fixed rules in §9.5; test data in Appendix D of the research until D2.3, then `backend/tests/fixtures/amounts.json`. Three new fields | §9.5, §12.2 | AI-02 rewritten, AI-07 |
| O1 | Optional | Dropped. OP-01 is not applicable | §3, §9.7, §18 | OP-01 |

**Schedule:** 31.6 h planned → 32.75 h; buffer 4.4 h → 3.25 h. Friday is 5 minutes over.

**Instruction files:** `CLAUDE.md`, both agents, all seven skills and `HANDOFF.md` were synchronized with this design the same day, which closes §9. No application code was written, nothing was deployed and no test was run.

---

## 13. Approved fixes of 19 December 2026

**Approved by the user** ("Approve FX-01, 06, 04"), from `research/andaaz-research-review/FINAL_AUDIO_RECIPE_RESEARCH_AND_FIX_PLAN.md` §8. The other five fixes in that plan (FX-02, FX-03, FX-05, FX-07, FX-08) are **not** approved and were not built.

| Fix | Change | Design | Code | Tests |
|---|---|---|---|---|
| FX-01 | C1 deterministic recipe regression test with a model answer written by hand from the C1 reference; Transcribe language arguments pinned for `en` and `hi_mixed` | None | None | `test_c1_regression.py` (new); `test_api.py` |
| FX-06 | V7 now also covers time, heat and *done when* phrases. The detail stays as said; its sentence goes under *Please check* with `misheard`. Uses the existing field and code: no schema change | §9.4 V7 | `check.py` | `test_check.py`; AI-04 steps 7–8 |
| FX-04 | §9.5 rule 13: after a single fraction below 1, one *a/an* before a unit belongs to the fraction (*1/2 a cup*, *half a cup* = ½ cup) | §9.5 rule 13, test-data note | `amounts.py` | `test_amounts.py` (outside the Appendix D copy, whose 127 / 319 / 74 counts are unchanged); AI-02 step 4 |

**English C1 changes, both intended and both checked by `test_c1_regression.py`:**
- Peas "1/2 a cup" was `ambiguous, unclear`; it is now `stated` ½ cup. That matches the C1 reference.
- u2 gets a *Please check* `misheard` entry, because "medium" is at 0.594. **The reference confirms "medium", so this is a known false alarm** of keeping the 0.6 rule.

Nothing else in C1 changes.

**Not changed:** the 0.6 threshold; segmentation (D-10); the word lists; the Transcribe settings; the Gemini request; the schema; the frontend; AWS. Offline suite: 122 passed (93 earlier tests unchanged, 29 new). Checklist statuses stay NOT RUN: a PASS needs evidence saved outside the repository.

**Not yet verified:** whether the React page shows a *Please check* entry for a sentence that is inside a step *(verify before the demo)*.

---

## 14. Approved FX-02 diagnostic logging (19 December 2026)

**Approved by the user** (FX-02 from `research/andaaz-research-review/FINAL_AUDIO_RECIPE_RESEARCH_AND_FIX_PLAN.md`). **FX-03, FX-05, FX-07, FX-08 remain not implemented.**

- **Implementation (`gemini.py`, `check.py`, `build_recipe.py`):**
  - Added separate `code="ai_diag"` metadata-only logging for Run 1 AI attempts (preserving existing operational/fallback events and M4 test expectations).
  - Added closed fixed `v1_code` classifications propagated through `GeminiError` / `ValidationError` (never derived from exception text or raw model output).
  - Extracted exact `SYSTEM_INSTRUCTION` constant (unchanged) and computed 12-hex `PROMPT_SHA256 = "2c210fbf857d"`; added manually maintained `CODE_VERSION = "h1-fx02"`.
  - Added `check_and_build_recipe_with_stats()` with `drop_v3`, `drop_v4`, `drop_v6`, `drop_v11` counters while preserving `check_and_build_recipe()`'s original return contract.
- **No recipe-generation or architecture changes:** V1–V11 validation rules, Gemini prompt content, model, sampling, retries, `template.yaml`, frontend, and AWS deployment are unchanged.
- **Test & review status (historical initial sync):** Reported offline run (`PYTHONDONTWRITEBYTECODE=1 python -B -m pytest backend/tests -p no:cacheprovider -v`): `132 passed, 0 failed, 0 skipped` (adding `test_FX02_T09a_diagnostic_counts_and_versions` and `test_FX02_T09b_no_text_leakage_and_closed_v1_code`; M4 assertions retained). Initial source review verdict: `PASS WITH CONDITIONS — implementation review complete` (not independently rerun at that time; not deployed).
- **Independent test verification (19 December 2026):** **`PASS — independent test verification complete`**. Independently rerun on Windows (`win32`), Python `3.14.7`, pytest `9.1.1` with `PYTHONDONTWRITEBYTECODE=1 python -B -m pytest backend/tests -p no:cacheprovider -v`: **`132 collected, 132 passed, 0 failed, 0 skipped, 0 errors, 0 pytest warnings` in `0.43 s`**. Verified `PROMPT_SHA256 = "2c210fbf857d"` against `build_request_payload(...)["system_instruction"]`, `CODE_VERSION = "h1-fx02"`, single `code="ai_diag"` event per Run 1 AI attempt, `drop_v3/v4/v6/v11` (amount-only rejection does not increment `drop_v4`), and preserved `check_and_build_recipe()` contract. *Minor test-breadth qualification:* `T-09b` directly exercises four of the eight V1 failure codes (`json`, `status`, `unknown_id`, `schema`); the remaining four (`duplicate_id`, `invalid_kind`, `no_output`, `unexpected`) were verified through source inspection (not a known implementation defect). Not deployed.

---

## 15. Approved FX-05 V9 missing completion-endpoint detection (19 December 2026)

**Approved by the user** (FX-05 Option A + `DESIGN_HACKATHON.md` §9.4 V9 wording update). **FX-03, FX-07, FX-08 remain not implemented.**

- **Implementation (`backend/check.py`, `DESIGN_HACKATHON.md` §9.4, `backend/tests/test_check.py`):**
  - Added V9 `done_when` check over `non_v6_sents` using `END_POINT_PHRASES`, `normalize_text(...)`, and `_match_whole_phrase(...)` when `details_out["done_when"]["status"] == "not_stated"`, setting `{"status": "maybe_missed"}` (no new schema fields, no invented endpoint text, no `words.py` changes).
  - Updated `DESIGN_HACKATHON.md` §9.4 V9 wording to `"a time, heat, end-point or amount word"`.
  - Added `test_FX05_T05a`–`T05e` in `backend/tests/test_check.py`.
- **Known semantic limitation & pre-existing V6 note:** `jab tak` can occasionally mean "while/as long as" rather than a completion endpoint, so Option A may emit a conservative non-destructive `maybe_missed` flag in such cases. Separately, a pre-existing V6 regex limitation (`_strip_endpoint_clause` handles Romanized `na`, not `nahi`) causes `"jab tak ... nahi"` to be V6-flagged and skipped by V9 (outside FX-05 scope).
- **Offline test & independent review status (19 December 2026):** **`PASS WITH CONDITIONS`** (independently reviewed, read-only; no confirmed FX-05 defects). `T-05a`–`T-05e` independently verified; full offline suite (`PYTHONDONTWRITEBYTECODE=1 python -B -m pytest backend/tests -p no:cacheprovider -v`) independently reproduced **`137 passed, 0 failed, 0 skipped, 0 errors, 0 pytest warnings` in `0.47 s`**. `DESIGN_HACKATHON.md` §9.4 wording matches implementation. Deployment: **NOT DONE**; frontend rendering of `done_when.maybe_missed`: **UNVERIFIED** (no frontend code in repo).

---

## 16. Approved FX-07 step & within-step sentence ordering (19 December 2026)

**Approved by the user** (FX-07 / P-36 from `research/andaaz-research-review/FINAL_AUDIO_RECIPE_RESEARCH_AND_FIX_PLAN.md`). **FX-03 and FX-08 remain not implemented.**

- **Implementation (`backend/check.py`, `backend/tests/test_check.py`):**
  - `check_and_build_recipe_with_stats()` now sorts steps by `min(sent_order[sid] for sid in st["sentences"])`, sorts `step_sids` by `sent_order[sid]`, and computes step `start` / `end` defensively via `min(s["start"] ...)` and `max(s["end"] ...)`.
  - Ingredient `step` numbers are assigned inside the post-sort `enumerate(sorted_raw_steps, start=1)` loop, so ingredients in re-sorted steps automatically carry the final `step` number.
  - Added `test_FX07_T07a`–`T07d` in `backend/tests/test_check.py`.
- **Unchanged:** Non-contiguous steps remain allowed; V1–V11 validation rules, Gemini prompt/schema, `words.py`, `transcript.py`, `amounts.py`, and `0.6` threshold are unchanged.
- **Offline test & independent verification status (19 December 2026):** **FX-07: `PASS — independent verification complete. Not deployed.`** Helium independently reviewed `backend/check.py` and `backend/tests/test_check.py`, verified `T-07a`–`T07d`, step ordering, sentence ordering, timestamps, ingredient step numbering, edge-case probes, and FX-01/02/04/05/06 + V6–V9 compatibility, and independently reproduced `PYTHONDONTWRITEBYTECODE=1 python -B -m pytest backend/tests -p no:cacheprovider -v` → **`141 collected, 141 passed, 0 failed, 0 skipped, 0 errors, 0 pytest warnings` in `0.62 s`**. No confirmed FX-07 defects; no AWS/Gemini/Transcribe calls; no deployment, staging, commit, or push.

---

## 17. Approved FX-08 additional time/heat detail flagging (19 December 2026)

**Approved by the user** (FX-08 / P-40 from `research/andaaz-research-review/FINAL_AUDIO_RECIPE_RESEARCH_AND_FIX_PLAN.md`, scoped to `time` and `heat` only). **FX-03 remains not implemented.**

- **Implementation (`backend/check.py`, `backend/tests/test_check.py`):**
  - Inside `check_and_build_recipe_with_stats()`, after keeping the first valid detail (`details_out[kind]["status"] == "not_stated"`) with FX-06 confidence checking, added `elif kind in ("time", "heat"):` to emit `{"sentence": sid, "reason": "maybe_missed"}` via `seen_please_check` when a subsequent valid `time` or `heat` detail is not an exact duplicate (`heard` and `sentence` both matching the retained detail).
  - Invalid candidates rejected by V3/V4/V5/V6 continue to be filtered earlier without triggering FX-08 flags; `drop_v3/v4/v6/v11`, `done_when`, schema, and prompts are unchanged.
  - Added `test_FX08_T08a`–`T08f` in `backend/tests/test_check.py`.
- **Offline test & verification status:** Independent verification completed (`time` and `heat` only; `done_when` unchanged; first valid detail and FX-06 confidence handling preserved; V3/V4/V5/V6 guards run before FX-08; exact duplicates suppressed; Run B defect reproduced and corrected behaviour verified; `test_FX08_T08a`–`T08f` reviewed). Full offline suite independently reproduced (`PYTHONDONTWRITEBYTECODE=1 python -B -m pytest backend/tests -p no:cacheprovider -v`) → **`147 collected, 147 passed, 0 failed, 0 skipped, 0 warnings` in `0.51 s`** (an initial failed test run was caused by a missing test-local import in `T-08c`, corrected without changing production code or weakening assertions). **FX-08: `PASS — Independent verification complete; 147/147 offline tests passed; NOT DEPLOYED.`** (Offline implementation & regression verification: `PASS`; frontend visibility: `UNVERIFIED`; AWS deployment: `NOT DEPLOYED`.)
