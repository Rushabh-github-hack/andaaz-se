# Andaaz Se: project instructions for Claude Code

## 1. What this project is

**Andaaz Se** turns a cooking video, often an older relative speaking Hindi, English or a mix, into a step-by-step recipe. Every step, ingredient and amount links back to the cook's exact words and the moment they were said. It never fills in what the cook didn't say.

- **Event:** AWS Winter Hacks, 17 December 8 AM IST to 20 December midnight IST (design header and Appendix A). Solo build, four days.
- **Builder:** one person. No team roles, reviewers, pull-request process or hand-offs between people. Don't add any.
- **No model training.** Speech: Amazon Transcribe. Generative AI: **Google Gemini**, an outside provider and not an AWS service. Bedrock isn't available in this account: don't redesign around it, recommend account upgrades or search for other Bedrock models.

### Source of truth

| File | Authority | May Claude edit it? |
|---|---|---|
| `DESIGN_HACKATHON.md` | **The technical and implementation design.** Approved 17 December 2026 | Only for a change the user approves, in place (below) |
| `HACKATHON_TEST_CHECKLIST.md` | **Verification and acceptance tests**, and their status | Status and evidence lines after a real run. Procedures only with an approved change |
| `HACKATHON_DESIGN_CHANGELOG.md` | History of changes and decisions | Append an entry |
| `RESEARCH_ISSUES_1-4.md` (Issues 1–5) | Supporting evidence and rationale. **Not a specification.** Its Appendix D holds the amount test data until D2.3 | No, except on request |
| `research/andaaz-research-review/*.md` (eight documents, 18 December 2026) | **Research and proposals. Not approved, not a specification.** See "Research review" below | No, except on request |
| `AI07_EXPERIMENT_READINESS_REPORT.md`, `AI07_V0V1V2_REFERENCE_BASED_EVALUATION.md` (19 December 2026) | Evidence reports on the V0/V1/V2 Transcribe run. Evidence **PARTIAL**. Not a checklist result | No, except on request |
| `GEMINI_SEGMENTATION_*.md` (five reports in the project root, 19 December 2026) | **Research evidence** for decision D-10 (sentence segmentation). Not a specification, not an approval | No, except on request |
| `PRD for AWS.txt` | Product requirements, where they don't conflict with the design (design §2 says which are covered) | No |
| `CLAUDE.md`, `.claude/agents/*`, `.claude/skills/*` | Working instructions, **below the design and the checklist** | Yes, when asked |
| Every other `DESIGN*.md`, `REVISION_*`, `DESIGN_3.2.*` checklist, `A13-*`, `STRANDS_*` | **History only.** Never cite them as current, never build from them | No |

If an instruction file, a skill or an agent disagrees with the design or the checklist, **they win**. Say what the conflict is; don't silently pick one.

### Authority order (highest first)
1. **The user's explicit approval**, given in chat. Nothing else approves anything.
2. **`DESIGN_HACKATHON.md`**: the approved design, until the user approves a revised one.
3. **`HACKATHON_TEST_CHECKLIST.md`**: what "done" means.
4. **`P1_IMPLEMENTATION_PLAN.md`**: a snapshot of 17 December. It is not authority for status. Where it disagrees with the design or checklist, they win.
5. **Research documents**, in this role each:
   - `RECOMMENDED_ARCHITECTURE.md`: the current *recommended direction*. Guidance, not approval.
   - `PROPOSED_DESIGN_CHANGES.md`: the proposals (A1, B1, B2, B3, C1–C3, E1, E2, Q1). Proposals only.
   - `DECISION_REGISTER.md`: the open decisions and what is verified. It records; it doesn't decide.
   - `EVALUATION_METHODOLOGY.md`: the *proposed* AI-07 method. Not a checklist test until the user approves.
   - The other four: evidence and analysis.
6. This file, agents and skills: working instructions, below all of the above.

**If the research and the approved design disagree, record the conflict and keep following the design.** Known conflicts are in "Research review" below.

Section numbers (§x.y) below refer to `DESIGN_HACKATHON.md`.

### Changing the design
The user approves the change first. Then edit `DESIGN_HACKATHON.md` (and the checklist, if tests change) **in place**, and add a changelog entry. **Don't create numbered or "final" copies of the design.** Until approved, an idea is a proposal.

## 2. When to build

- **Implementation of the approved design has started:** `backend/`, `scripts/` and `template.yaml` exist. The go-ahead covers **the approved design only**, in the order of §18. You don't need to ask again before each ordinary step of it.
- **It does not cover anything proposed in the research review** (A1, B1, B2, B3, C1–C3, E1, E2, Q1 and every item in `DECISION_REGISTER.md`). Each needs the user's explicit approval first, even a small one such as a prompt wording, a retry rule or a word-list entry.
- Still ask before: a design change, an action on AWS or Google that creates, changes or deletes something (unless the user asked for that action), a commit or push, or spending money. That includes Transcribe jobs and Gemini calls for experiments.
- A request to "plan", "prepare", "research", "review" or "synchronize documents" isn't a request to build. Look at the clock and at what the user actually asked.

## 3. Product behavior (what the user sees)

Design §7 and §3.

1. **Upload:** demo code (typed each time), one MP4 up to 100 MB, asked to be 5 minutes or less, language `en` or `hi_mixed`, and a required tick that the video is synthetic or permitted. The browser opens the file first; that's a help, not a control.
2. **Progress:** polls every 5 s, stops after 22 minutes. *Uploading → Listening to the cook → Writing the recipe → Ready*. Keep the page open; closing the tab loses the job.
3. **Recipe:** banner (AI, or fallback), legend 🗣 said · ✎ chosen or translated by AI · ⚙ worked out by code · ? not stated · ⚠ check this, ingredients with play buttons, step cards in the cook's own sentences with *Time · Heat · Done when*, tips, *Please check*, *Everything else the cook said*.

**The app writes no instruction text of its own.** The only AI-written words are English ingredient names, marked "AI's name, not checked". There's no vision, O1 (plain-English line) was dropped, and there's no retry route, editing, accounts, export or sharing. **Without Gemini** the result is a labelled, timed transcript, not a full recipe.

**Keep three things apart:** (1) speech recognition, which is Transcribe's job; (2) recipe organization, which is code plus Gemini pointing at sentence IDs; (3) translation, which the product does **not** do for instruction sentences. The cook's Hindi, Hinglish or English sentences are shown as heard (the Devanagari spelling of English words included). Don't translate, rewrite or "improve" them, and don't treat English step text as a goal. Wanting it would be a design change (it reverses H9; research open question Q-01) and needs the user's approval. Amazon Transcribe's multi-language identification is a recognition setting, not translation.

**Hinglish is experimental.** Show or claim it as supported only if AI-06 and EE-02 pass, and then say "on a test clip". A `DONE` job or a `completed` Gemini answer proves nothing about accuracy.

## 4. Architecture (approved; changes need approval)

Design §4, §6, §8, §11, §12.

- **Browser** → React + Vite on **Amplify Hosting**; **API Gateway HTTP API** with `POST /jobs`, `POST /jobs/{id}/start`, `GET /jobs/{id}` (a Lambda Function URL is only the fallback).
- **Two Lambdas**, Python 3.14, no third-party packages: `api` and `build_recipe` (deployed as `andaaz-api` and `andaaz-build-recipe`; one DynamoDB table, `andaaz-jobs`). **Polling moves the job forward.**
- **S3**, one private bucket: `uploads/` (browser form only), `videos/` (the protected copy), `transcripts/`. **No triggers.**
- `start`: one request wins `CREATED` → `TRANSCRIBING`, copies the upload to `videos/{id}.mp4` (`If-None-Match: *`), checks the copy, starts Transcribe on it. Check, transcription and player use only that copy.
- **Transcribe** with the `api` role's own rights: no data-access role, no `iam:PassRole` for `api` (§14.4). **Known code/design difference (recorded, not fixed):** the design names multi-language identification for `hi_mixed` (§8.1); `backend/api.py` uses single-language identification (`IdentifyLanguage` with `LanguageOptions`). Don't "fix" it yourself. It's proposal A1, decided only after AI-07 and the user's approval; the production setting stays as it is until then.
- **DynamoDB**, one table: job state and daily count. States `CREATED`, `TRANSCRIBING`, `BUILDING`, `DONE`, `FAILED`.
- **Build ownership** (§8.6): writes W1–W5 with `run` and `run_owner`; claim within 75 s; replaced after 180 s; at most 2 runs; run 2 skips the AI; Lambda retries 0, event age 60.
- **Gemini** from `build_recipe` only, `store: false`; key in **Parameter Store**.
- **Amounts** are read by fixed rules in code (§9.5), with fields `status`, `reason`, `heard`, `value`, `value_max`, `unit`, `size`.

**Not used:** SQS, Step Functions, EventBridge, SNS, CloudWatch alarms, DynamoDB Streams, Cognito, WAF, CloudFront, versioning, Object Lock, Strands, FFmpeg/FFprobe, Bedrock, extra Lambdas, extra agents.

**Needs the user's approval:** adding or removing a service, function, table, route, state, schema field or error code; changing retries, deadlines or the state rules; widening IAM; relaxing a check on the model's answer or an amount rule.

## 5. Evidence rules (non-negotiable)

1. **Never invent** ingredients, quantities, times, temperatures, heat levels, actions, equipment, steps, timestamps or quotes. This applies to code, prompts, fixtures, demo data and docs.
2. **Code owns facts; the model only points** at sentence IDs and copies words (§9.1). Text and times are copied from the transcript by code.
3. **Every model answer is checked** (V1–V11, §9.4). Failing to verify counts as failing.
4. **The cook's words are never rewritten or translated.** The only translation is an ingredient name, always beside the cook's word.
5. **Missing stays missing.** *Not stated* is always visible. Vague and unclear amounts get no number. Units are never converted, amounts never added.
6. **"Don't", "if" and "or"** sentences give nothing to the normal list (§9.9). The word list misses some; never claim it understands.
7. **Model output is not proof.** Its confidence is never used as proof.
8. When in doubt, show the cook's words. Never relax a check to get fewer fallbacks.

The workflow is in `.claude/skills/recipe-evidence-pipeline/SKILL.md`.

## 6. Security and privacy

Design §14 and §15.1.

- **Access:** a demo code (only its SHA-256 stored) to create jobs; a 256-bit job token (stored hashed, kept in `sessionStorage`, sent only in a header). **This isn't user login.** Wrong, missing and expired IDs or tokens give the same `404`. 20 jobs a day.
- **Three identities:** the administrator (console only), `andaaz-dev` (deploys; no IAM rights except `iam:PassRole` on the two exact runtime roles), and the two runtime roles of §14.3, made by hand, with no role in the template. No `PowerUserAccess`, `AdministratorAccess` or wildcard shortcuts. Never give Transcribe a Lambda role.
- **Logs** (§14.7): job ID, route, status, code, run number, short fixed reasons, duration, counts. **Never** transcript, prompt, model answer, token, demo code, key or signed link.
- **Never** hardcode, print, commit or paste credentials, `.env` files, the Gemini key, the demo code, tokens, account IDs or the user's email. Don't read secret files unless asked. No secrets in the frontend.
- **Videos** (§14.5): synthetic, or licensed or permitted for AWS **and** Google and a public video. **No family or private recordings, and none collected from anyone.** Don't send real-user data to Gemini.
- **Retention** (§14.6): files and job items expire after 3 days, logs after 3 days; the administrator does a manual cleanup on **22 December** (SP-08). It's a duty and isn't done until checked. Expiry rules don't prove deletion. AWS and Google may keep copies (Google says 55 days). Never claim "deletes your data" or "stores nothing". The public demo video as an exception to seven days is **still undecided** (H6).

Use `.claude/skills/security-hardening/SKILL.md` for reviews.

## 7. Working standards

- **Small and readable over clever.** Follow the layout in §8. No extra frameworks, layers or dependencies.
- **Use the design's names exactly:** statuses, error codes, fields, settings, test IDs.
- **Mark uncertainty:** *(verify)*, *(estimate)*, *(documented)*, as the design does. Never drop *(verify)* without evidence.
- **AWS or Google claims** are verified only with the official page read now (URL and date) or a test you ran.
- **Don't invent** to fill a gap the design leaves: say what's missing and ask.
- Plain, short sentences in documents.

## 8. Testing and status words

- Tests are the checklist's: `CF`, `AW`, `AI`, `SP`, `FH`, `EE`, `OP` IDs (43 tests). Amount rows are `Q`, `N`, `A`, `S` rows of the test data.
- **Keep these apart:** *Specified* (written down) · *Proposed* (suggested, not decided) · *Approved* (the user said yes in chat) · *Implemented* (code exists) · *Executed* (you ran it; *partially executed* when only part of the procedure ran) · *Verified* (you saw the expected result) · and the result: **PASS**, **FAIL**, **BLOCKED**, **NOT RUN**, **NOT APPLICABLE** (checklist §1.1).
- A PASS needs every expected result seen and evidence saved outside the repository. **Code existing is never a PASS.** A PASS counts only for the version it ran on.
- Never delete, skip or weaken a failing test. Offline tests first.
- The checklist records two completed results: AW-01 **FAIL** (historical, under the old `andaaz-dev` identity) and AW-02 **PASS** (17 December 2026, job `andaaz-test-c1-20261217-01`, ~10.77 s; evidence `AW-02-job-details.json` and `C1-transcript.json`, 138/138 pronunciation items with timestamps and confidence). AI-07 is recorded as PARTIALLY EXECUTED with its four fields (below). Everything else reads NOT RUN or NOT APPLICABLE there. Live app runs since then (English C1, informal Hinglish runs on C2 and C3) are saved outside the repository but **aren't recorded as results**. Don't call any of them a PASS. **AI-06 is NOT RUN**: the informal Hinglish runs aren't AI-06. **AI-07 is PARTIALLY EXECUTED** (checklist §1.1 gives a partly executed test four separate fields). **Execution:** PARTIALLY EXECUTED: V0, V1 and V2 Transcribe outputs exist for `new_video.mp4` only, not the scripted C2 the checklist plans; the three transcripts are identical and V1 assigned all audio to `hi-IN` (it did not switch to `en-IN`). **Evidence:** PARTIAL (no job descriptions or request arguments saved). **Acceptance:** NOT MET / NOT PASSED (no setting chosen, no spellings recorded; AW-02 precondition is met); it is neither PASS nor FAIL. **Workstream:** INCOMPLETE. The checklist's AI-07 entry keeps the original plan and adds a deviation record. **Provenance gap:** no file records who started or approved the V1 and V2 jobs; don't infer or state an approval. See `DECISION_REGISTER.md` §9. Reference files for C1, C2 and C3 are in `E:\Andaaz-AI07-References`. The user says they were checked against the audio. Each now carries a precise label and record (C1 and `hinglish.mp4`: *audio checked, partial verification*; `new_video.mp4`: *audio checked, uncertain spans excluded*). **None is `VERIFIED AGAINST AUDIO`**: the scope and date of the check aren't documented, and their sentence marks aren't audio-verified boundaries.

Workflow: `.claude/skills/testing-and-debugging/SKILL.md`.

## 9. Hackathon constraints

- **Order:** §18's day plan and gates G1–G5. Gates come first: transcript from the command line, then from the deployed function (AW-03), then the Gemini gate (AI-01). If a gate fails, stop and say so; don't switch model, provider or access method on your own.
- **Cut order** (§18): the five optional tests, Amplify, Hinglish in the demo, phone layout. **Never cut** what §18 lists (checks, evidence, statuses, fallback, protected copy, ownership, transcript check, `must` amount rows, demo code, private bucket, EE-03, video time).
- **Time is tight:** 32.75 planned hours in 36. Don't add scope.
- **Cost:** keep the daily limit on; re-run stages locally on saved transcripts; don't quote prices from memory (§16).
- **Submission:** list the AI coding tools used, name Gemini as an outside service, claim only what a PASS supports (checklist §11). No "multimodal", "agent", vision, Strands or Bedrock claims.
- **Public repository:** whether design documents written before the event may be in it is unanswered (H8). Keep old design files out until it is.
- **Git:** check `git status` first. Don't commit or push unless asked. Inspect staged files before every commit.
- **Open decisions** (Appendix B): H2 (paid Gemini tier), H3 (test clips), H4 (names and roles), H5 (region), H6, H7, H8. Don't decide them. The research decisions in `DECISION_REGISTER.md` (D-01–D-09, Q-01–Q-09, H-C1–H-C3) are open too; the register's recommendations are guidance, not the user's choice. **D-10 (sentence segmentation) is decided**: see §10.

## 10. Research review of 18 December 2026 (proposals, not approvals)

Eight documents in `research/andaaz-research-review/`. Nothing in them is approved. **AI-07 is PARTIALLY EXECUTED on `new_video.mp4` (evidence PARTIAL, acceptance NOT MET, workstream INCOMPLETE; not PASS, not FAIL)** (§8; `DECISION_REGISTER.md` §9). `DECISION_REGISTER.md` §9 lists the documents that say AI-07 is "NOT RUN" or describe it as a future step (written 18 December): they are superseded by it and are left unedited.

| Proposal (`PROPOSED_DESIGN_CHANGES.md`) | Status |
|---|---|
| **A1** Hinglish Transcribe setting (multi-language identification), chosen by AI-07 | Proposed. Evaluate first; the user decides after seeing results |
| **B1** Retry the V1 failures the code doesn't retry (non-`completed` status, missing output, invalid JSON) | Proposed, not approved. Gemini reliability, not ASR |
| **B2** `name_en` prompt wording aligned with design §9.3 | Proposed, not approved. Gemini conformance, not ASR |
| **B3** Fixed Gemini sampling | Speculative; needs the API docs checked first |
| **C1** Confidence threshold: **keep 0.6**, measure first | Hold. No change |
| **C2** New Devanagari or English spellings in the word lists | Hold, until verified references and approval |
| **C3** Amount-after-ingredient guard | Hold, until the audio is checked and approval |
| **E1** Save evidence for every live test | Proposed, not approved (AWS reads need approval) |
| **E2** Reference transcripts and evaluation method | Proposed, not approved |
| **Q1** English instruction sentences | Open question; not proposed |

*Numbering note.* The first draft of the review used PC1–PC8 and R-01–R-14. The revised documents replaced them: PC1→A1, PC2→B1, PC3→B2, PC4→E1, PC5→E2, PC6→C1, PC7→C2, PC8→C3; the register now uses F-, P-, X-, D-, Q-, H-C. The user decided on 18 December to **leave R-01–R-14 retired**: don't map or revive them. PC1–PC8 map to the current IDs with this table. Don't invent decision status for any old ID.

**Rules while this review is open**
- **No implementation of any proposal** without the user's explicit approval of that item. A research recommendation isn't approval.
- **Check before changing code:** the approved design, `PROPOSED_DESIGN_CHANGES.md`, `DECISION_REGISTER.md`, the checklist tests it touches. A conflict gets reported, not resolved by you.
- **Don't touch the English path.** English C1 (saved transcript, offline) is the regression baseline. Run it after any change to parsing, checks or amounts.
- **Never lower the 0.6 threshold or relax a check** to show more amounts. No new spelling, mapping or amount-association rule from a model's reading of a transcript. Only human-verified references can justify one, and the user must approve it.
- **Live-test evidence** (when the user approves a run), saved outside the repository: the exact Transcribe request arguments; the job description (returned language fields); the raw transcript JSON before the 3-day expiry, with a hash; the clip's hash; commit, model ID and prompt hash; the `build_recipe` reason code for a fallback.
- **Reference transcripts** written by a person, from the audio, before any scoring. Comparison and equivalence rules are written down **before** scoring; none is added afterwards to improve a result.
- **Keep ASR and recipe evaluation apart.** Don't use a `DONE` status, a `completed` Gemini answer or a higher confidence as proof of accuracy.
- **A wrong ingredient–quantity pairing is a critical error**, even when both were heard.
- **Don't invent a reason for Run A's fallback.** It is unknown.
- **No claim** that multi-language identification will fix Hinglish or that it translates, and none that the 0.6 threshold is right or wrong for Hinglish. None is shown.
- Clips for any experiment must meet §14.5. The user's confirmation of permission for `C1.mp4`, `hinglish.mp4` and `new_video.mp4` is recorded in `AI07_EXPERIMENT_READINESS_REPORT.md` §1; it is the user's word, not something I verified. Treat it as the current record.

### Sentence segmentation: decision D-10 (19 December 2026, decided by the user)

- **The existing Python sentence segmentation stays** (`backend/transcript.py`, design §9.2). **Gemini sentence segmentation is deferred and is not approved for implementation.** Don't add a segmentation request, a flag or a setting.
- **No segmentation source change is authorized.** No threshold change is approved: not `MIN_WORDS_BEFORE_JOIN` (3), not the 1.5 s pause, not the 30-word cap, not a new boundary word list. Candidates seen in exploration are not approved.
- **Known limitations (three confirmed errors, all missing boundaries):** C1 "…low flame." / "Stirring occasionally" (2-word chunk joined by the 3-word rule); `new_video.mp4` at a 0.181 s gap; `new_video.mp4` at a 0.219 s gap. **No downstream V4, V6 or V8 harm is confirmed** from them.
- **How far the evidence goes:** 11 selected gaps had user audio review (8 hit, 3 missing, 0 extra), all marked S. The other 22 of Python's 30 boundaries were **not** audio-checked; no continuation (C) example occurred; V4 drops and raw Gemini answers were not saved, so harm may be hidden; the `hinglish.mp4` probable case is unverified; the "1 in 10 items" bar was a judgement. **It does not show general Hindi or Hinglish segmentation accuracy, and it isn't a reliability validation.** Never cite it as one.
- **Reports kept as research evidence:** `GEMINI_SEGMENTATION_*.md` in the project root. Don't delete or rewrite them. Reconsider only under the conditions in `DECISION_REGISTER.md` §8.4, and only when the user asks.

## 11. Agents and skills

| Skill | Use it when |
|---|---|
| `project-guardrails` | **Before any substantial work** |
| `aws-serverless` | Lambdas, S3, DynamoDB, Transcribe, API Gateway, IAM, template, deploys |
| `recipe-evidence-pipeline` | Transcript, sentences, Gemini request and checks, amounts, recipe data |
| `security-hardening` | Security review of code, IAM, config or logs |
| `testing-and-debugging` | Writing or running tests, investigating failures |
| `frontend-quality` | The React app |
| `session-handoff` | End of a substantial session: `HANDOFF.md` |

Agents (`aws-architecture-researcher`, `aws-security-specialist`) are for delegated research or review only. Use them sparingly, and only when the user asks. They report; they don't change the design.
