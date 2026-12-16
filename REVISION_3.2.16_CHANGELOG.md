# Changelog: revision 3.2.16

**PROPOSED — AWAITING REVIEW.** Nothing here is approved, implemented, deployed or tested. `DESIGN(3.2.5).md` stays authoritative.

| | |
|---|---|
| Date | 2026-12-16 |
| Compared with | `DESIGN(3.2.15).md`, an unapproved proposal |
| Files added | `DESIGN(3.2.16).md`, this file, `DESIGN_3.2.16_VERIFICATION_CHECKLIST.md` |
| Files changed | None. Earlier designs, `CLAUDE.md`, agents and skills are untouched |

This is a targeted correction. Section numbers (§) are in 3.2.16. "Verification" names tests in the checklist. **All of them are NOT RUN.**

## 1. Overview

| # | Change | Severity of the old problem |
|---|---|---|
| 1 | Transcribe is never trusted on a Lambda role; a dedicated minimal role instead | HIGH |
| 2 | Passing a role and queueing are separate things; `QUEUED` is handled | MEDIUM |
| 3 | Temporary files: own directory, sweep first, fail closed | HIGH |
| 4 | Four classes of deletion; temporary files in the purge report | MEDIUM |
| 5 | The purge deletes inputs before it waits for Transcribe | MEDIUM |
| 6 | The environment purge has an owner, deadlines, a calendar, escalation and evidence | HIGH |
| 7 | Every P0 test is costed; the schedule is rebuilt and the conflict stated | HIGH |
| 8 | Small corrections found on the way | MEDIUM to LOW |

## 2. Each change

### 1. Transcribe is never trusted on a Lambda role (O39, CH8)
- **Before:** if the caller's rights weren't enough, the next level added `transcribe.amazonaws.com` to the trust policy of `start_transcription`'s role.
- **Problem:** that role also has database, parameter, upload and Transcribe rights. Transcribe would have got all of them.
- **Change:** a new ladder. L0: the caller's existing rights. L1: one bucket-level action on our bucket, and only the one that the error names. L2: a dedicated role with two S3 rights, passed without a queue. L3: the same with a queue. L4: a dedicated calling role. Exact policies, trust conditions and `iam:PassRole` are written out. A table says who reads and who writes at each level, and what's UNVERIFIED (§17.2, §17.3).
- **Reason:** a trust policy gives the trusted service everything the role can do.
- **Risk accepted:** AWS's pages conflict, and none says who writes the output when a role is passed. Only a deployed test can settle it. If no level works, the project stops.
- **Verification:** IT-03, ST-04, IT-01.

### 2. Queueing (O39)
- **Before:** "a data access role needs job queueing". Recovery and purge didn't mention `QUEUED`.
- **Problem:** AWS's page says the two fields must be sent together, but the queueing field can be `false`. And a queued job could have outlasted a deadline or blocked a purge with no stated behavior.
- **Change:** L2 passes a role without a queue. For L3: waiting counts towards the 60 minutes, the job stays `TRANSCRIBING`, a retry adopts the same job, a late transcript isn't read, and the purge waits and raises an alarm. No new job status (§10, §15.1, §15.4, §16.3).
- **Reason:** every status that Transcribe can return needs a defined result.
- **Risk accepted:** a queue can't be brought about in our account, so it's tested with stubs only. Whether a queued job can be deleted is UNVERIFIED.
- **Verification:** UT-18, FR-19.

### 3. Temporary files in Lambda
- **Before:** each run deleted its files in a `finally` block; "then AWS".
- **Problem:** `finally` doesn't run after a timeout, a killed process or a memory failure. AWS documents that `/tmp` survives the reset and that environments are reused. The next job could have met an earlier job's video.
- **Change:** one module owns `/tmp`. A new directory per run; a sweep before anything else in every run of the two functions that write files; no file is ever reused; cleanup before the final status. If the sweep fails, the run does nothing and raises an error. If the last cleanup fails, the result stands and is marked. The vision time budget has 5 s for the sweep: 500 of 600 s (§8.1, §9.3, §13.2, §16.4).
- **Reason:** only code that runs at the start of the next invocation can be relied on after a crash.
- **Risk accepted:** the files of a crashed run can stay for an unknown time, and nobody can check. Synthetic content only.
- **Verification:** UT-19, FR-21.

### 4. Four classes of deletion (O33, O35)
- **Before:** one list, with "can't be checked" for temporary files.
- **Problem:** confirmed deletion, best effort and provider copies stood side by side.
- **Change:** A: confirmed project-controlled deletion. B: best-effort temporary cleanup. C: provider-controlled retention. D: internal copies that can't be verified. Each store is in a class. A job's report says `temp_files: confirmed` or `not_confirmed`. `DATA_DELETED` covers class A of one job; `FULLY_PURGED` covers class A of the project, and is always written with its scope (§19.1, §21.2–§21.4).
- **Reason:** we may only say "deleted" where we looked afterwards.
- **Risk accepted:** `DATA_DELETED` can be set while temporary files are unconfirmed, because no retry could fix that. The report shows it.
- **Verification:** FR-11, FR-14, FR-20.

### 5. Inputs are deleted first
- **Before:** the purge dealt with Transcribe first and the files afterwards.
- **Problem:** a running or queued job could have kept the video in the bucket.
- **Change:** uploads, sources and results go at once. The transcript goes after the Transcribe job has ended (§21.3).
- **Reason:** the most sensitive object shouldn't wait for the slowest service.
- **Risk accepted:** a job that loses its source will probably fail. That's fine in a purge.
- **Verification:** FR-19.

### 6. The environment purge (O50)
- **Before:** "due by the earliest `purge_by`", by "the operator".
- **Problem:** no name, no planned time, no reminder apart from an alarm, no plan for a failure, and no list of evidence.
- **Change:** a named owner; a planned run on 22 December, 10:00; a hard deadline; six calendar entries; five escalation steps; evidence for each of the 12 rows. `jobs` stays off until the calendar entries exist (§21.5–§21.7, §25.4).
- **Reason:** a duty without a person and a time is easily missed.
- **Risk accepted:** one owner and no deputy.
- **Verification:** FR-20; the checklist's section 7.2.

### 7. Tests and the four-day plan (O51)
- **Before:** 57 P0 tests; 4.75 hours of testing and 2.25 hours of AWS verification; 40 hours in all.
- **Problem:** the tests that must run before the submission need about 19 hours. With the building work, that's 45.9 hours against 40, with no buffer.
- **Change:** all 59 P0 tests have a place, a time, a setup, a slot and "blocks the MVP: yes or no". Proposed: no text agent in the plan, a plainer interface, 40 ingredients, the sample only if time is left, five tests after the submission, and 11-hour days. That's 41.75 of 44 hours. The MVP gate moves from Saturday 18:00 to Sunday 13:00 (§26).
- **Reason:** the brief asks for the real conflict and an honest adjustment.
- **Risk accepted:** a 5% buffer, no slack on Sunday morning, and a submission without generative AI. The user has to agree.
- **Verification:** none in advance. The daily gates show it.

### 8. Small corrections

| Before | Problem | Now | Verification |
|---|---|---|---|
| Alarm A3 built on Day 4 | FR-14 needs it on Day 3 | Built on Friday (§26.5) | FR-14 |
| Two registered files, at most 10 jobs each | The tests need about 35 jobs | Three or four more short clips (§26.3) | — |
| "Every P0 test has a result" before the demo | Five of them now come later | MVP-blocking tests need PASS; all others are named (§24, §25.4, §33) | — |
| "Rare parser forms" in the cut order | UT-01 tests every form, so a cut would fail a P0 test | Removed from the cut order (§26.9) | UT-01 |
| Videos made from 15 December | The planned purge could have come after the hard deadline | From 16 December, 10:00 (§21.1) | UT-16 |
| ST-06 sets the job counter to 29 | Nothing put it back, so the rest of the day would have been blocked | It's put back | ST-06 |

### 9. Repairs made in place, 16 December, evening

Made directly in the three 3.2.16 files. No new revision. **All 77 tests are still NOT RUN.** Where this section differs from sections 1–8, this section is right.

| # | Problem | Repair | Where |
|---|---|---|---|
| R1 | "Every P0 test must pass" stood next to nine that needn't | Four categories: A 52, B 6, C 17, D 2. Definitions of "MVP tested", "demo-ready" and "submission-ready" | §24, §25.4, §26.7, §33; checklist 1, 4, 5.3, 8 |
| R2 | FR-10 and E2E-06 were called non-blocking, though recovery, deletion and the final build rest on them | Moved to A | The same |
| R3 | E2E-07 counted as core, but the sample is optional | Moved to C. The core has 58 P0 tests, not 59 | §24, §26.1; checklist 4.5, 4.7 |
| R4 | The schedule had no time for debugging or failed tests | Said plainly: about 50 hours, so "MVP tested" is unlikely at submission. **The schedule itself isn't rebuilt yet** | §26.2, N7 |
| R5 | A completed job at L0 or L1 was taken as proof of whose rights were used | A negative control, and a note on what's only inferred | §17.3; IT-03 |
| R6 | L4 was described as giving Transcribe only S3 rights | It would also get `StartTranscriptionJob` for our bucket. Stated | §17.3; checklist 8 |
| R7 | FR-21 changed the configuration between the crash and the next run, which may replace the environment it wants to observe | The crash switch names one job | §24; FR-21 |

**This repair pass isn't complete.** Not done yet: a schedule that really fits, with the tests and claims it drops; the temporary-file states and purge report; the retention table per store; the full review of N1–N26; clearer decision texts in §31.2; and the final review of all three files.

## 3. Unchanged
The five functions, the services, the API, the job statuses, the admission check, the hash-bound upload, the evidence rules (§14), the sentence contract (§12.3), `recipe.json` version 5 and the quantity parser (Appendix A). In Appendix B only the size of the starter ingredient list changed.

## 4. Decisions
New: O50 (owner and timing of the environment purge), O51 (scope and schedule). Changed wording: O31, O39, O16. Everything else in §31.2 is still open. **None has been made.**

## 5. What this revision doesn't do
- It doesn't test anything. All 77 tests are NOT RUN.
- It doesn't remove the three blockers in §32.2: no approval, no test videos, and Transcribe's access unproven.
- It doesn't prove that the plan works. Every hour is an estimate.
- It doesn't approve itself.
