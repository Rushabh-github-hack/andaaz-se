# Revision 3.2.10 changelog: bounded Strands integration, step titles, English vocabulary

- **Previous revision:** `DESIGN(3.2.9).md` (proposed, never approved as a whole)
- **New revision:** `DESIGN(3.2.10).md`
- **Revised twice the same day:** after the user's review (§11) and in a final correction pass (§12). Still one revision, still proposed.
- **Status: PROPOSED, NOT APPROVED.** `DESIGN(3.2.5).md` stays authoritative until the user approves 3.2.10. This file doesn't approve 3.2.9 either, and creating it doesn't authorize implementation.
- Documentation only. No code, infrastructure, IAM policy, package or AWS resource was created or changed. No AWS command was run and no model was invoked.

## 1. Revision lineage

**Sources read for this revision:** `CLAUDE.md`; `DESIGN(3.2.5).md` and `DESIGN(3.2.9).md` (compared in full with `diff`; 44 changed regions); `REVISION_3.2.6_CHANGELOG.md` to `REVISION_3.2.9_CHANGELOG.md`; `STRANDS_INTEGRATION_RESEARCH.md`; the `project-guardrails` and `recipe-evidence-pipeline` skills.

**Accepted changes carried forward from 3.2.9.** Each requirement 3.2.9 changed from 3.2.5 traces to a decision the user approved, or follows directly from one:

| Change from 3.2.5 to 3.2.9 | Approval |
|---|---|
| Log retention 14 → 3 days; S3 lifecycle 7 → 5 days, as backstops; manual purge mandatory | P4 (2026-12-12) |
| `expires_at = min(now + 5 days, PURGE_DEADLINE)`; capped POST and GET lifetimes; `503` and `404` after the cutoff | C1 (3.2.8) |
| Workers stop at the cutoff; the parameter is mandatory and fails closed | U4 |
| No sensitive traceback or error contents in logs; no job ID or IP hash as a metric dimension | C2 |
| §12.5 conditions: authorized external videos and synthetic material; no recordings from anyone; seven days from when each file is obtained | U1, U8 and U9 (as adjusted), O2 |
| §12.10 rewrite: permission record, acquisition record, per-video deadlines, purge runbook, D6 gate, exemptions | U1–U3, U5, U9, D2, D4–D6 |
| Independently authored synthetic test rows; no source speech kept | D4, U5, U6 |
| §6.1 test inputs and the synthetic-first experiment order | U2 and U9 gates, O2, O9 (how synthetic media is made stays open) |
| Official event rules recorded; entry confirmed | U10, O1 (answered) |
| Public video uses synthetic material only | O2 (decided) |

**Carried forward but not approved (still flagged as in 3.2.9):** the earliest-cutoff rule (O3 open); the `none` value (O4); O5–O9; the 24-hour upload guideline; "another copy doesn't restart a clock"; the permission record's location and access; the acquisition record's form.

**Carried forward and flagged here:** the §2.1 sentence that Bedrock-side retention depends on settings and the model. It isn't a decision. It corrects an unverified 3.2.5 claim ("Nothing is stored") and supports D6.

**Superseded:** P1 and P3 (participant recordings), already superseded in 3.2.9.

**Not established, so not treated as approved:** 3.2.9 as a whole. No message or document approves it as a complete replacement for 3.2.5.

## 2. Decisions applied (user's direction, 2026-12-13)

| ID | Decision | Status in 3.2.10 |
|---|---|---|
| B1 | Option C: Strands as the model-calling layer inside `SEGMENTING` and `ANALYZING_VISUALS` only | Direction approved |
| B2 | One bounded text agent, no custom tools, structured output, explicit limits; validation, grounding, retries and fallback in code | Direction approved; §8.1 rules proposed |
| B3 | One bounded vision agent per step, only that step's context and frames, no custom tools | Direction approved; §8.1 rules proposed |
| B4 | `look_closer` deferred | Approved; applied |
| B5 | Deterministic responsibilities stay in code; agents get no AWS tools, credentials, tokens or write capability | Approved; applied |
| B6 | The configuration and safety requirements listed in the task | Requirements approved; values and mechanisms proposed, many **(verify)** |
| B7 | Don't trust step titles without grounding; prefer deterministic titles (R6) | Direction approved; §6.6 rules proposed |
| B8 | English vocabulary only with clear meaning; unknown stays unknown; no weaker grounding (R7) | Direction approved; §6.3–§6.5 additions proposed |
| B9 | Visual bisection deferred to a possible post-MVP enhancement (review corrections) | Approved; applied |
| B10 | One manual retry per job, enforced atomically, not by IP limits (final correction) | Direction approved; attribute name and error code proposed |

## 3. Changed sections

| Section | Change | Reason |
|---|---|---|
| Header, §0.2, §0.13 heading, §0.14 (new), §30 heading, §31 (new) | Revision bookkeeping and lineage; the §0.2 Strands row marked as reversed | History |
| §1, §2 diagram, §2.1, §2.2, §3.2 diagram | Bedrock is called through bounded Strands agents; the library is pinned in `build_recipe`; Strands features not used are listed | B1 |
| §4.1, §4.2 | A missing model configuration counts as a model failure; the continuation reserve becomes the model-call reserve (390 s, estimate); agents never touch job state | B5, B6 |
| §6.2 | The segmenting call is one bounded text-agent run; no step titles from the model; an optional `dish_name_as_spoken`, checked exactly; repair split between Strands' schema retry and one semantic repair; fallback titles | B2, B7 |
| §6.3 | G-D adds *they* and the conditional English vocabulary; G-H lists more vague words and **requires the same phrase or its fixed rendering**; G-I vague durations; G-K English cues and state forms; G-L preparation descriptors; the verifier goes through an agent; new tests G59–G73; acceptance criteria | B8 (R7) |
| §6.3.1 | Lexicon checks L8–L10; the techniques acceptance now covers L1–L10 | B8 |
| §6.4 | English forms, the "a/an" guard, the vague-amount rendering table | B8 |
| §6.5 | Rows Q36–Q43, N11–N14, A7; acceptance criteria | B8 |
| §6.6 | Code-built step titles and recipe title; tests ST1–ST8 | B7 (R6) |
| §7.2, §7.3, §7.5 | One bounded vision agent per step, with input limited to the step; bisection through an agent; failure rows | B3 |
| §7.6 | Rewritten: Option C chosen, A and B rejected; `look_closer` deferred | B1, B4 |
| §8 | Ownership table (titles move to code); Bedrock call rules | B5, B7 |
| §8.1 (new) | Agent scope, explicit configuration, limits, outcome table, cutoff points, data and U2 gate, model access as a blocking dependency, verified and unverified items, tests SA1–SA14 | B2–B6 |
| §9.1, §9.4 | Recipe title from the cook's phrase with `title_utterance`; step title example "Add ghee" | B7 |
| §12.5, §12.6, §12.11 | IAM unchanged (verify Converse permission); model-call log fields and Strands logging rules; cutoff inside the agent; PD10, PD11, PL3 | B6 |
| §13, §14.1, §14.2, §14.4 | `agents.py` and `titles.py`; no default model IDs; `BEDROCK_REGION`; Strands checks and the model smoke test | B6 |
| §15 | Before-event and day rows; a Strands work table with estimates; must/should table; cut item 1 and a note on Strands; never-cut list | Task item 10 |
| §16 | D10 reversed; D17 (titles) added | B1, B7 |
| §17.1–§17.4 | Four new risks, package-size row updated, A15, Strands and Bedrock verification items, new status rows | Verification |
| §18 | Item 5 marked blocking; item 10 decided; B1–B8; open O10–O14 | Decisions |
| §19 | Success criterion 7 and the demo note | B1 |

## 4. How R6 and R7 were resolved

**R6 (unchecked step titles).** The model no longer writes titles. In ASSEMBLING, code takes a step's first sentence that passed grounding and uses its first action (the allowed English form, or the cook's kept word) and its first ingredient. Otherwise the title is "Step n". The recipe title is the dish name only if the cook's exact phrase is found in an utterance, otherwise "Recipe from this video". Titles can't carry anything grounding didn't check. In the research example, "Heat oil" becomes "Add oil" (ST1). Deterministic generation needed no change to the step's `title` field. The recipe title needed one optional field (`title_utterance`) to show where it came from.

**R7 (English vocabulary).** There's no parser or lexicon code yet (Phase 0), so the inspection was of the design's specifications: §6.3 (G-A to G-N), §6.3.1 (action lexicon, L1–L7), §6.4 and §6.5 (Q1–Q35, N1–N10, A1–A6). Findings:
- *some* and the other English vague words were in G-H's detection list but in no parser row. §6.5 had only Hindi vague forms and "as per taste". So `quantity_as_spoken: "some"` would have been an unknown form, classed `ambiguous` (A10).
- G-H accepted **any** vague expression for any other. That would let "bahut saara" (a lot) become "a little". This is tightened, not relaxed.
- G-K listed English cues only on the AI side. A cook speaking English ("until golden brown") couldn't support an "until" sentence.
- *chopped* was in no list. *chop* is listed as a form `cut` must not use. So "chopped onions" failed G-D, which was safe.
- *they* wasn't among the allowed pronouns.

Additions: English vague forms with an "a/an" guard; a three-row rendering table (*thoda sa* → "a little", *thoda aur* → "a little more", *swaad anusaar* → "to taste"); English completion cues and state forms; preparation descriptors accepted only when copied, kept when the cook said them, never actions, and no Hindi rendering; vague durations only when copied. Unknown words still fail. The fallback is still the cook's words. Tests cover English and Hindi/Hinglish: G59–G73, Q36–Q43, N11–N14, A7, L8–L10.

## 5. Deliberately excluded

| Item | Why |
|---|---|
| `look_closer` and the `VISUAL_LOOK_CLOSER` variable proposed in the research | B4: deferred. No code, call, permission, test or plan item |
| Visual bisection (midpoint refine frames and refinement questions) | B9 (review): deferred. No code, call, budget, test or plan item |
| A watchdog thread calling `agent.cancel()` (research §8; in the first 3.2.10 text) | Review: removed. It can't abort a sent non-streaming request, and the before-call hook stops a run at the same boundary |
| Research tests S5 and S6 (tool budget, tool frame check) | They test `look_closer` only |
| A turn limit of 4 for the vision agent (research §8) | With no tools, 2 is enough |
| Bedrock's own structured-outputs feature | Strands' tool-based structured output needs no such feature, and Nova models don't offer it |
| Streaming (ConverseStream) | Not needed; would need `bedrock:InvokeModelWithResponseStream` |
| A model commitment (Nova Lite, Claude Haiku 4.5 or another) | Access, quotas, cost, image support, Region and retention aren't verified |
| The illustrative Python in the research | Not treated as executable or API-accurate |
| The AWS Support case number | Design files may be published; the design says a request is pending and keeps the reference elsewhere |
| Fixed renderings for *bahut saara*, *zyada*, *kaafi*, *andaaz se* | Meaning not clear enough for one English phrase; the cook's words are shown |
| Participles of action verbs as descriptors (*grated, peeled, boiled, soaked, fried, roasted*) | They could be confused with action forms; they stay out of the vocabulary |
| Hindi descriptor detection | Open (O11) |
| Edits to `CLAUDE.md`, skills, agents, earlier designs or changelogs | Not allowed by the task |

## 6. Unresolved decisions

- **New:** O10 (fall back to direct Converse if Strands fails a Day-1 check), O11 (Hindi descriptors), O12 (inference profiles), O13 (the changes reserved for the user: `BEDROCK_REGION`, `title_utterance`, SDK retries 5 → 3, continuation reserve 120 s → 390 s, the stricter G-H rule), O14 (update instruction files after approval), O15 (review: manual retries; **decided in the final pass as B10**). O13 now also lists the 390 s cutoff margin before model calls, and SDK retries off for model calls.
- **Carried:** O3–O9; §18 items 1–8 and 11–16. Item 5 (models) is now marked blocking.
- 3.2.9 as a whole isn't approved.

## 7. Verification still outstanding

Nothing below has been checked by running anything.

- **Model access:** no model is known to be callable in `ap-southeast-2`; Nova Lite and Nova Micro showed zero applied quotas on 2026-12-13, and a Support request is pending.
- **Strands, against the pinned release:** signatures and import paths; the `limits` argument and how retries count as turns; the success stop reason with structured output; that `retry_strategy=None` turns retries off; what `callback_handler=None` and the `strands` logger emit; whether exceptions carry prompt text; hook cancellation before a model call; whether `agent.cancel()` has any effect while a non-streaming request is in flight (no longer relied on); whether the number of SDK attempts can be read; the image block format; agents in separate threads; no telemetry by default; package size and cold start.
- **Bedrock:** Converse needing only `bedrock:InvokeModel`; inference-profile ARNs and destinations; image limits per request; quotas; the retention checks of D6 and U2; whether throttled requests and requests that time out on the client side are billed; whether the read timeout bounds a non-streaming response; how long adaptive retry mode can hold a request back; that Lambda ends an invocation at its timeout.
- **Tests:** SA1–SA17, ST1–ST15, E2E1, G59–G73, Q36–Q43, N11–N14, A7, L8–L10, PD10–PD15, PL3 and MR1–MR6 are specified, not written or run. SA14 is blocked by model access. All earlier outstanding items (§17.3, §17.4) remain.
- **Estimates:** the 390 s reserve and cutoff margin, 3 SDK attempts, 2 calls per run, the budget table's ceilings (8 requests per job with visuals off and 70 with them on, the one manual retry included), `max_tokens`, and the 13.5–17.5 h of added work.

## 8. Sources

No new web pages were read for this revision. The Strands and Bedrock facts come from `STRANDS_INTEGRATION_RESEARCH.md` §2.1, §9 and §13 (official documentation read on 2026-12-13, some only as summaries, labelled there). The account state (region, zero quotas, pending request) is as the user reported it on 2026-12-13.

## 9. Consistency review

Done on 2026-12-13, after writing. Documentation checks only; nothing was executed except text tools.
- **What was re-read:** every region that differs from 3.2.9 (77 regions by `diff`), and this changelog. The ~2,800 lines carried unchanged from 3.2.9 weren't re-read line by line; the diff shows they are byte-identical apart from line endings, which stay CRLF.
- **Sections and references:** headings run §0–§31 in order, with §0.14 after §0.13 and §8.1 after §8. A script found no `§` reference in the new text, or in this changelog, that points to a missing heading.
- **Test and decision IDs:** every SA, ST, G, Q, N, A, L, PD, PL, B and O ID used in the new text is defined as a table row. Code-block fences: 26, an even number, as in 3.2.9.
- **Accepted requirements:** every line `diff` shows as removed from 3.2.9 was reviewed. Each was replaced on purpose by the changes in §3. §12.10, the U1–U10 register, the P4, D, C1 and C2 decisions and PD1–PD9 are untouched.
- **Approval status:** O3–O9 and the earlier §18 items stay open. B1–B8 are recorded as the user's direction, with the detailed rules marked proposed. O10–O14 are open.
- **`look_closer`:** it appears only as deferred (§0.14, §7.6, D10, B4, §31). No environment variable, test, permission or plan item for it.
- **Model access:** every mention says that no model is known to be callable, or that a step is blocked until access is verified.
- **Corrections made during the review:** O14 and §10 named the wrong instruction files. Two source labels were too strong: the console handler's output, and the stop-reason list, which was only read as a summary. The bisection sentence contradicted the agent wording. Per-job call ceilings left out the optional extras. Two double blank lines.
- **Files:** a SHA-256 snapshot of the project files (including `.claude` and `.gitignore`), before and after, differs only by `DESIGN(3.2.10).md` and this changelog, both new. `git status` shows both as untracked; nothing was staged or committed (the repository has no commits).

## 10. Stale outside this revision (not edited, as instructed)

`CLAUDE.md` §4 ("Strands only if the event requires it"), the `project-guardrails` skill (Strands listed as an open §18 decision) and the `recipe-evidence-pipeline` skill (segmenting as "one Bedrock call") still describe 3.2.5. A text search of `.claude` found no other mention of Strands; the research report's statement that the `aws-architecture-researcher` agent also mentions it was wrong. They should be updated only after this revision is approved (O14).

## 11. Review corrections (2026-12-13)

The user reviewed the first 3.2.10 text and asked for six corrections. They're applied to `DESIGN(3.2.10).md` in place; no earlier revision was touched. Documentation only: nothing was implemented, installed, run or invoked.

| # | Correction | What changed | Sections |
|---|---|---|---|
| 1 | Defer visual bisection | §7.3's "optional extra" becomes a deferred post-MVP enhancement: no midpoint frames, no `role: "refine"` frames, no refinement questions. The sampled-frame boundary intervals stay the MVP approach. Removed from the §8.1 call ceilings, the §12.3 cost limits ("3 refine frames per boundary"), the §15 optional extras and cut list. Recorded as B9, with a §17.1 risk row (intervals only as narrow as frame spacing). P3's note and §7.6 updated | §0.14, §7.3, §7.4, §7.6, §8.1, §12.3, §15, §17.1, §18 |
| 2 | One model-call budget | A new "Model-call budget" table in §8.1 is the only place ceilings are set. It separates model calls from SDK attempts (up to 3 per call), says any attempt may be billable, and counts the stage attempts, vision re-runs after a lost invocation (previously unstated), the verifier (0 while off), and deferred features (0). Per job: 4 calls and 12 attempts with visuals off; 66 calls and 198 attempts with visuals on. Manual retries can add a segmenting allowance each, and aren't capped (new O15); the §12.3 spend bound now says so. Enforcement points listed; SA17 added | §8, §8.1, §12.3, §18 |
| 3 | Timeout and watchdog | A "Time limits" table covers before the agent is built, before every call, before a stage-code repair, while a call is in flight, and after it returns, for both agents. 390 s stays a provisional estimate, and the text explains why it isn't a proven bound. The watchdog thread is removed, and `agent.cancel()` is no longer relied on. New: a model call also needs `PURGE_DEADLINE` to be at least 390 s away, so SDK retries inside a call aren't sent after the cutoff (added to O13 as a change for the user to approve). New stage codes `model_time_reserve`, `model_budget_exhausted`, `model_cutoff_margin`. Lease release, continuation and fallback are stated for each case. SA9 rewritten; SA15, SA16 and PD12 added | §4.2, §4.6, §8.1, §12.11, §17.1, §17.3 |
| 4 | Title tests | The title rule is tighter: the ingredient must be in the first action's object phrase, it's the full lexicon entry (compound names kept whole), and anything uncertain gives "Step n". ST6's expected title changes from "Stir carrots" to "Stir" for that reason. ST9–ST15 added: several ingredients, compound names, no ingredient, several actions, kept Hindi actions, no usable sentence, and a "nothing added" check over G1–G73 and E2E1 | §6.6, §9.4 |
| 5 | End-to-end English test | E2E1: a synthetic English transcript with the five requested sentences, through real utterance splitting, grounding, parsing and assembling, with a stub model in three runs (faithful, and two sets of unfaithful rewrites that must fall back). It checks vague quantities stay vague, *a cup* is 1 cup unconverted, *chopped* never becomes an action, completion appears only where the cook said it, the titles, and determinism | §6.6 |
| 6 | Consistency | Test ranges, §13, §14.4, §15 (estimates now 12–16 h), §17.4, §0.14 and §31 updated. 3.2.5 stays authoritative; 3.2.9 isn't promoted; O3–O15 stay open | throughout |

**Review checks** (text tools only):
- **References and IDs:** a script found no `§` reference in the new or changed lines that points to a missing heading. Every new ID (SA15–SA17, PD12, ST9–ST15, E2E1, B9, O15) is defined exactly once as a table row or a heading. Code-block fences are still 26.
- **Leftovers:** no mention of bisection, refine frames, a watchdog or `agent.cancel()` remains except as deferred, removed or not relied on. No old test range (ST1–ST8, PD10–PD11, SA1–SA14) or old open-item range (O3–O14, O10–O14) remains in the design.
- **Approval status:** B9 is recorded as the user's review direction. Every rule written for it, and for corrections 2–5, is proposed. O15 and the cutoff-margin part of O13 are open.
- **Files:** only `DESIGN(3.2.10).md` and this changelog changed (hash comparison below, §9's method).

## 12. Final correction pass (2026-12-13)

Three corrections the user asked for, applied in place to `DESIGN(3.2.10).md`. Documentation only.

**1. One manual retry per job (B10).**
- **Rule.** `POST /jobs/{id}/retry` keeps its conditional `UpdateItem`, now with `manual_retries=if_not_exists(manual_retries, :zero) + :one` and the extra condition `attribute_not_exists(manual_retries) OR manual_retries < 1`.
- **Atomic.** Because the counter and the status change are one conditional write on one item, concurrent requests can't both pass (verify; MR3). IP limits play no part.
- **Error code.** `409 RETRY_LIMIT_REACHED` when the retry is used. `GET` reports `error.retryable` as false once it's used, and the UI hides Retry.
- **Conflict and smallest change.** Earlier text let every retryable failure be retried any number of times. A per-job counter makes a second failure final, even one unrelated to the model. The smallest change is one attribute, one condition and one error code, with no new state, route or permission (§4.5).
- **Tests.** MR1–MR6 added.
- **Updated sections:** §2.4, §4.5–§4.7, §10, §11, §8.1 budget, §12.3, §15 (table row 7, Retry button), §17.1, §17.3, §18.

**2. The cutoff guarantee corrected.**
- **The earlier claim didn't hold.** The review text said the 390 s margin kept SDK retries from being sent after the cutoff. It rested on an unproven time estimate, and on a Strands hook that doesn't see retries inside the SDK.
- **Sources read** (2026-12-13): the botocore `Config` reference (botocore 1.44.23), word for word, and the boto3 retries guide, partly as a summary.
- **Findings:**
  - `total_max_attempts` includes the first request, and 1 means no retries.
  - `max_attempts` counts only retries. So the earlier `max_attempts: 3` allowed up to 4 requests per call, not 3, and 3.2.5's `max_attempts: 5` allowed up to 6.
  - `connect_timeout` and `read_timeout` are separate timeouts; no total-deadline setting was found.
- **Chosen: A with C.** SDK retries are off for model requests (`retries={"mode": "standard", "total_max_attempts": 1}`), so one model call is one request, and code's checks come right before every request. A request already in flight at the cutoff is accepted as unrecallable; its response is discarded and nothing is persisted.
- **B not chosen.** There's no documented total deadline, and one built in code can't recall a sent request.
- **Guaranteed vs not.** The design now lists what is guaranteed (no request within 390 s of the cutoff, no SDK retry at all, no output persisted after the cutoff) and what isn't (that an in-flight request ends before the cutoff, what Bedrock does with it, a write started just before the cutoff).
- **390 s unchanged.** It stays a provisional estimate, now set against an expected ~130 s per request.
- **Tests.** SA2, SA8, SA17 and PD11 changed; PD13 (just inside and outside the margin), PD14 (a request crossing the deadline, then failing) and PD15 (nothing persisted after the deadline) added. §17.1 has a new risk: with no SDK retries, throttling gives more fallbacks.

**3. Consistency.**
- **Model-call ceilings:** per job, the retry included, 8 calls and 8 requests (visuals off), or 70 and 70 (visuals on). Earlier figures (66 calls, 198 SDK attempts, "per retry") are gone.
- **Agreement:** §4.5–§4.7, §8.1, §12.3, §12.11, §15, §17, §18, §0.14 and §31 now agree on the retry limit, timeouts and cost.
- **O-items:** O15 is marked decided (B10). O13 now lists SDK retries off (was 5) and `manual_retries` with its single retry. The open items are O3–O14.
- **Estimates:** the added work is now about 13.5–17.5 h (estimate).

**Checks** (text tools only):
- A script found no `§` reference in new or changed lines pointing to a missing heading.
- Every new ID (MR1–MR6, PD13–PD15, B10) is defined exactly once.
- Code fences: 26.
- No "66", "198", "SDK attempts" ceilings, `max_attempts: 3` setting, adaptive retry mode, or uncapped-retry wording remains, except as history.
- Only the two 3.2.10 files changed.

**Still to verify** (nothing run):
- Strands passes `total_max_attempts=1` through, and `total_max_attempts=1` stops retries after timeouts and connection errors in the pinned botocore.
- The before-call hook fires before a structured-output retry.
- Whether `read_timeout` bounds a non-streaming request's total time.
- How Bedrock bills throttled, timed-out and discarded requests.
- DynamoDB conditional-write atomicity for MR3.
- Plus everything listed in §7 above. Model access is still blocking.
