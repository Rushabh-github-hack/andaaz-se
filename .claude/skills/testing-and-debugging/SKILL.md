---
name: testing-and-debugging
description: Testing and root-cause debugging for Andaaz Se using HACKATHON_TEST_CHECKLIST.md (CF, AW, AI, SP, FH, EE, OP tests and the amount test rows). Use when writing or running tests, adding a regression test, testing failure or recovery paths, handling Hinglish and Devanagari cases, or investigating a bug.
---

# Testing and debugging

`HACKATHON_TEST_CHECKLIST.md` is the only list of acceptance tests: 43, of which 32 must pass before the demo. Old Q/G/L/F/R/X sets and the `VI/PM/MV/RC/AM` IDs of the research are not used (checklist §10 maps the research IDs).

## Status, never blurred

*Specified* → *Implemented* → *Executed* → **PASS / FAIL / BLOCKED / NOT RUN / NOT APPLICABLE**. PASS needs every expected result seen, plus evidence in a private folder outside the repository. Record date, time, commit and evidence on the test's Status line. A PASS counts only for that version; EE-03 always runs again. "Never say passed" for what didn't run.

## Order

Checklist §1.5: Thursday AW-01 → AW-02 → CF-01, AW-03 → AI-01; then the day's tests. Gates: transcript from the command line, then from the function, then Gemini.

## Writing tests

1. Copy the test's input and expected result exactly.
2. Write the test first; see it fail for the right reason.
3. Implement, run, report what you saw.
4. Offline first: sentences, amounts and checks are plain functions on saved transcripts. Stand-ins can't prove DynamoDB conditions (FH-06) or AWS access.
5. Fixtures are synthetic or licensed; never invent a statement and call it real.
6. Put the checklist ID in the test name (for example `test_AI03_unknown_sentence_id`).

Cover the failure side: dropped answers give the fallback; lost ownership writes nothing; a failed request changes nothing; `must` amount rows are exact and no row ever gives a wrong number.

**Never** delete, skip or loosen a failing test, or change an expected result because code disagrees. If the expectation looks wrong, report it; changing it needs approval.

## Debugging

1. Reproduce with the smallest input (one sentence, one saved transcript, one job).
2. Read the job item (`status`, `run`, `run_at`, `run_owner`, `error_code`) and the short log fields. Logs hold no content on purpose; don't add it.
3. One hypothesis, one change.
4. Locate the layer: model answer, code rule, AWS behavior, configuration or IAM.
5. Fix the cause and add a test that failed before.
6. If the fix would change the design, stop and ask.

Expected, not bugs: `claim_refused` with `too_late`, `lost_ownership` from a late run, a `status_check_failed` that leaves the job unchanged.
