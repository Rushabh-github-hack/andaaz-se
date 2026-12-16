# Changelog: revision 3.2.15

**PROPOSED — AWAITING REVIEW.** Nothing here is approved, implemented, deployed or tested. `DESIGN(3.2.5).md` stays authoritative.

| | |
|---|---|
| Date | 2026-12-16 |
| Compared with | `DESIGN(3.2.14).md`, an unapproved proposal |
| Files added | `DESIGN(3.2.15).md`, this file, `DESIGN_3.2.15_VERIFICATION_CHECKLIST.md` |
| Files changed | None. Earlier designs, `CLAUDE.md`, agents and skills are untouched |

Section numbers (§) are in 3.2.15 unless marked otherwise. "Verification" names tests in the checklist. **All of them are NOT RUN.** Where a change also differs from the approved 3.2.5, the CH number in §1.4 is given.

## 1. Overview

| # | Change | Issue | Severity of the old problem |
|---|---|---|---|
| 1 | An existing Transcribe job is verified before it's accepted | O38 | BLOCKER |
| 2 | Transcribe's access: smallest first, tested first | O39 | BLOCKER until tested |
| 3 | The vision stage has a time budget that fits | O37 | HIGH |
| 4 | Job records no longer expire before their files are deleted | O35, O38 | HIGH |
| 5 | A tracked, retried and alarmed purge, in two levels | O35 | HIGH |
| 6 | The frozen source is a hash-checked, create-only write | O36 | HIGH |
| 7 | API Gateway with throttling in front of the public function | O41 | HIGH |
| 8 | The seven days start when the content was made | O35 | MEDIUM |
| 9 | The upload link works only for the registered bytes | O32, O36 | MEDIUM |
| 10 | One parameter per registered file; several jobs per file | O32, O35 | MEDIUM |
| 11 | Leases: a defined owner, and lost replies handled | O38 | MEDIUM |
| 12 | The ceiling on Gemini requests is enforced | O34, O37 | MEDIUM |
| 13 | The sentence-ID contract is written out | O34 | MEDIUM |
| 14 | Provider retention inventory | O33 | MEDIUM |
| 15 | Monitoring covers stuck work and the purge | O40 | MEDIUM |
| 16 | Job token: 24 hours, limits written down | O42 | LOW |
| 17 | Shutdown steps, for emergencies and after the demo | O41 | MEDIUM |
| 18 | A more honest four-day plan | §8 of the brief | HIGH |
| 19 | Evidence sorted into four kinds | §6 of the brief | MEDIUM |
| 20 | Small corrections | — | LOW |

## 2. Each change

### 1. An existing Transcribe job is verified before it's accepted (O38)
- **Before:** if Transcribe said the job name already existed, `start_transcription` went on as if it had started the job itself.
- **Problem:** a name shows only that some job has it. The job could have failed, or could point at another file. The role also lacked `transcribe:GetTranscriptionJob`, so it couldn't have checked.
- **Change:** the intent is saved before the start. An existing job is then compared by name, source, language, output and creation time, and by status. A mismatch ends the job. `recover_jobs` uses the same check (§16.3). The permission is added (§17.2).
- **Reason:** recovery must not turn an unknown state into a success.
- **Risk accepted:** the check shows the job is ours. It doesn't show which bytes it read.
- **Verification:** UT-18, FR-12, FR-13.

### 2. Transcribe's access: smallest first, tested first (O39)
- **Before:** the design assumed that the caller's permissions were enough, marked "(verify)" in a table. The test came after the admission code.
- **Problem:** AWS's own pages conflict. One says Transcribe uses the caller's permissions. Another says the caller needs a trust policy for Transcribe, and shows `s3:ListBucket`. If the assumption is wrong, nothing works.
- **Change:** four levels, from the caller's role alone to a separate service role, each with its added risk. The test is the first integration work on Day 1, with a stop rule at 13:00 (§17.3, §26.2).
- **Reason:** only a deployed test can settle it, so it must come before anything is built on top.
- **Risk accepted:** if a higher level is needed, the role gets wider than shown here.
- **Verification:** IT-03, then IT-01.

### 3. The vision stage has a time budget that fits (O37, CH3)
- **Before:** up to 6 steps with 3 frames each, 20 s per frame and 60 s per model run. A step could start with 90 s left.
- **Problem:** the worst case was 720 s, plus 75 s for text, against a 600 s timeout. One step could take 120 s, more than its own start threshold.
- **Change:** 4 steps with 2 frames each, 10 s per frame, 40 s per model run: 495 s at worst, with everything before it. A 60 s reserve. Start thresholds above each piece's worst case. Each step is saved on its own, and nothing is merged at the end (§13.2).
- **Reason:** a stage must be able to finish, or stop, inside its limit.
- **Risk accepted:** fewer frames. The numbers are estimates. Vision isn't expected to ship.
- **Verification:** UT-17, FR-16, FR-17.

### 4. Job records no longer expire before their files are deleted
- **Before:** DynamoDB's automatic expiry was set to 5 days for every accepted job.
- **Problem:** once the record is gone, nothing knows which files, Transcribe jobs and deadlines belonged to it. The purge was planned for day 6.
- **Change:** automatic expiry only for jobs without an upload and for counters. The purge removes the rest and leaves a ledger line (§15.4).
- **Reason:** you can't prove the deletion of something you've lost track of.
- **Risk accepted:** records stay if nobody does the environment purge. An alarm asks for it.
- **Verification:** UT-15, FR-11, FR-20.

### 5. A tracked, retried and alarmed purge, in two levels (O35, CH12)
- **Before:** a list of manual steps, done once for the whole stack.
- **Problem:** no record per job, no retry, no alarm, and no way to notice a partial failure.
- **Change:** a fifth Lambda, `purge`, deletes one job's data, checks that nothing is left and reports per store. It's started by `recover_jobs` 24 hours before the deadline. Failures are retried, then raised. The environment purge stays manual, with twelve checked rows. `DATA_DELETED` is kept apart from `FULLY_PURGED` (§21).
- **Reason:** a deletion duty needs the same care as processing.
- **Risk accepted:** one more function and about 2 hours of work. It shares the schedule with recovery. If it isn't ready by 11:00 on Day 3, the steps are done by hand.
- **Verification:** FR-11, FR-14, FR-15, FR-19, FR-20.

### 6. The frozen source is a hash-checked, create-only write (O36, CH7)
- **Before:** `CopyObject` from `uploads/` to `sources/`, with conditions.
- **Problem:** a bucket policy that enforces create-only makes `CopyObject` fail, so S3 couldn't enforce it. The copy could also need object-annotation permissions that weren't listed. That gap had been found in the earlier A13 review and was lost in 3.2.14.
- **Change:** the function downloads the upload, hashes it, and writes those same bytes with the registered checksum and `If-None-Match`. The bucket policy now requires that header. Writing and deleting sources are rights of two different roles (§9.3, §17.4, §20).
- **Reason:** the bytes checked are the bytes stored, and S3 enforces it.
- **Risk accepted:** up to 200 MB passes through Lambda. An administrator can still change everything. Exactly which bytes Transcribe read still can't be proven.
- **Verification:** IT-02, IT-07, ST-11, FR-02, FR-03, FR-04.

### 7. API Gateway with throttling in front of the public function (O41, CH10, CH14)
- **Before:** a public Function URL. The cap of 30 jobs a day was the main protection.
- **Problem:** a job quota doesn't limit requests. Every request ran a Lambda that shared its capacity with the workers.
- **Change:** an HTTP API with throttling. WAF, a REST API and per-address counters were considered and rejected or deferred, with reasons. The leftover risk, its cost and the response are written down (§17.5).
- **Reason:** it's the cheapest control that acts before Lambda runs.
- **Risk accepted:** AWS calls these limits targets, not guarantees. They're shared, so a flood can still lock out real users.
- **Verification:** ST-12, ST-06, IT-06.

### 8. The seven days start when the content was made (O35)
- **Before:** the clock started at the first upload to the stack.
- **Problem:** content made earlier could be kept for longer than seven days. It also differed from the approved rule U1 and from the brief.
- **Change:** T0 is when the earliest non-public input was made or obtained. An earlier end of permission or licence wins. Work stops 26 hours before the deadline (§21.1).
- **Reason:** the duty is about the content's age, not about when we happened to upload it.
- **Risk accepted:** the operator enters T0 by hand, and the system can't check it. Videos made before 15 December could expire during the event.
- **Verification:** UT-16.

### 9. The upload link works only for the registered bytes (O32, O36, CH15)
- **Before:** a presigned POST that accepted any file. An unregistered one was stored and read, then refused.
- **Problem:** private content could reach our bucket before any check.
- **Change:** the browser sends the file's hash first. An unknown hash is refused with nothing uploaded. Otherwise S3 gets a signed checksum and refuses other bytes. The check after the upload stays, and it's the one that counts (§9.2, §18.6). This brings back an idea (O28) that earlier revisions left out of the MVP.
- **Reason:** the cheapest way not to hold content is not to accept it.
- **Risk accepted:** untested in a browser. If it doesn't work within 45 minutes, the old method returns, with its weakness, and that's recorded.
- **Verification:** IT-13, ST-01, ST-03, ST-15.

### 10. One parameter per registered file; several jobs per file (O32, O35)
- **Before:** one parameter held the switches and all files. One job per file.
- **Problem:** one mistake stopped everything. Old hashes stayed in the shared history. Every rehearsal needed a new manual entry.
- **Change:** one parameter per file, with size, duration, T0, rights expiry and `max_jobs` (1–10). Deleting it removes its history (§18.3, §18.4).
- **Reason:** each file can then be refused, limited and purged on its own.
- **Risk accepted:** a file can be processed up to 10 times. One person still registers and approves.
- **Verification:** UT-11, ST-02, ST-06, FR-15.

### 11. Leases: a defined owner, and lost replies handled (O38)
- **Before:** "the lease owner is this run", without saying what identifies a run. Two Lambda retries for `start_transcription`.
- **Problem:** a retried event could have been taken for the first one, if the request ID were used. A claim whose reply was lost looked like someone else's. Lambda's retries came while the lease was still held.
- **Change:** a new random ID per run. The old item is returned with a failed condition, so a run can recognize its own claim. Lambda's retries are 0 everywhere, and recovery does the retrying. All transitions, idempotency guards and crash windows are listed (§15, §16.4).
- **Reason:** these are the cases where duplicate work starts.
- **Risk accepted:** after a crash, a job waits for its lease to end: about 5 to 12 minutes.
- **Verification:** UT-15, FR-01, FR-04, FR-05, FR-08.

### 12. The ceiling on Gemini requests is enforced (O34, O37)
- **Before:** "2 per run until a test measures it".
- **Problem:** a measured number isn't a limit. Strands and the Google library each have their own retries.
- **Change:** our own HTTP transport counts requests and refuses the third. The other retries are switched off as well. At most 2 for text and 8 for vision per job (§12.4).
- **Reason:** one place, under our control, sees every request.
- **Risk accepted:** it relies on library behavior that was read in the source of two pinned versions and not run.
- **Verification:** IT-10, IT-08.

### 13. The sentence-ID contract is written out (O34, CH2)
- **Before:** the rules were spread over three sections, and a left-out sentence wasn't clearly defined.
- **Problem:** unclear cases invite guesses in code.
- **Change:** one table covers how IDs are made, the schema, and unknown, duplicate, missing, malformed and truncated answers, and how the recipe is rebuilt (§12.3).
- **Reason:** the transcript must stay the only source of truth.
- **Risk accepted:** one bad ID drops a whole, otherwise good answer. The code recipe stays.
- **Verification:** UT-02, UT-09, UT-12.

### 14. Provider retention inventory (O33)
- **Before:** a table of stores and a section about Google.
- **Problem:** it mixed what we delete with what providers keep, and left out some stores.
- **Change:** thirteen stores, each with data, place, owner, period, deletion, whether it can be checked, and the source. Unknowns are marked UNVERIFIED, with their consequence (§19).
- **Reason:** nobody can accept a risk they can't see.
- **Risk accepted:** none by this document. The user decides (O33). Transcribe's storage period wasn't found. Google states 55 days.
- **Verification:** ST-16, FR-20; the rest depends on provider statements.

### 15. Monitoring covers stuck work and the purge (O40, CH9)
- **Before:** two alarms on built-in metrics. A recovery run that skipped a job went unnoticed.
- **Problem:** the failures that matter most here are silent: stuck jobs and late deletions.
- **Change:** one health line a minute and four alarms. Every asked-for measure has a named source. Lines share the job ID (§22).
- **Reason:** no new service and about half an hour of work.
- **Risk accepted:** nobody watches at night. It depends on the schedule, which alarm A1 covers.
- **Verification:** FR-08, FR-10, FR-14, ST-12.

### 16. Job token: 24 hours, limits written down (O42)
- **Before:** valid until the job expired, 5 days. The demo code was also kept in `sessionStorage`.
- **Problem:** longer than a demo needs, and one more secret within reach of injected script.
- **Change:** 24 hours, a way to end it early, the demo code in memory only, and a Content Security Policy. Scope, theft and what production needs are described (§17.6).
- **Reason:** less to lose.
- **Risk accepted:** script running in the page could still read the token. This isn't a secure cookie.
- **Verification:** ST-05, ST-07, ST-13.

### 17. Shutdown steps, for emergencies and after the demo (O41)
- **Before:** a few lines among the AI switches.
- **Problem:** no order, no effect per step, and nothing for after the event.
- **Change:** two short runbooks. The purge keeps running during a shutdown (§25.5, §25.6).
- **Reason:** nobody plans well during an incident.
- **Risk accepted:** it can't recall requests already sent.
- **Verification:** ST-17.

### 18. A more honest four-day plan
- **Before:** 29.5 hours of core work, 3 for text, 3 for vision and 4.5 of buffer.
- **Problem:** the fixes above cost time, and vision was planned although it probably wouldn't fit.
- **Change:** 33.75 mandatory hours, 3 optional hours for text, and 3.25 of buffer. **Vision is out of the plan.** Tasks are marked as implementation, AWS verification, testing, demo or optional, with gates and stop rules (§26).
- **Reason:** a plan that hides the cost isn't useful.
- **Risk accepted:** the buffer is only about 10%. One bad half-day costs the text agent.
- **Verification:** none possible in advance. The Day-3 gate shows it.

### 19. Evidence sorted into four kinds
- **Before:** one register for everything.
- **Problem:** "documented" and "tested" could be confused at a glance.
- **Change:** documented, tested when deployed (empty today), specified, and unknown. Documented claims list what's still uncertain (§30).
- **Reason:** required by the brief, and it shows that nothing has been tested.
- **Risk accepted:** AWS and Google can change their pages.
- **Verification:** a reviewer can open each link.

### 20. Small corrections

| Before | Problem | Now | Reason | Risk accepted | Verification |
|---|---|---|---|---|---|
| MP4 and MOV | MOV isn't in AWS's list of batch formats | MP4 only (CH6) | Fewer surprises | MOV users must convert | UT-14 |
| `s3:ListBucket` for no role | The purge must prove that a prefix is empty | Only `purge` has it, and it can't read objects (CH8) | Proof of deletion | It can see job IDs | ST-04 |
| One vision file, written at the end | A crash lost finished steps | One file per step | Progress survives | A few more reads | FR-16 |
| No Region | Nothing to check against | `ap-south-1`, proposed (O48) | Near the user | Prices there not read | Day-1 check |
| Schedule role not described | Other schedules could have used it | Trust limited by account and schedule group | AWS's advice | — | FR-10 |
| Published material not discussed | `CLAUDE.md` has no exception for it | A decision for the user (O49) | Otherwise the submission breaks our own rule | — | FR-20 |

## 3. Unchanged
Transcript processing (§11), evidence rules (§14), the quantity parser (Appendix A) and the lexicon (Appendix B) are copied from 3.2.14 word for word. The priority order, the non-goals and `recipe.json` version 5 are also the same.

## 4. New and changed decisions
New: O45 (API Gateway), O46 (`purge`), O47 (hash-bound upload), O48 (Region), O49 (published material). Asked again with new content: O31–O42. Still open: O7, O9, O16, O17, O19, O21, O22, O43, O44. **None has been made.** The list is in §31.2.

## 5. What this revision doesn't do
- It doesn't test anything, and it doesn't turn any open question into a fact.
- It doesn't remove the three blockers in §32.2: no approval, no test videos, and Transcribe's access unproven.
- It doesn't approve itself.
