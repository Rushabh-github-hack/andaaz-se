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
| `PRD for AWS.txt` | Product requirements, where they don't conflict with the design (design §2 says which are covered) | No |
| `CLAUDE.md`, `.claude/agents/*`, `.claude/skills/*` | Working instructions, **below the design and the checklist** | Yes, when asked |
| Every other `DESIGN*.md`, `REVISION_*`, `DESIGN_3.2.*` checklist, `A13-*`, `STRANDS_*` | **History only.** Never cite them as current, never build from them | No |

If an instruction file, a skill or an agent disagrees with the design or the checklist, **they win**. Say what the conflict is; don't silently pick one.

Section numbers (§x.y) below refer to `DESIGN_HACKATHON.md`.

### Changing the design
The user approves the change first. Then edit `DESIGN_HACKATHON.md` (and the checklist, if tests change) **in place**, and add a changelog entry. **Don't create numbered or "final" copies of the design.** Until approved, an idea is a proposal.

## 2. When to build

- **Before 17 December 2026, 8 AM IST:** no application code, `template.yaml`, deployment script, test code or project scaffolding. Documents, research, instruction files, test specifications and test data are fine.
- **After that, when the user tells you to implement:** build the approved design in the order of §18. **You don't need to ask again before each ordinary step.**
- Still ask before: a design change, an action on AWS or Google that creates, changes or deletes something (unless the user asked for that action), a commit or push, or spending money.
- The check of the date is real: look at the clock. A request to "plan" or "prepare" isn't a request to build.

## 3. Product behavior (what the user sees)

Design §7 and §3.

1. **Upload:** demo code (typed each time), one MP4 up to 100 MB, asked to be 5 minutes or less, language `en` or `hi_mixed`, and a required tick that the video is synthetic or permitted. The browser opens the file first; that's a help, not a control.
2. **Progress:** polls every 5 s, stops after 22 minutes. *Uploading → Listening to the cook → Writing the recipe → Ready*. Keep the page open; closing the tab loses the job.
3. **Recipe:** banner (AI, or fallback), legend 🗣 said · ✎ chosen or translated by AI · ⚙ worked out by code · ? not stated · ⚠ check this, ingredients with play buttons, step cards in the cook's own sentences with *Time · Heat · Done when*, tips, *Please check*, *Everything else the cook said*.

**The app writes no instruction text of its own.** The only AI-written words are English ingredient names, marked "AI's name, not checked". There's no vision, O1 (plain-English line) was dropped, and there's no retry route, editing, accounts, export or sharing. **Without Gemini** the result is a labelled, timed transcript, not a full recipe.

## 4. Architecture (approved; changes need approval)

Design §4, §6, §8, §11, §12.

- **Browser** → React + Vite on **Amplify Hosting**; **API Gateway HTTP API** with `POST /jobs`, `POST /jobs/{id}/start`, `GET /jobs/{id}` (a Lambda Function URL is only the fallback).
- **Two Lambdas**, Python 3.14, no third-party packages: `api` and `build_recipe`. **Polling moves the job forward.**
- **S3**, one private bucket: `uploads/` (browser form only), `videos/` (the protected copy), `transcripts/`. **No triggers.**
- `start`: one request wins `CREATED` → `TRANSCRIBING`, copies the upload to `videos/{id}.mp4` (`If-None-Match: *`), checks the copy, starts Transcribe on it. Check, transcription and player use only that copy.
- **Transcribe** with the `api` role's own rights: no data-access role, no `iam:PassRole` for `api` (§14.4).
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
- **Keep these apart:** *Specified* (written down) · *Implemented* (code exists) · *Executed* (you ran it) · and the result: **PASS**, **FAIL**, **BLOCKED**, **NOT RUN**, **NOT APPLICABLE** (checklist §1.1).
- A PASS needs every expected result seen and evidence saved outside the repository. **Code existing is never a PASS.** A PASS counts only for the version it ran on.
- Never delete, skip or weaken a failing test. Offline tests first.
- Today one test has a result: AW-01 **FAIL** (`andaaz-dev` had no rights). Everything else is NOT RUN or NOT APPLICABLE.

Workflow: `.claude/skills/testing-and-debugging/SKILL.md`.

## 9. Hackathon constraints

- **Order:** §18's day plan and gates G1–G5. Gates come first: transcript from the command line, then from the deployed function (AW-03), then the Gemini gate (AI-01). If a gate fails, stop and say so; don't switch model, provider or access method on your own.
- **Cut order** (§18): the five optional tests, Amplify, Hinglish in the demo, phone layout. **Never cut** what §18 lists (checks, evidence, statuses, fallback, protected copy, ownership, transcript check, `must` amount rows, demo code, private bucket, EE-03, video time).
- **Time is tight:** 32.75 planned hours in 36. Don't add scope.
- **Cost:** keep the daily limit on; re-run stages locally on saved transcripts; don't quote prices from memory (§16).
- **Submission:** list the AI coding tools used, name Gemini as an outside service, claim only what a PASS supports (checklist §11). No "multimodal", "agent", vision, Strands or Bedrock claims.
- **Public repository:** whether design documents written before the event may be in it is unanswered (H8). Keep old design files out until it is.
- **Git:** check `git status` first. Don't commit or push unless asked. Inspect staged files before every commit.
- **Open decisions** (Appendix B): H2 (paid Gemini tier), H3 (test clips), H4 (names and roles), H5 (region), H6, H7, H8. Don't decide them.

## 10. Agents and skills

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
