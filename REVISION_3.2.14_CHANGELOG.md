# Revision 3.2.14 changelog

| | |
|---|---|
| File | `DESIGN(3.2.14).md` |
| Previous revision | `DESIGN(3.2.13).md` (proposed, never approved) |
| Authoritative design | Still `DESIGN(3.2.5).md` |
| Date | 2026-12-16 |
| **Status** | **PROPOSED. Not approved, implemented, deployed or tested** |

**Confirmation:** this revision is documentation only. No code was written. No package was installed. No AWS resource, Google project or key was created. Transcribe and Gemini weren't called. **No test was run.** No earlier design file, changelog, the PRD, `CLAUDE.md` or `.claude/` file was changed.

Section references (§) are to `DESIGN(3.2.14).md`.

## 1. Why this revision exists

3.2.13 kept a wide product and added more protection around it. Its own estimate put 20–26.5 hours of extra work on an already full four-day plan. This revision narrows the product first, then drops what the narrower product doesn't need. It's written as a complete design, so an earlier revision isn't needed to build from it.

## 2. Material changes

The "Approved?" column shows whether the change touches something the user approved earlier. Those are the ones that most need a decision.

| # | Change | Approved earlier? | Section | Decision |
|---|---|---|---|---|
| CH1 | Only registered synthetic files are processed. There's no setting that allows external video | **Yes, changes it** | §1.3, §19 | O32 |
| CH2 | The text agent returns sentence IDs only. No AI sentences or translations. The recipe shows the cook's words, with fixed glosses | **Yes, changes it** | §11, §12 | O34 |
| CH3 | Vision answers closed questions per frame. No counts, measurements, estimates or intervals | **Yes, changes it** | §13 | O37 |
| CH4 | Four Lambdas instead of five | **Yes, changes it** | §8 | O38 |
| CH5 | Seven states instead of nine | **Yes, changes it** | §15 | O38 |
| CH6 | 200 MB and 10 minutes. The operator declares the duration; no `ffprobe` | **Yes, changes it** | §4.2 | O38 |
| CH7 | One registered SHA-256 replaces CRC64NVME and its fallbacks | **Yes, changes it** | §9.3, §20 | O39 |
| CH8 | No role has `s3:ListBucket` | **Yes, tightens it** | §17.2 | O39 |
| CH9 | Two alarms on built-in metrics, and a "taking longer" notice instead of three-state recovery health | **Yes, changes it** | §22, §7.2 | O40 |
| CH10 | Per-IP limits and lockout deferred | **Yes, changes it** | §17.1 | O41 |
| CH11 | One model answer per run, no repair; one vision run at a time | **Yes, tightens it** (B2, B3) | §12 | O41 |
| CH12 | `PURGE_DEADLINE` and the external-video records aren't built | **Yes, changes it** (C1, U4) | §21 | O32 |
| CH13 | `recipe.json` schema version 5 | **Yes, changes it** | §23.4 | O38 |
| — | `AWS_RETENTION_GATE` removed. An always-on admission check, and a plain account of what happens before a refusal, replace it | No (proposal O27) | §19 | O32 |
| — | One operator control parameter holds the switches and the registry, so stopping needs no redeploy | No | §18.3 | O32 |
| — | The code-built recipe is saved before any model call | No | §11.5 | O34 |
| — | Single-use run markers replace the call-reservation counter | No (proposal O25) | §12.4 | O41 |
| — | Run deadlines of 75 s and 60 s instead of 300 s | No (proposal O26) | §12.3 | O41 |
| — | The seven-day purge now covers synthetic job data too | Extends P4 | §21 | O35 |
| — | A static synthetic sample recipe as the minimum demo | No | §26.8 | O38 |
| — | Winter dishes and framing, to fit the event's theme | No | §2 | O44 |

## 3. Findings of 3.2.13 that this design resolves

"Resolved" means resolved **in the design**. Nothing has been tested.

| 3.2.13 finding | Here |
|---|---|
| The retention gate was presented as more than it is, and rested on a value the operator sets | No open value exists. §19.1 separates policy, check, pre-refusal facts, cleanup and purge |
| The plan didn't fit four days | Re-planned at about 40 hours with buffers; the core is 29.5 (§26) |
| Two overlapping gates with separate parsing and records | One control parameter, one parser, one claim |
| The kill switch needed a redeploy | The switches are read before each outside call |
| Up to 8 or 70 provisional requests per job | 7 intended, 14 at most, until a test measures it |
| A model failure could leave no recipe | The recipe is saved first |
| Stopping was described loosely | §12.5 says what each action stops and doesn't. None is called immediate |
| `kms:Decrypt` might not be needed for `aws/ssm` | Documentation read on 2026-12-16 says it's needed. Included |
| Wide `s3:ListBucket` | Removed |

## 4. Findings that stay unresolved

1. S3 stores, and a Lambda reads, an unregistered file before it's refused. (O28, a check before the upload, stays outside this build.)
2. The system can't tell whether a registered file is synthetic.
3. Transcribe doesn't report which bytes it read. The link is inferred.
4. What Transcribe keeps outside our bucket, and whether this account can opt out, is unknown.
5. Google may keep prompts and responses for up to 55 days. They can't be deleted by this project.
6. The real number of HTTP requests per agent run, and the behavior of the Strands hook before a forced structured-output call, are unmeasured.
7. How quickly a disabled Gemini key stops working isn't documented in the pages read.
8. Whether pre-event design documents may be in the public repository (O7).
9. How the synthetic videos will be made (O9). **This blocks Day 1.**

## 5. Earlier decisions kept

- **Product:** the cook's words and times kept exactly; quantities decided by the parser; vague stays vague; techniques never merged; missing information shown.
- **AI:** Strands only as a bounded layer; no custom tools; Gemini in place of Bedrock; code keeps control.
- **Privacy:** published material is synthetic only; safe logging; 5-day and 3-day backstops; the manual purge; the acquisition-based clock for any later external video.
- **Operation:** one manual retry per job; leases; one-minute recovery; one role per function; the demo code and job token.

§31.1 of the design lists each approved decision and what happens to it.

## 6. Risks

**To accept (each needs the user's decision)**

| Risk | Decision |
|---|---|
| Transcribe may keep synthetic content, and Google may for up to 55 days | O33 |
| The source-integrity gap during transcription | O36 |
| No per-IP limits during the event | O41 |
| The job token in `sessionStorage` can be read by an injected script | O42 |
| No evidence from real home cooking | O32 |

**New in this revision**

| Risk | Limit |
|---|---|
| Without AI sentences, people who don't read the cook's language get little help | Glosses, recognized ingredients, and audio |
| Code-built steps may be grouped badly | The text agent may improve them; the cook's sentences are always there |
| The word lists are small | The interface says the list covers only recognized words |
| Transcribe may need `s3:ListBucket` after all | Tested on Day 1; a narrow fallback is written down |
| The `api` role can both issue uploads and sign downloads | Listed in §17.2 |
| A wrongly declared duration raises cost | The size limit and the daily cap |
| 40 tests are marked as needed before the demo | The likeliest overrun in the plan. Offline tests are written with the code |

## 7. Tests

The test list is new: 55 tests in five groups (§24). 40 are needed before the demo. **None has been written or run.**

| 3.2.13 tests | Here |
|---|---|
| Parser rows Q, N, A | Kept in full (Appendix A), run by UT-01 |
| Grounding G1–G58 and later additions | Mostly unnecessary, because no model text exists. Replaced by UT-03 to UT-10 |
| Freeze F1–F18; source integrity SI1–SI12 | FR-01, FR-02, FR-03, IT-02, ST-11 |
| AWS gate AG1–AG17; provenance PV1–PV23 | ST-01 to ST-04, ST-08, UT-11 |
| Recovery status R1–R12 | Removed with the feature. Recovery itself: FR-04 to FR-08, FR-10 |
| Observed counts X1–X9 | Removed with the feature |
| Gemini and Strands tests | IT-08 to IT-12, ST-07, FR-09, UT-12, UT-13 |

## 8. Documentation read for this revision

§30 of the design lists 36 claims with their sources, dates, what each page establishes and the test still needed. Most pages were read on 2026-12-16 through a fetch tool, some only as summaries; those are marked. **Reading a page isn't a test.** One row, V33, has no source, because the pages returned no text.

## 9. Verification still required

**Before any job runs:** the account checks of §26.2; the live settings in §19.4; ST-01 and ST-04; O33.

**Before the text agent is turned on:** paid tier and logging settings in Google's console; UT-12, IT-08, IT-09, IT-10, ST-07, ST-08 and FR-09.

**Before vision is turned on:** all of that, UT-13 and the Day-3 core gate.

**Before submission:** every test marked "Needed: Yes", the purge rehearsal, and a repository check for secrets and private data.

## 10. Approval status

Everything here is proposed. Decisions O31–O44, and O7, O9, O16, O17, O19, O21 and O22, are open. If the design is approved, `CLAUDE.md` and the `.claude/` files need a separate update (O43), because they still describe 3.2.5 and would steer the build wrongly.
