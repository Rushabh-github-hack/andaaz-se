# Design 3.2.14: review checklist

**For:** `DESIGN(3.2.14).md` (proposed; not approved, implemented, deployed or tested) · **Date:** 2026-12-16

## How to read this

| Mark | Meaning |
|---|---|
| **PASS** | Supported by evidence that exists today. Only document checks can pass now. The evidence is named |
| **FAIL** | A known defect or a missing prerequisite |
| **UNVERIFIED** | Described in the design, but not shown by a test, the live account or a complete source |
| **ACCEPTED RISK** | Already accepted by the user, with the decision named |
| **UNVERIFIED (risk to accept)** | A risk the design proposes to accept. The user hasn't accepted it yet |

**Nothing about the running system can pass, because there is no running system.** Being described in the design is never counted as a pass. "Document check" means a script or a reading of the file by its author, not an independent review.

## 1. Internal consistency

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 1.1 | Every § reference points to an existing section | PASS | Scripted document check, 2026-12-16 |
| 1.2 | Every V, O, CH and test ID used is defined once (O2, O3, O15 and O30 refer to earlier revisions) | PASS | Scripted document check, 2026-12-16 |
| 1.3 | The five Mermaid diagrams render | PASS | Rendered with Mermaid 11, 2026-12-16 |
| 1.4 | The state diagram matches the transition table, and each transition has an owner | PASS | Author's comparison of §15.1 and §15.2 |
| 1.5 | Day-plan hours add up | PASS | Recalculated: 9 + 9 + 8.5 + 9 = 35.5, plus 4.5 of buffer = 40 |
| 1.6 | The design agrees with `CLAUDE.md` and `.claude/` | **FAIL** | They describe 3.2.5: five Lambdas, Bedrock, nine states. Needs O43 after approval |
| 1.7 | The design agrees with the PRD | **FAIL** | The PRD lists Bedrock (O21), and its main input is real cooking video. Both are stated openly |
| 1.8 | An independent person has reviewed the design | UNVERIFIED | That's the purpose of this file |

## 2. Security

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 2.1 | Every Lambda permission has a stated reason | PASS | Document check of §17.2. Says nothing about whether the list is sufficient |
| 2.2 | The permissions are sufficient and no wider in the account | UNVERIFIED | ST-04, IT-03 |
| 2.3 | No Lambda can change the control parameter | UNVERIFIED | ST-04 |
| 2.4 | An unregistered file can't reach Transcribe by any path | UNVERIFIED | ST-01, ST-02 |
| 2.5 | Wrong IDs and tokens get identical answers | UNVERIFIED | ST-05 |
| 2.6 | No secret or content in logs | UNVERIFIED | ST-07, ST-09 |
| 2.7 | The public URL can be created in this account | UNVERIFIED | IT-06 |
| 2.8 | No secrets, email addresses or account IDs in the three new files | PASS | Pattern search, 2026-12-16 |
| 2.9 | No per-IP limits | UNVERIFIED (risk to accept) | O41 |
| 2.10 | The job token in `sessionStorage` | UNVERIFIED (risk to accept) | O42 |
| 2.11 | The earlier broad `s3:ListBucket` trade-off | ACCEPTED RISK | Accepted in 3.2.5 §12.5. This design proposes to remove it |

## 3. Data retention

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 3.1 | Every stored object has a retention and deletion rule on paper | PASS | Document check of §21.3 |
| 3.2 | The gate isn't described as complete data-retention protection | PASS | Document check of §19 |
| 3.3 | What Transcribe keeps outside our bucket | UNVERIFIED | Documentation says it may store content. No period found |
| 3.4 | This account can apply the AI opt-out | UNVERIFIED | §19.4 |
| 3.5 | Versioning, replication, backups and log retention are as designed | UNVERIFIED | Needs the live account, not the template |
| 3.6 | The purge works within seven days | UNVERIFIED | FR-11. Never rehearsed |
| 3.7 | Synthetic content may stay with AWS and Google | UNVERIFIED (risk to accept) | O33 |
| 3.8 | Unregistered files are kept out of S3 | **FAIL** | By design they're stored briefly. A known limit (§19.2) |

## 4. AWS correctness

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 4.1 | The AWS claims the design depends on have a source and date | **FAIL** | V33 (presigned POST rules) has no source. The rest are in §30.1 |
| 4.2 | S3 returns a full-object SHA-256 after the copy | UNVERIFIED | IT-02. A fallback exists |
| 4.3 | Transcribe works without `s3:ListBucket` | UNVERIFIED | IT-03. AWS's example includes it |
| 4.4 | Both copy conditions work in one request | UNVERIFIED | IT-01 |
| 4.5 | SAM creates both Function URL permissions | UNVERIFIED | IT-06 |
| 4.6 | Service limits in this account | UNVERIFIED | New accounts can have lower Lambda limits (documented) |
| 4.7 | Transcribe's quality on Hinglish | UNVERIFIED | IT-05 |

## 5. Gemini correctness

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 5.1 | The model exists and takes text and images | UNVERIFIED | Documented (V14); no call made |
| 5.2 | Quality on Hindi and Hinglish transcripts | UNVERIFIED | IT-11 |
| 5.3 | Rate limits for this project | UNVERIFIED | Shown only in the project's console |
| 5.4 | Paid tier, prepaid balance and logging settings | UNVERIFIED | No Google project exists (O17) |
| 5.5 | How fast a disabled key stops working | UNVERIFIED | Not documented in the pages read |
| 5.6 | Prices | UNVERIFIED | Read on 2026-12-16; recheck on Day 1 |

## 6. Strands correctness

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 6.1 | The provider, package and settings exist | UNVERIFIED | Documentation and source read; not installed |
| 6.2 | One HTTP request per run | UNVERIFIED | IT-10. The stated ceiling is 2 |
| 6.3 | Turning off Strands and SDK retries works | UNVERIFIED | IT-10 |
| 6.4 | Deadlines stop a stalled stream | UNVERIFIED | IT-08 |
| 6.5 | The package fits in a Lambda ZIP | UNVERIFIED | IT-09. A container image is the fallback |

## 7. Source integrity

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 7.1 | The design doesn't claim proof of Transcribe's exact input | PASS | Document check of §20.2 |
| 7.2 | Overwritten uploads are caught | UNVERIFIED | FR-02 |
| 7.3 | A source that's swapped and restored is caught | UNVERIFIED | FR-03, which is optional |
| 7.4 | The bucket policy blocks other roles and not our copy | UNVERIFIED | ST-11, IT-01 |
| 7.5 | The gap that remains during transcription | UNVERIFIED (risk to accept) | O36 |

## 8. Provenance

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 8.1 | The design says a hash doesn't prove synthetic origin | PASS | Document check of §18.1 |
| 8.2 | The registration procedure has been tried | UNVERIFIED | Never done |
| 8.3 | Synthetic test videos exist | **FAIL** | None exists in the project, and how to make them is undecided (O9) |
| 8.4 | One job per entry holds under simultaneous requests | UNVERIFIED | FR-01, ST-02 |
| 8.5 | A wrongly registered file would be noticed | **FAIL** | The system can't detect it (§18.7). Only the operator's care limits it |

## 9. Recipe grounding

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 9.1 | No field lets a model write text, numbers or times into a recipe | PASS | Document check of the answer formats in §12.1 and §13.2 |
| 9.2 | The parser gives the expected result for every Appendix A row | UNVERIFIED | UT-01 |
| 9.3 | Negated and conditional sentences never give a gloss, ingredient or amount | UNVERIFIED | UT-04. Unlisted phrasings can still be missed |
| 9.4 | Quotes and times are unchanged from the transcript | UNVERIFIED | UT-02, UT-10, E2E-01, E2E-02 |
| 9.5 | Kept techniques have no gloss in the tables | PASS | Document check of Appendix B |
| 9.6 | The recipe is useful without AI | UNVERIFIED | E2E-01, E2E-02 |
| 9.7 | It works on real home cooking | UNVERIFIED | Can't be tested in this build |

## 10. Solo feasibility and four-day scope

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 10.1 | The core fits in four days | UNVERIFIED | Estimated at 29.5 of 40 hours. No task has been timed |
| 10.2 | Testing time is enough | UNVERIFIED | 40 needed tests. **The likeliest overrun** |
| 10.3 | Something is named to cut on each day | PASS | Document check of §26 |
| 10.4 | Decisions needed for Day 1 are made | **FAIL** | O9, O31–O33, O38 and O39 are open |
| 10.5 | Pre-event design documents are allowed in the repository | UNVERIFIED | The rules pages don't say (O7) |

## 11. Testability

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 11.1 | Each test has an objective, preconditions, steps, a result, and its need, AWS and cost flags | PASS | Document check of §24 |
| 11.2 | Tests exist as code | **FAIL** | None. Writing them before the event isn't allowed |
| 11.3 | Any test has been run | **FAIL** | None has |

## 12. Demo readiness

| # | Item | Mark | Evidence or gap |
|---|---|---|---|
| 12.1 | There's a demo that doesn't need Gemini or vision | UNVERIFIED | Designed (§26.8); not built |
| 12.2 | The sample recipe works with AWS unreachable | UNVERIFIED | E2E-07 |
| 12.3 | The demo path works three times in a row | UNVERIFIED | E2E-06 |
| 12.4 | The submission meets the event rules | UNVERIFIED | Checked against the rules pages on paper only |

## Result

**Ready for human review. Not ready to build or deploy.**

Before Day 1, the user needs to decide O9, O31, O32, O33, O34, O38 and O39. Before any job runs, checks 2.2 to 2.4, 3.5 and 4.2 to 4.5 need evidence from the live account.

Approved by: ________ · Date: ________ · *(to be filled in by the user only)*
