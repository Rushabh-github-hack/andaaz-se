# Andaaz Se: verification checklist for design revision 3.2.16

**For `DESIGN(3.2.16).md`: PROPOSED — AWAITING REVIEW.** Date: 2026-12-16.

**All 77 tests are NOT RUN.** No code, AWS resource, Google project or test video exists. Every procedure below is a specification. A specification isn't proof.

Section numbers (§) refer to `DESIGN(3.2.16).md`. Evidence numbers (E-, X-) refer to its §30.

## 1. How to use this file

**Allowed statuses**

| Status | When it may be used |
|---|---|
| **NOT RUN** | The test hasn't been done. The starting point for every test |
| **PASS** | It was run as written, every expected result was seen, **and** the evidence is recorded in section 7 of this file |
| **FAIL** | It was run, and at least one expected result wasn't seen. It stays in the log after a fix and a new run |
| **BLOCKED** | It was due and couldn't be run. The reason is written down |
| **NOT APPLICABLE** | Category C only: the optional feature didn't ship. The reason is written down. It's set at submission, not before, and it's never a PASS |

**Rules**
1. Reading the documentation never gives a PASS. Neither does reading the code.
2. A test that needs deployed AWS can't pass offline, with stubs or in the policy simulator alone.
3. If the steps had to be changed, write down how, before setting a status.
4. Evidence never contains keys, tokens, the demo code, presigned URLs, account IDs or an email address.
5. Evidence that comes from a test video falls under the seven-day purge (§21).
6. A test isn't dropped because time is short. It stays NOT RUN, and the submission names it.
7. A part of a test that couldn't be brought about (for example, a reused Lambda environment) is BLOCKED, even if the rest passed.
8. Only registered synthetic files are used, in every test.

**Categories** (defined in §24). Each test is in exactly one.

| Category | Tests | At submission |
|---|---|---|
| **A. Core P0, blocks the MVP** | 52 | All need PASS before "the MVP is tested" may be said |
| **B. Core P0, doesn't block the MVP** | 6 | May be NOT RUN. Named in the submission; the claim isn't made |
| **C. P0 only if an optional feature ships** | 17 | PASS before the feature is turned on. If it doesn't ship: NOT APPLICABLE, with the reason |
| **D. P1** | 2 | May be NOT RUN. Not claimed |
| **Total** | **77** | Today all 77 are NOT RUN |

**If time runs short, run these first,** in this order: IT-03, ST-04, ST-01, ST-15, FR-01, FR-12, UT-19, FR-21, UT-01, UT-04, UT-10, E2E-01, E2E-02, FR-11, FR-14, FR-19, ST-09, ST-10, ST-05, E2E-06. They cover the core path, the evidence rules, the priority crash and the deletion duty. The rest of the P0 list still counts, and what wasn't run must be named.

## 2. For the independent reviewer

Questions worth trying to break, with the place to look:

| # | Question | Where |
|---|---|---|
| 1 | Can any path reach `StartTranscriptionJob` without the admission check straight before it? | §9.3, §18.6 |
| 2 | Is there a moment when a Transcribe job exists and nothing in our records would lead to it? | §9.3 steps 8–10, §16.3 |
| 3 | Can two workers both believe they hold the lease? | §15.3 |
| 4 | Can a job's data outlive its record? Can a purge report success too early? | §15.4, §21.3 |
| 5 | Does any single role have both write and delete on `sources/`? | §17.2 |
| 6 | Do the limits in §13.2 add up, and is each one enforced? | §13.2 |
| 7 | Does any sentence claim more about AWS or Google than the source in §30 says? | §19, §30.1 |
| 8 | Is the Transcribe access ladder in the right order, and is anything missing? | §17.3 |
| 9 | Are the hours in §26 believable for one person? | §26 |
| 10 | Is each severity in §32 fair? Is a blocker hidden as something smaller? | §32 |
| 11 | Can Transcribe assume anything wider than two S3 rights, at any level? | §17.2, §17.3 |
| 12 | Can a run start work, or read a file, while an older run's files are in `/tmp`? | §8.1 |
| 13 | Is anything from classes B, C or D counted as deleted? | §21.2, §21.4 |
| 14 | Should any of the six tests of category B be in A? | Section 4, §26.2 |

**Review result** (for the reviewer): ☐ Accept ☐ Accept with changes ☐ Reject. Name, date, reasons: ____________

## 3. Required tests and where they are

| Required by the brief | Test |
|---|---|
| Synthetic registration | UT-11, IT-01 |
| Unregistered file rejection | ST-01 |
| Hash mismatch | IT-13, ST-15 |
| Source replacement | FR-02, FR-03, ST-11 |
| Direct invocation bypass | ST-14 |
| Duplicate upload | FR-18 |
| Duplicate event | FR-01 |
| Concurrent workers | UT-15, FR-01 |
| Crash after source copy | FR-04 |
| Crash after Transcribe start | FR-12 |
| Recovery of an existing Transcribe job | UT-18, FR-12, FR-13 |
| Transcribe IAM input and output | IT-01, IT-03 |
| Gemini unavailable | IT-08, FR-09, E2E-05 |
| Gemini malformed response | UT-12, IT-08 |
| Invalid sentence IDs | UT-12 |
| Gemini retry ceiling | IT-10 |
| Vision timeout | FR-17 |
| Lambda timeout protection | UT-17, FR-16 |
| Public endpoint invalid-request flood | ST-12 |
| Job quota | ST-06 |
| Token expiry and invalidation | ST-13 |
| Secret exposure | ST-07, ST-09, ST-10, ST-16 |
| Purge of all project-controlled resources | FR-11, FR-19, FR-20 |
| Partial purge failure | FR-14 |
| Parameter Store historical-version cleanup | FR-15 |
| Post-demo shutdown | ST-17 |
| Transcribe never trusted on a Lambda role | IT-03, ST-04 |
| Passing the dedicated role, and only that | IT-03, ST-04 |
| Queued Transcribe jobs | UT-18, FR-19 (stubs only) |
| Temporary files: unique, swept, failed cleanup | UT-19 |
| Crash after the download, reused environment | FR-21 |
| Unconfirmed temporary files reported as such | FR-11, FR-20 |

## 4. Every P0 test: how, where, how long, when

Minutes are estimates of one person's hands-on time. "Set up" includes writing an automated test. "Wait" overlaps with other work and isn't in the totals. **No test has been timed.** Slots: S1 08:00, S2 10:30, S3 14:00, S4 16:30, S5 20:00 (§26.3). "Blocks" means category A: the core MVP can't be called tested without it.

### 4.1 Day 1 · Thursday 17 December

| Test | What | How | Where | Set up | Run | Wait | Needs | Blocks | Slot |
|---|---|---|---|---|---|---|---|---|---|
| IT-03 | Transcribe's access level | Manual | AWS | 20 | 40 | 10 | Bare stack, one clip, dedicated role ready | Yes | S2 |
| ST-01 | Unregistered file is rejected | Manual | AWS | 5 | 15 | 5 | An unregistered synthetic file | Yes | S4 |
| ST-04 | Roles can do no more than §17.2 | Auto | AWS | 20 | 15 | 0 | Simulator script; deployed roles | Yes | S4 |
| IT-01 | Transcribe, end to end, in eight steps | Manual | AWS | 10 | 30 | 5 | Stack, registered clip, IT-03 done | Yes | S5 |
| IT-02 | S3 reports a full-object SHA-256 | Manual | AWS | 0 | 5 | 0 | IT-01's source | Yes | S5 |
| IT-04 | What's in the transcript | Manual | AWS | 0 | 10 | 0 | Transcripts of both clips | Yes | S5 |

**6 tests, 170 minutes (2.8 h).**

### 4.2 Day 2 · Friday 18 December

| Test | What | How | Where | Set up | Run | Wait | Needs | Blocks | Slot |
|---|---|---|---|---|---|---|---|---|---|
| UT-02 | Utterances keep text and times | Auto | Offline | 15 | 1 | 0 | One saved transcript | Yes | S1 |
| UT-01 | Spoken quantities | Auto | Offline | 45 | 2 | 0 | Appendix A typed as data | Yes | S2 |
| UT-16 | Deadlines | Auto | Offline | 10 | 1 | 0 | Four registry entries | Yes | S2 |
| UT-03 | Lexicon safety | Auto | Offline | 10 | 1 | 0 | Appendix B as data | Yes | S3 |
| UT-04 | Caution cues | Auto | Offline | 10 | 1 | 0 | Four sentences | Yes | S3 |
| UT-05 | Attaching amounts | Auto | Offline | 10 | 1 | 0 | Two sentences | Yes | S3 |
| UT-06 | Vague wording | Auto | Offline | 5 | 1 | 0 | Vague phrases | Yes | S3 |
| UT-07 | Low confidence | Auto | Offline | 5 | 1 | 0 | A transcript with low confidences | Yes | S3 |
| UT-08 | The code recipe always works | Auto | Offline | 10 | 1 | 0 | Odd and empty transcripts | Yes | S4 |
| UT-09 | Same input, same output | Auto | Offline | 10 | 1 | 0 | One saved transcript | Yes | S4 |
| UT-10 | Checks before saving | Auto | Offline | 15 | 1 | 0 | Recipes broken on purpose | Yes | S4 |
| UT-15 | State machine and leases | Auto | Offline | 40 | 2 | 0 | A stand-in table that checks conditions | Yes | S4 |

**12 tests, 199 minutes (3.3 h).**

### 4.3 Day 3 · Saturday 19 December

| Test | What | How | Where | Set up | Run | Wait | Needs | Blocks | Slot |
|---|---|---|---|---|---|---|---|---|---|
| UT-11 | Switches and registry entries | Auto | Offline | 15 | 1 | 0 | Good and bad parameters | Yes | S1 |
| UT-14 | Request validation | Auto | Offline | 15 | 1 | 0 | Bad requests; AWS stubs | Yes | S1 |
| UT-18 | Transcribe job identity and QUEUED | Auto | Offline | 20 | 1 | 0 | Saved Transcribe answers, with and without a role | Yes | S1 |
| UT-19 | Temporary files | Auto | Offline | 20 | 1 | 0 | A temporary folder; failing delete stubs | Yes | S1 |
| IT-05 | Language setting | Manual | AWS | 10 | 20 | 10 | Hinglish clip and its script | Yes | S1 |
| ST-15 | Hash mismatch at admission | Manual | AWS | 5 | 10 | 2 | Wrong bytes put in by hand | Yes | S1 |
| FR-02 | Upload replaced | Auto | Offline | 15 | 1 | 0 | A stand-in S3 that changes objects | Yes | S1 |
| FR-08 | One bad item doesn't block recovery | Auto | Offline | 10 | 1 | 0 | A table with a broken item | Yes | S1 |
| FR-01 | Duplicate and simultaneous events | Auto | AWS | 10 | 10 | 5 | Script for five calls at once | Yes | S2 |
| FR-04 | Crash after the source is frozen | Manual | AWS | 5 | 10 | 6 | Crash switch | Yes | S2 |
| FR-05 | Crash while building the recipe | Manual | AWS | 0 | 10 | 12 | Crash switch | Yes | S2 |
| FR-12 | Crash after the Transcribe start | Manual | AWS | 0 | 15 | 8 | Crash switch | Yes | S2 |
| FR-21 | Crash after the download | Manual | AWS | 5 | 20 | 10 | Crash switch; short timeout | Yes | S2 |
| IT-13 | Upload bound to the hash | Both | AWS | 15 | 15 | 10 | A page on an allowed origin; two jobs | Yes | S3 |
| FR-11 | Purge of one job | Manual | AWS | 0 | 15 | 2 | Two finished jobs | Yes | S3 |
| E2E-01 | English video, AI off | Manual | AWS | 0 | 30 | 5 | English clip and script; the browser app | Yes | S5 |

**16 tests, 306 minutes (5.1 h).**

### 4.4 Day 4 · Sunday 20 December

| Test | What | How | Where | Set up | Run | Wait | Needs | Blocks | Slot |
|---|---|---|---|---|---|---|---|---|---|
| ST-14 | Direct invocation can't bypass the checks | Manual | AWS | 5 | 20 | 0 | Jobs in several states | Yes | S1 |
| FR-07 | Transcribe failure and the one retry | Manual | AWS | 5 | 10 | 5 | A registered file Transcribe can't read | Yes | S1 |
| FR-13 | An existing job that isn't ours, or has failed | Manual | AWS | 10 | 15 | 5 | Two Transcribe jobs started by hand | Yes | S1 |
| FR-14 | Purge that fails part-way | Manual | AWS | 5 | 20 | 15 | A temporary denial on purge's role; alarm A3 | Yes | S1 |
| FR-19 | Purge against running work | Both | Offline + AWS | 15 | 15 | 10 | Stand-ins; one job being transcribed | Yes | S1 |
| E2E-02 | Hinglish video, AI off | Manual | AWS | 0 | 30 | 5 | Hinglish clip and script | Yes | S1 |
| IT-06 | API from the browser | Manual | AWS | 0 | 10 | 0 | Amplify page | Yes | S2 |
| ST-02 | Entry states | Both | Offline + AWS | 15 | 10 | 0 | Stubs; one entry to delete | Yes | S2 |
| ST-03 | Client claims are ignored | Manual | AWS | 0 | 10 | 0 | An unregistered file | Yes | S2 |
| ST-05 | Tokens and job IDs | Auto | AWS | 10 | 5 | 0 | Two jobs | Yes | S2 |
| ST-07 | Secrets stay hidden | Auto | Offline | 15 | 10 | 0 | Marker secrets; the built frontend | Yes | S2 |
| ST-09 | No content in logs | Both | Offline + AWS | 15 | 15 | 5 | Marker phrases; crash switch | Yes | S2 |
| ST-11 | Bucket protection | Manual | AWS | 5 | 15 | 0 | One frozen source | Yes | S2 |
| ST-13 | Token expiry and invalidation | Manual | AWS | 5 | 10 | 15 | Three finished jobs | Yes | S2 |
| ST-06 | Demo code and job quota | Manual | AWS | 5 | 10 | 0 | Counter at 29; entry with one job | Yes | S3 |
| FR-10 | Alarm drill | Manual | AWS | 0 | 10 | 15 | Confirmed email | Yes | S3 |
| E2E-06 | The demo path, three times | Manual | AWS | 0 | 25 | 10 | Final build | Yes | S3 |
| ST-10 | Nothing secret in the repository | Auto | Local | 10 | 15 | 0 | Search script | Yes | S3, and before every push |

**18 tests, 375 minutes (6.2 h).**

### 4.5 Monday 21 December, after the submission

| Test | What | How | Where | Set up | Run | Wait | Needs | Blocks | Slot |
|---|---|---|---|---|---|---|---|---|---|
| IT-07 | Largest allowed file | Manual | AWS | 10 | 10 | 5 | A registered file of almost 200 MB | No | 10:00 |
| ST-12 | Flood of invalid requests | Both | AWS | 10 | 15 | 5 | Load script; alarm A4 | No | 10:00 |
| ST-17 | Shutdown, emergency and after the demo | Manual | AWS | 0 | 20 | 0 | One finished and one waiting job | No | 10:00 |
| FR-15 | Parameter Store history cleanup | Manual | AWS | 5 | 10 | 2 | An entry with three versions | No | 10:00 |
| FR-18 | Duplicate upload | Manual | AWS | 0 | 10 | 0 | An entry for two jobs | No | 10:00 |

**5 tests, 90 minutes (1.5 h).** E2E-07 is category C: 5 more minutes, only if the static sample is built.

### 4.6 Tuesday 22 December, the environment purge

| Test | What | How | Where | Set up | Run | Wait | Needs | Blocks | Slot |
|---|---|---|---|---|---|---|---|---|---|
| FR-20 | The environment purge | Manual | AWS, Google, local | 0 | 90 | 0 | Submission done; ledger copied | No | 10:00 |

**1 test, 90 minutes (1.5 h).**

### 4.7 Totals

58 P0 tests of the core, 1230 minutes (20.5 h) with the environment purge. **52 are category A. Six are category B:**

| Test | Why it doesn't block the MVP | What remains until it passes |
|---|---|---|
| IT-07 | The demo clips are far smaller | Nobody knows whether 200 MB works. The submission doesn't state that limit as working |
| ST-12 | Testing a flood doesn't change the recipe | "Rate limited" may not be claimed |
| ST-17 | Shutdown comes after the recipe | The emergency steps were never rehearsed while the API was public |
| FR-15 | The environment purge checks the same parameters again | Automatic cleanup of registry history may not be claimed. It must pass before the environment purge |
| FR-18 | UT-15, FR-01 and IT-13 cover the dangerous cases | "A double upload does no harm" may not be claimed |
| FR-20 | It can only happen at the end | "Everything we control was deleted" may not be claimed |

These minutes contain no time for debugging or for repeating a failed test (§26.2).

Tests of optional features aren't in the plan. They have no slot and no estimate (§26.2).

## 5. Gates

### 5.1 Before any code or deployment
- [ ] The design has been reviewed by someone or something other than its author.
- [ ] The user has answered every *Day 1* row of §31.2, O9 and O51.
- [ ] It's past 17 December, 8 AM IST, and the user has said to start.
- [ ] Two synthetic videos exist, with scripts, licences and T0 written down (§18).
- [ ] The organizers' answer on pre-event documents (O7) is known, or the documents stay out of the repository.

### 5.2 Before `jobs` is turned on for a registered file
Record each value from the live account, not from the template.

| Setting | Required | Found | Date |
|---|---|---|---|
| Region of every resource | The same one | | |
| S3 versioning; replication | Never enabled; none | | |
| S3 Block Public Access | On | | |
| Default encryption | S3-managed keys | | |
| DynamoDB point-in-time recovery; backups | Off; none | | |
| Log retention on all five groups | 3 days | | |
| Lambda concurrency quota | Any; written down | | |
| Async retries on the four background functions | 0 | | |
| API throttle: default; `POST` routes | 5 and burst 10; 1 and burst 3 | | |
| Who can invoke each function | As §17.2 | | |
| Trust policy of the five function roles | `lambda.amazonaws.com` only | | |
| Transcribe access level; principal that reads; principal that writes | From IT-03 | | |
| `iam:PassRole` | Nobody, or one role at L2 or L3 | | |
| T0, hard deadline and owner of the environment purge | Written down | | |
| Calendar entries K1–K6 (§21.6) | All made | | |
| AI services opt-out | Applied, or "not possible", with the reason | | |
| Schedule; SNS subscription | Enabled; confirmed | | |

### 5.3 Before the recorded demo
- [ ] "Demo-ready" holds (§24). The project says "MVP tested" only if all 52 tests of category A have PASS on the submitted build.
- [ ] The submission names every test of categories A and B that isn't PASS, with its status. The six of category B are expected to be among them, and probably some of A (§26.2).
- [ ] `TEST_CRASH_POINT` is empty, and every temporary policy from FR-03, FR-14 and IT-03 has been removed.

## 6. Tests

### Unit tests (offline, no cost)

#### UT-01 · Spoken quantities

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S2 | 45 + 2 min | **NOT RUN** |

- **Objective:** Every spoken form gives the result in Appendix A, and no vague form gives a number.
- **Preconditions:** Appendix A as test data.
- **Steps:**
  1. Run the parser on every variant of rows Q1–Q43, N1–N14 and A1–A7.
  2. Compare type, value and unit.
- **Expected:** Every variant matches its row.
- **Fails if:** Any variant differs, or a vague or `ambiguous` phrase yields a number.
- **Evidence to keep:** Test output with the number of variants run.

#### UT-02 · Utterances keep text and times

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S1 | 15 + 1 min | **NOT RUN** |

- **Objective:** Splitting loses and changes nothing.
- **Preconditions:** One saved transcript of a synthetic clip.
- **Steps:**
  1. Split it.
  2. Join all utterances and compare with the source words.
  3. Compare every start and end with the first and last word.
  4. Check that IDs run from u1 with no gaps, and are the same on a second run.
- **Expected:** Identical text, copied times, stable IDs.
- **Fails if:** A word is missing, changed or doubled; a time differs; an ID changes.
- **Evidence to keep:** Test output.

#### UT-03 · Lexicon safety

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S3 | 10 + 1 min | **NOT RUN** |

- **Objective:** The word table can't merge cooking techniques.
- **Preconditions:** Appendix B data.
- **Steps:**
  1. Check that each form has one action ID.
  2. Check that bhun, sek, tadka, dum and chadha have no gloss.
  3. Check that no gloss belongs to two IDs.
- **Expected:** All three hold.
- **Fails if:** Any exception.
- **Evidence to keep:** Test output.

#### UT-04 · Caution cues

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S3 | 10 + 1 min | **NOT RUN** |

- **Objective:** A negated or optional sentence never becomes an instruction.
- **Preconditions:** "Don't add water"; "paani mat daalo"; "agar chaho to mirchi daal do"; "jab tak gal na jaaye".
- **Steps:**
  1. Organize each sentence.
- **Expected:** The first three give no gloss, ingredient or amount, and appear in Needs checking. The last gives Done when.
- **Fails if:** A gloss, ingredient or amount from one of the first three.
- **Evidence to keep:** Test output.

#### UT-05 · Attaching amounts

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S3 | 10 + 1 min | **NOT RUN** |

- **Objective:** An amount goes only to the ingredient next to it.
- **Preconditions:** "2 cups of milk and sugar"; "salt and a little water".
- **Steps:**
  1. Organize both.
- **Expected:** Milk 2 cups; sugar not stated; water "a little"; salt not stated.
- **Fails if:** Sugar or salt gets an amount.
- **Evidence to keep:** Test output.

#### UT-06 · Vague wording

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S3 | 5 + 1 min | **NOT RUN** |

- **Objective:** Missing details stay missing.
- **Preconditions:** "Add some salt. Cook until done."
- **Steps:**
  1. Organize it.
- **Expected:** Salt "some" with no number; Done when "until done"; Time not stated.
- **Fails if:** Any number or time appears.
- **Evidence to keep:** Test output.

#### UT-07 · Low confidence

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S3 | 5 + 1 min | **NOT RUN** |

- **Objective:** A poorly heard amount isn't stated as fact.
- **Preconditions:** An amount whose word confidence is 0.4.
- **Steps:**
  1. Organize it.
- **Expected:** `ambiguous`, no number, sentence flagged.
- **Fails if:** A number is shown.
- **Evidence to keep:** Test output.

#### UT-08 · The code recipe always works

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S4 | 10 + 1 min | **NOT RUN** |

- **Objective:** There's always a recipe without AI.
- **Preconditions:** Transcripts that are empty, one word long, without punctuation, and with no known words.
- **Steps:**
  1. Build a recipe from each.
- **Expected:** A valid `recipe.json` each time; `NO_SPEECH` for the empty one.
- **Fails if:** A crash, or an invalid file.
- **Evidence to keep:** Test output.

#### UT-09 · Same input, same output

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S4 | 10 + 1 min | **NOT RUN** |

- **Objective:** Rebuilding is deterministic.
- **Preconditions:** One transcript; one fixed set of ID lists.
- **Steps:**
  1. Build the code recipe twice.
  2. Rebuild twice from the ID lists.
  3. Compare the bytes.
- **Expected:** Identical files in both cases.
- **Fails if:** Any difference.
- **Evidence to keep:** The two pairs of file hashes.

#### UT-10 · Checks before saving

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S4 | 15 + 1 min | **NOT RUN** |

- **Objective:** A recipe that breaks an evidence rule is never saved.
- **Preconditions:** Recipes with a changed quote, a changed time, an unknown ID, and a number with no parse.
- **Steps:**
  1. Validate each.
- **Expected:** Each is rejected, and the plain form is saved instead.
- **Fails if:** One is accepted.
- **Evidence to keep:** Test output.

#### UT-11 · Switches and registry entries

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Sat S1 | 15 + 1 min | **NOT RUN** |

- **Objective:** Only exact, valid parameters are accepted.
- **Preconditions:** Valid ones, and ones with: an unknown field; a string for a boolean; a 63-character hash; a future t0; `max_jobs` 0 and 11; size 0; two entries with the same hash.
- **Steps:**
  1. Parse each.
- **Expected:** Only the valid ones pass. A bad entry refuses only its own file. Bad switches stop everything. Both duplicates are refused.
- **Fails if:** A bad one passes, or a bad entry stops a good one.
- **Evidence to keep:** Test output.

#### UT-12 · Invalid sentence IDs and malformed answers

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the text agent ships | – | Offline | Not planned | Not estimated | **NOT RUN** |

- **Objective:** A bad model answer can't change the recipe.
- **Preconditions:** Answers with: an unknown ID; a duplicate ID; an empty step; an extra field; interleaved steps; invalid JSON; truncated JSON; a missing ID; an instruction placed in `chatter`.
- **Steps:**
  1. Run each through the answer check.
- **Expected:** The first seven are dropped whole, and the code recipe stays. The last two are kept, and the sentence is listed as left out, or in Needs checking if it held an instruction.
- **Fails if:** Part of a bad answer is used, or a left-out instruction disappears.
- **Evidence to keep:** Test output.

#### UT-13 · Vision answer checks

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if vision ships | – | Offline | Not planned | Not estimated | **NOT RUN** |

- **Objective:** A frame reading stays inside the closed lists.
- **Preconditions:** Answers with an unknown frame, item or value, a text field, and low confidence.
- **Steps:**
  1. Check each.
- **Expected:** The first four make the step unavailable. Low confidence is dropped.
- **Fails if:** Free text or an unknown value gets through.
- **Evidence to keep:** Test output.

#### UT-14 · Request validation

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Sat S1 | 15 + 1 min | **NOT RUN** |

- **Objective:** Bad requests are refused before any other work.
- **Preconditions:** Wrong sizes, types, hash formats, extra fields (including `"synthetic": true`), bodies over 2 KB.
- **Steps:**
  1. Call the validator with each, with stubs that record any AWS call.
- **Expected:** The right error code each time, and no AWS call.
- **Fails if:** A wrong code, or any AWS call.
- **Evidence to keep:** Test output.

#### UT-15 · State machine and leases

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S4 | 40 + 2 min | **NOT RUN** |

- **Objective:** Only the transitions in §15.2 are possible, and only by the owner.
- **Preconditions:** A local stand-in for DynamoDB that evaluates conditions.
- **Steps:**
  1. Try every pair of states as every function, with and without the lease.
  2. Try each write with `purge_state` set.
  3. Let two workers claim at once.
  4. Lose the reply of a successful claim, and repeat the write.
  5. Start a fourth attempt.
- **Expected:** Only listed transitions succeed. Nothing succeeds once a purge has begun. One claim wins. The owner whose reply was lost goes on. The fourth attempt is refused.
- **Fails if:** Any other write succeeds, or a live job is treated as lost.
- **Evidence to keep:** The full table of pairs and results.

#### UT-16 · Deadlines

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Fri S2 | 10 + 1 min | **NOT RUN** |

- **Objective:** The seven-day clock is computed correctly.
- **Preconditions:** Entries with: T0 now; T0 5 days 21 hours ago; T0 5 days 23 hours ago; a rights expiry 3 days from now.
- **Steps:**
  1. Compute `purge_by`, `purge_due_at` and `work_until` for each.
  2. Check admission.
- **Expected:** `purge_by` = the earlier of T0 + 7 days and the rights expiry; the others 24 h and 26 h before it. The second is admitted, the third refused.
- **Fails if:** Any time is off, or the third is admitted.
- **Evidence to keep:** Test output.

#### UT-17 · Vision time budget

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if vision ships | – | Offline | Not planned | Not estimated | **NOT RUN** |

- **Objective:** No step starts without time to finish.
- **Preconditions:** A fake clock; every operation set to its limit.
- **Steps:**
  1. Run the stage with 600 s, then with starting times just above and below 160, 170 and 130 s left.
- **Expected:** The sweep takes its 5 s first. Four steps finish within 500 s. Below a threshold, nothing starts. The 60 s reserve is never used to start work.
- **Fails if:** Work starts below its threshold, or the total passes 540 s.
- **Evidence to keep:** The timeline printed by the test.

#### UT-18 · Transcribe job identity and QUEUED

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Sat S1 | 20 + 1 min | **NOT RUN** |

- **Objective:** A job is accepted only if every field matches, and a queued job is neither lost nor started twice.
- **Preconditions:** Saved `GetTranscriptionJob` answers: correct and queued; correct and running; correct and completed; correct and failed; and, one at a time, a wrong source, language, output, creation time and data access role; a role when none was recorded; an unknown status; not found; an error. Also a job item whose second run comes 10 minutes after the first.
- **Steps:**
  1. Run the identity check on each.
  2. Let a correct job stay queued past the 60-minute deadline, then use the manual retry.
  3. Let a transcript arrive after the timeout.
  4. Answer the start call with LimitExceededException three times.
- **Expected:** Queued, running and completed are accepted; failed gives `TRANSCRIBE_FAILED`; each wrong field gives `TRANSCRIBE_MISMATCH`; "not found", the unknown status and the error assume nothing. The queued job ends as TIMED_OUT, and the retry adopts the same job. The late transcript isn't read. Three refusals give INTERNAL. The second run keeps the first start_intent_at.
- **Fails if:** A wrong field is accepted, an error is read as success, or a second job is started for the same number.
- **Evidence to keep:** Test output.

#### UT-19 · Temporary files

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Sat S1 | 20 + 1 min | **NOT RUN** |

- **Objective:** A run never works next to another run's files, and a failed cleanup is safe.
- **Preconditions:** workspace.py with a test folder in place of /tmp/andaaz/; stubs that record every other call.
- **Steps:**
  1. Put two old run directories, a loose file and a symbolic link to a file outside into the folder, and start a run.
  2. Start two runs one after the other and compare their directories.
  3. Raise an error in the middle of a run.
  4. Create a file that already exists in the run's directory.
  5. Make the sweep fail: once by an error, once by leaving a file behind.
  6. Make the cleanup at the end fail.
- **Expected:** The folder is empty before anything else is called; the file behind the link still exists. The directories differ. After the error, the run's directory is gone. The existing file causes an error and isn't used. After a failed sweep there's no claim, no download and no write, and the run raises an error. After a failed cleanup the result is saved, and the run stays marked open.
- **Fails if:** Any other call comes before a successful sweep, an old file is read, or a failed cleanup changes the job's result.
- **Evidence to keep:** Test output, with the order of calls.

### Integration tests

#### IT-01 · Transcribe, end to end, in eight steps

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Thu S5 | 10 + 30 min, 5 waiting | **NOT RUN** |

- **Objective:** The full AWS path works with the deployed roles, and nothing more is allowed.
- **Preconditions:** Deployed stack; one registered synthetic clip; IT-03 has found the access level.
- **Steps:**
  1. Upload the approved clip through the app's path.
  2. Let `start_transcription` start the job.
  3. Confirm input access: the job doesn't fail with an access error.
  4. Confirm that `GetTranscriptionJob` shows the job, with our source URI.
  5. Confirm `transcripts/{job}-1.json` exists.
  6. Read it through `build_recipe`.
  7. Clean up with purge, and list what's left, in the prefixes and in the whole bucket.
  8. With the same role, try to read another prefix it has no right to, delete a source, and start a job with another output bucket.
- **Expected:** Steps 1–7 succeed; the listing is empty; each attempt in step 8 is denied.
- **Fails if:** Any step fails, something is left over, or anything in step 8 succeeds.
- **Evidence to keep:** Job record, object listings before and after, and the denied errors. On Day 1 step 7 is done by hand, because purge comes on Day 3.

#### IT-02 · S3 reports a full-object SHA-256

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Thu S5 | 0 + 5 min | **NOT RUN** |

- **Objective:** The frozen source can be checked without reading it.
- **Preconditions:** A source written by the freeze step.
- **Steps:**
  1. Call `HeadObject` with checksum mode on.
- **Expected:** The SHA-256 is there, marked full-object, and equals the registered hash.
- **Fails if:** It's missing or a composite value. Then the read-and-hash path must be used, and recorded.
- **Evidence to keep:** The `HeadObject` output.

#### IT-03 · Transcribe's access level

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0, first on Day 1 | Yes | Deployed AWS | Thu S2 | 20 + 40 min, 10 waiting | **NOT RUN** |

- **Objective:** Find the smallest permission level of §17.3 that works, and which principal reads and writes, without letting Transcribe assume a Lambda role.
- **Preconditions:** Bucket and roles deployed, bucket-policy denials not yet added; a synthetic clip put in `sources/` by hand; a bare function with `start_transcription`'s role.
- **Steps:**
  1. Save the trust policies of all five function roles. None may name Transcribe.
  2. L0: start a job with the caller's rights only.
  3. If it fails, save the error. Go back to L0's rights, add only the bucket-level action that the error names (L1), and repeat.
  4. If that fails, create the dedicated role and pass it with queueing off (L2); then with queueing on (L3); then try the dedicated calling role (L4). Remove the rights of each failed level first.
  5. At L2 or L3, do the split test of §17.3: take the write right from the caller, then give it back if needed; take the read right from the dedicated role.
  6. At L2 or L3, try to pass another role, and to pass this role to another service.
  7. At L0, L1 or L4, do the negative control of §17.3: without the read right the job must fail; without the write right it must fail; then restore both.
  8. Add the bucket-policy denials and repeat once at the level that worked.
  9. Save the trust policies again.
- **Expected:** A level works. The principals that read and write are named, or written down as unknown. Passing anything else is denied. No function role trusts Transcribe, before or after.
- **Fails if:** A job completes although the right was removed: the gate stays BLOCKED. Or No level works by 13:00: the project stops for this alone. Or a level works only with a wildcard or with Transcribe trusted on a Lambda role: that counts as not working.
- **Evidence to keep:** Both trust-policy listings, the exact policies, each error text, the finished job with its JobExecutionSettings, and any AssumeRole event.

#### IT-04 · What's in the transcript

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Thu S5 | 0 + 10 min | **NOT RUN** |

- **Objective:** The fields the code relies on are there.
- **Preconditions:** IT-03 passed.
- **Steps:**
  1. Open the JSON of one English and one Hinglish clip.
  2. Look for word times, confidences and `jobName`; note Hindi punctuation and script.
- **Expected:** Word times and confidences are there. The other findings are written down.
- **Fails if:** Word times or confidences are missing.
- **Evidence to keep:** A short description and the saved JSON of the synthetic clip.

#### IT-05 · Language setting

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S1 | 10 + 20 min, 10 waiting | **NOT RUN** |

- **Objective:** Choose the setting for Hinglish.
- **Preconditions:** One synthetic Hinglish clip with its script.
- **Steps:**
  1. Transcribe it with settings A, B and C of §10.
  2. Count correct quantities and ingredient names for each.
- **Expected:** One setting is chosen, with its scores. Targets: 90% and 80%.
- **Fails if:** No setting gives usable text. Below target isn't a failure, but must be stated in the demo.
- **Evidence to keep:** The score table.

#### IT-06 · API from the browser

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S2 | 0 + 10 min | **NOT RUN** |

- **Objective:** The app can call the API, and other sites can't read its answers.
- **Preconditions:** Deployed API and Amplify page.
- **Steps:**
  1. Call all three routes from the page.
  2. Call from another origin.
- **Expected:** The page works; the browser blocks the other origin.
- **Fails if:** The page is blocked, or the other origin reads an answer.
- **Evidence to keep:** Network panel screenshots, with the token hidden.

#### IT-07 · Largest allowed file

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | No | Deployed AWS | Mon | 10 + 10 min, 5 waiting | **NOT RUN** |

- **Objective:** 200 MB fits in `start_transcription`'s time, memory and /tmp.
- **Preconditions:** A synthetic file just under 200 MB, registered.
- **Steps:**
  1. Upload it from the browser.
  2. Read the function's duration and memory.
- **Expected:** Admission, freeze and start finish in under 90 s.
- **Fails if:** Over 150 s, out of memory or out of disk. Then the size limit is lowered.
- **Evidence to keep:** The function's report line.

#### IT-08 · Agents against a stub

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the text agent ships | – | Offline | Not planned | Not estimated | **NOT RUN** |

- **Objective:** Gemini unavailable or malformed: every failure gives the outcome in §12.7.
- **Preconditions:** A local stub server in place of Google.
- **Steps:**
  1. Return, one at a time: a valid answer; plain text; invalid JSON; a truncated answer; 400; 401; 402; 429; 503; a refused connection; a stalled stream.
- **Expected:** Only the valid answer is used. In every other case the code recipe stays and nothing is run again.
- **Fails if:** A retry, a crash, a partial answer, or a recipe change.
- **Evidence to keep:** Test output with the request count for each case.

#### IT-09 · Package size and cold start

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the text agent ships | – | Build machine and deployed AWS | Not planned | Not estimated | **NOT RUN** |

- **Objective:** The package fits Lambda's limit.
- **Preconditions:** A built package with pinned versions.
- **Steps:**
  1. Measure the unzipped size with layers.
  2. Invoke once cold.
- **Expected:** Under 250 MB, or a container image is used. Cold start recorded.
- **Fails if:** Over the limit with no working image.
- **Evidence to keep:** The size and the report line.

#### IT-10 · Gemini request ceiling

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the text agent ships | – | Offline | Not planned | Not estimated | **NOT RUN** |

- **Objective:** No run can send a third request.
- **Preconditions:** IT-08's stub, counting requests; a stub that always answers in plain text; one that always returns 503; one that drops the connection.
- **Steps:**
  1. Run the agent against each.
  2. Raise Strands' and the SDK's own retry settings on purpose, and run again.
- **Expected:** Never more than 2 requests, whatever the other settings say. The third is stopped in our transport.
- **Fails if:** The stub sees a third request.
- **Evidence to keep:** The stub's count for each case.

#### IT-11 · Live text run

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the text agent ships | – | Deployed AWS and Google | Not planned | Not estimated | **NOT RUN** |

- **Objective:** One real run works with the deployed role.
- **Preconditions:** Gemini set up as §25.2 says, logging off; a registered Hinglish clip.
- **Steps:**
  1. Run one job with `text_model` on.
  2. Compare our request count with Google's, if it's shown.
- **Expected:** A valid answer, and a sensible grouping on reading it. Counts recorded.
- **Fails if:** No valid answer, or the counts differ.
- **Evidence to keep:** The outcome line, and a screenshot of the usage page.

#### IT-12 · Live vision run

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if vision ships | – | Deployed AWS and Google | Not planned | Not estimated | **NOT RUN** |

- **Objective:** One real step works.
- **Preconditions:** IT-11 passed; `vision_model` on.
- **Steps:**
  1. Run a job with one eligible step.
- **Expected:** A valid closed-list answer for the frames sent.
- **Fails if:** No valid answer.
- **Evidence to keep:** The outcome line and the step file.

#### IT-13 · Upload bound to the hash

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S3 | 15 + 15 min, 10 waiting | **NOT RUN** |

- **Objective:** S3 accepts only the registered bytes, once, from a browser.
- **Preconditions:** A job for a registered file; a browser page on an allowed origin.
- **Steps:**
  1. Upload the right file.
  2. Upload it again with the same URL.
  3. With a new job, upload a file of the same size and other content.
  4. Leave out the checksum header; change it; leave out `If-None-Match`.
  5. Use the URL after 10 minutes.
- **Expected:** The first succeeds. The second gets 412. All others are refused, and no object exists after them.
- **Fails if:** Any other bytes are stored, or the right file is refused. After 45 minutes of trying, use the fallback of §9.2 and record the loss.
- **Evidence to keep:** Each response code and a listing after each attempt.

### Security tests

#### ST-01 · Unregistered file is rejected

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Thu S4 | 5 + 15 min, 5 waiting | **NOT RUN** |

- **Objective:** Content that isn't registered never reaches Transcribe or Google.
- **Preconditions:** Deployed stack; a harmless synthetic file that isn't registered.
- **Steps:**
  1. Choose it in the app, or call `POST /jobs` with its hash.
  2. As administrator, put it in `uploads/` under a real job's key.
  3. Let the event and recovery run.
- **Expected:** 403 and no upload in the first case. `SOURCE_NOT_ALLOWED` and a deleted upload in the second. No Transcribe job in either.
- **Fails if:** A Transcribe job appears, or the object stays.
- **Evidence to keep:** Responses, job item, bucket listing, Transcribe job list.

#### ST-02 · Entry states

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline, one case deployed | Sun S2 | 15 + 10 min | **NOT RUN** |

- **Objective:** Removed, expired, full and unreadable entries are refused.
- **Preconditions:** Stubs for each state; on AWS, an entry that's deleted after the upload.
- **Steps:**
  1. Run admission for each state.
- **Expected:** Nothing starts. Unreadable is retried; the others are refused.
- **Fails if:** Any start.
- **Evidence to keep:** Test output and one job item.

#### ST-03 · Client claims are ignored

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S2 | 0 + 10 min | **NOT RUN** |

- **Objective:** The browser can't declare a file acceptable.
- **Preconditions:** An unregistered file.
- **Steps:**
  1. Send `"synthetic": true`, an extra header, and S3 metadata.
- **Expected:** 400, ignored, or refused by S3. Never admitted.
- **Fails if:** Any admission.
- **Evidence to keep:** Responses.

#### ST-04 · Roles can do no more than §17.2

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Thu S4 | 20 + 15 min | **NOT RUN** |

- **Objective:** Each role is refused what it doesn't need.
- **Preconditions:** Deployed roles.
- **Steps:**
  1. For each role, use the IAM policy simulator on: writing a parameter; writing and deleting in `sources/`; listing the bucket; starting Transcribe; reading the Gemini key; passing any role.
  2. Read each role's trust policy and compare it with the table in §17.2.
  3. Make one real denied call per role.
  4. Read a missing object and note the code.
- **Expected:** Only the rights in §17.2 are allowed. No function role trusts Transcribe. iam:PassRole exists only at L2 or L3, for one role. A missing object gives 403, and the code handles it.
- **Fails if:** An extra right or trust, or a missing one.
- **Evidence to keep:** Simulator results and the denied errors. Repeat for purge on Saturday: 5 minutes, from the buffer.

#### ST-05 · Tokens and job IDs

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S2 | 10 + 5 min | **NOT RUN** |

- **Objective:** A token opens its own job only, and errors say nothing.
- **Preconditions:** Two jobs.
- **Steps:**
  1. Use: no token; a wrong one; the other job's; a malformed one; a malformed ID; a missing ID.
  2. Compare status, body and headers.
- **Expected:** The same 404 each time.
- **Fails if:** Any difference, or any access.
- **Evidence to keep:** The responses.

#### ST-06 · Demo code and job quota

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S3 | 5 + 10 min | **NOT RUN** |

- **Objective:** The daily quota and the per-file limit hold.
- **Preconditions:** The counter set to 29 by hand; an entry with `max_jobs` 1.
- **Steps:**
  1. Send a wrong code.
  2. Create one job, then another.
  3. Create a second job for the full entry.
  4. Send two requests at once at 29.
  5. Put the counter back to its real value, or no job can be created until the next UTC day.
- **Expected:** 401; then 201 and 429; 409; exactly one of the two succeeds.
- **Fails if:** A 31st job, or a second job for the full entry.
- **Evidence to keep:** Responses and the counter.

#### ST-07 · Secrets stay hidden

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline, and the built frontend | Sun S2 | 15 + 10 min | **NOT RUN** |

- **Objective:** No key, demo code or token appears where it shouldn't.
- **Preconditions:** Marker values in place of each secret.
- **Steps:**
  1. Force every failure.
  2. Search logs, Lambda environment settings, the built frontend, URLs and the browser console.
- **Expected:** No marker, except the key in the request header to the stub and the token in `sessionStorage` and the Authorization header.
- **Fails if:** A marker anywhere else.
- **Evidence to keep:** The search commands and their empty output.

#### ST-08 · Switching off during a run

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the text agent ships | – | Offline, and one deployed timing | Not planned | Not estimated | **NOT RUN** |

- **Objective:** After a switch is off, nothing new starts.
- **Preconditions:** A stub that waits.
- **Steps:**
  1. Turn `text_model` off during a run.
  2. Start another job.
  3. On AWS, change a switch and read it every second.
- **Expected:** The running call ends; no later one starts. The delay is written down.
- **Fails if:** A new run after the change is visible.
- **Evidence to keep:** Test output and the measured delay.

#### ST-09 · No content in logs

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline, one case deployed | Sun S2 | 15 + 15 min, 5 waiting | **NOT RUN** |

- **Objective:** Transcript text, prompts and errors don't reach the logs.
- **Preconditions:** A marker phrase in the transcript and in error messages.
- **Steps:**
  1. Force handled, unhandled, timeout and out-of-memory failures.
  2. Search every log line.
- **Expected:** No marker. Every line has the job ID.
- **Fails if:** A marker in any line.
- **Evidence to keep:** The query and its empty result.

#### ST-10 · Nothing secret in the repository

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Local | Sun S3, and before every push | 10 + 15 min | **NOT RUN** |

- **Objective:** The public repository holds no secret or private material.
- **Preconditions:** Staged changes.
- **Steps:**
  1. Search staged files and history for keys, tokens, the demo code, email addresses, account IDs and media files.
- **Expected:** Nothing found.
- **Fails if:** Anything found. Then don't push.
- **Evidence to keep:** The command and its output.

#### ST-11 · Bucket protection

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S2 | 5 + 15 min | **NOT RUN** |

- **Objective:** The bucket is private and a frozen source can't be overwritten.
- **Preconditions:** One frozen source.
- **Steps:**
  1. Read an object with no credentials.
  2. Use plain HTTP.
  3. Write to `sources/` as administrator.
  4. Write to it as `start_transcription`'s role without `If-None-Match`, then with it on the existing key.
- **Expected:** All five are refused; the last one with 412. A normal freeze still works.
- **Fails if:** Any of them succeeds.
- **Evidence to keep:** Response codes, and ETag and `Last-Modified` before and after.

#### ST-12 · Flood of invalid requests

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | No | Deployed AWS | Mon | 10 + 15 min, 5 waiting | **NOT RUN** |

- **Objective:** See what the throttle really does.
- **Preconditions:** A4 deployed; our own API only; a local script.
- **Steps:**
  1. Send 50 invalid requests a second for 60 seconds.
  2. At the same time, poll one real job from another network.
  3. Read API and Lambda counts, concurrency and log size.
- **Expected:** Many 429s. Lambda invocations far below the number sent. No DynamoDB or Parameter Store read for invalid requests. A4 fires if the count passes 500.
- **Fails if:** Nearly all requests reach Lambda, or the workers are throttled. Real polling may fail: that's the accepted risk, and it's recorded.
- **Evidence to keep:** Counts sent, answered 429 and invoked; whether polling worked; the alarm email.

#### ST-13 · Token expiry and invalidation

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S2 | 5 + 10 min, 15 waiting | **NOT RUN** |

- **Objective:** A token ends when it should.
- **Preconditions:** Three finished jobs.
- **Steps:**
  1. Set `token_expires_at` of the first to the past.
  2. Remove `token_hash` from the second.
  3. Purge the third.
  4. Call GET and retry with each token.
  5. Open an earlier media link of the second at once, and after 15 minutes.
- **Expected:** 404 for all. The media link works at first and stops within 15 minutes.
- **Fails if:** Any token still works.
- **Evidence to keep:** Responses and times.

#### ST-14 · Direct invocation can't bypass the checks

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S1 | 5 + 20 min | **NOT RUN** |

- **Objective:** Invoking a function by hand gives no shortcut.
- **Preconditions:** Administrator access; an unregistered object; jobs in several states.
- **Steps:**
  1. Invoke `start_transcription` with a made-up event, a missing job, a refused job and extra fields.
  2. Invoke `build_recipe` for a job that isn't ready and for one whose source was never frozen.
  3. Invoke purge for a job that isn't due, without the operator flag.
  4. Read each function's resource policy.
- **Expected:** No Transcribe job, no model call, no deletion. Policies name only S3, API Gateway and our roles.
- **Fails if:** Any effect, or a wider policy.
- **Evidence to keep:** Outcome lines, job items, policies.

#### ST-15 · Hash mismatch at admission

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S1 | 5 + 10 min, 2 waiting | **NOT RUN** |

- **Objective:** If other bytes ever reach `uploads/`, admission still stops them.
- **Preconditions:** A job for a registered file. As administrator, put other bytes under its key.
- **Steps:**
  1. Let `start_transcription` run.
- **Expected:** `SOURCE_NOT_ALLOWED`; the upload is deleted; no source; no Transcribe job.
- **Fails if:** A source is written.
- **Evidence to keep:** Job item and listings.

#### ST-16 · What CloudTrail keeps

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 before the real Gemini key is entered, otherwise P1 | – | Deployed AWS | Not planned | Not estimated | **NOT RUN** |

- **Objective:** Learn whether parameter values appear in event history.
- **Preconditions:** A dummy String and a dummy SecureString parameter, deleted afterwards.
- **Steps:**
  1. Create and change both in the console.
  2. Wait for the events and read them.
- **Expected:** The values aren't there. If they are, hashes are accepted as a 90-day leftover, and the key is entered only if the SecureString value is hidden.
- **Fails if:** The SecureString's value is readable.
- **Evidence to keep:** The two events, with the account ID removed.

#### ST-17 · Shutdown, emergency and after the demo

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | No | Deployed AWS | Mon | 0 + 20 min | **NOT RUN** |

- **Objective:** §25.5 stops the app, and the purge goes on.
- **Preconditions:** One finished job; one waiting.
- **Steps:**
  1. Do §25.5 steps 1 to 3, timing each.
  2. Try to create a job, read a job and start a worker.
  3. Purge the finished job.
  4. Undo the steps. After submission, do them for good.
- **Expected:** New work stops within a minute. The API refuses calls. The purge still works.
- **Fails if:** A job can be created, a worker starts, or the purge stops.
- **Evidence to keep:** Times, responses, the purge report.

### Failure, recovery and purge tests

#### FR-01 · Duplicate and simultaneous events

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S2 | 10 + 10 min, 5 waiting | **NOT RUN** |

- **Objective:** One job gives one Transcribe job, whatever arrives twice.
- **Preconditions:** A registered clip.
- **Steps:**
  1. Invoke `start_transcription` five times at once with the same event.
  2. Do the same with the transcript event.
  3. Send the first event again after the job is done.
- **Expected:** One frozen source, one Transcribe job, one recipe. The other runs exit.
- **Fails if:** A second job or a changed recipe.
- **Evidence to keep:** Transcribe job list and `lease_conflict` lines.

#### FR-02 · Upload replaced

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Sat S1 | 15 + 1 min | **NOT RUN** |

- **Objective:** A change during admission can't slip through.
- **Preconditions:** A stand-in for S3 that can change an object between calls.
- **Steps:**
  1. Replace the upload before the download, during it, and after the freeze.
- **Expected:** `UPLOAD_CHANGED`, `UPLOAD_CHANGED`, no effect.
- **Fails if:** Unregistered bytes are frozen.
- **Evidence to keep:** Test output.

#### FR-03 · Source replaced during transcription

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P1 | – | Deployed AWS | If time is left | Not estimated | **NOT RUN** |

- **Objective:** A changed source is noticed afterwards.
- **Preconditions:** Administrator access; the bucket-policy denials lifted for this test.
- **Steps:**
  1. After the start, delete and rewrite the source with other bytes.
  2. In a second job, swap it and then put the right bytes back.
  3. Put the policy back.
- **Expected:** `SOURCE_MISMATCH` both times (the second through `Last-Modified`). No recipe, no model call. Transcribe did run.
- **Fails if:** A recipe from a changed source.
- **Evidence to keep:** Job items; the two `Last-Modified` values.

#### FR-04 · Crash after the source is frozen

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S2 | 5 + 10 min, 6 waiting | **NOT RUN** |

- **Objective:** The next run checks the existing source and goes on.
- **Preconditions:** `TEST_CRASH_POINT` = `after_freeze`.
- **Steps:**
  1. Upload; let it crash; clear the switch; wait for recovery.
- **Expected:** One source, not rewritten; one Transcribe job; `DONE`.
- **Fails if:** The job stays stuck, or a source is written twice.
- **Evidence to keep:** `Last-Modified` of the source; the `recovered` line; total time.

#### FR-05 · Crash while building the recipe

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S2 | 0 + 10 min, 12 waiting | **NOT RUN** |

- **Objective:** A lost worker is replaced with no browser open.
- **Preconditions:** `TEST_CRASH_POINT` = `in_segmenting`.
- **Steps:**
  1. Run a job; close the browser; clear the switch; wait.
- **Expected:** `DONE` within about 12 minutes.
- **Fails if:** Longer than 15 minutes, or never.
- **Evidence to keep:** Times from the log lines.

#### FR-06 · Lost S3 event

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P1 | – | Deployed AWS | If time is left | Not estimated | **NOT RUN** |

- **Objective:** A missing event doesn't lose the job.
- **Preconditions:** The bucket notification removed for the test.
- **Steps:**
  1. Upload; wait; put the notification back.
- **Expected:** Recovery starts the job at about 3 minutes.
- **Fails if:** It's never started.
- **Evidence to keep:** The `recovered` line.

#### FR-07 · Transcribe failure and the one retry

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S1 | 5 + 10 min, 5 waiting | **NOT RUN** |

- **Objective:** A failed job can be retried once, and only once.
- **Preconditions:** A registered file that Transcribe can't read.
- **Steps:**
  1. Upload; retry; retry again.
- **Expected:** `TRANSCRIBE_FAILED`; a job named -2; then 409 `RETRY_LIMIT_REACHED`.
- **Fails if:** A third Transcribe job.
- **Evidence to keep:** Job list and responses.

#### FR-08 · One bad item doesn't block recovery

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline | Sat S1 | 10 + 1 min | **NOT RUN** |

- **Objective:** Recovery handles every other item.
- **Preconditions:** Stand-in table with a malformed item first.
- **Steps:**
  1. Run recovery.
- **Expected:** The others are handled; `items_skipped` is 1; `NeedsAttention` is 1.
- **Fails if:** Others wait, or nothing is reported.
- **Evidence to keep:** Test output and the health line.

#### FR-09 · Gemini unavailable

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the text agent ships | – | Offline | Not planned | Not estimated | **NOT RUN** |

- **Objective:** The recipe doesn't depend on Gemini.
- **Preconditions:** A stub that always fails, and one that crashes the worker mid-call.
- **Steps:**
  1. Run a job with each.
- **Expected:** `DONE`, organized by code, the same bytes as with AI off. `text_run` was used once.
- **Fails if:** `FAILED`, a second run, or a different recipe.
- **Evidence to keep:** Both recipe hashes.

#### FR-10 · Alarm drill

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S3 | 0 + 10 min, 15 waiting | **NOT RUN** |

- **Objective:** A stopped schedule and a stuck job are noticed.
- **Preconditions:** SNS email confirmed.
- **Steps:**
  1. Disable the schedule; wait; enable it.
  2. Put one job past its deadline with a live lease.
- **Expected:** A1's email within about 15 minutes, and A3's within 5. Both clear.
- **Fails if:** No email.
- **Evidence to keep:** Both emails and the times.

#### FR-11 · Purge of one job

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S3 | 0 + 15 min, 2 waiting | **NOT RUN** |

- **Objective:** The function deletes everything it controls for one job, and only that job, and doesn't claim more.
- **Preconditions:** Two finished jobs, one with a second Transcribe attempt; FR-21's job, whose crashed run is marked open.
- **Steps:**
  1. Ask for the purge of the first.
  2. List its four prefixes and multipart uploads yourself, not through the app.
  3. Ask Transcribe for both job names.
  4. Open the second job.
  5. Purge FR-21's job and read its report.
- **Expected:** Nothing is left of the first. Both names are "not found". Its item is a ledger line with `DATA_DELETED` and temp_files "confirmed". The second job is untouched. FR-21's job is `DATA_DELETED` with temp_files "not_confirmed" and the right number of runs.
- **Fails if:** Anything is left, the second is changed, the state says more than `DATA_DELETED`, or an unchecked temporary file is reported as deleted.
- **Evidence to keep:** Listings before and after; both copies of `purge_report`.

#### FR-12 · Crash after the Transcribe start

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S2 | 0 + 15 min, 8 waiting | **NOT RUN** |

- **Objective:** The priority case: no second job, no blind trust.
- **Preconditions:** `TEST_CRASH_POINT` = `after_start`, so the job exists and the status is still `UPLOADED`.
- **Steps:**
  1. Upload; let it crash; check both states; clear the switch; wait for recovery.
- **Expected:** The existing job is asked for, compared and adopted. One Transcribe job. `DONE` within about 8 minutes of the crash.
- **Fails if:** A second job; a stuck job; or no `GetTranscriptionJob` call before `TRANSCRIBING` is set.
- **Evidence to keep:** Transcribe job list; the adopt outcome line; CloudTrail or log proof of the question; total time.

#### FR-13 · An existing job that isn't ours, or has failed

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S1 | 10 + 15 min, 5 waiting | **NOT RUN** |

- **Objective:** A job with the right name but the wrong content is refused.
- **Preconditions:** As administrator, start jobs named for two waiting test jobs less than 5 minutes before the function runs: one on another synthetic object, and one that will fail.
- **Steps:**
  1. Let `start_transcription` run for both.
- **Expected:** `TRANSCRIBE_MISMATCH` for the first; `TRANSCRIBE_FAILED` for the second. No transcript is read from either.
- **Fails if:** Either is adopted as a success.
- **Evidence to keep:** Job items and outcome lines.

#### FR-14 · Purge that fails part-way

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S1 | 5 + 20 min, 15 waiting | **NOT RUN** |

- **Objective:** A partial purge is detected, retried, raised and never called done.
- **Preconditions:** One finished job; a temporary denial of `DeleteObject` on `work/*` for purge's role.
- **Steps:**
  1. Ask for the purge.
  2. Read the state and report.
  3. Set `purge_attempts` to 9 and wait for one more try.
  4. Remove the denial and wait.
- **Expected:** `PURGING`, with work "failed" and the other stores done. Then `BLOCKED` and alarm A3. After the fix, `DATA_DELETED` with no help.
- **Fails if:** `DATA_DELETED` while files remain, or no alarm.
- **Evidence to keep:** Three copies of `purge_report`; the email; the final listing.

#### FR-15 · Parameter Store history cleanup

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | No | Deployed AWS | Mon | 5 + 10 min, 2 waiting | **NOT RUN** |

- **Objective:** A registry entry goes together with its old versions.
- **Preconditions:** An entry edited twice, so it has three versions; all its jobs purged.
- **Steps:**
  1. Read its history.
  2. Let purge delete the entry.
  3. Ask for the parameter and its history.
  4. Check that another entry still works.
- **Expected:** "Not found" for both. The other entry is fine.
- **Fails if:** A version can still be read, or the entry goes while a job of it isn't purged.
- **Evidence to keep:** The history before, and the errors after.

#### FR-16 · Lambda timeout protection

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if an agent ships | – | Deployed AWS | Not planned | Not estimated | **NOT RUN** |

- **Objective:** A worker that's killed loses nothing that was already shown.
- **Preconditions:** The function's timeout set to 60 s for the test; a stub or delay that uses it up after the recipe is saved.
- **Steps:**
  1. Run a job; let Lambda kill it; put the timeout back; wait.
- **Expected:** The recipe can be read all the time. Recovery finishes the job. No model run is repeated.
- **Fails if:** The recipe disappears, the job fails, or a run repeats.
- **Evidence to keep:** The timeout line, the job item, the run markers.

#### FR-17 · Vision timeout

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if vision ships | – | Offline, one case deployed | Not planned | Not estimated | **NOT RUN** |

- **Objective:** One slow frame or answer can't use up the stage.
- **Preconditions:** An FFmpeg stand-in that hangs; a model stub that never answers; one that blocks the event loop.
- **Steps:**
  1. Run the stage with each.
- **Expected:** FFmpeg is killed at 10 s and the model run ends at 40 s. The step is unavailable, the next one runs, and finished steps are kept.
- **Fails if:** A limit is passed by more than 5 s, or finished steps are lost.
- **Evidence to keep:** The timeline and the step files.

#### FR-18 · Duplicate upload

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | No | Deployed AWS | Mon | 0 + 10 min | **NOT RUN** |

- **Objective:** The same file twice does no harm.
- **Preconditions:** An entry with `max_jobs` 2.
- **Steps:**
  1. Press Upload twice quickly.
  2. Upload the same file in a second job.
  3. Try a third.
- **Expected:** At most one extra `CREATED` job, hidden after 2 hours. Two independent jobs. 409 for the third.
- **Fails if:** Jobs mix, or a third runs.
- **Evidence to keep:** Job items and responses.

#### FR-19 · Purge against running work

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Offline, one case deployed | Sun S1 | 15 + 15 min, 10 waiting | **NOT RUN** |

- **Objective:** A purge can't run alongside a worker, and a late transcript can't escape it.
- **Preconditions:** Stand-ins; on AWS, a job that's being transcribed.
- **Steps:**
  1. Ask for the purge while a lease is live.
  2. Ask for it while Transcribe is running, and with a stub that answers QUEUED.
  3. Send a transcript event after the fence.
- **Expected:** It waits for the lease. The inputs are deleted at once. It then waits for Transcribe, and deletes the job and the late transcript. A queued job (stub) is treated like a running one, and raises the alarm after 10 tries. The event changes nothing.
- **Fails if:** A worker writes after the fence, or a file appears after `DATA_DELETED`.
- **Evidence to keep:** The order of the log lines, and a listing 10 minutes later.

#### FR-20 · The environment purge

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0, after the demo | No | Deployed AWS, Google, local | Tue 22 Dec | 0 + 90 min | **NOT RUN** |

- **Objective:** Every store the project controls is empty, on time, and the rest is stated honestly.
- **Preconditions:** Submission done; Monday's tests done; O49 and O50 decided; the calendar entries of §21.6 exist.
- **Steps:**
  1. Do §21.5 rows 1 to 12 in order, starting at the planned time.
  2. Save the evidence of each row before going on.
  3. If a row fails, follow §21.7.
- **Expected:** Rows 1–10 pass before the hard deadline. Row 11 states class B runs not confirmed, class C with end dates, and class D as unknown. Only then is `FULLY_PURGED` (project-controlled stores) written.
- **Fails if:** A row fails, is skipped or has no evidence: `INCOMPLETE`. The deadline passes: missed, whatever happens later. The record says that Lambda's or a provider's internal copies were deleted.
- **Evidence to keep:** The private record, with a count and evidence for each row, the owner, and the start and end times.

#### FR-21 · Crash after the download

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S2 | 5 + 20 min, 10 waiting | **NOT RUN** |

- **Objective:** Files that a crashed run leaves in /tmp are removed before the next run works, and are never used.
- **Preconditions:** `TEST_CRASH_POINT` = after_download for the first job only, by its job ID in `start_transcription`; a registered synthetic clip; a second job ready. For the test, every run logs its run ID, its directory and what it found in /tmp/andaaz/ before the sweep.
- **Steps:**
  1. Start a job and let the function download the clip to its directory in /tmp.
  2. Force a crash: end the process at once, without finally. In a second round, let it sleep past a timeout that's set to 30 s for the test.
  3. **Without changing the configuration**, invoke the function for the second job straight away, up to five times, so that the same environment is likely to be reused.
  4. Read the log: did the new run find the old directory?
  5. Check that tmp_swept, with the crashed run's ID, comes before the claim and the download.
  6. Compare the two directories.
  7. Look at temp_runs of the crashed job.
- **Expected:** The old directory is found, removed and listed as gone before any other work. The new run has another directory, downloads again, and the job finishes with one Transcribe job. The crashed run stays marked open.
- **Fails if:** Any work before the sweep, the same directory, an old file read, or the crashed run marked clean. **If no try lands in the same environment,** the reuse part is `BLOCKED`, not PASS, and that's written down. UT-19 then covers the logic only.
- **Evidence to keep:** The log lines of both runs in order, with run IDs; the log stream names; temp_runs; which of the five tries reused the environment.

### End-to-end tests

#### E2E-01 · English video, AI off

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sat S5 | 0 + 30 min, 5 waiting | **NOT RUN** |

- **Objective:** The MVP works.
- **Preconditions:** Registered English clip with its script; agents off.
- **Steps:**
  1. Go from the browser's upload to the recipe.
  2. Compare every quote and time with the transcript by hand.
  3. Press Hear it on every step.
- **Expected:** The recipe follows the script; every quote and time matches; the audio plays the right words.
- **Fails if:** Anything invented, changed or missing without a note.
- **Evidence to keep:** Screenshots and the filled-in comparison.

#### E2E-02 · Hinglish video, AI off

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S1 | 0 + 30 min, 5 waiting | **NOT RUN** |

- **Objective:** The same for mixed speech.
- **Preconditions:** Registered Hinglish clip with its script.
- **Steps:**
  1. As E2E-01.
- **Expected:** No invented item; kept cooking words unchanged; amounts as in Appendix A. Transcription errors are counted and reported.
- **Fails if:** An invented item, or a kept word that was explained or merged.
- **Evidence to keep:** As E2E-01.

#### E2E-03 · AI text grouping

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the text agent ships | – | Deployed AWS and Google | Not planned | Not estimated | **NOT RUN** |

- **Objective:** AI changes the grouping only.
- **Preconditions:** As E2E-02, with `text_model` on.
- **Steps:**
  1. Run it and compare with E2E-02.
- **Expected:** "Grouped by AI" is shown. Every quote, time and amount is unchanged.
- **Fails if:** Any text, time or number differs.
- **Evidence to keep:** A comparison of the two files.

#### E2E-04 · Vision

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if vision ships | – | Deployed AWS and Google | Not planned | Not estimated | **NOT RUN** |

- **Objective:** Vision only adds a layer.
- **Preconditions:** As E2E-03, with `vision_model` on.
- **Steps:**
  1. Run it.
- **Expected:** Readings appear beside frames. `recipe.json` is the same with and without them.
- **Fails if:** `recipe.json` differs.
- **Evidence to keep:** Both file hashes.

#### E2E-05 · AI broken during the demo

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the text agent ships | – | Deployed AWS and Google | Not planned | Not estimated | **NOT RUN** |

- **Objective:** A broken key doesn't break the demo.
- **Preconditions:** A disabled test key.
- **Steps:**
  1. Run the demo path.
- **Expected:** `DONE`, with the code recipe.
- **Fails if:** `FAILED`, or no recipe.
- **Evidence to keep:** Screenshot and outcome line.

#### E2E-06 · The demo path, three times

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 | Yes | Deployed AWS | Sun S3 | 0 + 25 min, 10 waiting | **NOT RUN** |

- **Objective:** The demo repeats.
- **Preconditions:** Final build; `TEST_CRASH_POINT` empty.
- **Steps:**
  1. Run the demo path three times in a row.
- **Expected:** It works three times.
- **Fails if:** Any failure. Then start again from one.
- **Evidence to keep:** Three job records and times.

#### E2E-07 · Sample recipe with AWS off

| Priority | Blocks MVP | Environment | When | Set up + run | Status |
|---|---|---|---|---|---|
| P0 if the static sample ships | – | Local or Amplify | Mon, if the sample exists | 0 + 5 min | **NOT RUN** |

- **Objective:** There's something to show if AWS is down.
- **Preconditions:** The static sample, if O49 allows it.
- **Steps:**
  1. Turn the API off and open the sample.
- **Expected:** The full recipe screen works.
- **Fails if:** A missing file or a call to the API.
- **Evidence to keep:** Screenshot.

## 7. Evidence log and purge record

### 7.1 Tests

One row per run. A repeated test gets a new row. **Empty, because nothing has been run.**

| Test | Date and time (IST) | Commit | Result | Where the evidence is | Changes to the procedure | Notes |
|---|---|---|---|---|---|---|
| | | | | | | |

### 7.2 The environment purge

The private record has this form (§21.5). It's kept outside AWS and this repository. **Not started.**

| Field | Value |
|---|---|
| Owner | |
| Earliest T0; hard deadline | |
| Planned start; real start; end | |
| Rows 1–10: result, count, evidence for each | |
| Class B: runs whose temporary files aren't confirmed | |
| Class C: provider, what, end date if known | |
| Class D: "can't be known", per provider | |
| Escalation steps used; Support case number | |
| Status: `FULLY_PURGED` (project-controlled stores), `INCOMPLETE` or missed | |

## 8. Claims the project may make, and when

| Claim | Allowed only after |
|---|---|
| "Unregistered files are refused" | ST-01, ST-14, ST-15 pass |
| "Recovers from a crash after Transcribe starts" | FR-12 and FR-13 pass |
| "Works without Gemini" | E2E-01 and E2E-02 pass |
| "Job data is deleted within seven days" | FR-11, FR-14 and FR-15 pass. Say "from the stores we control" |
| "Everything was purged" | **Never in these words.** After FR-20: "every store the project controls was deleted and checked", with the statements on classes B, C and D next to it |
| "Temporary files never outlive a job" | **Never.** After UT-19 and FR-21: "the next run in the same environment removes them before it works" |
| "Lambda's copies were deleted" | **Never** for a crashed run or an environment that's gone |
| "Transcribe has access to two prefixes only" | IT-03 and ST-04 pass at L2 or L3. At L4, add "and may start jobs that write to our bucket". At L0 or L1, say "Transcribe uses the calling role's rights" |
| "The MVP is tested" | All 52 tests of category A have PASS on the submitted build |
| "The public API is rate limited" | ST-12 passes. Say "best effort" |
| "Transcribe processed exactly the registered bytes" | **Never** |
| "Nothing is kept by AWS or Google" | **Never** |
| "Works on real home cooking" | **Never, in this build** |
| "Least privilege", "secure", "audited" | **Never, in this build** |

*End of the checklist. All tests: NOT RUN.*
