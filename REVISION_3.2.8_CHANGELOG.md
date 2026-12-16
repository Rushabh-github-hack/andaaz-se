# Revision 3.2.8 changelog — approved decisions on retention, test videos and cutoff

- **Previous revision:** `DESIGN(3.2.7).md` (proposed, never approved as a whole)
- **New revision:** `DESIGN(3.2.8).md`
- **Status: PROPOSED.** `DESIGN(3.2.5).md` stays authoritative until the user approves 3.2.8. Creating it doesn't authorize implementation.
- Documentation only. No code, infrastructure, IAM policy or AWS resource was changed, and no AWS command was run.

## 1. Decision implementation summary

| Decision | What was incorporated | Where |
|---|---|---|
| D2 | 31 March 2027 long-stop when there's no clearly defined end; a longer official requirement overrides it | §12.10 Consent record, §18 |
| D3 | Public video: synthetic or non-participant material only. Testing: real cooking videos allowed with permission or reuse rights; synthetic is supplementary | §6.1, §12.5, §12.10, §15, §17.2 |
| D4 | No participant phrases as permanent test data; synthetic rows authored independently | §6.5, §12.10 |
| D5 | Closed list of five exemptions; consent record kept under P3 | §12.10, §12.5 |
| D6 | Per-service, per-model, per-Region verification before participant data is sent; alternative rather than longer retention | §12.10, §17.3, §17.4 |
| C1 | `PURGE_DEADLINE`: no new jobs or uploads, `404` after it, `expires_at` and media URLs capped | §5.2, §10, §11, §12.1, §12.9, §12.11, §14, §15 |
| C2 | No sensitive traceback or error contents; no job ID or IP hash in metric dimensions; unhandled errors to be verified | §12.6, §12.11, §17 |

Preserved unchanged: non-family participants only; only synthetic fixtures committed; deletion within seven days of recording; no participant material in the public video; consent kept through judging and a 30-day (or longer) dispute period; 5-day and 3-day backstops; all project-controlled copies in scope.

## 2. Changes from 3.2.7, by section

| Section | Change | Reason |
|---|---|---|
| Header, §0.12 (new), §0.11 | Revision number; change table; 3.2.7 marked superseded in part | History |
| §4.2, §4.4 | Note: no work after the cutoff (the worker rule is proposed, U4) | C1 |
| §5.2 A.1, A.3 | Refuse after the cutoff; `expires_at = min(now + 5 days, PURGE_DEADLINE)` (3.2.7 had 7 days) | C1 |
| §6.1 | Test clips may be authorized external videos; synthetic supplements | D3 |
| §6.5 | Independently authored rows only | D4 |
| §10, §11, §12.1 | Capped lifetimes, `503` and `404` after the cutoff, frontend not-found state | C1 |
| §12.5 | Condition 1 covers authorized external videos; condition 3 names the exceptions and the open external-video clock | D3, D5 |
| §12.6 | Logging rules applied | C2 |
| §12.9 | `expires_at` wording | C1 |
| §12.10 | Rewritten: three input types, external-video policy, classes, recording-time capture, cutoff, D6 gate, runbook with checks and pass conditions, consent long-stop, closed exemptions | D2–D6, C1 |
| §12.11 | Was "changes that need approval — not applied"; now the approved cutoff and logging rules, with test cases PD1–PD9 and PL1–PL2 | C1, C2 |
| §14.1, §14.2, §14.4 | `PurgeDeadline` parameter, environment variable, smoke check | C1, C2 |
| §15 | Test-video sources; cutoff and logging work on Day 1 | D3, C1, C2 |
| §17.2–§17.4 | A1 wording; new outstanding checks | D3, verification |
| §18 | D2–D6, C1, C2 recorded as approved; U1–U10 open | Decisions |
| §28, §29 (new) | Summaries | History |

Two changes beyond the decision text, both needed to apply them: §12.5 condition 1 now names external videos (D3 would otherwise contradict it), and the §12.10 consent text mentions the long-stop (D2).

## 3. Unresolved questions

| ID | Question | Interim or proposed answer in the design |
|---|---|---|
| U1 | When do the seven days start for external videos? The recording time is long past for a published video | Day obtained, or the permission's shorter term |
| U2 | Does the D6 gate apply to external videos? | Yes |
| U3 | How long are permission and credit records kept? They aren't in the D5 list | No proposal yet; keep apart from footage |
| U4 | Approve two additions to C1: workers stop after the cutoff; parameter mandatory and fails closed | Recommended |
| U5 | May counts and verdicts from participant clips be kept? Not in the D5 list | Delete them |
| U6 | May a single ordinary cooking word from a clip go into a lexicon? | Yes |
| U7 | Destroy consent forms within 7 days of the period's end; deletion proof | Proposed |
| U8 | Show participant data in a live demonstration? | Only if consented, before cutoff, not recorded |
| U9 | Proposed wording and procedures in §12.10 | As written |
| U10 | Event rules not read: judging and dispute dates, publication requirements, account ownership | Read before recording |

The other §18 items (1–8 and 10–16) are still open as before. These decisions didn't cover them.

## 4. External sources read on 2026-12-12 (documentation, not testing; some pages were cut off)

- https://www.youtube.com/static?template=terms (effective 5 January 2022)
- https://support.google.com/youtube/answer/2797468
- https://support.google.com/youtube/answer/56100
- https://creativecommons.org/licenses/by/3.0/
- https://creativecommons.org/licenses/by/4.0/

The AWS pages relied on are listed in `REVISION_3.2.7_CHANGELOG.md` §5. Nothing about Kabita's Kitchen or any other channel was checked, and no permission was requested.

## 5. Limits

- Only a verified manual purge meets the deadline. The cutoff limits access through the application and deletes nothing.
- `T0` is self-reported.
- AWS retention settings, the runbook and every cutoff and logging test are unverified or not run.
- If Transcribe or Bedrock retention can't be verified, no participant recording can be processed.
- `CLAUDE.md`, the skills and the agents still describe 3.2.5. Not updated, as instructed.
- No legal review.
