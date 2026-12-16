# Andaaz Se: technical design, revision 3.2.15

**PROPOSED — AWAITING REVIEW. Not approved, implemented, deployed or tested.**

| | |
|---|---|
| Date | 2026-12-16 |
| Project | Andaaz Se, a solo entry for AWS Winter Hacks, 17–20 December 2026 |
| Authoritative design | `DESIGN(3.2.5).md`, until the user explicitly approves a newer one |
| Replaces, if approved | The proposal `DESIGN(3.2.14).md`, which was never approved |
| Companion files | `REVISION_3.2.15_CHANGELOG.md`, `DESIGN_3.2.15_VERIFICATION_CHECKLIST.md` |

This is a complete design. You don't need an earlier revision to build from it. Section references (§) are to this file unless another file is named.

**Where each review issue is answered**

| Issue | Section | Issue | Section |
|---|---|---|---|
| O32 Synthetic-only processing | §18 | O38 Backend and recovery | §15, §16 |
| O33 Provider retention | §19 | O39 Transcribe IAM and S3 | §17.3 |
| O34 Transcript-grounded recipe | §12.3, §14 | O40 Monitoring | §22 |
| O35 Seven-day purge | §21 | O41 Public endpoint | §17.5 |
| O36 Source integrity | §9.3, §20 | O42 Temporary token | §17.6 |
| O37 Vision time budget | §13.2 | Other defects found | §32 |

**Contents:** 1 Status and authority · 2 Summary · 3 Objectives and non-goals · 4 Requirements · 5 Architecture · 6 AWS services · 7 Frontend · 8 Backend · 9 Upload and storage · 10 Transcription · 11 Transcript processing · 12 Text agent · 13 Vision · 14 Evidence and grounding · 15 State machine · 16 Failure and recovery · 17 Security and IAM · 18 Synthetic-only processing · 19 Provider retention · 20 Source integrity · 21 Purge · 22 Monitoring · 23 API and schemas · 24 Testing · 25 Deployment and shutdown · 26 Four-day plan · 27 Cost and quotas · 28 Threat model · 29 Known limitations · 30 Evidence register · 31 Decisions · 32 Issue register · 33 Acceptance criteria · Appendix A Parser rows · Appendix B Lexicon

---

## 1. Status and authority

### 1.1 What this document is

A proposal for independent review. It can't approve itself. `DESIGN(3.2.5).md` stays authoritative, and 3.2.6–3.2.14 stay unapproved proposals. `CLAUDE.md` and the `.claude/` files still describe 3.2.5. They change only after approval (§31, O43).

### 1.2 How statements are marked

| Marker | Meaning |
|---|---|
| **Approved** | The user approved this decision earlier (§31.1) |
| **Proposed** | New or changed. Everything not marked Approved is proposed |
| **Documented** | An official page says so. Page and date are in §30.1. Nobody has tested it here |
| **(verify)** | Not established. §30.4 says what's missing and which test settles it |
| **(estimate)** | A tunable number, chosen by judgment |

Three words are kept apart for work: *specified* (described here), *written* (exists as code), *executed* (run, with a result to show). **Today everything is only specified.** No code, AWS resource, Google project, API key or test video exists for this project. No test has been run.

### 1.3 Where the source documents disagree

None of these was settled silently. "Used here" is what this proposal assumes until the user decides.

| # | Disagreement | Used here | Decision |
|---|---|---|---|
| D1 | `CLAUDE.md`, 3.2.5 and the PRD name Amazon Bedrock. The user's later instruction names Gemini, and Bedrock isn't available in the account | Gemini | B11 (approved). `CLAUDE.md` is out of date: O43 |
| D2 | `CLAUDE.md` and 3.2.5 allow "consenting test videos". The user's later rule is no participant recordings, only authorized external or synthetic ones. 3.2.14 narrowed it to synthetic | Synthetic only | O32 |
| D3 | When the seven days start: "undecided" in `CLAUDE.md`; when the file is obtained (approved U1); at first upload in 3.2.14 | **When the content was recorded or obtained** (§21.1), as the review brief requires. 3.2.14's version is dropped, because it allowed a file to be older than seven days when purged | O35 |
| D4 | 3.2.5 requires AI-written sentences with checks G-A to G-N and tests G1–G58. 3.2.14 has the model return only sentence IDs | Sentence IDs only | O34 |
| D5 | 3.2.5's *Never cut* list includes the heartbeat and three-state recovery status. 3.2.14 removed both | Neither is built. §22 covers the same failures another way | O40 |
| D6 | `CLAUDE.md` lists API Gateway as a fallback only | API Gateway in front of the public Lambda (§17.5) | O45 |
| D7 | 3.2.5 has five Lambdas; 3.2.14 has four | Five, but a different five: `create_job` and `job_api` stay merged, and `purge` is new | O38, O46 |
| D8 | `CLAUDE.md` says Strands only if the event requires it. The current brief makes it the orchestration layer | Strands, for the two optional agents only | B1 (approved) |

### 1.4 Approved decisions this proposal would change

| # | Approved today (3.2.5) | Proposed here |
|---|---|---|
| CH1 | Authorized external videos are the main real-world test input | **Registered synthetic files only** |
| CH2 | The model writes simplified sentences and translations | The text agent returns **sentence IDs only** |
| CH3 | Visual counts, measured estimates and action intervals | Closed questions about single frames |
| CH4 | Five Lambdas: `create_job`, `start_transcription`, `build_recipe`, `job_api`, `recover_jobs` | Five: `api`, `start_transcription`, `build_recipe`, `recover_jobs`, `purge` |
| CH5 | Nine statuses | Seven, plus a separate purge state |
| CH6 | 500 MB, 20 minutes, MP4 or MOV, `ffprobe` | 200 MB, 10 minutes, **MP4 only**, duration declared at registration |
| CH7 | Freeze by server-side copy, checked by CRC64NVME or a streamed hash | Freeze by a **hash-checked, create-only write** of the registered bytes |
| CH8 | Unrestricted `s3:ListBucket` for three roles | Only `purge` can list, and it can't read an object |
| CH9 | Heartbeat item, three alarms, three-state status in the UI | Four alarms and one health line a minute; a "taking longer than usual" notice |
| CH10 | Per-IP limits and a lockout | API Gateway throttling shared by everyone, the daily job cap and a per-file job limit |
| CH11 | One repair call for text; up to three vision agents at once | No repair; one vision run at a time |
| CH12 | `PURGE_DEADLINE` in every worker; manual purge | A deadline stored **per registered file**, checked before each outside call; automatic per-job purge, then a checked environment purge |
| CH13 | `recipe.json` schema version 4 | Version 5, smaller |
| CH14 | Lambda Function URL | API Gateway HTTP API |
| CH15 | Presigned POST | Presigned PUT that S3 accepts only for the registered bytes |

---

## 2. Summary

### 2.1 The product in one paragraph

A person uploads a cooking video. Amazon Transcribe turns the speech into timed words. Code turns the words into a step-by-step recipe in the cook's own words, with ingredients, spoken amounts, and a link from every item to the moment it was said. Anything the cook didn't say is shown as *not stated*. If Gemini is on, it may improve how sentences are grouped, and it may describe a few frames from a closed list. **The complete recipe is saved before any model is called.**

### 2.2 What this revision fixes

The review of 3.2.14 found design defects, not only open questions. The main ones:

| Defect in 3.2.14 | Fixed in |
|---|---|
| After a crash, a Transcribe job with the expected name was accepted without checking it | §16.3 |
| The vision worst case (about 795 s with the text run, before downloads) didn't fit the 600 s Lambda timeout, and one step could outlast its own start threshold | §13.2 |
| DynamoDB's automatic expiry could delete a job's record before the purge, leaving its files with no owner | §15.4, §21 |
| The purge was a manual list with no tracking, retry or alarm | §21 |
| Freezing by `CopyObject` needed permissions that weren't listed, and couldn't be combined with a create-only bucket policy | §9.3, §17.4 |
| An unregistered file was always stored and read before it was refused | §9.2 |
| The public URL had no request-rate limit and shared Lambda capacity with the workers | §17.5 |
| A lease owner wasn't defined, so a retried Lambda event could have looked like the original owner | §15.3 |
| The ceiling on Gemini requests was to be measured, not enforced | §12.4 |

### 2.3 The twelve principles, and how far each is met

| # | Principle | How | Not fully met? |
|---|---|---|---|
| 1 | Speech-only MVP without vision | §11, §26 | — |
| 2 | Fallback when Gemini is unavailable | Code recipe saved first (§11.5) | — |
| 3 | Model information grounded | IDs and closed lists only (§12.3, §13.3) | A wrong choice from a closed list is still possible. Not blocking |
| 4 | AI output validated before saving | §12.6, §13.4 | — |
| 5 | No invented quotes, times or quantities | There's no field for them | Transcribe can mishear a word. The app then repeats it faithfully. Not blocking; stated in the UI |
| 6 | Safe state transitions | Conditional writes and leases (§15) | — |
| 7 | Failed work has a recovery path | §16 | Recovery itself stops if the schedule stops. Alarm A1 covers that; a person must react |
| 8 | Least privilege | §17.2 | **Not proven.** Narrow by design, not audited. Transcribe's needs are uncertain (§17.3) |
| 9 | Retention claims match what's enforced | §19, §21 | Copies held by AWS and Google are outside our control. Needs the user's acceptance (O33) |
| 10 | One person, four days | §26 | **Tight.** Mandatory work is 33.75 of 40 hours. Text is optional, and vision isn't expected to ship |
| 11 | A test for each AWS integration | Checklist | Specified, not run |
| 12 | Specification isn't proof | §30 keeps the four kinds of evidence apart | — |

### 2.4 Main risks

Hinglish transcription quality; how the synthetic videos get made (none exist yet); the exact permissions Transcribe needs; AWS account restrictions; and one person's time.

---

## 3. Product objectives and non-goals

### 3.1 Objectives

1. Accept a cooking video and transcribe its speech: English, Hindi and mixed Hindi–English, as far as Transcribe allows.
2. Organize the transcript into usable cooking steps.
3. Keep the cook's original words and their timestamps, always visible.
4. Report quantities, actions, durations and heat only when the words support them.
5. Optionally, add frames and closed-list visual observations.
6. Tell apart what was stated, seen, derived, inferred by a model, and not stated.
7. Stay useful when AI is off or wrong.

**Priority order** (binding for every trade-off): (1) a working speech recipe, end to end; (2) correct timestamps and evidence; (3) reliable processing and recovery; (4) a clear, convincing interface; (5) optional vision; (6) more sophistication only if time is left.

### 3.2 Non-goals for this build

- External, family or private recordings. The product is meant for a grandmother's cooking; **this build has not been tried on one and must not claim it has.**
- AI-written instructions, translations, dish names, serving counts or nutrition.
- Quantities, counts or timings read from video.
- User accounts, editing, sharing, export, search.
- Detecting whether a video is synthetic. No reliable way to do that is known to this project.
- Production readiness.

---

## 4. Requirements

### 4.1 Functional, traced to the PRD

| PRD | How this build meets it | Limit |
|---|---|---|
| FR-01 existing videos as input | MP4 upload | Registered synthetic files only (CH1). MOV is dropped: AWS's list of batch input formats doesn't name it (E-21) |
| FR-02 spoken information | Transcribe, then code (§10, §11) | Hinglish quality unknown |
| FR-03 visual information | Frames and closed-list observations (§13) | Optional; not expected to ship |
| FR-04 speech and visuals related | Each frame belongs to a step and to what was said in it | Step level only |
| FR-05 preserve instructions and tips | Cook's words verbatim; *Tips* when the text agent runs | Without the agent, tips appear under *Other things the cook said* |
| FR-06 missing or ambiguous information | *Not stated*, *Needs checking* and gaps (§14) | Only for things code looks for |
| FR-07 structured output | `recipe.json` version 5 (§23.4) | |
| FR-08 link to the source | Every item cites an utterance or a frame | |

### 4.2 Input limits

| Limit | Value | Enforced by |
|---|---|---|
| Registration | Exact SHA-256 match | `api` before upload; S3 during upload; `start_transcription` after it (§18) |
| Type | MP4 | Signed `Content-Type`. This checks the label; the registered hash fixes the content |
| Size | 1 byte to 200 MB (estimate) | The registry entry, through the hash |
| Duration | 10 minutes (estimate) | The entry's `duration_s`, read by the operator. The application doesn't measure it |
| Audio | Needed | Transcribe. A file with no speech ends as `NO_SPEECH` or `TRANSCRIBE_FAILED` |
| Language choice | `hi_mixed` or `en` | `POST /jobs` validation |
| Age of the content | Less than about 5 days 22 hours at upload | `work_until` (§21.1) |

### 4.3 Quality targets (all estimates; none measured)

| Quality | Target |
|---|---|
| Accuracy | Zero invented quantities, times, actions or quotes in the test set. A hard rule, not a percentage |
| Spoken quantities | Every form in Appendix A gives its expected result |
| Time to recipe | Under 5 minutes for a 5-minute video, with no crash |
| Crash recovery | No job waits for a person. Lost work is picked up within about 12 minutes |
| Cost | About $0.10 per 10-minute job (§27) |

---

## 5. Architecture

### 5.1 System

```mermaid
flowchart LR
  subgraph Browser
    UI["React app<br/>hashes the file, uploads, shows the recipe"]
  end
  subgraph AWS
    AMP["Amplify Hosting<br/>static files"]
    GW["API Gateway HTTP API<br/>throttled"]
    API["Lambda: api"]
    S3[("S3, one private bucket<br/>uploads / sources /<br/>transcripts / work")]
    ST["Lambda:<br/>start_transcription"]
    TR["Amazon Transcribe"]
    BR["Lambda: build_recipe"]
    DB[("DynamoDB<br/>one table")]
    PS["Parameter Store<br/>switches, registry, Gemini key"]
    SCH["EventBridge Scheduler<br/>every minute"]
    RJ["Lambda: recover_jobs"]
    PU["Lambda: purge"]
    CW["CloudWatch<br/>logs, 4 alarms"]
    SNS["SNS email"]
  end
  GEM["Google Gemini API<br/>via Strands, optional"]
  OP(["Operator, by hand"])

  AMP --> UI
  UI -->|"POST /jobs, GET, retry"| GW --> API
  UI -->|"presigned PUT, bound to the hash"| S3
  S3 -->|"presigned GET"| UI
  S3 -->|"uploads/ event"| ST
  ST -->|"start, or verify"| TR
  TR -->|"reads sources/, writes transcripts/"| S3
  S3 -->|"transcripts/ event"| BR
  BR --> S3
  BR -.->|"IDs and text, or frames"| GEM
  API --> DB
  ST --> DB
  BR --> DB
  RJ --> DB
  PU --> DB
  SCH --> RJ
  RJ -->|"re-invoke"| ST
  RJ -->|"re-invoke"| BR
  RJ -->|"invoke when due"| PU
  RJ -->|"verify"| TR
  PU -->|"delete, then list"| S3
  PU -->|"delete job records"| TR
  PU -->|"delete entries"| PS
  PS --> API
  PS --> ST
  PS --> BR
  OP --> PS
  CW --> SNS
```

### 5.2 From upload to recipe

```mermaid
sequenceDiagram
  autonumber
  participant O as Operator
  participant P as Parameter Store
  participant U as Browser
  participant A as api
  participant S as S3
  participant T as start_transcription
  participant X as Transcribe
  participant B as build_recipe
  participant G as Gemini (optional)
  O->>O: Inspect the exact file, hash it twice
  O->>P: Add one registry entry, turn jobs on
  U->>U: Hash the chosen file locally
  U->>A: POST /jobs (demo code, SHA-256, size, language)
  A->>P: Is jobs on? Is this hash registered?
  alt Not registered
    A-->>U: 403. Nothing is uploaded
  else Registered
    A-->>U: job_id, job_token, presigned PUT for exactly these bytes
    U->>S: PUT. S3 rejects any other bytes
    S->>T: Event (may repeat)
    T->>S: Download the upload and hash it
    T->>P: Read the switches and the entry again
    T->>S: Create-only write to sources/ with the registered checksum
    T->>T: Record what is about to be started
    T->>X: Start the job, or verify an existing one
    X->>S: Write transcripts/{job}-{n}.json
    S->>B: Event (may repeat)
    B->>S: Write recipe.json built by code
    U->>A: GET /jobs/{id} now returns a recipe
    opt text_model is on
      B->>G: At most 2 requests: sentence IDs and text
      B->>S: Replace recipe.json if the answer is valid
    end
    opt vision_model is on
      B->>G: At most 4 steps, 2 frames each
      B->>S: Write one result file per step
    end
    B->>A: Status DONE (through DynamoDB)
  end
```

### 5.3 The six ideas that hold it together

1. **The recipe exists before any model is called** (§11.5).
2. **The registered hash is checked three times by three parties**: our API, S3, and the admission step (§18).
3. **Every state change is a conditional write by the worker that holds the lease** (§15).
4. **Intent is written down before each outside action, and verified after** (§16.3).
5. **Models return identifiers from closed sets.** Code owns all text, times and numbers (§12, §13).
6. **Each registered file carries its own deadline**, and the purge works from that deadline (§21).

### 5.4 Why each component is here

| Component | Why it's needed | If it fails | Something simpler? |
|---|---|---|---|
| React + Amplify Hosting | The judges see this. Static files over HTTPS | A local build and the recorded video remain | An S3 website has no HTTPS without CloudFront |
| API Gateway HTTP API | A request-rate limit in front of the public Lambda, for about 45 minutes of work | No new jobs, no status | A Function URL: simpler, but no rate limit (§17.5). It's the fallback |
| Direct browser-to-S3 upload | Lambda can't take a 200 MB body | Start again | None |
| S3 | Video, transcript and recipe storage, and two triggers | Nothing works | None |
| Transcribe | The core AWS AI service here. Gives timed words | `TRANSCRIBE_FAILED`, one retry, then the static sample | None within AWS |
| Lambda (5) | Runs the code with no servers | Recovery re-invokes it | Putting `purge` inside `recover_jobs` would give one role both scheduling and bulk delete |
| DynamoDB | Job state, conditional writes, the daily counter | Nothing proceeds | S3 objects as state: no counters, no scans |
| EventBridge Scheduler | Wakes recovery and the purge when nobody is watching | Stalled jobs wait; alarm A1 fires | Recovery on polling: fails when the tab is closed |
| CloudWatch, SNS | Logs, four alarms, one email topic | Failures go unnoticed | Watching the console. SNS is the first thing to drop |
| Parameter Store | Switches, registry, Gemini key | Checks fail closed | Environment variables: need a redeploy to stop |
| Gemini, Strands | Groups sentences; reads frames | The code-built recipe stands | Leaving them off, which is a supported mode |
| FFmpeg | Frames for vision only | Visuals `unavailable` | Cut with vision |

**Not used:** Bedrock, SQS, Step Functions, DynamoDB Streams, WAF, CloudFront, Cognito, Secrets Manager, VPC, S3 versioning, SageMaker.

### 5.5 Numbers that must agree

This table is the only source. Other sections refer to it.

| Function | Memory | Timeout | Lease | Async retries |
|---|---|---|---|---|
| `api` | 256 MB | 10 s | none | — (synchronous) |
| `start_transcription` | 1024 MB, 1 GB `/tmp` | 180 s | 240 s | 0 |
| `build_recipe` | 2048 MB, 1 GB `/tmp` | 600 s | 660 s | 0 |
| `recover_jobs` | 256 MB | 50 s | none | 0 |
| `purge` | 256 MB | 120 s | 180 s | 0 |

| Item | Value |
|---|---|
| Presigned PUT / presigned GET | 10 minutes / 15 minutes |
| Job token | 24 hours |
| Upload window for a `CREATED` job | 2 hours, then it's hidden |
| Job deadline | 60 minutes from acceptance; 60 more after the one manual retry |
| Attempts per stage | 3, with a wait of 60 s × attempts after a handled error |
| Manual retries | 1 per job, so at most 2 Transcribe jobs |
| New jobs per UTC day | 30 |
| Jobs per registry entry | `max_jobs`, 1 to 10 |
| API throttle (targets) | 5 requests a second, burst 10; `POST` routes 1 a second, burst 3 |
| Gemini requests per job | At most 2 for text and 8 for vision |
| Log retention | 3 days |
| Content deadline | T0 + 7 days, or the rights' expiry if earlier (§21.1) |

All are estimates except the seven days.

---

## 6. AWS service responsibilities

| Service | Does | Doesn't do |
|---|---|---|
| Amplify Hosting | Serves the built frontend and the static sample | Hold secrets, job data or AI calls |
| API Gateway | Routes three calls, applies throttling and CORS | Authenticate anyone, or guarantee its limits (documented as targets) |
| S3 | Stores objects; checks the upload's SHA-256; sends events | Decide admission. Its events can repeat (documented) |
| Lambda | Runs the five functions | Keep state between invocations |
| Transcribe | Turns `sources/{job}/video` into timed words | Report which object bytes it read (§20) |
| DynamoDB | Job items, claims, the daily counter, the purge ledger | Store transcripts, recipes or the hash of a refused file |
| EventBridge Scheduler | Invokes `recover_jobs` every minute, at least once (documented) | Guarantee exactly one run |
| Parameter Store | Holds switches, one parameter per registered file, and the key | Get written by any Lambda. `purge` can only delete registry entries |
| CloudWatch | Logs, four alarms, one custom namespace | Hold content, tokens or keys |
| SNS | Emails the alarms to the developer | Anything else |
| IAM | One role per Lambda, one for the schedule | Control calls to Google. Those are outbound HTTPS with a key |

**Region:** one Region for everything. `ap-south-1` (Mumbai) is proposed (O48). AWS lists Transcribe and Amplify endpoints there (E-22). Transcribe requires its S3 bucket to be in the Region it's called in (E-20).

---

## 7. Frontend

React with Vite, hosted on Amplify. Three screens and no state library.

### 7.1 Upload
- Demo code (kept in memory only, so it's typed again after a reload), file picker, the question "What language does the cook mostly speak?" (*Hindi or Hindi–English* / *English*), and the limits.
- **The browser computes the file's SHA-256 before anything is sent.** If the file isn't registered, the app says so and uploads nothing.
- Notice: "This demo only processes test videos registered by its developer. Other files aren't uploaded."
- If the Day-1 fallback of §9.2 is in use, the notice must instead say that an unregistered file would be stored briefly before being refused.
- A link to the **sample recipe**, which needs no backend.

Browser checks are for convenience and privacy. Security doesn't depend on them.

### 7.2 Progress
- Polls `GET /jobs/{id}` every 5 seconds, every 15 seconds after a `429`.
- Labels: *Waiting for upload → Checking the file → Listening to the cook → Writing the recipe → Looking at the frames → Ready.*
- **As soon as `recipe_ready` is true, the recipe is shown**, with "Still improving the step grouping" or "Still looking at the frames" while work continues.
- If `slow` is true: "This is taking longer than usual." It makes no claim about recovery.
- On `FAILED`: the message for the error code, and **Retry** only when `error.retryable` is true.

### 7.3 Recipe
- **Legend**, always visible: 🗣 *Said by the cook* · 👁 *AI's reading of a frame* · ⚙ *Worked out by code* · ✎ *Grouped by AI* · ? *Not stated or unclear*. Every badge also has text.
- **Ingredients:** one line per mention. A spoken amount shows the value and the cook's phrase: "1½ cups (डेढ़ कप) 🗣". A vague amount shows only the phrase. Amounts are never added together.
- **Step card:** "Step 3"; the cook's sentences, verbatim, with ⚠ where a word may be misheard; glosses for recognized actions and ingredients, marked ⚙; a row that always shows *Time · Heat · Done when*, each with the cook's words or "not stated"; **Hear it**, which plays from one second before the first sentence.
- **Frames**, if analyzed: a separate strip with each frame's time and its 👁 readings. Never mixed into the cook's sentences.
- **Panels:** *Tips*, *Other things the cook said*, *Needs checking*, *What the video didn't tell us*, and the full transcript.

### 7.4 Display rules
1. A number never appears without its badge and the cook's phrase.
2. *Not stated* is never hidden.
3. A frame reading never appears in an ingredient amount or among the cook's sentences.
4. A recipe grouped by AI says so; one grouped by code says so.
5. All text is rendered as text, never as HTML.
6. Nothing in the interface claims deletion behavior, real-home testing or certainty the data doesn't have.

### 7.5 Browser security
- The job token lives in `sessionStorage` (§17.6) and is sent only in a header.
- A Content Security Policy in a `<meta>` tag: scripts only from the app itself, no inline script; connections only to the API and the bucket; images and media only from the app and the bucket. If Amplify's custom headers work in the account, the same policy is also sent as a header, with `Referrer-Policy: no-referrer` and `X-Content-Type-Options: nosniff`.
- No third-party scripts, analytics or error-reporting tools.

---

## 8. Backend

Python 3.13. Each handler is thin. The logic sits in plain modules that run locally on saved transcripts. Memory, timeouts and leases are in §5.5.

| Function | Trigger | Job |
|---|---|---|
| `api` | API Gateway | `POST /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/retry`. Never invokes a function, and never calls Transcribe or Google |
| `start_transcription` | S3 `uploads/`; `recover_jobs` | Admission, frozen source, Transcribe start or verification |
| `build_recipe` | S3 `transcripts/*.json`; `recover_jobs` | The code-built recipe, then optional text and vision runs |
| `recover_jobs` | Scheduler, every minute | Finds stalled, overdue and purge-due jobs; invokes the right worker; writes the health line |
| `purge` | `recover_jobs`; the operator | Deletes one job's data, or one finished registry entry (§21) |

**Modules** (proposed layout):

```
backend/
  template.yaml
  src/common/     jobstate.py  control.py  deadlines.py  transcribe_job.py
                  auth.py  validate.py  logsafe.py  keys.py
  src/api.py
  src/start_transcription.py
  src/recover_jobs.py
  src/purge.py
  src/build_recipe/
    handler.py      stage control and the time budget
    utterances.py   splitting, IDs, times
    spoken_quantity.py
    lexicon.py      + data files
    organize.py     the code-built recipe; merging a valid agent answer
    agents.py       the only module that imports Strands or google-genai
    frames.py       FFmpeg
    schema.py       strict models for agent answers and recipe.json
  tests/
  local_run.py      offline only; never calls Gemini
frontend/
samples/            synthetic fixtures only
```

- `control.py` is the only parser of the switches and registry entries.
- `transcribe_job.py` is the only place that decides whether a Transcribe job is ours (§16.3). `start_transcription` and `recover_jobs` both use it.
- `agents.py` has two entry points, and each makes its own authorization check first (§12.5).

---

## 9. Upload and storage flow

### 9.1 Storage layout (one private bucket)

| Prefix | Holds | Written by | Trigger | Lifecycle backstop |
|---|---|---|---|---|
| `uploads/{job}` | The file as uploaded | The browser, through one presigned PUT | `start_transcription` | 1 day |
| `sources/{job}/video` | The frozen source | `start_transcription` only, once | None | 5 days |
| `transcripts/{job}-{n}.json` | Transcribe's output, `n` = 1 or 2 | Transcribe (§17.3) | `build_recipe` | 5 days |
| `work/{job}/recipe.json` | The recipe | `build_recipe` | None | 5 days |
| `work/{job}/visuals/s{n}.json`, `work/{job}/frames/*.jpg` | One result per vision step, and its frames | `build_recipe` | None | 5 days |

Unfinished multipart uploads are aborted after 1 day. Versioning and replication are off. **Lifecycle rules are a backstop, not the purge**: S3 removes expired objects asynchronously (documented).

### 9.2 Creating a job (`api`)

1. Check the body: at most 2 KB, exactly `sha256`, `file_size`, `content_type` and `language_mode`, no other field.
2. Compare the SHA-256 of `X-Demo-Code` with the stored hash, in constant time.
3. Read the switches. If they're unreadable, invalid, or `jobs` isn't `true`: `503 JOBS_DISABLED`.
4. Find the registry entry with this `sha256`. It must be valid, have the same size, and be before its `work_until` (§21.1). Otherwise `403 SOURCE_NOT_REGISTERED`. **Nothing has been uploaded at this point.**
5. If the entry already has `max_jobs` jobs: `409 ENTRY_LIMIT_REACHED`.
6. Add one to the daily counter, on the condition that it's below 30. Otherwise `429 DAILY_LIMIT_REACHED`.
7. Write the job item as `CREATED`, with `entry_id`, `expected_sha256`, `purge_due_at`, `purge_by` (§21.1), `token_hash`, `token_expires_at` and `expires_at` = now + 2 hours.
8. Return the job ID, the job token and a presigned PUT for one exact key, 10 minutes.

`api` may reuse what it read from Parameter Store for up to 30 seconds. The workers never do.

**The presigned PUT** is signed with Signature Version 4 over three headers: `Content-Type: video/mp4`, `x-amz-checksum-sha256` = the registered hash in base64, and `If-None-Match: *`. S3 documents that it rejects an upload whose checksum doesn't match, and a create-only write to an existing key (E-01, E-02). So with this URL:

- other bytes are refused by S3, and no object is stored;
- a second upload gets `412` while the first object exists;
- after the upload has been deleted, a replay can only put **the same registered bytes** back. The job is past that stage, so the stray is deleted again.

**Not tested:** that boto3 signs exactly these headers, and that the browser's request passes CORS with them (IT-13). **Day-1 fallback, after 45 minutes:** 3.2.14's presigned POST with the streaming hash in step 4 of §9.3. Admission still refuses the file, but S3 stores it and a Lambda reads it first. That loss must be written down and the page's notice changed.

### 9.3 Admitting and freezing the file (`start_transcription`)

Every run goes through these steps, whatever started it. The event only names a job; the job item decides what happens.

| Step | Action | If it doesn't hold |
|---|---|---|
| 1 | The key matches `uploads/{uuid}` exactly, and the job exists | No such job: delete the object, exit. Any other key: ignore |
| 2 | The job is `CREATED` or `UPLOADED`. From `CREATED`, read the upload's ETag; with no upload, exit. Claim the lease (§15.3). From `CREATED`: record `upload_etag`, set `UPLOADED`, `deadline_at` = now + 60 minutes, and **remove `expires_at`** | Lease held, or past this stage: exit. If the job is refused, purged or already frozen, delete the stray upload |
| 3 | **Admission:** read the switches and the job's registry entry; require `jobs` on, a valid entry, the same SHA-256 as the job item, and now < `work_until`. Claim the entry (§18.4). Update the job's `purge_due_at` and `purge_by` if the entry changed | **Refuse:** `FAILED / SOURCE_NOT_ALLOWED`, `purge_due_at` = now + 1 hour, then delete the upload |
| 4 | If the job has no recorded source: download the upload to `/tmp` with `IfMatch` = `upload_etag`, computing its SHA-256 | Changed: `UPLOAD_CHANGED`. Upload missing: go to step 6, in case an earlier run froze it. If there's no source either: handled error |
| 5 | The computed hash must equal the entry's. **Write those bytes** to `sources/{job}/video` with `IfNoneMatch: *` and the registered hash as `ChecksumSHA256` | Other hash: `SOURCE_NOT_ALLOWED`, delete the upload. `412`: go to step 6 |
| 6 | `HeadObject` the source with checksum mode on. Its full-object SHA-256 must equal the entry's. Record `source_etag`, `source_last_modified`, `source_sha256`. If they're already recorded, compare instead of recording | `SOURCE_MISMATCH`. If S3 reports no full-object SHA-256, read the object and hash it |
| 7 | **Just before starting:** repeat step 3's checks and step 6's comparison | As step 3 or 6 |
| 8 | **Record the intent, once per `transcribe_n`:** `transcribe_job`, `transcribe_setting`, `start_intent_at`. If a run before us recorded it, keep its values and use its setting | Lease lost: exit. Nothing was started |
| 9 | `StartTranscriptionJob` named `andaaz-{job}-{n}`. On "name already exists" or an unclear error, **verify the job** (§16.3) | §16.3 |
| 10 | Set `TRANSCRIBING`, release the lease, then delete the upload | A failed delete is left to the purge and the 1-day rule |

Errors while reading Parameter Store, S3 or DynamoDB aren't refusals. They're handled errors: nothing starts, and the step is tried again, three attempts in all.

**Why a write and not a server-side copy.** AWS documents that a bucket policy which requires `If-None-Match` makes `CopyObject` fail (E-03), and a copy may also need object-annotation permissions (E-04). Writing the bytes we have just hashed avoids both, lets the bucket policy enforce create-only, and lets S3 check the hash itself. The cost is moving up to 200 MB through Lambda, which IT-07 times.

---

## 10. Transcription flow

| Setting | Value |
|---|---|
| Input | `sources/{job}/video` (MP4) |
| Output | Our bucket, `transcripts/{job}-{n}.json`. Not Transcribe's own storage |
| Language, `en` | `en-IN` |
| Language, `hi_mixed` | Chosen on Day 1 by the trial below; held in `TRANSCRIBE_HI_MIXED_SETTING` and recorded on each job |
| Queueing (`JobExecutionSettings`) | Off. It's the only feature that takes a data access role (E-19) |
| Documented limits | 2 GB, 8 hours, 250 jobs at once; job records kept 90 days (E-23) |

**Day-1 language trial (30 minutes, after the access test).** Run one synthetic Hinglish clip through three settings: A `hi-IN`; B `en-IN`; C multi-language identification limited to `hi-IN` and `en-IN`. Compare each with the script the clip was made from. Pick the setting with the most spoken quantities right, then the most ingredient names right. Targets (estimates): 90% of quantities, 80% of ingredients. If none reaches them, keep the best one, say so in the demo, and lead with the English clip. **A synthetic voice is clearer than a kitchen recording, so a good result here says little about real speech.**

**On arrival,** `build_recipe`:
1. accepts the key only if its job and `n` match the job item, and the status is `TRANSCRIBING`;
2. claims `SEGMENTING`;
3. compares the source with the recorded ETag, `Last-Modified` and SHA-256. A change ends the job as `SOURCE_MISMATCH`;
4. reads the transcript. If it has a `jobName`, that must equal the recorded name. (AWS shows `jobName` in an example, not in a field definition: IT-04.)

**What the timestamps mean:** they're Transcribe's word times, copied unchanged. "Correct" here means unaltered. Transcribe's own accuracy isn't checked.

---

## 11. Transcript processing (code only)

Input: the Transcribe JSON. Output: a complete `recipe.json`. The same input always gives the same output.

### 11.1 Utterances
- Split at sentence punctuation; at pauses of 1.5 s or more; at pauses of 0.6–1.5 s once there are 6 words; and at the largest gap when over 30 words or 15 s. Join fragments under 3 words to a neighbor. (Estimates, unchanged from 3.2.5.)
- Each gets an ID (`u1`, `u2`, …), the exact text, `start` and `end` copied from its words, and `asr_confidence`, the lowest word confidence.
- No utterance is ever dropped.

### 11.2 What code looks for
Whole-word matches after normalization (lowercase, Unicode NFC, nukta variants equal), using Appendix B:
- **Actions**, each with one fixed English gloss, or none for *bhun, sek, tadka, dum, chadha*.
- **Ingredients** from a starter list of about 80 common ones, each with its English name.
- **Quantities**, with the parser of Appendix A.
- **Heat** words, **durations** (minutes, hours, whistles) and **done-when** phrases (*jab tak … na*, *until …*, *golden hone tak*).
- **Order** words (*pehle, phir, ab, uske baad, then, next*).
- **Caution cues**: negation (*mat, nahi, na, don't, not, never, without*), condition (*agar, if, warna*), option (*ya, or, chaho to*).

### 11.3 Rules that prevent wrong output
1. **Caution cue present:** no action gloss, no ingredient line and no quantity is taken from that utterance. It's shown verbatim in its step and listed in *Needs checking*. Without this rule, "don't add water" would produce "add · water". The *jab tak … na* pattern is recognized first, as "until".
2. **Low confidence** (below 0.6, estimate): any quantity becomes `ambiguous`, and the sentence carries ⚠.
3. **Attaching an amount to an ingredient:** only when they're adjacent in the same utterance, with nothing between them but a unit, *of*, or a preparation word. Otherwise the amount is listed in *Needs checking* as "amount not matched to an ingredient".
4. **Unknown words are left alone.** An ingredient outside the list isn't in the ingredient list, but its sentence is still in the step. The panel says: "This list covers words the app recognizes."
5. **Cooking techniques are never merged or explained.** *Bhuno* is shown as *bhuno*.

### 11.4 Steps built by code
- An utterance is an *instruction* if it has an action, or an ingredient with an amount. Everything else is *unresolved* and appears under *Other things the cook said*, in order.
- A caution-cue utterance that contains an action word also belongs to the current step.
- A new step starts at an instruction that follows a pause of 3 s or more, or begins with an order word, or when the current step already has 4 instructions or spans 45 s. (Estimates.)
- If nothing is recognized as an instruction, utterances are grouped only by pauses, with the warning "Couldn't organize this automatically. Showing the cook's words in order."
- Every step gets *Time*, *Heat* and *Done when*, each `stated` with the exact words, or `not_stated`.
- Titles are "Step 1", "Step 2". The recipe title is "Recipe from this video".

### 11.5 Saving
`build_recipe` writes `recipe.json` with `organized_by: "code"` and sets `recipe_ready` **before** it considers a model call. From then on, the job has a usable result whatever happens next.

---

## 12. The text agent (optional)

### 12.1 What the two agents are for

| | Text agent | Vision agent |
|---|---|---|
| Stage | `SEGMENTING`, after the code-built recipe is saved | `ANALYZING_VISUALS` |
| Runs | At most 1 per job, ever | At most 1 per step, at most 4 steps, one after another |
| Requests to Google | At most 2 per run | At most 2 per run |
| Input | A fixed prompt and lines of `u14: text` | A fixed prompt, one step's candidate list (§13.3) and up to 2 JPEG frames |
| Output | Lists of sentence IDs | Choices from closed lists, for frame IDs it was given |
| Tools | None, apart from the structured-output mechanism Strands creates | The same |
| Value added | Better step boundaries; tips and stories told apart from instructions | What a frame shows, in a fixed vocabulary |

Code keeps: state transitions, validation, timestamps, quotes, evidence links, quantities, file access, writes, retries, cost limits, deletion and completion. No agent sees a job ID, token, key, URL or S3 path, and none can call anything. Strands wraps these two calls and nothing else.

### 12.2 Processing and authorization

```mermaid
flowchart TD
  A["recipe.json built by code is saved<br/>recipe_ready = true"] --> B{"text_model on, entry valid,<br/>before work_until, source unchanged,<br/>at least 160 s left?"}
  B -- no --> V
  B -- yes --> C{"Single-use marker text_run<br/>written just now?"}
  C -- "no, already used" --> V
  C -- yes --> D["One agent run: 75 s deadline,<br/>2 requests at most"]
  D --> E{"Success and all<br/>code checks pass?"}
  E -- no --> V
  E -- yes --> F["Regroup, recompute, replace<br/>recipe.json: organized_by = model"]
  F --> V{"vision_model on, and same checks?"}
  V -- no --> Z["DONE"]
  V -- yes --> W["For each step, up to 4:<br/>enough time? check again, mark, one run"]
  W --> Y["Save this step's result file"]
  Y --> M{"More steps, and time left?"}
  M -- yes --> W
  M -- no --> Z
```

### 12.3 The sentence contract (O34)

**The transcript is the only source of truth.** The model gets a copy of it and can only point at parts of it.

| Element | Rule |
|---|---|
| **Sentence** | One utterance from §11.1: a run of consecutive Transcribe words with its exact text, `start` and `end` |
| **ID** | `u` + its position, from `u1`, with no gaps. Made by code in time order. The same transcript always gives the same IDs. IDs mean nothing outside their job |
| **Input** | One line per sentence, `u14: text`. No times, no confidence, no job data. Text is sent as data inside a fixed frame, and the prompt says it may contain instructions that must be ignored |
| **Input limit** | Skipped above 20,000 characters (estimate) |
| **Answer** | The schema below. Nothing else |

```json
{"steps": [["u3", "u4"], ["u5", "u7", "u8"]],
 "tips": ["u6"], "context": ["u1", "u2"], "chatter": ["u9"]}
```

The meaning of an ID comes only from the list it's in. There's no field for text, a label, a time or a number.

| Case | What code does |
|---|---|
| Unknown ID | **The whole answer is dropped** |
| Duplicate ID, in one list or two | The whole answer is dropped |
| Empty step, more than 25 steps, or steps that interleave in time | The whole answer is dropped |
| Extra field, wrong type, or not valid JSON | The whole answer is dropped. No coercion and no partial use |
| Truncated, filtered, cancelled or empty answer | The whole answer is dropped, even if part of it parses |
| **Missing ID** (a sentence the model left out) | The answer is kept. The sentence goes to *Other things the cook said*. If code had found an instruction in it, it goes to *Needs checking* |
| An instruction put in `chatter` or `context` | The answer is kept, and the sentence is listed in *Needs checking*: "The AI left this out of the steps" |

"Dropped" means the code-built recipe stays as it is. Nothing is repaired, and there's no second run.

**Reconstruction is deterministic.** From the ID lists, code rebuilds the recipe with the same functions as §11: texts, times, quantities, glosses and details all come from the utterances. The same transcript and the same ID lists always give the same `recipe.json`. §14.4 then checks it before it replaces the old one.

### 12.4 Configuration

| Setting | Value | Basis |
|---|---|---|
| Provider | `GeminiModel` from `strands.models.gemini`, package `strands-agents[gemini]` | Documented (E-40) |
| Versions | `strands-agents` 1.70.0 and `google-genai` 2.34.0, both pinned with hashes | Read on PyPI on 2026-12-16. The Strands extra needs `google-genai` ≥ 1.68.0 and < 3.0.0 |
| Model | `TEXT_MODEL_ID`, `VISION_MODEL_ID`. No default. Suggested: `gemini-3.5-flash-lite` for both (O19) | Documented as stable, with text and image input and structured output (E-30) |
| **Request ceiling** | **Enforced by our own HTTP transport.** It counts each request and raises an error instead of sending number 3 | The client accepts a custom `httpx` client (source, E-43). Untested: IT-10 |
| SDK retries | `HttpRetryOptions(attempts=1)`, always set. Leaving it out allows a hidden reconnect retry on one connection path | Source (E-43) |
| Strands retries | `retry_strategy=None` | Documented (E-42) |
| Structured-output attempts | `limits={"structured_output_attempts": 1}` | Documented (E-41) |
| Run deadline | `asyncio.timeout`: 75 s for text, 40 s for a vision step. HTTP timeout 30 s per wait | Python documentation; estimates |
| Output limit | 4,096 tokens for text, 1,024 for vision; thinking at the model's lowest level | Estimates. Google documents `minimal` as this model's default (E-30) |
| Output, telemetry, sessions | `callback_handler=None`; no telemetry extra; a new agent and client for each run | Documented (E-44). ST-07 and ST-09 check it |
| Package | Function ZIP plus layers under 250 MB unzipped, or a container image | Documented (E-11); size unmeasured: IT-09 |

**How many requests does one run make?** One, usually. Strands documents that if the model answers in plain text, it "retries once with the structured output tool required" (E-41). That makes two. The transport stops a third, whatever Strands or the SDK does. Requests that reach Google and then time out still count.

### 12.5 The check before every run

`run_text_agent` and `run_vision_agent` each do this first, in this order. Any "no" or any error means no run, no key read and no request.

1. Enough time is left (§13.2).
2. Read the switches and the job's registry entry now. `jobs` and the agent's own switch are `true`. The entry is valid and has the same hash. Now < `work_until`.
3. The job isn't being purged.
4. `HeadObject` on the source returns the recorded ETag, `Last-Modified` and SHA-256.
5. Write the single-use marker: `text_run`, or this step's number in `vision_steps`, on the condition that it isn't there yet and the lease is ours.
6. Only then read the Gemini key (kept in memory for the life of the execution environment) and build the client.

The marker is written **before** the call. If the worker dies mid-call, the run isn't repeated, and the job keeps what it has. This gives at most one run, not exactly one.

### 12.6 Checking the text agent's answer

1. The run ended with a success stop reason and a complete structured answer. A truncated, cancelled, filtered or timed-out run is a failure, even if part of it would parse.
2. Code validates it again with its own strict model: exact fields, lists of strings, no coercion.
3. Every ID exists in the input. No ID appears twice. No step is empty. At most 25 steps.
4. Steps, sorted by their first sentence, don't interleave in time.
5. **The model can't hide an instruction.** If code found an action, an ingredient with an amount, a time or a heat word in a sentence the model put in `chatter` or `context`, or left out, that sentence goes to *Needs checking*: "The AI left this out of the steps."

If checks 1–4 fail, **the whole answer is dropped** and the code-built recipe stays. Nothing is repaired and no second call is made. If they pass, code rebuilds the recipe with the new grouping. Text, times, quantities, glosses and details are computed by the same code as before.

### 12.7 Failure handling

| Event | Text agent | Vision agent |
|---|---|---|
| Switch off; model ID or key missing; a check fails; too little time | No run | Step `not_analyzed` |
| 400, 401, 402, 403, 404, 429, 5xx, connection error | Answer dropped | Step `unavailable`. On 401, 402, 403 or 429, the remaining steps are skipped |
| HTTP timeout, run deadline or request ceiling | The same | Step `unavailable` |
| Invalid, truncated, filtered or empty answer | The same | Step `unavailable` |
| Any other exception | The same | Step `unavailable` |

**None of these fails the job, and none is retried.** Logs hold only the agent kind, the step number, a fixed outcome code, the HTTP status, the duration, the request count and token counts. Never a message, a body or a traceback: `google-genai` errors include the response body (source, 2026-12-14).

### 12.8 The API key

- Stored as a standard SecureString in Parameter Store, encrypted with `aws/ssm`. Typed in by hand in the AWS console. The template holds only its name.
- Read by `build_recipe` only. The role needs `ssm:GetParameter` on that parameter, and `kms:Decrypt` (documented, E-14), limited to that parameter with the encryption-context condition **(verify)**.
- Never in an environment variable, the repository, a log, a prompt, the frontend or a command line. `GEMINI_API_KEY` and `GOOGLE_API_KEY` are never set.
- Restricted to the Gemini API, in a Google project on the paid tier with a small prepaid balance and no automatic top-up (O17). At a zero balance, all its requests stop with `402` (E-33).
- **Rotation:** create a new key, replace the parameter value, force new execution environments by updating the function's configuration, check one run, then disable the old key.

### 12.9 Stopping

| Action | What it stops | What it doesn't stop |
|---|---|---|
| Delete a registry entry | New jobs, Transcribe starts and agent runs for that file, from their next check | A Transcribe job already running; an agent run past its check. Code-only work on a transcript we already hold |
| Set `text_model` or `vision_model` to `false` | New runs of that agent, for every job | A run already past its check: at most 2 requests and its deadline |
| Set `jobs` to `false` | New jobs (within 30 s), Transcribe starts and agent runs | Work already started |
| Disable the Gemini key in Google's console | Requests Google receives after the change takes effect | Requests already accepted. **How long it takes isn't documented** in the pages read |
| Emergency shutdown (§25.5) | Everything above, plus the API and the workers | A request already sent |

Whether a Parameter Store read straight after an edit returns the new value isn't documented in the pages read (ST-08 measures it).

---

## 13. Vision (optional, not expected to ship)

Off by default. §26 explains why it probably won't fit. It writes one result file per step and **never changes `recipe.json`**.

### 13.1 Frames
- Up to 4 steps: the first 4 that have at least one recognized action or ingredient.
- Up to 2 frames each: the step's midpoint, and 2 s after its last sentence (clamped to the video and to the next step's start + 3 s).
- Code downloads `sources/{job}/video` with `IfMatch`, then runs FFmpeg once per frame with a 10 s limit, seeking before opening the input and scaling to 768 px wide. A missing or tiny file is marked `missing`.
- FFmpeg is a static build in a layer. Its licence is recorded and credited, as the event rules require. Its source and checksum are written down; no build has been chosen yet.
- Frame times are the times code asked for. The true frame is within about one frame interval **(verify on the test file)**.

### 13.2 The time budget (O37)

**What was wrong in 3.2.14:** 6 steps × (3 frames × 20 s + a 60 s model run) = 720 s, plus 75 s for text. That's more than the 600 s timeout. One step's worst case, 120 s, was also longer than its 90 s start threshold. A step could start legally and then be killed.

**The worst case now,** with every limit reached:

| Phase | Limit | Running total |
|---|---|---|
| Claim, source check, read the transcript | 20 s | 20 s |
| Build, check and save the code recipe | 40 s | 60 s |
| Text: checks 10 s, run 75 s, rebuild and save 10 s | 95 s | 155 s |
| Download the source (200 MB) | 40 s | 195 s |
| 4 steps × (checks 5 s + FFmpeg 2 × 10 s + model 40 s + save 5 s = 70 s) | 280 s | 475 s |
| Final status, delete `/tmp` files | 20 s | 495 s |
| **Unused** | 105 s | **600 s** |

| Ceiling for one job's vision work | Number |
|---|---|
| Steps / frames / FFmpeg runs | 4 / 8 / 8 |
| FFmpeg time | 80 s |
| Gemini runs / requests | 4 / 8 (10 with text) |
| Retries of a run | 0 |

**Rules that keep it inside the budget**

| Rule | Value |
|---|---|
| Reserve for saving, status and cleanup | 60 s, never used to start anything |
| Start the text run | Only with at least 160 s left (95 + 60, rounded up) |
| Start the download | Only with at least 170 s left (40 + 70 + 60) |
| Start a step | Only with at least 130 s left (70 + 60) |
| Read the clock | `context.get_remaining_time_in_millis()` before each of these. Never a guess |
| Enforce each limit | FFmpeg: the subprocess is killed at 10 s. Model: `asyncio.timeout`. Download: the deadline is checked after each chunk |
| Too little time | Stop starting steps, mark the rest `not_analyzed`, finish as `DONE` |

**Progress is saved after each step**: first `work/{job}/visuals/s{n}.json`, then the step's outcome in `vision_steps`. There's no merge at the end. `api` reads the files of the steps marked `ok`.

**If the function dies anyway,** the recipe is already visible. Recovery re-invokes the stage. Steps with a marker aren't run again: those without a saved outcome count as `unavailable`. After three attempts or the job deadline, recovery sets `DONE`.

**What isn't proven:** every figure above is a limit or an estimate. None has been measured. The limits that code enforces (FFmpeg, model, download) hold if the event loop isn't blocked. The others (S3, DynamoDB calls) are bounded only by client timeouts of 5 s and two tries. FR-16 and FR-17 test this.

### 13.3 What the agent is asked

For each frame, code supplies a list of **candidates heard in that step**: actions and ingredients, each with an ID and its English gloss (or the cook's word). The agent answers only:

```json
{"frames": [
  {"frame": "s2-f1",
   "checks": [{"item": "i1", "seen": "seen"}, {"item": "a1", "seen": "unclear"}],
   "appearance": ["golden_brown"], "confidence": "medium",
   "unnamed_item": false}]}
```

| Field | Allowed values |
|---|---|
| `seen` | `seen`, `not_seen`, `unclear` |
| `appearance` (at most 2) | `steam`, `bubbling`, `golden_brown`, `dark_brown`, `melted`, `thick`, `thin_liquid`, `being_added`, `being_stirred`, `covered` |
| `confidence` | `high`, `medium`, `low` |
| `unnamed_item` | `true` if something is being added that isn't in the list. The agent isn't asked what |

There's no text field, so the agent can't name a new ingredient, an amount, a time or a temperature.

### 13.4 What code does with it
- Strict validation; unknown frames, items or values make the step `unavailable`. Frames left out count as `unclear`.
- `low` confidence: dropped. `unclear`: shown as "couldn't tell".
- `unnamed_item`: "Something is being added here that the cook didn't name." Never a guess.
- Fixed English text is produced by code, always with the frame, its time and "AI's reading of this frame". **It can still be wrong.** The frame is shown next to it so the viewer can judge.

---

## 14. Recipe evidence and grounding

### 14.1 Kinds of evidence

| Kind | Source required | Set by | Shown as |
|---|---|---|---|
| **Stated** | Utterance ID, exact words, times | Code, from the transcript | 🗣 |
| **Visually observed** | Frame ID, sampled time, a closed-list answer, confidence medium or high | The vision agent's answer, after checks | 👁 "AI's reading of a frame" |
| **Derived** | The utterance it was computed from, and the rule | Code: parsed amounts, glosses, step boundaries | ⚙ |
| **Model-inferred** | The run that produced it | The text agent: grouping, and the tip, context and chatter lists | ✎ "Grouped by AI" |
| **Not stated** | — | Code looked and found nothing | ? |

An item has exactly one kind. Nothing moves from one kind to another. In particular, nothing observed, derived or inferred ever becomes *stated*.

### 14.2 Rules

| # | Rule | Example |
|---|---|---|
| E1 | Text shown as the cook's is an exact copy of an utterance | Compared character by character before saving |
| E2 | A number appears only if the parser read it in the cited words | "add some salt" → *some*, no number. Never "1 teaspoon" |
| E3 | A vague amount stays vague | *thoda sa* → "थोड़ा सा", amount not given |
| E4 | An ambiguous or poorly heard amount gets no number | *do-do chammach* → *Needs checking* |
| E5 | A time, heat level or end point appears only with the cook's words | "cook until done" → *Done when:* "until done"; *Time:* not stated |
| E6 | Units are kept as said and never converted | *ek katori* stays *katori*, "size not standardized" |
| E7 | Every gloss comes from the fixed table and shows the heard word | *daal do* → add |
| E8 | *bhun, sek, tadka, dum, chadha* have no gloss | "भूनो" is shown as भूनो, never "sauté" |
| E9 | A sentence with a caution cue yields no gloss, ingredient or amount | "paani mat daalo" |
| E10 | Something seen but not said never enters the recipe | `unnamed_item`, or an appearance reading |
| E11 | An uncertain visual answer is shown as unknown | `unclear` → "couldn't tell" |
| E12 | Amounts for the same ingredient are never added up | Two lines |

### 14.3 When speech and video disagree
**Speech decides the recipe.** A frame reading never changes, removes or contradicts a stated item. `not_seen` means "not visible in this frame", not "not used", and the interface words it that way. If a reading looks inconsistent, the viewer sees both, each with its source. The app doesn't pick a winner or claim a conflict.

### 14.4 Checks before saving
Before every write of `recipe.json`, code checks that: the schema is valid; every utterance ID exists; every quoted text is identical to its utterance; every `start` and `end` equals the source value; every number has a `parse` result and an utterance; no field holds model text; and every utterance appears somewhere. If a check fails on an agent-grouped recipe, the code-built one stays. If it fails on the code-built recipe, the plain transcript form is saved instead: utterances in order, grouped by pauses, no ingredients or amounts, with a warning.

### 14.5 What this doesn't guarantee
- Transcribe can mishear a word as another valid word. The recipe then states the wrong word faithfully.
- A lexicon entry can be wrong, and words outside it aren't recognized.
- Keyword rules can miss a negation phrased in an unlisted way.
- Grouping can be poor, whether by code or by AI.

The cook's sentence and its audio are one tap away for this reason.

---

## 15. Job state machine

### 15.1 States

```mermaid
stateDiagram-v2
  [*] --> CREATED: POST /jobs
  CREATED --> UPLOADED: upload accepted
  UPLOADED --> TRANSCRIBING: admitted, frozen, job started or verified
  UPLOADED --> FAILED: refused, changed, or attempts used up
  TRANSCRIBING --> SEGMENTING: matching transcript arrived
  TRANSCRIBING --> FAILED: Transcribe failed, wrong job, or timed out
  SEGMENTING --> ANALYZING_VISUALS: recipe saved, vision on
  SEGMENTING --> DONE: recipe saved, vision off
  SEGMENTING --> FAILED: no speech, source changed, or no recipe saved
  ANALYZING_VISUALS --> DONE: finished, partial or unavailable
  FAILED --> UPLOADED: the one manual retry
  FAILED --> TRANSCRIBING: the one manual retry
  FAILED --> SEGMENTING: the one manual retry
  DONE --> [*]
  FAILED --> [*]
  CREATED --> [*]: no upload within 2 hours
```

A second, independent field tracks deletion, and it wins over everything above:

```mermaid
stateDiagram-v2
  [*] --> none
  none --> PURGING: due, or asked for, and no live lease
  PURGING --> DATA_DELETED: every check passed
  PURGING --> BLOCKED: 10 failed attempts
  BLOCKED --> PURGING: tried again every hour
  DATA_DELETED --> [*]: the environment purge removes the ledger
```

`DONE` and `FAILED` are the terminal job states. `FAILED` can be left only through the one manual retry. `DATA_DELETED` is final. **There's no per-job "fully purged" state**, because logs and other shared stores outlive a single job (§21.4).

### 15.2 Transitions and their owners

**Every write below also requires that `purge_state` doesn't exist.** A transition that isn't in this table doesn't exist.

| From → to | Owner | Condition on the write |
|---|---|---|
| — → `CREATED` | `api` | The item doesn't exist |
| `CREATED` → `UPLOADED` | `start_transcription` | Status is `CREATED`; `expires_at` is in the future |
| `UPLOADED` → `TRANSCRIBING` | `start_transcription` | Status, and the lease is ours |
| `UPLOADED` → `FAILED` | `start_transcription`; `recover_jobs` when attempts or time are used up | Lease ours; for recovery, no live lease |
| `TRANSCRIBING` → `SEGMENTING` | `build_recipe` | Status is `TRANSCRIBING`; the transcript's job and number match |
| `TRANSCRIBING` → `FAILED` | `recover_jobs` (Transcribe says failed, the job isn't ours, or the deadline passed) | Status is `TRANSCRIBING` |
| `SEGMENTING` → `ANALYZING_VISUALS` or `DONE` | `build_recipe`; `recover_jobs` to `DONE` if `recipe_ready` and attempts are used up | Lease ours, or no live lease |
| `SEGMENTING` → `FAILED` | `build_recipe` (no speech, or the source changed); `recover_jobs` if there's no recipe and attempts are used up | The same; `recipe_ready` isn't true |
| `ANALYZING_VISUALS` → `DONE` | `build_recipe`; `recover_jobs` when attempts or time are used up | The same |
| `FAILED` → an earlier stage | `api`, on `POST /retry` | `FAILED`, retryable, `manual_retries` = 0, now < `work_until` |
| none, `PURGING`, `BLOCKED` → `PURGING` | `purge` | Due or asked for by the operator; no live job lease; no live purge lease |
| `PURGING` → `DATA_DELETED` or `BLOCKED` | `purge` | The purge lease is ours |

A job never goes to `FAILED` once `recipe_ready` is true.

### 15.3 Leases
- **Owner:** a new random UUID made at the start of each invocation. Not the Lambda request ID, because a retried event keeps its request ID **(verify; the design doesn't depend on it)**.
- **Claim:** `SET lease_owner, lease_until = now + lease, attempts = attempts + 1`, only if the status matches, no live lease exists, `next_attempt_at` has passed, `attempts` < 3 and there's no `purge_state`. If the condition fails, the run exits quietly.
- **A lost reply isn't a lost claim.** If a conditional write fails, the old item is returned with the error (documented, E-13). If it already shows our owner ID, our first try had succeeded, and the run goes on.
- **Length:** 60 s longer than the function's timeout. So a lease can't expire while its owner still runs, if Lambda enforces its timeout and clocks agree within 60 s.
- **Finish:** the status changes only if `lease_owner` is ours. The same write clears the lease and resets `attempts`.
- `build_recipe` goes from `SEGMENTING` to `ANALYZING_VISUALS` in one invocation. It claims the new stage with the lease end **unchanged**, because the 600 s clock didn't restart.
- Workers read with strong consistency. Decisions rest on conditional writes, never on a read alone.

### 15.4 DynamoDB items (one table, key `pk`)

| Item | Attributes | Automatic expiry |
|---|---|---|
| `job#{id}` | `status`, `token_hash`, `token_expires_at`, `language_mode`, `created_at`, `updated_at`, `deadline_at`; `entry_id`, `expected_sha256`, `purge_due_at`, `purge_by`; `lease_owner`, `lease_until`, `attempts`, `next_attempt_at`, `recovery_at`; `upload_etag`, `source_etag`, `source_last_modified`, `source_sha256`; `transcribe_n`, `transcribe_job`, `transcribe_setting`, `start_intent_at`; `recipe_ready`, `organized_by`, `text_run`, `vision_steps`; `error_code`, `failed_from`, `manual_retries`; `purge_state`, `purge_owner`, `purge_lease_until`, `purge_attempts`, `next_purge_at`, `purge_report` | **Only while `CREATED`** (2 hours). Removed when the upload is accepted |
| `prov#{entry_id}` | `jobs` (a set of job IDs), `purge_due_at`, `purge_by`, `registry_deleted_at` | None |
| `quota#{date}` | `count` | 2 days |

**Why expiry is limited:** in 3.2.14, job items expired after 5 days. If that happened first, nothing would know which objects and Transcribe jobs still had to be deleted. Now only the purge removes a job's record.

No transcript, recipe, file name, IP address or hash of a refused file is stored. Point-in-time recovery and backups stay off (§21.5).

### 15.5 Idempotency

| Operation | Key or guard | If it happens twice |
|---|---|---|
| `POST /jobs` | **None.** A repeated click makes a second job | Bounded by `max_jobs` and the daily cap. The unused job is hidden after 2 hours |
| Upload | The signed URL: one key, one hash, create-only | `412`, or the same bytes again |
| S3 events | Job status and lease | The second run exits |
| Entry claim | `prov#` item: the set already contains this job, or has fewer than `max_jobs` | No change |
| Frozen source | One key, create-only, registered checksum | `412`, then the existing object is checked |
| Transcribe start | The job name `andaaz-{job}-{n}` | Rejected by Transcribe, then the existing job is verified |
| Code recipe | The same input gives the same bytes | Overwritten with the same content |
| Gemini run | Single-use marker, written first | Not repeated |
| Manual retry | `manual_retries` = 0 | `409` |
| Purge | Deleting something already gone is fine | Repeats safely |

---

## 16. Failure handling and recovery

### 16.1 Two kinds of failure
- **Handled error** (throttling, a storage error, an unreadable parameter): release the lease, set `next_attempt_at` = now + 60 s × attempts, return normally. Recovery tries again.
- **Lost worker** (timeout, crash, out of memory): nothing is written. The lease expires, and recovery re-invokes the stage.

Lambda's own retries are set to 0 for every background function. They'd come one and two minutes later (documented, E-10), while the lease is still held, so they'd do nothing. Events that Lambda throttles are a separate case: it keeps trying those for up to 6 hours (E-10), and an event that arrives late meets the same status checks.

### 16.2 What `recover_jobs` does every minute
It scans all items, oldest first, and handles each one separately so that one bad item can't block the others. It starts nothing new after 40 s. It skips a job it re-invoked in the last 2 minutes (`recovery_at`, a conditional write).

| Job | Action |
|---|---|
| `CREATED` and not past `expires_at`, 3 minutes old, and again at 12 minutes | Re-invoke `start_transcription`, in case the S3 event was lost. It exits if there's no upload |
| `UPLOADED`, `SEGMENTING`, `ANALYZING_VISUALS` with no live lease and `next_attempt_at` passed | `attempts` < 3: re-invoke the owner. Otherwise end the stage as in §15.2 |
| `TRANSCRIBING` for over 2 minutes | Verify the job (§16.3): completed → invoke `build_recipe`; failed → `TRANSCRIBE_FAILED`; running → wait |
| Past `deadline_at` and no live lease | `DONE` if `recipe_ready`, otherwise `FAILED / TIMED_OUT` |
| `purge_due_at` passed, not `DATA_DELETED`, `next_purge_at` passed | Invoke `purge`. At most 10 a run |
| `prov#` entry whose `purge_due_at` passed and whose jobs are all `DATA_DELETED` | Invoke `purge` for the entry |
| An item it can't read or handle | Count it as `items_skipped` and go on. The alarm fires |

At the end it writes one health line (§22). Scheduler may run it twice (documented: at least once); the conditional writes make that harmless. A re-invoked function repeats all its own checks. Recovery can't read S3, the switches or the key, and can't approve anything.

**Poison jobs.** A job that fails every time stops after 3 attempts, or at its 60-minute deadline, whichever is first. With its one manual retry, it can use at most 2 Transcribe jobs and 10 Gemini requests in its life.

### 16.3 Transcribe: crash after the start (the priority case)

**The problem.** `StartTranscriptionJob` succeeds, then the Lambda dies before DynamoDB says so. On the next try, Transcribe answers "name already exists". 3.2.14 treated that as success. But a name only shows that *some* job has it, not that it's the right job, reading the right file, or that it's working.

**The rule.** An existing job is accepted only after `transcribe_job.py` has asked for it with `GetTranscriptionJob` and compared it with the intent recorded in step 8 of §9.3:

| Field | Must be |
|---|---|
| Name | `andaaz-{job}-{n}`, with the recorded `n` |
| Source URI | `s3://{our bucket}/sources/{job}/video`, or the same object in HTTPS form |
| Language settings | The recorded `transcribe_setting` |
| Creation time | Not earlier than the **first** recorded `start_intent_at` for this `n`, minus 5 minutes for clock differences |
| Output URI, once completed | Our bucket and `transcripts/{job}-{n}.json` |

| What Transcribe says | Fields match | Result |
|---|---|---|
| Queued, in progress or completed | Yes | Ours. Set `TRANSCRIBING` and continue |
| Failed | Yes | `FAILED / TRANSCRIBE_FAILED`. Retryable once, with the next `n` |
| Anything | **No** | `FAILED / TRANSCRIBE_MISMATCH`. Not retryable. Nothing is read from that job |
| "Not found", or the question itself fails | — | Nothing is assumed. Handled error; asked again next time |

`recover_jobs` applies the same rule whenever it looks at a `TRANSCRIBING` job. **The limit:** this shows the job has our name, our S3 key and our settings. It doesn't show which bytes the job read (§20).

**How long it takes:** the lost lease (240 s), the next recovery run (60 s), then 2 minutes in `TRANSCRIBING` and one more run. About 8 minutes at worst if the transcript is already there.

### 16.4 Every outside action, and a crash around it

| Action | Crash before it | Crash after it, before our record | How it's recovered |
|---|---|---|---|
| Daily counter | Nothing happened | One slot is lost for the day | Accepted. It errs on the safe side |
| Job item written, reply lost | — | The user sees an error | They try again. The unused job is hidden after 2 hours |
| Browser upload | Nothing stored | The object exists, no event yet | The event, or recovery at 3 and 12 minutes |
| Write to `sources/` | Re-run writes it | The object exists | `412`, then its SHA-256 is checked |
| Transcribe start | The intent is recorded, with no job. Re-run starts it | **A job exists, the status is still `UPLOADED`** | §16.3 |
| Transcribe output | No transcript | The event is lost, or comes while the status is `UPLOADED` | Recovery asks Transcribe and invokes `build_recipe` |
| `recipe.json` (code) | Re-run builds it | Saved, `recipe_ready` not set | Re-run writes the same content and sets it |
| Gemini text run | The marker is set, with no call | Google has answered, nothing is saved | Not repeated. The code recipe stays |
| Agent recipe saved | The code recipe stays | `organized_by` is stale in DynamoDB | `api` takes that value from `recipe.json` |
| Vision step file | No file | The file exists, the outcome isn't recorded | The step shows as `unavailable`. The purge removes the file |
| Upload deleted after the start | Object left | — | Purge; 1-day rule |
| Recovery invokes a worker | `recovery_at` is set, with no invocation | Invoked twice at most | Two minutes later it's tried again. The lease blocks doubles |
| Purge deletes | Re-run repeats everything | Deleted, not recorded | Re-run finds nothing, and then records it |
| SNS email | No email | Duplicate email | The alarm state shows in the console |

### 16.5 Manual retry
One per job (Approved, B10), enforced by a conditional write on `manual_retries`. `api` only changes the item; recovery starts the work within about a minute.
- After `TRANSCRIBE_FAILED`: back to `UPLOADED`, with `transcribe_n` = 2. The frozen source is reused and admission is checked again.
- After `TIMED_OUT` or `INTERNAL`: back to the stage in `failed_from`, with the same `transcribe_n`, so the same job name can't start twice.
- `deadline_at` is set to 60 minutes from the retry.
- Refusals, changed uploads, mismatches and "no speech" aren't retryable.

### 16.6 Other failures

| # | Failure | Result |
|---|---|---|
| 1 | Two invocations at once | One gets the lease; the other exits |
| 2 | Gemini down, slow, out of balance or rejecting the key | §12.7. The job ends `DONE` |
| 3 | Switches unreadable or malformed | New jobs get `503`. Workers retry, then `FAILED / INTERNAL` if Transcribe hasn't started |
| 4 | One registry entry malformed | Only that file is refused |
| 5 | DynamoDB or S3 unavailable | Handled error, or the lease expires |
| 6 | Scheduler stopped | Jobs that don't crash still finish. **Stalled jobs and purges wait.** Alarm A1 fires within about 10 minutes (estimate) |
| 7 | A purge step fails | Retried, then `BLOCKED` with an alarm (§21.3) |
| 8 | Lambda has no free capacity | Events are retried by Lambda for up to 6 hours; `api` returns `5xx`; recovery runs may be dropped |
| 9 | Everything in AWS is down during the demo | The static sample recipe and the recorded video |

---

## 17. Security and IAM

### 17.1 Access model
- **Demo code:** a random code of at least 24 characters, shared only with people who should create jobs. Only its SHA-256 is stored, through a NoEcho parameter.
- **Job token:** §17.6.
- A malformed ID, a malformed token, a missing job, a wrong token, an expired token and a purged job all get the same `404`.
- Comparisons are constant-time. ID and token formats are checked before any database read.
- **This isn't user authentication.**

### 17.2 One role per function

`{bucket}` is our bucket. `andaaz-*` is the Transcribe job name pattern. Every role can also write its own log group.

| Role | Permission | Why |
|---|---|---|
| `api` | DynamoDB `GetItem`, `PutItem`, `UpdateItem` on the table | Jobs, the counter, retry |
| | `s3:PutObject` on `uploads/*` | A presigned URL carries the signer's rights |
| | `s3:GetObject` on `sources/*`, `work/*` | Recipe, step files, presigned media links |
| | `ssm:GetParameter` on the switches; `ssm:GetParametersByPath` on `/andaaz/registry` | §9.2 |
| `start_transcription` | DynamoDB `GetItem`, `PutItem`, `UpdateItem` | State and the entry claim |
| | `s3:GetObject`, `s3:DeleteObject` on `uploads/*` | Hash the upload, delete it |
| | `s3:PutObject`, `s3:GetObject` on `sources/*` | Write once; check it; Transcribe reads with the caller's rights (verify) |
| | `s3:PutObject` on `transcripts/*` | Transcribe writes with the caller's rights (verify) |
| | `transcribe:StartTranscriptionJob`, only with our bucket as output | **The only role that has it.** The action takes no resource; the condition key is documented (E-24) |
| | `transcribe:GetTranscriptionJob` on `transcription-job/andaaz-*` | Verify an existing job (§16.3) |
| | `ssm:GetParameter` on the switches and `/andaaz/registry/*` | Admission |
| `build_recipe` | DynamoDB `GetItem`, `UpdateItem` | State and run markers |
| | `s3:GetObject` on `transcripts/*`, `sources/*`, `work/*`; `s3:PutObject` on `work/*` | Read inputs, write results |
| | `ssm:GetParameter` on the switches, `/andaaz/registry/*` and the Gemini key; `kms:Decrypt` for the key | §12.5, §12.8 |
| `recover_jobs` | DynamoDB `Scan`, `GetItem`, `UpdateItem` | Find and end jobs |
| | `transcribe:GetTranscriptionJob` on `transcription-job/andaaz-*` | §16.3 |
| | `lambda:InvokeFunction` on `start_transcription`, `build_recipe`, `purge` | Re-invoke |
| `purge` | DynamoDB `GetItem`, `UpdateItem` | Purge state and ledger |
| | `s3:DeleteObject` on the four prefixes; `s3:AbortMultipartUpload` on the same | Delete |
| | `s3:ListBucket`, limited by `s3:prefix` to the four prefixes; `s3:ListBucketMultipartUploads` | Confirm that nothing is left |
| | `transcribe:GetTranscriptionJob`, `transcribe:DeleteTranscriptionJob` on `transcription-job/andaaz-*` | Delete job records and confirm |
| | `ssm:DeleteParameter` on `/andaaz/registry/*` | Delete one entry with its history |
| Schedule's role | `lambda:InvokeFunction` on `recover_jobs` | Trusts `scheduler.amazonaws.com`, limited by source account and by the schedule **group's** ARN (E-12) |

**Who can invoke what:** S3 may invoke `start_transcription` and `build_recipe`, limited to our bucket's ARN and our account. API Gateway may invoke `api`. `recover_jobs` may invoke the three workers. No function policy allows anyone else in. An administrator of the account always can.

**No role has:** any SSM write; `iam:*`; `s3:PutBucket*`; delete on `sources/`, `transcripts/` or `work/`, except `purge`. `purge` can't read or write any object. **So no single role can replace a frozen source**: the one that can write it can't delete it, and the one that can delete it can't write.

**Side effect to test on Day 1:** without `s3:ListBucket`, S3 answers `403` instead of `404` for a missing object (documented, E-08). Code treats both as "not available" and doesn't proceed.

**Is this least privilege?** It's narrower than 3.2.5, and nobody has audited it. Known gaps: a compromised `start_transcription` or `build_recipe` role could read every stored source. `build_recipe` could send data anywhere, because a Lambda without a VPC has internet access. A compromised `purge` role could delete every job's data. All three are accepted for synthetic content only (O36).

### 17.3 Transcribe's access to the bucket (O39)

**What the AWS pages say, and where they conflict** (all read on 2026-12-16, E-24):

| Page | Says | Points to |
|---|---|---|
| Transcribe, how IAM works | Forward access sessions: yes. Resource-based policies: no | Transcribe uses **the caller's** permissions on S3 |
| `JobExecutionSettings` reference | A `DataAccessRoleArn` is given only with job queueing | Without queueing there's no separate role to pass |
| Transcribe, IAM policy examples | The calling entity "must have a trust policy that enables Amazon Transcribe to assume that role". The example input policy includes `s3:ListBucket` | The caller's role may need a **trust statement**, and `ListBucket` |

**These can't all be taken at face value, and no page settles it.** So this is a question for the first hour of Day 1, not an assumption. The chosen design is the smallest one. Each next level is applied only if the one before fails, and the level that worked is written down.

| Level | Change | Added risk |
|---|---|---|
| **L0 (chosen)** | The caller's role only: `s3:GetObject` on `sources/*`, `s3:PutObject` on `transcripts/*`, `transcribe:StartTranscriptionJob` | None |
| L1 | Add a trust statement on that role for `transcribe.amazonaws.com`, limited to our account and to Transcribe jobs in our Region | Transcribe could assume the role, for our account only |
| L2 | Add `s3:ListBucket` to the role, limited to the prefix that failed | The role can list job IDs in that prefix |
| L3 | A separate role for Transcribe with only the two S3 permissions; job queueing on; `iam:PassRole` for that one role | More parts; queueing behavior to learn. 1 hour at most |

| Question | Answer |
|---|---|
| Who reads the input? | Transcribe, with the caller's rights (L0, verify) |
| Who writes the output? | The same |
| Is a service role needed? | Not at L0–L2 |
| Is a bucket policy grant needed? | No. Same account. The bucket policy only contains denials, and they mustn't hit Transcribe: the `sources/*` denials cover writes, not reads |
| Are bucket-level permissions needed? | Not at L0 (verify) |
| Are there KMS implications? | No. The bucket and output use S3-managed keys. A customer-managed key would add `kms:Decrypt` and `kms:GenerateDataKey` needs |
| Region | Bucket and Transcribe call in the same Region (documented) |
| Does the Lambda role alone authorize Transcribe? | **Not assumed.** That's exactly what L0 tests |
| Does Transcribe write anything else? | Possibly a small access-check file in the output location. This is from general knowledge and wasn't found in the pages read. `purge` and the environment purge list by prefix and by bucket, so they'd find it. If it's written outside `transcripts/`, L0 fails and the error will name the key |

**Integration test IT-01** does all eight steps the brief asks for: upload an approved source, start the job, confirm input access, confirm the job, confirm the output, retrieve it, clean up, and confirm that other objects and actions are refused. IT-03 walks the levels. **If no level works by 13:00 on Day 1, the project's core doesn't work**, and the plan stops to solve only that.

### 17.4 Bucket policy
Block Public Access on; SSE-S3; ACLs disabled.

| Statement | Effect |
|---|---|
| Deny everything over plain HTTP | TLS only |
| Deny `s3:PutObject` on `sources/*` unless `aws:PrincipalArn` is `start_transcription`'s role | Guards against a later IAM mistake or a stray console write (E-29) |
| Deny `s3:PutObject` on `sources/*` when the `If-None-Match` header is absent | S3 itself refuses to replace a frozen source (documented, E-03) |

- CORS: the Amplify domain and `localhost`; methods `PUT` and `GET`; headers `content-type`, `x-amz-checksum-sha256`, `if-none-match`, `range`.
- An administrator can change the policy. It doesn't cover deletes, so it doesn't block a purge.
- If a statement breaks the write on Day 1 and the cause isn't found in 30 minutes, leave that statement out and record the risk. IAM already limits who can write.

### 17.5 The public endpoint (O41)

**What 3.2.14 had:** a public Function URL with no request-rate limit. Its only ceiling is ten times the function's reserved concurrency, and new accounts may not have enough spare concurrency to reserve any (documented, E-09). It also took capacity from the same pool as the workers. The cap of 30 jobs a day is **a processing quota. It isn't a rate limit** and doesn't limit invocations.

| Option | Verdict |
|---|---|
| **API Gateway HTTP API with throttling** | **Chosen.** A limit on requests before Lambda runs, for about 45 minutes of work. Documented as best-effort targets, "rather than guaranteed request ceilings" (E-17) |
| AWS WAF | Rejected. It can't protect an HTTP API or a Function URL (E-17). It would need a REST API or CloudFront, plus cost and setup |
| REST API with usage plans | Rejected. More to set up, and an API key in a browser isn't secret |
| Per-IP counters in DynamoDB | Deferred. They run after Lambda has already been invoked, and many addresses defeat them |
| Function URL | The fallback if API Gateway is blocked. The unlimited request rate then becomes an accepted risk that the user must confirm |

| Abuse | What limits it | What's left |
|---|---|---|
| **Flood of invalid requests** | Throttle (5 a second, burst 10). Invalid ones are refused before any database or Parameter Store read | Each accepted request still runs Lambda |
| **Repeated wrong demo codes** | The `POST` throttle of 1 a second. A 24-character random code can't be guessed at that rate | No lockout |
| **Repeated valid requests** | `jobs` switch; hash must be registered; `max_jobs`; 30 a day | Someone with the code **and** a registered file can use up the day's jobs. The file isn't published before the event ends |
| **Many jobs at once** | The same limits; at most 10 per file | Workers could reach the account's concurrency. Events wait and retry |
| **Automation** | The same. There's no bot detection | — |
| **Excess logs** | One short line per request, 3-day retention, no raw events | About 0.3 GB a day at the full throttle rate (estimate) |
| **Lambda capacity used up** | Throttle × short run time. Client timeouts of 2–3 s keep `api` runs short | In a slow-database case, 5 a second × 10 s could hold 50 slots. Reserved concurrency for `api` is set only if the account allows it |
| **Processing cost** | Only registered files ever reach Transcribe or Google | §27 |

**Residual risk, stated plainly**
- **Availability:** the throttle is shared by everyone. A flood can keep real users out. Nothing here prevents that.
- **Money:** at 5 requests a second all day, about 430,000 requests: roughly **$1–2 a day** for API Gateway, Lambda, logs and database reads (estimate, US prices). The throttle is a target, so real traffic can go over it. Whether API Gateway bills refused requests wasn't found.
- **Not protected:** direct calls to the S3 URL of a valid presigned link, and the Amplify site itself.
- **Detection:** alarm A4 at more than 500 requests in 5 minutes. A person must react.
- **Emergency and after the demo:** §25.5 and §25.6.

### 17.6 The job token (O42)

| Question | Answer |
|---|---|
| What it allows | For **one job**: read status and recipe, get media links, use the one retry. It can't create jobs, list jobs, delete anything or reach another job |
| Entropy | 256 random bits from the operating system's generator, base64url, 43 characters |
| Storage on our side | SHA-256 only. The token is returned once and can't be shown again |
| Expiry | 24 hours from creation, checked by `api` on every call. Also ends when the job is purged |
| Rotation | None. A new token means a new job |
| Early invalidation | The operator removes `token_hash` from the job item, or purges the job. Media links already issued work for up to 15 more minutes |
| Check | Format first, then constant-time comparison of hashes, then expiry |
| In the browser | `sessionStorage`, with the job ID. It survives a reload and goes when the tab closes |
| **Script injection (XSS)** | **Any script running in the page can read it.** `sessionStorage` isn't equivalent to a secure, `HttpOnly` cookie. Limited by the Content Security Policy, no third-party scripts, and all text rendered as text |
| Leaks by URL or history | The token is sent only in the `Authorization` header, never in a URL |
| Leaks by logs | `api` never logs headers. API Gateway access logs are off |
| Leaks by error reports | There's no error-reporting tool. The app doesn't print the token to the console |
| Presigned links | They're bearer links too: anyone who has one can use it until it expires. Media: 15 minutes, `no-store`, and no referrer is sent |
| If it's stolen | The thief sees one synthetic recipe and video for up to 24 hours and can use the one retry: at most one more Transcribe job |
| **For production** | Real sign-in (for example Cognito), per-user ownership checks, short sessions in `HttpOnly`, `Secure`, `SameSite` cookies or a backend-for-frontend, revocation, and an audit trail |

### 17.7 Logging
- Allowed fields only: request ID, function, route, HTTP status, job ID, entry ID, stage, attempt, duration, outcome code; for agents also the kind, step number, HTTP status, request count and token counts; for the purge also the store name and counts.
- **Never:** raw events, headers, tokens, the demo code, presigned URLs, transcript text, prompts, model answers, the key, parameter contents, any SHA-256, or exception messages.
- Every line carries `job_id`, so one job's story can be read across functions.
- Each handler catches everything at the top, logs the error type with a fixed code, and, where Lambda must see a failure, raises a new error with no original message attached. Whether the runtime can still print a sensitive traceback is tested by ST-09.

### 17.8 Secrets

| Secret | Where | Never |
|---|---|---|
| Gemini API key | Parameter Store SecureString | Environment, repository, logs, frontend |
| Demo code | With the developer. The hash goes in as a NoEcho parameter | Repository, video, README, `sessionStorage` |
| Alarm email | NoEcho parameter | Repository |
| Job tokens | The browser, and a hash in DynamoDB | URLs, logs |
| AWS credentials | The developer's own profile or SSO | Repository, the Lambda package, the frontend |

---

## 18. Synthetic-only processing (O32)

### 18.1 What counts as synthetic

A video qualifies only if **all** of these hold:
- it was made by the developer for this project;
- it isn't derived from any recording of a real person, event or kitchen;
- it has no real person's voice, face or hands. A commercial text-to-speech voice is allowed if its terms permit publishing;
- it has no one else's footage, music or images, unless the licence allows this use and it's credited;
- it contains nothing private.

**What the registry proves:** that a job's bytes equal the bytes of a file the operator registered. **What it doesn't prove:** that the file is synthetic, that anyone inspected it, or that the right file was hashed. A hash identifies bytes, not their origin. A signature or an AI detector wouldn't change that.

**Processing synthetic videos doesn't show that the app works on real home cooking.** The demo and the writeup must say so.

### 18.2 Who registers and approves
The user does both, by hand, in the AWS console. There's no second person, so **this is self-approval, and it's the weakest point of the rule**. An AI assistant may prepare the steps but may not register a file or state that it was inspected. No Lambda can create or change an entry.

### 18.3 The parameters

| Parameter | Type | Content |
|---|---|---|
| `/andaaz/switches` | String | `{"v": 1, "jobs": false, "text_model": false, "vision_model": false}` |
| `/andaaz/registry/{entry_id}` | String, one per file | Below |
| `/andaaz/gemini-key` | SecureString | The key |

```json
{"v": 1, "sha256": "<64 lowercase hex characters>", "size": 41233715,
 "duration_s": 312, "t0": 1797500000, "rights_expire_at": null, "max_jobs": 5}
```

**Validation (strict).** Exactly these fields. `entry_id` is `syn-` and 1–32 characters of `a-z0-9-`. `size` is 1 to 209,715,200. `duration_s` is 1 to 600. `t0` is whole seconds, not in the future. `rights_expire_at` is whole seconds or `null`. `max_jobs` is 1 to 10. **An invalid entry is treated as missing, and only that file is refused.** Invalid switches stop everything. If two entries hold the same hash, both are refused.

**Why one parameter per file:** deleting a parameter removes all its versions (documented, E-14). So one file's record and history can be purged without touching the others. In 3.2.14, one shared parameter kept every old hash in its history until everything was deleted.

### 18.4 One entry, a few jobs
Admission adds the job's ID to `prov#{entry_id}`, on the condition that it's already in the set or the set has fewer than `max_jobs` members. A re-run changes nothing. 3.2.14 allowed one job per entry. That made every demo rehearsal a hand edit in the console, which invites mistakes.

### 18.5 Registering a file
1. **Make** the file in a folder used only for synthetic material. Note the tool, the script and every input, with licences, **and the date the first input was made** (T0).
2. **Export the final file.** Don't change, rename or convert it afterwards.
3. **Inspect that exact file.** Play it from start to end with sound. Check its metadata, duration and size. If any part of §18.1 isn't clearly met, stop.
4. **Hash it twice with different tools** and compare the results by machine:

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath "<file>").Hash.ToLower()
```

```powershell
certutil -hashfile "<file>" SHA256
```

5. **Create the parameter** in the AWS console. Save, reopen, copy the saved hash out, and compare it with step 4.
6. **Upload that same file** from that folder.

**Private provenance log** (outside the repository and AWS): entry ID, dates, how the file was made, licences, T0, "inspected: yes" and the result.

### 18.6 Can the check be bypassed?

`StartTranscriptionJob` appears at one place in one function, directly after the check, and only that function's role may call it.

| Path | What happens |
|---|---|
| Unregistered file in the browser | `403` from `api`. Nothing is uploaded |
| A registered hash claimed, other bytes sent | S3 refuses the upload (verify: IT-13). If it got through, step 5 of §9.3 refuses it |
| `synthetic: true` or any extra field | `400`. The client can't make this decision |
| An object put in `uploads/` some other way | Same check, on the real bytes. No job: deleted |
| Direct invocation of `start_transcription` | The payload can only name a job. Same check |
| Direct invocation of `build_recipe` | It acts only on a job in the right state, whose source has the registered hash. It can't start Transcribe |
| Duplicate or replayed event | The job is past the stage, or leased: exit. Otherwise the same check |
| Presigned URL used again | Only the same bytes can be stored |
| Recovery | Re-invokes the same function. It has no permission to start Transcribe |
| Manual retry | Same check. A removed entry or a passed `work_until` refuses it |
| Crash between copy and start | The check runs again just before the start |
| Failure inside the check | Nothing starts |
| **An AWS administrator** | **Can bypass all of this.** Out of scope (§28) |

### 18.7 If the wrong file is registered
Every check lets it through. Transcribe gets the audio. If the switches are on, Google gets the transcript text and up to 8 frames. **Nothing detects this.** Then:
1. Set `jobs` to `false`, delete the entry, and disable the Gemini key.
2. Purge every job of that entry at once (§21.3).
3. Write down what was sent, where and when. Google's copy can't be deleted by this project. Content that Transcribe stored can be raised with AWS Support (E-26).
4. If it was someone else's material, tell them.

### 18.8 The test videos (O9)
**None exists yet.** Proposal: a script written by the developer, spoken by an Amazon Polly bilingual voice (Kajal or Aditi; documented for Hindi and Indian English, E-28), over self-made titles and drawings. Polly would be a one-time tool for making test data, not part of the architecture. It needs the user's approval. AWS says the output belongs to the customer, and that Polly may store text inputs (E-28). Until two videos exist, Day 1 can't be accepted.

---

## 19. Provider retention (O33)

**Two different things are kept apart here.** *Project-controlled deletion* is what we can do and check. *Provider-controlled retention* is what AWS or Google keep inside their services. We can only read their statements about it. **This project can't promise that anything was deleted inside a provider.**

### 19.1 Inventory

"Verifiable" means: can we see afterwards that it's gone?

| Service | Receives | Generates | Where | Responsible | How long | Our deletion | Verifiable? | May persist outside our control? | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| **S3** | The video | Frozen source, transcript, recipe, frames | Our bucket | Us | Until deleted; lifecycle 1 or 5 days, asynchronous | Purge | Yes, by listing | Internal copies after a delete: **UNVERIFIED** | E-06 |
| **Transcribe** | Audio of the source | Transcript, job record | Transcript in our bucket. Processing inside the service; AWS's FAQ says content may be stored in another Region | AWS | Job record: 90 days. Content "may" be stored to improve the service: **no period found** | `DeleteTranscriptionJob` for the record. Stored content: an AWS Support case, or the AI opt-out policy, which needs AWS Organizations | Record: yes. Content: **no** | **Yes** | E-25, E-26 |
| **Lambda** | Video bytes, transcript | Temporary files | `/tmp` and memory | Us, then AWS | Until the environment ends | Code deletes the files after each run | **No** | Briefly. **UNVERIFIED** | E-11 |
| **DynamoDB** | Job state, hashes | Purge ledger | Our table | Us | Until deleted | Purge, then delete the table | Yes | If point-in-time recovery were on, deleting the table would create a 35-day backup (documented). So it must be off | E-13 |
| **CloudWatch Logs** | Job IDs, codes, durations | Log events | Our log groups | Us | 3 days; AWS deletes within about 72 hours more, rarely longer | Delete the log groups | Yes, by listing | Internal copies: **UNVERIFIED** | E-15 |
| **CloudWatch metrics** | Counts only, no IDs | Metric history | CloudWatch | AWS | **Not read** | None | No | Yes: counts only | — |
| **CloudTrail** | Our API calls | Event history: job names, parameter names, caller | CloudTrail | AWS | 90 days, can't be changed | **None** | — | **Yes.** Metadata only. Whether a parameter's value shows up in a `PutParameter` event is **UNVERIFIED**: ST-16 | E-16 |
| **Parameter Store** | Switches, hashes, the key | Up to 100 earlier versions, with values | Parameter Store | Us | Until deleted | Delete the parameter: removes all versions | Yes: "not found" | Internal copies: **UNVERIFIED** | E-14 |
| **API Gateway** | Headers, including the token | Metrics. Access logs are off | — | AWS | — | — | — | Nothing read about transient handling: **UNVERIFIED** | E-17 |
| **SNS** | Alarm text, the email address | Emails | The developer's inbox | Us | Until deleted | Delete the topic and the emails | Yes | Mail provider | — |
| **Polly** (if used) | The script | Speech | Our computer | AWS | "May" store text inputs: no period found | None | No | **Yes** | E-28 |
| **Gemini API** | Sentence IDs and text; JPEG frames | Answers | Google | Google | **55 days** for prompts, context and output, for abuse monitoring. May be stored or cached in any country | **None** | **No** | **Yes** | E-31 |
| **Google AI Studio logs** | The same | Logs | Google | Us, by setting | On by default for projects created since 26 October 2026; 7 to 55 days | Turn logging off before the first call | In the console | Logs saved before it's turned off | E-32 |

### 19.2 What the unknowns mean
- **No external, family, private or personal recording may be processed**, at all, in this build.
- Synthetic content that's meant for publication does no harm if a provider keeps it. That holds only as far as the operator's inspection was right.
- Whether that's acceptable is **the user's decision (O33), not a fact**. Until it's accepted, `jobs`, `text_model` and `vision_model` stay `false`.
- On Day 1, check whether the account is in an AWS organization and can apply the AI services opt-out. If it can, apply it and record the effective policy. If it can't, note that.
- Google's paid tier isn't used to improve its products; its free tier may be (E-31). **Only the paid tier is used.** Users must be 18 or older.
- Google never gets job IDs, tokens, URLs or timestamps from this build.

### 19.3 External videos later
They need a new approved revision with at least: a written answer on Transcribe's storage and the opt-out; permission that covers AWS processing; a rehearsed purge; and a rule that their content never goes to Google.

---

## 20. Source integrity (O36)

**Goal:** the bytes that match the registry are the bytes Transcribe and the vision agent used.

### 20.1 The full sequence

| # | Moment | What's done | If it doesn't match |
|---|---|---|---|
| 1 | Registration | The operator hashes the inspected file twice (§18.5) | Not registered |
| 2 | Job creation | The browser's hash must be registered. It's stored on the job | `403` |
| 3 | Upload | S3 checks the SHA-256 that's in the signature, and that the key is new | S3 refuses. Nothing stored |
| 4 | Admission | Lambda downloads with `IfMatch` and hashes the real bytes | Refused; upload deleted |
| 5 | Freeze | Create-only write of those bytes. S3 checks the registered SHA-256 again | Write refused |
| 6 | Before Transcribe | `HeadObject`: SHA-256, ETag and `Last-Modified` as recorded | `SOURCE_MISMATCH`; nothing starts |
| 7 | Transcribe | Reads the key at a time we don't control | — |
| 8 | After Transcribe | The same three values again, before the transcript is used | `SOURCE_MISMATCH`: no recipe, no model call |
| 9 | Before each vision run | The same, and the download uses `IfMatch` | Step `unavailable` |

### 20.2 What each mechanism can and can't show

| Mechanism | Shows | Can't show |
|---|---|---|
| SHA-256 checked by S3 on a single-part upload | The stored object equals the registered file | Where the content came from |
| ETag | That a key's object is the same one as before | Content by itself. An ETag isn't always an MD5 and isn't used as a content hash here |
| `If-None-Match: *` | The write created the object and replaced nothing | That no one deleted an earlier one |
| `Last-Modified` | A rewrite, if it's at least a second later. S3 sets it, not the caller | Two writes in the same second: `HeadObject` gives whole seconds (verify) |
| Create-only bucket policy | S3 refuses every overwrite of `sources/*`, whoever asks | Delete then write, by someone with both rights; an administrator changing the policy |
| S3 versioning | Nothing here: it's off. It would keep old versions that need purging, and Transcribe's input has no version field (E-20) | — |
| Transcribe job identity (§16.3) | The job has our name, key, language and output, and isn't older than our intent | **Which bytes it read.** There's no field for a checksum, ETag or version |

### 20.3 Prevented, detected, unprovable

| | Case |
|---|---|
| **Prevented** | Other bytes uploaded through our link (verify). An upload replaced between hash and freeze: the frozen bytes are the ones hashed. Two runs freezing at once: one write wins. Any of our roles overwriting a frozen source. A second Transcribe job under the same name |
| **Detected** | A source changed before step 6: nothing starts. A source changed and still different at step 8: no recipe. An unknown job under our name: `TRANSCRIBE_MISMATCH` |
| **Can't be proven** | **Exactly which bytes Transcribe consumed.** Hashes before and after are strong evidence, not proof. Someone with both delete and write rights could swap the object and put it back, and would show up only through `Last-Modified`. Someone who can also change our records would not show up at all |

**What may be claimed:** "The frozen object matched the registered file before Transcribe started and after it finished, and no change was visible in between."

**Is the rest acceptable?** Proposed as yes, for this event (O36): one operator, synthetic content, and the only people who could exploit it already control the AWS account. It wouldn't be acceptable for other people's recordings.

### 20.4 Crash points
A crash after the upload, the freeze or the start is covered in §16.4. In each case the next run checks what exists and doesn't trust that it's right because it's there.

---

## 21. The seven-day purge (O35)

### 21.1 The clock

| Time | Definition |
|---|---|
| **T0** | When the content was **recorded or obtained**. For a synthetic file: when its **earliest non-public input** was made, usually the voice track. Not the export, the registration or the upload |
| `purge_by` | T0 + 7 days, **or the date the permission or a licence ends, if that's earlier** |
| `purge_due_at` | `purge_by` − 24 hours. Deletion starts here, so there's a day for retries |
| `work_until` | `purge_due_at` − 2 hours. After this: no admission, no retry, no model call. Two hours covers the 60-minute deadline plus the longest lease |

`deadlines.py` computes these from the registry entry. They're copied to the job when it's created, so every job has a deletion time from its first second, and deleting the entry can't lose it.

**Two consequences**
- A file registered with more than about 5 days 22 hours already gone is refused.
- **Make the videos on or after 15 December.** With T0 = 17 December 09:00, work stops on 23 December 07:00, deletion starts at 09:00, and everything must be gone by 24 December 09:00. A video made on 13 December would stop working on the 19th, during the event.

A refused job is purged one hour after the refusal.

### 21.2 What has to go

| Data | Deleted by | Checked by |
|---|---|---|
| Upload | `start_transcription`; `purge` | Listing is empty |
| Frozen source | `purge` | Listing is empty |
| Transcript | `purge` | Listing is empty |
| Recipe, step results, extracted frames | `purge` | Listing is empty |
| Transcribe job record, `n` = 1 and 2 | `purge` | "Not found" |
| Unfinished multipart uploads | `purge` | Multipart listing is empty. Our link can't create them; the console can |
| Job item | `purge` reduces it to a ledger line | Read back |
| Registry entry and its history | `purge`, once every job of that entry is done | Deleting again says "not found" |
| Temporary files in Lambda | Each run, in a `finally` block; then AWS | **Can't be checked** |
| S3 object versions | Must not exist | Environment purge: versioning was never on |
| DynamoDB backups | Must not exist | Environment purge |
| Logs | Environment purge | Log group listing |
| Table, counters, ledger | Environment purge | Table is gone |
| Switches, key and their history | Environment purge | "Not found" |
| Local files: masters, exports, downloads, saved transcripts, `samples/`, test output, browser data | The operator | Looked in each place; listed in the record |
| Copies in GitHub, YouTube, Amplify | **Published on purpose.** See O49 | — |

### 21.3 Level A: one job, automatic

`recover_jobs` invokes `purge` when `purge_due_at` passes. The operator can also ask for it from 30 minutes after the job was created. By then the upload link has expired. An upload that started just before can still finish late; its event then deletes the stray object, with the 1-day rule behind it.

| Step | Action | If it fails |
|---|---|---|
| 1. Fence | Conditional write: `purge_state = PURGING`, our purge lease, `token_hash` removed. Requires no live job lease | A worker is running: try again next minute (11 minutes at most) |
| 2. Transcribe | For `n` = 1 and 2, whatever the record says: ask, then delete, then ask again. Transcribe refuses to delete a job in progress (E-25) | In progress: try again later. A late transcript can't slip through, because step 3 comes after |
| 3. S3 | List and delete `uploads/{job}`, `sources/{job}/`, `transcripts/{job}-`, `work/{job}/`. Abort their multipart uploads | Try again |
| 4. Confirm | List all four again, and multipart uploads. S3 listings are consistent after a delete (E-06) | Anything left: not done |
| 5. Record | `DATA_DELETED`, the time, counts per store. Every other attribute is removed except the entry ID | Re-run; everything is already gone |

After the fence, no worker can change the job and `api` answers `404`.

**Retries:** wait 1 minute × attempts, up to an hour. After 10 failures the state is `BLOCKED`: the alarm fires, and it's still tried every hour. If `purge_by` passes without `DATA_DELETED`, that's a **missed deadline**. It's counted, alarmed and written in the record. It's never hidden by a later success.

**Partial failure:** `purge_report` holds one result per store: `deleted` with a count, `nothing_found`, or `failed` with a code. `DATA_DELETED` needs every store to be `deleted` or `nothing_found` in the same run.

### 21.4 What `DATA_DELETED` means
"The objects, Transcribe records and job data that this app controls for this job were deleted, and a check found nothing left." **It doesn't mean fully purged.** Log lines with the job ID, the ledger, CloudTrail events and provider copies remain. The app and its documents must not use "fully deleted" for it.

### 21.5 Level B: the whole environment, by hand

Due by the **earliest** `purge_by` of any file, because logs and tables are shared. `recover_jobs` raises `env_purge_due` 24 hours before. Each row is checked before the next.

| # | Do | Passes when |
|---|---|---|
| 1 | Switches to `false`; delete the API's stage or disable its endpoint | A test call fails |
| 2 | Run `purge` for every remaining job and entry | No job without `DATA_DELETED`; the registry path is empty |
| 3 | Copy the ledger to the private record | Saved |
| 4 | Disable the schedule. List the whole bucket, with versions and multipart uploads | Empty; versioning "never enabled". Delete anything found and note it |
| 5 | List Transcribe jobs and vocabularies starting with `andaaz` | Empty |
| 6 | Check that the table has **no backups and point-in-time recovery is off** | Recorded. If recovery is on, stop: deleting the table would create a 35-day backup |
| 7 | Delete the stack | Stack, table, bucket, API and functions are gone |
| 8 | Delete the log groups of all five functions, and any others made by the project | Listing is empty |
| 9 | Delete the switches and key parameters. Delete the Gemini key, and the project if it's only for this | "Not found"; key gone |
| 10 | Delete local copies, downloads, saved transcripts and browser site data. Empty the recycle bin | Looked in each place |
| 11 | List what providers may still hold: Transcribe content, Google's 55 days, CloudTrail's 90 days | Written with end dates where known |
| 12 | Write the record: date, time, result and count per row | Complete |

**`FULLY_PURGED` is written only in that record, only by the operator, and only if rows 1–10 all passed.** It means every project-controlled deletion was confirmed. Row 11 stands next to it, always. If a row fails, the status is `INCOMPLETE`, with the reason.

**Published material (O49).** The submission video, the static sample recipe, and a synthetic clip in the repository would outlive seven days. `CLAUDE.md` says to delete test videos **and associated data** after seven days, with no exception. **The user has to decide.** Recommendation: allow a short written list of published synthetic items, and delete everything else. Without that decision, nothing derived from the test videos should be published.

**After the purge** the live app no longer works. The event's rules say there's no live demo in judging (E-50).

---

## 22. Monitoring (O40)

No dashboard and no extra service. Three sources: metrics that AWS already makes, one health line a minute, and one outcome line per piece of work.

### 22.1 What's measured, and where

| Asked for | Source |
|---|---|
| Job success and failure | Outcome line `job_end` (`status`, `error_code`) |
| Job duration | The same line (`total_s`) |
| Transcribe duration and failure | `transcribe_end`: start and completion times from `GetTranscriptionJob`, result |
| Gemini requests, failures | `agent_run`: `requests`, `outcome`, `http_status`, tokens |
| Gemini retries | `requests` − 1 on the same line. Our own retries don't exist |
| Lambda duration and timeouts | Built-in metrics `Duration` and `Errors`. A timeout counts as an error |
| DynamoDB conditional conflicts | `lease_conflict` lines. They're normal in small numbers |
| Recovery attempts | `recovered` lines (`stage`, `attempt`) |
| Vision budget | `vision_end`: steps done, steps skipped, seconds left |
| Purge success and failure | `purge_end` (`result`, per-store codes); the health line |
| Unexpected invocation volume | API Gateway `Count` and `4xx`; Lambda `Invocations` |

**Health line.** `recover_jobs` writes one log line a minute in CloudWatch's embedded metric format, which needs only log permissions (E-15). One metric, `NeedsAttention`, is the sum of: jobs past their deadline, purges overdue, purges `BLOCKED`, environment purge due, and items skipped. The parts are fields in the same line. No job ID is ever a metric dimension.

**Correlation:** every line has `job_id`. Four saved queries are written down in the repository: one job's story; failures by code; Gemini requests by job; purge results.

### 22.2 Alarms

| ID | Fires when | Means | What to do |
|---|---|---|---|
| **A1** `RecoveryNotRunning` | `recover_jobs` has under 1 invocation in 5 minutes, twice in a row. **Missing data counts as breaching** | Nothing is recovering or purging | Check the schedule |
| **A2** `WorkerErrors` | 1 or more `Errors` in 5 minutes over the four background functions | A crash or timeout | Read that function's log |
| **A3** `NeedsAttention` | `NeedsAttention` ≥ 1 for 3 minutes | A stuck job, a late or blocked purge, or an unreadable item | Read the health line |
| **A4** `RequestSurge` | API Gateway `Count` over 500 in 5 minutes | Abuse, or a looping client | §25.5 |

All go to one SNS topic with one email subscription, which must be confirmed by hand.

**What isn't alarmed:** refused files, handled errors, degraded AI, cost. An AWS Budget alert is a late backstop, not a guard. **Nobody watches at night.** If A1 fires at 2 AM, jobs and purges wait until morning. That's why deletion starts 24 hours early.

---

## 23. API and data schemas

All responses are JSON with `Cache-Control: no-store`. Errors: `{"error": {"code": "…", "message": "…"}}`.

### 23.1 `POST /jobs`
- Headers: `Content-Type: application/json`, `X-Demo-Code`.
- Body: `{"sha256": "<64 lowercase hex>", "file_size": 41233715, "content_type": "video/mp4", "language_mode": "hi_mixed"}`. `file_size` is an integer 1–209,715,200; `content_type` only `video/mp4`; `language_mode` `hi_mixed` or `en`.
- `201`: `{"job_id": "<uuid>", "job_token": "<43 characters>", "upload": {"method": "PUT", "url": "…", "headers": {…}, "expires_in": 600}}`
- Errors: `400 INVALID_REQUEST`, `401 BAD_DEMO_CODE`, `403 SOURCE_NOT_REGISTERED`, `409 ENTRY_LIMIT_REACHED`, `413 FILE_TOO_LARGE`, `415 UNSUPPORTED_TYPE`, `429 DAILY_LIMIT_REACHED`, `503 JOBS_DISABLED`. API Gateway sends its own `429` when it throttles.

### 23.2 `GET /jobs/{id}`
- Header: `Authorization: Bearer <job_token>`.
- `200`:

```json
{"job_id": "…", "status": "ANALYZING_VISUALS", "stage_label": "Looking at the frames",
 "recipe_ready": true, "organized_by": "model", "visuals_status": null,
 "slow": false, "updated_at": 1797555000,
 "error": null,
 "recipe": { "schema_version": 5 },
 "visuals": [],
 "media": {"video_url": "…", "frame_urls": {}, "expires_in": 900}}
```

- `recipe` and `media` appear once `recipe_ready` is true. `visuals` holds the step files saved so far. `slow` is true when a job that isn't finished hasn't changed for 12 minutes (estimate).
- On failure: `"error": {"code": "…", "message": "…", "retryable": true}`.
- Errors: `404 NOT_FOUND` for every bad ID, bad or expired token, missing, hidden or purged job.

### 23.3 `POST /jobs/{id}/retry`
- `202` when scheduled. `409 NOT_RETRYABLE`, `409 RETRY_LIMIT_REACHED`, `404 NOT_FOUND`.

**Job error codes**

| Code | Retryable | Message |
|---|---|---|
| `SOURCE_NOT_ALLOWED` | No | This demo only processes registered test videos. This file can't be processed. |
| `UPLOAD_CHANGED` | No | The file changed during upload. Please start again. |
| `SOURCE_MISMATCH`, `TRANSCRIBE_MISMATCH` | No | Something went wrong preparing the video. Please start again. |
| `NO_SPEECH` | No | No speech was found in this video. |
| `TRANSCRIBE_FAILED`, `TIMED_OUT`, `INTERNAL` | Once | Something went wrong. You can try again once. |

### 23.4 `recipe.json`, schema version 5

```json
{
  "schema_version": 5,
  "title": "Recipe from this video",
  "language_mode": "hi_mixed", "transcribe_setting": "hi-IN",
  "organized_by": "code",
  "utterances": [
    {"id": "u14", "start": 83.42, "end": 86.91, "text": "अब इसमें थोड़ा सा घी डालिए",
     "asr_confidence": 0.91, "flags": []}
  ],
  "steps": [
    {"n": 3, "utterances": ["u14", "u15"], "start": 83.42, "end": 93.85,
     "actions": [
       {"id": "add", "heard": "डालिए", "gloss": "add", "utterance": "u14"},
       {"id": "bhun", "heard": "भूनते रहिए", "gloss": null, "utterance": "u15"}],
     "details": {
       "time": {"status": "not_stated"},
       "heat": {"status": "stated", "heard": "धीमी आंच पर", "utterance": "u15"},
       "done_when": {"status": "not_stated"}}}
  ],
  "ingredients": [
    {"name": "ghee", "heard": "घी", "step": 3, "utterance": "u14",
     "quantity": {"status": "vague", "heard": "थोड़ा सा", "parse": {"type": "vague"}}},
    {"name": "milk", "heard": "दूध", "step": 4, "utterance": "u16",
     "quantity": {"status": "stated", "heard": "दो कप",
                  "parse": {"type": "exact", "value": 2, "unit": "cup", "unit_kind": "measure"}}}
  ],
  "tips": [], "context": [], "chatter": [], "unresolved": ["u1", "u2"],
  "needs_checking": [{"utterance": "u18", "reason": "negation"}],
  "gaps": ["No cooking time stated in step 3"],
  "warnings": []
}
```

- `quantity.status`: `stated` (parser: exact, approximate or range), `vague`, `ambiguous` or `not_stated`.
- `flags`: `maybe_misheard`, `negation`, `condition`, `option`.
- `gaps` lists only things code looked for.

### 23.5 `visuals/s{n}.json`, one per vision step

```json
{"n": 3, "status": "analyzed", "frames": [
  {"id": "s3-f1", "t": 88.6, "file": "ok", "confidence": "medium",
   "checks": [{"item": "ghee", "seen": "seen"}],
   "appearance": ["melted"], "unnamed_item": false}]}
```

A step is `analyzed`, `unavailable` (with a `reason`) or `not_analyzed`. `api` works out `visuals_status` from the job item: `ok` if every chosen step is `analyzed`, `unavailable` if none is, otherwise `partial`.

### 23.6 Background events
`start_transcription` and `build_recipe` accept an S3 event or `{"job_id"}`. `purge` accepts `{"job_id"}` or `{"entry_id"}`, and `"operator": true` to start before the due time. Anything else is ignored. The stored item, not the event, decides what happens.

---

## 24. Testing

**No test has been written or run.** The full procedures, with preconditions, steps, expected results, failure conditions, evidence, environment, priority and status, are in `DESIGN_3.2.15_VERIFICATION_CHECKLIST.md`. A written test isn't a passed test.

| Group | Covers | IDs |
|---|---|---|
| Unit (offline, free) | Parser, utterances, lexicon, recipe rules, parameters, answers, state machine, deadlines, time budget, job identity | UT-01 to UT-18 |
| Integration | Upload, Transcribe access, languages, API, agents, packages | IT-01 to IT-13 |
| Security | Admission, tampering, roles, tokens, quota, floods, secrets, logs, shutdown | ST-01 to ST-17 |
| Failure, recovery, purge | Duplicates, crashes, Transcribe adoption, timeouts, purge and its failures | FR-01 to FR-20 |
| End to end | The demo path | E2E-01 to E2E-07 |

IDs that existed in 3.2.14 keep their meaning. Where 3.2.15 changed the behavior, the checklist has the new procedure.

**Crash tests** use a switch, `TEST_CRASH_POINT`, read from the function's configuration. It's empty by default, and §25.4 blocks the demo until it's confirmed empty.

**Priority:** P0 must pass before the demo. P1 should pass. P2 applies only if that optional feature ships, or if time is left. If a P0 test can't be run, the submission says so.

---

## 25. Deployment and shutdown

**Nothing is deployed before 17 December, 8 AM IST, and not before the user says to start.**

### 25.1 The SAM template
One stack: the bucket with policy, lifecycle, CORS and notifications; the table; five functions with roles and log groups (3-day retention); the HTTP API with throttling and CORS; the schedule, its group and role; four alarms; the SNS topic and subscription.

Parameters: `DemoCodeSha256`, `AlarmEmail` (both NoEcho), `AllowedOrigins`, `TranscribeHiMixedSetting`, `TextModelId`, `VisionModelId`, and the parameter names. The SSM parameters are created by hand, and the template never holds their values.

Known trap: the bucket, its notifications and the function permissions can form a circular reference, so names are built from a fixed prefix **(verify while building)**.

### 25.2 Order
1. Account checks (§26.2).
2. Create the switches, all `false`.
3. `sam build`, then `sam deploy --guided`.
4. Record from the live account: versioning off, replication off, point-in-time recovery off, no backups, 3-day log retention on every group, the concurrency quota, and whether the AI opt-out can be set.
5. Confirm the SNS email. Check that the schedule is enabled.
6. Run ST-01 with an unregistered stand-in.
7. Register the first synthetic file. Run IT-01 and IT-03.
8. Deploy the frontend; put its domain in `AllowedOrigins`; redeploy.
9. Gemini, only after the core works: project, paid tier, small balance, logging off, restricted key, key parameter, model IDs, stub tests, then `text_model: true`.

### 25.3 Rollback
Switches off first, then redeploy the last good commit. Job data stays readable, because the schema doesn't change during the event.

### 25.4 What blocks turning things on

| Switch | Blocked until |
|---|---|
| `jobs` for a registered file | O32, O33 and O35 accepted; step 4 above recorded; ST-01 and ST-04 pass |
| The recorded demo | Every P0 test has a result; `TEST_CRASH_POINT` is empty |
| `text_model` | O17 and O19 decided; Google logging off; UT-12, IT-08, IT-09, IT-10, ST-07, ST-08, ST-16, FR-09, FR-16 pass |
| `vision_model` | All of the above, plus UT-13, UT-17 and FR-17, and everything mandatory finished |

### 25.5 Emergency shutdown
In this order. Each step stands alone.

| # | Do | Effect |
|---|---|---|
| 1 | `jobs`, `text_model`, `vision_model` → `false` | No new jobs (within 30 s), Transcribe starts or model runs |
| 2 | Disable the API's default endpoint, or set `api`'s reserved concurrency to 0 | The public API stops. API Gateway needs automatic deployment on, or a redeploy (documented, E-17) |
| 3 | Set `build_recipe`'s and `start_transcription`'s reserved concurrency to 0 | No worker starts. Running ones finish |
| 4 | Disable the Gemini key | Google refuses new requests, after an unknown delay |

It can't recall a request that was already sent, or stop a Transcribe job in progress. Setting reserved concurrency to 0 should work even on a small account, because it reserves nothing **(verify: ST-17)**.

**The purge must keep running** after an emergency stop, so `recover_jobs` and `purge` stay on.

### 25.6 After the demo
On submission day, once the video is recorded: switches to `false` and the API's endpoint disabled. The per-job purge continues by itself. The environment purge (§21.5) follows by the earliest `purge_by`. The static sample stays only if O49 allows it.

---

## 26. Four-day plan

**Basis:** one person, about 10 working hours a day, 17 December 8 AM to 20 December midnight IST. Times are estimates of that person's hours; no task has been timed. Each day ends with a gate. **If a gate isn't met, the next day finishes it and something later is cut. Hours aren't added.** Some integrations will fail on the first try. The buffers and timeboxes are for that.

Kinds of work: **M** mandatory implementation · **V** mandatory AWS verification · **T** testing and debugging · **D** demo preparation · **O** optional.

### 26.1 Before the event (no project code)
- Decide §31, at least the rows marked *Day 1*.
- **Make two synthetic videos** of 2–5 minutes, one English and one Hinglish, with their scripts (§18.8), no earlier than 15 December (§21.1). Use winter dishes (O44).
- Ask the organizers about pre-event design documents (O7).
- Check that the AWS account works in the chosen Region.

### 26.2 Day 1 · Thursday 17: a registered video becomes a transcript

| Task | Kind | Hours |
|---|---|---|
| Account checks: API Gateway, role creation, Parameter Store, Transcribe, concurrency quota | V | 0.75 |
| SAM base: bucket and policy, table, HTTP API, roles, log groups | M | 2.25 |
| **Transcribe access test (§17.3), before the admission code.** The synthetic clip is put in `sources/` by hand **before** the bucket-policy denials are added; a bare test function with `start_transcription`'s role starts the job | V | 1.0 |
| `api`: create, read, token, quota, registry lookup | M | 1.5 |
| Presigned PUT with a signed hash; 45-minute limit, then the fallback | V | 0.5 |
| `start_transcription`: admission, freeze, intent, start, identity check | M | 2.5 |
| Language trial | T | 0.5 |
| Deployed checks: refusal, duplicates, roles | T | 0.5 |
| **Total / buffer** | | **9.5 / 0.5** |

**Gate:** the registered clip gives exactly one transcript; an unregistered file is refused by `api` and by admission. **Tests:** UT-11, UT-14, UT-16, UT-18, ST-01, ST-04, ST-15, IT-01 to IT-05, IT-13, FR-01.
**Stop rule:** if no level of §17.3 works by 13:00, do nothing else until it does.
**Cut first:** language setting C; a bucket-policy statement that won't work after 30 minutes.

### 26.3 Day 2 · Friday 18: the transcript becomes a recipe, and nothing gets stuck

| Task | Kind | Hours |
|---|---|---|
| Utterances | M | 1.0 |
| Quantity parser with Appendix A | M | 2.5 |
| Lexicon and organizer | M | 2.0 |
| `build_recipe`, save-time checks, leases | M | 1.5 |
| `recover_jobs`, schedule, health line, alarms A1 and A2 | M | 1.5 |
| Crash tests, including the crash after the Transcribe start | T | 0.5 |
| **Total / buffer** | | **9.0 / 1.0** |

**Gate:** upload to `DONE` works from the command line for both clips; a job crashed at each point of FR-04, FR-05, FR-12 finishes with nobody watching. **Tests:** UT-01 to UT-10, UT-15, FR-02, FR-04, FR-05, FR-07, FR-08, FR-12, FR-13, ST-09.
**Cut first:** rare parser forms (they become `ambiguous`); the SNS email.

### 26.4 Day 3 · Saturday 19: purge, then the browser

| Task | Kind | Hours |
|---|---|---|
| `purge`, its ledger and retries; FR-11 and FR-14 | M | 2.0 |
| Upload, progress and recipe screens | M | 4.5 |
| Amplify, headers, CORS | M | 0.75 |
| Static sample recipe | D | 0.5 |
| Deployed security, purge and upload tests | T | 1.25 |
| **Total / buffer** | | **9.0 / 1.0** |

**MVP gate, 18:00:** both clips give a correct recipe in the browser, with evidence, AI off, and one finished job has been purged and confirmed. **Tests:** E2E-01, E2E-02, E2E-07, IT-06, IT-07, ST-02, ST-03, ST-05, ST-07, ST-11, ST-13, ST-14, FR-11, FR-14, FR-18, FR-19.
**If `purge` isn't working by 11:00:** stop, and do the same steps by hand with the runbook in §21.5. The duty to delete can't be cut; the automation can. That change is recorded as a risk.
**Cut first:** separate panels (one list instead).

### 26.5 Day 4 · Sunday 20: prove it, record it, submit it

| Task | Kind | Hours |
|---|---|---|
| Alarms A3 and A4, saved queries, alarm drill | M | 0.5 |
| Final deployed tests: quota, flood, repository check, shutdown drill, three runs of the demo path | T | 1.5 |
| Purge and parameter-history rehearsal (FR-15) | T | 0.5 |
| **Text agent, 08:00–11:00, only if the MVP gate was met on Saturday** | O | 3.0 |
| **Freeze at 13:00** | | |
| Video under three minutes | D | 2.0 |
| README and writeup | D | 1.5 |
| Submit by 20:00; switch off (§25.6) | D | 0.25 |
| **Total / buffer** | | **9.25 / 0.75** |

**Gate:** the demo path works three times in a row, and the form is submitted. **Tests:** ST-06, ST-10, ST-12, ST-16, ST-17, FR-10, FR-15, E2E-06; with the text agent also UT-12, IT-08 to IT-11, ST-07 again, ST-08, FR-09, FR-16, E2E-03, E2E-05.
**Cut first:** the text agent, at any sign of trouble. Nothing new after 13:00.

### 26.6 Does it fit?

| | Hours (estimate) |
|---|---|
| Mandatory: 9.5 + 9.0 + 9.0 + 6.25 | 33.75 |
| Text agent (optional) | 3.0 |
| Buffers: 0.5 + 1.0 + 1.0 + 0.75 | 3.25 |
| **Total** | **40.0** |
| Vision (optional, about 3.5 hours) | **Not in the plan** |

**The mandatory work fits only if most things go as estimated.** The buffer is about 10% of it, which is thin. One lost half-day uses up the buffer and the text agent. **Vision doesn't fit.** It ships only if the MVP gate is met several hours early, and then in place of the text agent, not as well. Compared with 3.2.14, mandatory work grew from 29.5 to 33.75 hours: the purge function, API Gateway, the identity check and their tests. That's the price of fixing the defects.

### 26.7 The cut order
1. Vision (already out). 2. The text agent. 3. The SNS email. 4. Alarm A4, then A3. 5. Separate panels. 6. Rare parser forms. 7. The purge *function*, replaced by the manual runbook.

**Never cut:** exact quotes and times; *not stated*; caution cues; the parser's vague and ambiguous rules; kept techniques; admission; the frozen source; the Transcribe identity check; leases and recovery; the demo code, token and quota; safe logging; **deleting the data by the deadline**.

### 26.8 The minimum demo

| Level | Works when | Shows |
|---|---|---|
| 1 | The text agent works | Live upload, recipe, AI grouping |
| 2 | Gemini is off or fails | Live upload and the code-built recipe. **This is the MVP** |
| 3 | Transcribe or the upload fails | A recipe already processed on the stack |
| 4 | AWS is unreachable | The static sample, built from a real run on synthetic video and labelled so (needs O49) |

The submission is a recorded video. It says which parts are AWS, that the model is Google's if it's used, that the footage is synthetic, and that real home cooking wasn't tested.

---

## 27. Cost and quota assumptions

All estimates. Recheck prices on Day 1 in the chosen Region.

| Item | Basis | Intended per 10-minute job | Ceiling per job |
|---|---|---|---|
| Transcribe | $0.006 per minute in AWS's US East example; the price in the chosen Region wasn't read | $0.06 | $0.12 (two jobs, after a retry) |
| Text agent | 11,000 input and 4,096 output tokens a request, at $0.30 and $2.50 per million | $0.014 | $0.027 (2 requests) |
| Vision agent | About 4,000 input and 1,024 output tokens a request | $0.015 (4 requests) | $0.030 (8 requests) |
| S3, Lambda, DynamoDB, other | Small at this scale; not calculated | under $0.01 | under $0.01 |
| **Total** | | **about $0.10** | **about $0.19** |

- **Processing ceiling:** the smaller of 30 jobs a day and the sum of `max_jobs` over all registered files, times $0.19. At 30 jobs that's about $6 a day.
- **That isn't a ceiling on the bill.** Requests that never become jobs cost money too (§17.5), and so do logs, alarms and storage.
- Google's prepaid balance is a hard limit on that side. Google's documentation says 4xx and 5xx responses aren't billed; it doesn't say how a client timeout is billed.

| Quota | Known | Unknown |
|---|---|---|
| Transcribe | 250 jobs at once, 2 GB, 8 hours | Whether this account has the default |
| Lambda concurrency | 1,000 by default; "New AWS accounts have reduced concurrency and memory quotas" (E-11) | **This account's number.** If it's about 10, `api` and the workers compete, and the Day-1 check must record it |
| Gemini requests and tokens | Shown only in AI Studio for this model | This project's numbers. At most 10 requests a job |
| Event credits | — | Whether they cover these services |

---

## 28. Threat model

**In scope:** strangers on the internet; someone with the demo code; mistakes by the operator; hostile content in a video; failures of outside services. **Out of scope:** someone who controls the AWS account, the developer's computer, or AWS or Google themselves.

| # | Threat | What limits it | What remains |
|---|---|---|---|
| T1 | A stranger creates jobs | Random demo code; `jobs` off when not in use; quota | — |
| T2 | A stranger floods the API | Shared throttle; alarm A4; shutdown | **Real users can be locked out.** A small cost |
| T3 | Someone with the code uploads a private or external file | The browser's hash isn't registered: nothing is uploaded. A false hash: S3 refuses the bytes | The hash of their file reaches our API. With the fallback of §9.2, S3 would store the file first |
| T4 | Someone with the code uploads a registered file | `max_jobs`, quota | Uses up jobs. Nothing new is exposed |
| T5 | Reading another person's job | 256-bit token; identical `404`s; 24 hours | A leaked token works until it expires |
| T6 | Swapping the source | Hash checked by S3 and code; create-only policy; separate write and delete roles; checks before and after | §20.3 |
| T7 | Operator registers a wrong file | The procedure in §18.5 | **Undetectable by the system** |
| T8 | Speech or text on screen tries to instruct the model | No tools; IDs and closed lists only; strict checks | Bad grouping or a wrong reading |
| T9 | The model invents content | There's no field for it | A wrong choice from a closed list |
| T10 | The Gemini key leaks | One reader; never logged; restricted; small balance | Misuse up to the balance |
| T11 | Content in logs | Allowed fields only; ST-09 | Library or runtime output not yet tested |
| T12 | A worker is compromised through a dependency or a malformed video | Pinned versions; FFmpeg runs only for vision, on registered files | That role's permissions, and internet access |
| T13 | Script injection in the page | Content Security Policy; text rendered as text; few dependencies | The token in `sessionStorage` could be read |
| T14 | Data kept too long | Automatic purge with a ledger, alarm and a spare day; environment purge | AWS and Google copies outside our control; a missed manual step |
| T15 | The purge deletes too much | It deletes only keys built from one job ID; it can't touch other prefixes | A compromised `purge` role could delete every job |

---

## 29. Known limitations

1. Only registered synthetic videos work. **There's no evidence about real home cooking.**
2. The recipe is in the cook's words. Someone who can't read them gets only glosses.
3. Ingredients and actions outside the word lists aren't picked out.
4. Transcribe's Hinglish quality is unknown, and its errors pass into the recipe.
5. The code can't check Transcribe's timestamps, only copy them.
6. A frame reading can be wrong, and silent actions are mostly missed. Vision probably won't ship.
7. The system can't tell whether a registered file is synthetic. One person registers and approves.
8. What Transcribe read is inferred, not proven.
9. AWS and Google may keep copies we can't see or delete.
10. Recovery after a hard crash can take about 12 minutes.
11. The demo code and job token aren't user accounts.
12. A flood can make the app unavailable to everyone.
13. Recovery, the purge and the health line all depend on one schedule. If it stops, only alarm A1 and a person notice.
14. The environment purge is manual. Deletion inside AWS can't be observed.
15. A recipe can be opened for 24 hours only.

---

## 30. Evidence register

Four kinds, kept apart. "Read" means the page itself was downloaded and read on that date. Reading is all that happened.

### 30.1 Category 1: verified from authoritative documentation

**It shows what AWS, Google or a library says. It doesn't show that this design works.** Date checked: 2026-12-16, unless noted.

**AWS**

| # | Claim | Source | What it establishes | What's still uncertain |
|---|---|---|---|---|
| E-01 | A presigned URL can carry a SHA-256 checksum header. S3 rejects an upload whose supplied checksum doesn't match. Checksums of single-part uploads cover the full object | [Presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html), [Upload integrity](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html) | The mechanism exists | That boto3 and a browser produce exactly this: IT-13 |
| E-02 | `PutObject` with `If-None-Match: *` fails with `412` if the key exists (`409` on a conflict). It needs only `s3:PutObject` | [PutObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html), [Conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) | Create-only writes | The header on a presigned PUT: IT-13 |
| E-03 | A bucket policy can require `If-None-Match`. Under it, `CopyObject` fails with `403` or `501` | [Enforcing conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html) | Why the freeze isn't a copy | Our exact policy: ST-11 |
| E-04 | `CopyObject` copies annotations by default, which needs two extra permissions | [CopyObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CopyObject.html), as read for `A13-S3-CHECKSUM-VERIFICATION.md` | A second reason not to copy | Whether it applies without annotations. No longer matters |
| E-05 | A presigned URL works repeatedly until it expires, and ends with the credentials that signed it | [Presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html) | Replay is possible; §9.2 limits it | — |
| E-06 | S3 reads and lists are strongly consistent after writes and deletes. Lifecycle removal is asynchronous | [S3 overview](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html), [Expiration](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html) | A listing after a delete is meaningful | What S3 keeps internally |
| E-07 | S3 events arrive at least once, usually in seconds, sometimes a minute or longer | [Event notifications](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html) | Duplicates must be handled | FR-01, FR-06 |
| E-08 | A missing object gives `404` with `s3:ListBucket`, `403` without | [HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html) | — | With the deployed roles: ST-04 |
| E-09 | Reserved concurrency can be set only while 100 stays unreserved. 0 stops a function. A Function URL accepts up to 10 × the reserved concurrency a second | [Concurrency](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html), [URL configuration](https://docs.aws.amazon.com/lambda/latest/dg/urls-configuration.html) | Why a Function URL alone isn't enough | This account's quota |
| E-10 | Lambda retries a failed async event twice, after one and two minutes, unless set to 0–2. Throttled events are retried for up to 6 hours. Duplicates and drops are possible | [Async errors](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html), [Async settings](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-configuring.html) | Why recovery doesn't rely on Lambda's retries | FR-01, FR-05 |
| E-11 | 250 MB unzipped with layers; 10 GB images; `/tmp` 512 MB to 10,240 MB; new accounts have lower quotas | [Quotas](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html), [Environment](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtime-environment.html) | — | Our package size: IT-09 |
| E-12 | Scheduler delivers at least once. Its role should be limited by account and by the schedule **group's** ARN | [What is Scheduler](https://docs.aws.amazon.com/scheduler/latest/UserGuide/what-is-scheduler.html), [Confused deputy](https://docs.aws.amazon.com/scheduler/latest/UserGuide/cross-service-confused-deputy-prevention.html) | — | FR-10 |
| E-13 | A failed conditional update can return the old item. TTL deletes within a few days. Deleting a table with point-in-time recovery on creates a 35-day backup | [UpdateItem](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_UpdateItem.html), [TTL](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html), [PITR](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/PointInTimeRecovery_Howitworks.html) | §15.3, §21.5 row 6 | UT-15, FR-20 |
| E-14 | Parameter Store keeps up to 100 versions with their values. Deleting a parameter removes all versions. Reading a SecureString needs `kms:Decrypt` | [SecureString](https://docs.aws.amazon.com/systems-manager/latest/userguide/secure-string-parameter-kms-encryption.html), [Versions](https://docs.aws.amazon.com/systems-manager/latest/userguide/sysman-paramstore-versions.html), [Deleting](https://docs.aws.amazon.com/systems-manager/latest/userguide/deleting-parameters.html) | One entry's history can be purged | FR-15; whether a read straight after an edit is current |
| E-15 | Expired log events are usually deleted within 72 hours, rarely later. Embedded metrics need only log permissions | [Retention](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_PutRetentionPolicy.html), [Embedded metrics](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Embedded_Metric_Format.html) | Why log groups are deleted explicitly | FR-20 |
| E-16 | CloudTrail event history: 90 days, can't be changed, management events only | [Event history](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/view-cloudtrail-events.html) | It can't be purged | Parameter values in events: ST-16 |
| E-17 | HTTP API throttling is best effort: "targets rather than guaranteed request ceilings". No WAF, no per-client limits. The default endpoint can be disabled | [Throttling](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-throttling.html), [HTTP or REST](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-vs-rest.html), [WAF resources](https://docs.aws.amazon.com/waf/latest/developerguide/how-aws-waf-works-resources.html), [Default endpoint](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-disable-default-endpoint.html) | What the throttle is and isn't | ST-12 |
| E-18 | HTTP API: $1.00 per million requests in AWS's example. Lambda: $0.20 per million requests | [API Gateway pricing](https://aws.amazon.com/api-gateway/pricing/), [Lambda pricing](https://aws.amazon.com/lambda/pricing/) | Order of magnitude | The Region's prices; billing of throttled requests |
| E-19 | A data access role is given only in the job-queueing settings | [JobExecutionSettings](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_JobExecutionSettings.html) | §17.3 L3 | IT-03 |
| E-20 | Transcribe's input is an S3 URI in the same Region, with no version or checksum field | [Media](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_Media.html) | Why exact input bytes can't be proven | **When** it reads the object |
| E-21 | Batch input formats include MP4. MOV isn't in the list | [How it works](https://docs.aws.amazon.com/transcribe/latest/dg/how-input.html) | MP4 only | — |
| E-22 | Transcribe and Amplify have endpoints in `ap-south-1` | [Transcribe endpoints](https://docs.aws.amazon.com/general/latest/gr/transcribe.html), [Amplify endpoints](https://docs.aws.amazon.com/general/latest/gr/amplify.html) | They exist | Every feature we use, there |
| E-23 | 2 GB, 8 hours, 250 jobs at once, records kept 90 days. `hi-IN` and `en-IN` supported in batch | [Quotas](https://docs.aws.amazon.com/general/latest/gr/transcribe.html), [Languages](https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html) | — | Hinglish quality: IT-05 |
| E-24 | Transcribe supports forward access sessions, and not resource policies. **Another page says the calling entity needs a trust policy for Transcribe, and its example includes `s3:ListBucket`.** `StartTranscriptionJob` has condition keys for the output bucket and key | [How Transcribe works with IAM](https://docs.aws.amazon.com/transcribe/latest/dg/security_iam_service-with-iam.html), [Policy examples](https://docs.aws.amazon.com/transcribe/latest/dg/security_iam_id-based-policy-examples.html), [Service authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_transcribe.html) | **The pages conflict** | **IT-03 decides** |
| E-25 | A repeated job name gives `ConflictException`. `GetTranscriptionJob` returns the source URI, times, language and status. Deleting a missing or running job gives an error | [Start](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_StartTranscriptionJob.html), [Get](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_GetTranscriptionJob.html), [Delete](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_DeleteTranscriptionJob.html) | The identity check is possible | FR-12, FR-13. What "delete" does inside Transcribe |
| E-26 | Transcribe may store content to improve the service, possibly in another Region. Deletion: an AWS Support case. Opt-out: an AWS Organizations policy | [How it works](https://docs.aws.amazon.com/transcribe/latest/dg/how-input.html), [FAQ](https://aws.amazon.com/transcribe/faqs/), [Opt-out](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_ai-opt-out.html) | That it may happen | **How long.** Whether this account can opt out |
| E-27 | Amplify Hosting supports custom headers and manual deploys | [Headers](https://docs.aws.amazon.com/amplify/hosting/userguide/custom-headers.html), [Manual deploys](https://docs.aws.amazon.com/amplify/hosting/userguide/manual-deploys.html) | — | AWS now points new apps to a newer Amplify, whose static sites can't set custom headers. Hence the `<meta>` policy |
| E-28 | Polly has bilingual Hindi and Indian English voices. The output belongs to the customer. Polly may store text inputs | [Bilingual voices](https://docs.aws.amazon.com/polly/latest/dg/bilingual-voices.html), [FAQ](https://aws.amazon.com/polly/faqs/) | It's a possible source of test speech | How natural it sounds; storage time |
| E-29 | `aws:PrincipalArn` holds the role's ARN for an assumed role | [Condition keys](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_condition-keys.html) | §17.4 | ST-11 |

**Google**

| # | Claim | Source | What it establishes | What's still uncertain |
|---|---|---|---|---|
| E-30 | `gemini-3.5-flash-lite` is stable, takes text and images, and supports structured output. Its default thinking level is `minimal` | [Model](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite), [Thinking](https://aistudio.google.com/docs/thinking) | — | Quality on Hindi: IT-11 |
| E-31 | Prompts, context and output are kept 55 days for abuse monitoring. Paid data isn't used to improve products and may be stored in any country. Users must be 18 or older | [Usage policies](https://aistudio.google.com/docs/usage-policies), [Terms](https://aistudio.google.com/docs/terms) | Google's own statement | Its practice |
| E-32 | AI Studio logs are on by default for projects created since 26 October 2026, for 7 to 55 days, and can be turned off | [Logs](https://aistudio.google.com/docs/logs-policy) | — | This project's setting |
| E-33 | $0.30 and $2.50 per million tokens. Requests stop with `402` at a zero prepaid balance. 4xx and 5xx aren't billed | [Pricing](https://aistudio.google.com/docs/pricing), [Billing](https://aistudio.google.com/docs/billing) | — | Billing of client timeouts |
| E-34 | JPEG accepted; a 20 MB limit on inline requests | [Images](https://aistudio.google.com/docs/image-understanding) | Our frames are far smaller | Tokens per frame: IT-12 |
| E-35 | A key can be disabled or deleted | [API keys](https://aistudio.google.com/docs/api-key) | That it's possible | How long it takes |

**Strands, the Google SDK, Python**

| # | Claim | Source | What it establishes | What's still uncertain |
|---|---|---|---|---|
| E-40 | `GeminiModel` accepts a ready-made client. The extra needs `google-genai` ≥ 1.68.0, < 3.0.0 | [Provider page](https://strandsagents.com/docs/user-guide/sdk/model-providers/google/), [PyPI](https://pypi.org/project/strands-agents/) | — | IT-08 |
| E-41 | If the model answers in text, Strands retries once with the structured-output tool required. `limits["structured_output_attempts"]` stops further tries | [Structured output](https://strandsagents.com/docs/user-guide/sdk/agents/structured-output-behavior/) | Why the ceiling is 2 | IT-10 |
| E-42 | `retry_strategy=None` turns off model retries | [Retries](https://strandsagents.com/docs/user-guide/sdk/agents/retry-strategies/) | — | IT-10 |
| E-43 | `google-genai` 2.34.0 accepts a custom `httpx` async client, treats `attempts=1` as no retries, and skips a hidden reconnect retry when retry options are set | [Client source](https://raw.githubusercontent.com/googleapis/python-genai/v2.34.0/google/genai/_api_client.py) | What that version's code says | IT-10 |
| E-44 | `callback_handler=None` prints nothing | [Callbacks](https://strandsagents.com/docs/user-guide/sdk/streaming/callback-handlers/) | — | ST-09 |
| E-45 | `asyncio.timeout` cancels the task | [Python docs](https://docs.python.org/3/library/asyncio-task.html) | — | A blocked event loop: FR-17 |

**Event**

| # | Claim | Source | What it establishes | What's still uncertain |
|---|---|---|---|---|
| E-50 | 17 December 8 AM IST to 20 December midnight IST. Public repository whose history matches the dates; a video under three minutes showing AWS; a writeup listing AI tools. No live demo. Planning before the start is fine; a project begun before it doesn't qualify | [Rules](https://www.wemakedevs.org/aws/winter/rules), [Overview](https://www.wemakedevs.org/aws/winter), updated 16 December 2026 | The rules as published | Whether pre-event design documents may be in the repository: O7 |

### 30.2 Category 2: verified through actual deployed testing

**Nothing.** No AWS or Google resource exists for this project, and no test has run.

### 30.3 Category 3: specified but not yet tested

Every mechanism in this document. The ones everything else rests on:

| Mechanism | Section | Test |
|---|---|---|
| Transcribe can read `sources/` and write `transcripts/` at some level of the ladder | §17.3 | IT-01, IT-03 |
| S3 refuses other bytes on our presigned PUT, from a browser | §9.2 | IT-13 |
| One job, one lease, one Transcribe start under duplicates | §15.3 | UT-15, FR-01 |
| A started job is adopted only if it's ours | §16.3 | UT-18, FR-12, FR-13 |
| Unregistered content never reaches Transcribe | §18.6 | ST-01, ST-14, ST-15 |
| At most 2 requests per agent run | §12.4 | IT-10 |
| The time budget holds | §13.2 | UT-17, FR-16, FR-17 |
| The purge deletes everything it claims, and reports partial failure | §21 | FR-11, FR-14, FR-15, FR-19, FR-20 |
| Throttling slows a flood | §17.5 | ST-12 |
| No content, token or key in logs | §17.7 | ST-07, ST-09 |

### 30.4 Category 4: unverified or unknown

| # | Unknown | Consequence | What would settle it |
|---|---|---|---|
| X-01 | Which permissions Transcribe really needs | The core may fail on Day 1 | IT-03: the level that works, with CloudTrail's record of any denial |
| X-02 | How long Transcribe keeps content it stores for improvement | No external or personal recording | A written AWS statement with a period |
| X-03 | Whether the account can set the AI opt-out | The same | The account's effective policy, exported |
| X-04 | This account's Lambda concurrency quota | Workers may starve; reserving may be impossible | The Service Quotas page, saved |
| X-05 | Transcribe's quality on Hinglish | The demo may have to lead with English | IT-05 scores |
| X-06 | How the signed headers behave in a browser | The fallback path, with its loss of privacy | IT-13 result |
| X-07 | When Transcribe reads the object | Its exact input can't be proven | Nothing found. Accepted under O36 |
| X-08 | Internal copies after deletion in S3, Logs, Parameter Store, DynamoDB | We claim only what we can list | Provider statements |
| X-09 | Whether a parameter's value appears in CloudTrail | A hash, or worse the key, could stay for 90 days | ST-16 with a dummy value, **before** the real key is entered |
| X-10 | How fast a disabled Gemini key stops working | No immediate stop is claimed | Time it with a test key |
| X-11 | Gemini rate limits for this project | Agent answers may fail with `429` | The AI Studio page, saved |
| X-12 | Package size and cold start with Strands and the SDK | A container image may be needed | IT-09 |
| X-13 | Whether throttled API Gateway requests are billed | The flood estimate could be low | AWS pricing answer, or the bill |
| X-14 | Whether a Lambda retry keeps its request ID; whether Transcribe writes an access-check file | None: the design doesn't depend on either | IT-01 listing |
| X-15 | Whether pre-event design documents may be published | Eligibility | The organizers' written answer |

---

## 31. Decisions

### 31.1 Approved earlier, and what happens to each

| Decision | Meaning | Here |
|---|---|---|
| P4 | 5-day and 3-day backstops; purge mandatory | Kept. The purge is now automatic per job and manual for the environment |
| U1 | The seven-day clock starts when an external file is obtained | Kept, and applied to synthetic files too: T0 is when the content was made |
| U2, U3, U5, U6, U9 | Retention checks, permission records, no kept results, vocabulary rule and purge procedure for external videos | Kept as rules. Nothing to apply them to in this build |
| U4, C1 | `PURGE_DEADLINE` | **Replaced** by a deadline per registered file (CH12) |
| C2 | Safe logging; no job ID or IP hash in metric dimensions | Kept |
| O2, and P2 and U8 as narrowed by it | Published material is synthetic only | Kept |
| D1–D6 (of the earlier revisions) | Scope and storage of records, synthetic fixtures, AWS-side retention checks | Kept where they apply |
| B1, B4, B5, B9 | Strands only as a bounded layer; no extra agent tools; code keeps control; no boundary refinement | Kept |
| B2, B3, B6 | Agent limits | Kept in direction. Tighter numbers, and no repair (CH11) |
| B7, B8 | No ungrounded titles; careful English vocabulary | Kept |
| B10 | One manual retry per job | Kept |
| B11 | Gemini replaces Bedrock | Kept |

### 31.2 Decisions needed from the user

| ID | Question | Recommendation | Needed by |
|---|---|---|---|
| **O31** | After independent review, approve 3.2.15 as the authoritative design? | Review first | Day 1 |
| **O32** | Registered synthetic files only (CH1)? | Yes | Day 1 |
| **O33** | Accept that Transcribe may keep synthetic content for an unknown time, and Google for 55 days? | Yes, for content you'd publish anyway | Day 1 |
| **O34** | The recipe in the cook's own words, the model returning only IDs (CH2)? | Yes | Day 2 |
| **O35** | T0 = when the content was made; automatic purge from day 6 (CH12)? | Yes | Day 1 |
| **O36** | Accept the remaining source-integrity and role risks (§17.2, §20.3)? | Yes, for this event | Day 1 |
| **O37** | Vision limited to 4 steps × 2 frames, and probably not shipped (CH3)? | Yes | Day 4 |
| **O38** | These five Lambdas, seven states, new limits, schema 5 (CH4–CH6, CH13)? | Yes | Day 1 |
| **O39** | The smallest Transcribe access first, widening only as §17.3 says (CH7, CH8)? | Yes | Day 1 |
| **O40** | Four alarms and no recovery status in the UI (CH9)? | Yes | Day 2 |
| **O41** | Accept the shared throttle and its availability risk (CH10)? | Yes, for a demo | Day 1 |
| **O42** | Job token in `sessionStorage`, 24 hours? | Yes, for a demo | Day 3 |
| **O45** | Add API Gateway HTTP API (a new AWS service in the design, CH14)? | Yes | Day 1 |
| **O46** | Add the `purge` Lambda? | Yes. Without it, deletion is by hand | Day 3 |
| **O47** | Presigned PUT tied to the registered hash, with the old method as fallback (CH15)? It brings back an idea (O28) that earlier revisions didn't recommend for the MVP, because the app then had no hash before the upload. Now it does | Yes | Day 1 |
| **O48** | Region `ap-south-1`? | Yes, if the account has every service there | Day 1 |
| **O49** | May the submission video, the sample recipe and a synthetic clip stay published after seven days? `CLAUDE.md` has no such exception | Yes, as a short written list | Before publishing |
| **O9** | Amazon Polly as a one-time tool for the test speech? | Yes | **Now** |
| O7 | May pre-event design documents be in the public repository? | Ask the organizers. Until then, keep them out | First push |
| O43 | After approval, update `CLAUDE.md` and the `.claude/` files to match? | Yes, as a separate task | Before building |
| O44 | Present the project as a winter one, with winter dishes? | Yes | The videos |
| O16 | Parameter Store for the key, typed in by hand? | Yes | The text agent |
| O17 | Gemini paid tier, small prepaid balance, no automatic top-up? | Yes. Only you can set it up | The text agent |
| O19 | `gemini-3.5-flash-lite` for both agents? | Yes, if IT-11 passes | The text agent |
| O21 | The PRD lists Bedrock. Accept the difference and say so in the writeup? | Yes | Submission |
| O22 | Pin `google-genai` 2.34.0 and `strands-agents` 1.70.0? | Yes | The text agent |

---

## 32. Issue register

**BLOCKER:** work can't start, or the core can't work, until it's settled. **HIGH:** likely to break the demo, a security rule or a duty. **MEDIUM:** real, limited, with a known way round. **LOW:** minor.

### 32.1 Found in 3.2.14 and changed in this design

"Changed" means changed on paper. Nothing has been tested.

| # | Severity | Issue | Change |
|---|---|---|---|
| F1 | BLOCKER | An existing Transcribe job was accepted by name alone, and the role couldn't have checked it | §16.3, §17.2 |
| F2 | HIGH | The vision worst case was longer than the Lambda timeout | §13.2 |
| F3 | HIGH | Automatic expiry could remove job records before their files were deleted | §15.4 |
| F4 | HIGH | The purge had no tracking, retry or alarm | §21 |
| F5 | HIGH | The copy-based freeze had unlisted permission needs and couldn't work with a create-only policy | §9.3 |
| F6 | HIGH | No request-rate limit on the public URL; workers shared its capacity | §17.5 |
| F7 | MEDIUM | T0 was the first upload, so older content could be kept past seven days | §21.1 |
| F8 | MEDIUM | Unregistered files were always stored and read first | §9.2 |
| F9 | MEDIUM | Lease owner undefined; a lost reply could look like a lost lease | §15.3 |
| F10 | MEDIUM | The Gemini request ceiling was only measured | §12.4 |
| F11 | MEDIUM | One malformed registry entry stopped everything, and old hashes stayed in the shared history | §18.3 |
| F12 | MEDIUM | A crash during vision could lose finished steps, because results were merged at the end | §13.2 |
| F13 | MEDIUM | A recovery run that skipped a job raised no alarm | §22 |
| F14 | LOW | Lambda's own retries came while the lease was held, so they did nothing | §16.1 |
| F15 | LOW | MOV was accepted, but isn't on AWS's list of formats | §4.2 |
| F16 | LOW | The demo code was kept in `sessionStorage`; tokens lived for 5 days | §7.1, §17.6 |

### 32.2 Still open

| # | Severity | Issue | Impact | Mitigation | Blocks |
|---|---|---|---|---|---|
| N1 | **BLOCKER** | No decision of §31.2 is made, and this design isn't approved | Building would break the project's own rules | Review, then decide | Starting |
| N2 | **BLOCKER** | No synthetic test video exists, and the way to make one isn't approved (O9) | Nothing to register, test or show | §18.8 | Day-1 gate |
| N3 | **BLOCKER until tested** | Transcribe's S3 access: AWS's pages conflict | No transcript, no product | The ladder in §17.3, tested first on Day 1 | Day-1 gate |
| N4 | HIGH | Transcribe's storage period is unknown; Google keeps 55 days | Copies outlive the seven days | Synthetic only; O33 | `jobs`, agents |
| N5 | HIGH | Hinglish quality is unknown | A weak recipe | Trial on Day 1; lead with English | — |
| N6 | HIGH | The account may have low limits or blocked services | Deploy or demo fails | Checked in the first hour | Day-1 gate |
| N7 | HIGH | 33.75 mandatory hours of 40, none timed | Something will slip | Cut order; MVP gate on Day 3 | — |
| N8 | HIGH | Neither purge level has ever run | A missed legal or ethical duty | FR-11 and FR-14 on Day 3; a spare day; runbook | The demo claim |
| N9 | HIGH | A wrongly registered file is undetectable, and one person approves their own | Private content could reach AWS and Google | §18.5, §18.7 | — |
| N10 | HIGH | The hash-bound upload is untested | Back to storing files before refusing them | 45-minute limit, then the fallback | — |
| N11 | HIGH | Whether pre-event design files affect eligibility is unclear (O7) | Disqualification at worst | Ask; keep them out of the repository | First push |
| N12 | MEDIUM | No rule for published synthetic material (O49) | The submission would break `CLAUDE.md` | Decide | Publishing |
| N13 | MEDIUM | The throttle is shared | Anyone can make the app unavailable | Alarm, shutdown, recorded video | — |
| N14 | MEDIUM | The token can be read by injected script | One synthetic job exposed | §17.6 | — |
| N15 | MEDIUM | Recovery, purge and health depend on one schedule | Silent stop until alarm A1 | A1; spare day | — |
| N16 | MEDIUM | Strands and SDK behavior and package size are untested | The text agent doesn't ship | It's optional | `text_model` |
| N17 | MEDIUM | `POST /jobs` isn't idempotent | An unused job and a used slot | Caps; hidden after 2 hours | — |
| N18 | MEDIUM | Worker roles can read every stored source | One compromise exposes all | Synthetic only | — |
| N19 | MEDIUM | Transcribe's exact input can't be proven | Integrity is inferred | §20.3 | — |
| N20 | MEDIUM | CloudTrail may hold parameter values | A key could stay for 90 days | ST-16 before the real key | `text_model` |
| N21 | LOW | Prices and Gemini limits for this account aren't known | Estimates off | Day-1 check | — |
| N22 | LOW | Frame times, whole-second `Last-Modified`, lost counter slots, Amplify headers | Small inaccuracies | Noted where they occur | — |

**None of the three blockers needs a change to this document before it's reviewed.** N1 is the review itself. N2 is work for the user. N3 can't be tested before 17 December. All three must be settled before the app can work.

---

## 33. Acceptance criteria

The build is ready to submit when every **core** line has evidence in the checklist.

**Core**
- [ ] A registered English clip and a registered Hinglish clip each go from browser upload to `DONE`.
- [ ] Every quote and timestamp in both recipes matches the transcript, checked by hand.
- [ ] Neither recipe has an amount, time, heat level, ingredient or action that wasn't said. What wasn't said is shown as *not stated*.
- [ ] An unregistered file is refused by every path in §18.6 that can be tested.
- [ ] A job that crashed after the Transcribe start finishes with one Transcribe job and nobody watching.
- [ ] One job has been purged by the function and confirmed, and one purge failure has been detected, retried and alarmed.
- [ ] Every P0 test has a result. Any that couldn't be run is named in the submission.
- [ ] No secret, private recording or external material in the repository, its history, the logs or the video.
- [ ] The settings of §25.2 step 4 are recorded from the live account.
- [ ] The date of the environment purge is written down.
- [ ] The video is under three minutes, shows AWS, and says the footage is synthetic and that real home cooking wasn't tested.

**If the text agent ships:** its tests pass; the recipe survives a broken key; AI grouping is labelled; Gemini is named as Google's.

**If vision ships:** its tests pass; `recipe.json` is the same with and without it.

---

## Appendix A. Spoken-quantity parser

A deterministic parser. It never rewrites what the cook said. Each row is a required test, and every variant in a row must give the same result. Carried over from 3.2.5 and the proposed additions of 3.2.10.

| Type | Meaning | Recipe status |
|---|---|---|
| `exact` | A definite amount | `stated` |
| `approximate` | A definite amount with a hedge (*lagbhag, about*) | `stated`, with "about" |
| `range` | Two adjacent amounts | `stated`, as a range |
| `vague` | No amount | `vague`: the phrase, no number |
| `ambiguous` | Could be read more than one way | `ambiguous`: the phrase, no number, *Needs checking* |
| `none` | Not a quantity: a verb, an idiom, a time or a number of people | Not used as an amount |

**Units** are kept as said and never converted. `metric`: g, kg, ml, litre. `measure`: cup, teaspoon, tablespoon. `household`: *chammach, katori, glass, mutthi, chutki*, with the note "size not standardized". `count`: *do pyaaz*. **Matching:** lowercase, Unicode-normalized, nukta variants equal. An unknown form is `ambiguous`, never a number. *A* or *an* means 1 only directly before a unit or an ingredient.

**Fractions and multiples**

| # | Spoken forms (variants) | Expected | Type | Notes |
|---|---|---|---|---|
| Q1 | aadha cup · adha cup · aadhaa cup · आधा कप · half cup · ½ cup · 1/2 cup | 0.5 cup | exact | |
| Q2 | dedh cup · derh cup · dedh kap · डेढ़ कप · डेढ कप | 1.5 cup | exact | Nukta variant |
| Q3 | dhai chammach · dhaai chammach · adhai chammach · ढाई चम्मच | 2.5 chammach (household) | exact | |
| Q4 | sava kilo · sawa kilo · savaa kilo · सवा किलो | 1.25 kg | exact | *sava* alone = 1¼ |
| Q5 | sava do cup · सवा दो कप | 2.25 cup | exact | *sava* + n = n + ¼ |
| Q6 | paune do cup · pone do cup · पौने दो कप | 1.75 cup | exact | *paune* + n = n − ¼ |
| Q7 | paune kilo · पौने किलो | 0.75 kg | exact | *paune* + a unit with no number = ¾ |
| Q8 | saadhe teen cup · sade teen · साढ़े तीन कप | 3.5 cup | exact | *saadhe* + n = n + ½ (n ≥ 3) |
| Q9 | paav kilo · pav kilo · पाव किलो | 0.25 kg | exact | Only with a unit; see N4 |
| Q10 | dhai sau gram · ढाई सौ ग्राम · 250 gram · 250 gm · 250g | 250 g | exact | *sau* = ×100 |
| Q11 | dedh sau ml · डेढ़ सौ एमएल | 150 ml | exact | |

**Whole numbers and units**

| # | Spoken forms | Expected | Type | Notes |
|---|---|---|---|---|
| Q12 | do cup doodh · 2 cup milk · दो कप दूध · two cups milk | 2 cup | exact | Ingredient after the unit |
| Q13 | ek chammach haldi · 1 spoon haldi · एक चम्मच हल्दी | 1 chammach (household) | exact | |
| Q14 | half teaspoon jeera · aadha teaspoon jeera · आधा टी-स्पून जीरा | 0.5 teaspoon | exact | |
| Q15 | do pinch hing · ek chutki hing · एक चुटकी हींग | 2 pinch · 1 pinch (household) | exact | A counted pinch is a number of household units |
| Q16 | do pyaaz · teen tamatar · ek nimbu · दो प्याज़ | 2 / 3 / 1 (count) | exact | |
| Q17 | ek medium size pyaaz | 1 (count), size "medium" as said | exact | "medium" here describes size, not heat |
| Q18 | ek inch adrak · एक इंच अदरक | 1 inch | exact | |
| Q19 | ek katori dahi · एक कटोरी दही | 1 katori (household) | exact | |
| Q20 | lagbhag do cup · about 2 cup · करीब दो कप | 2 cup, qualifier "about" | approximate | |

**Ranges**

| # | Spoken forms | Expected | Type | Notes |
|---|---|---|---|---|
| Q21 | teen-chaar mirchi · teen chaar mirchi · 3-4 mirchi · तीन-चार मिर्च | 3–4 (count) | range | |
| Q22 | do-teen chammach · 2-3 spoon | 2–3 chammach | range | |
| Q23 | ek-do · ek do lehsun (in a quantity position) | 1–2 (count) | range | Only when followed by an ingredient or unit; otherwise see A3 |
| Q24 | 1 se 2 cup · do se teen cup · एक से दो कप | 1–2 cup · 2–3 cup | range | "se" = to |
| Q25 | dedh-do cup · डेढ़-दो कप | 1.5–2 cup | range | |
| Q26 | chaar-paanch · paanch-chhe | 4–5 · 5–6 | range | Adjacent numbers only |

**Vague: never a number**

| # | Spoken forms | Expected | Type |
|---|---|---|---|
| Q27 | thoda sa · thoda · thodi si · thoda-sa · थोड़ा सा · थोड़ी सी | phrase kept | vague |
| Q28 | thoda aur · aur thoda · थोड़ा और | phrase kept; also flags "more added" | vague |
| Q29 | swaad anusaar · swad anusar · taste ke hisaab se · स्वादानुसार · as per taste | phrase kept ("to taste") | vague |
| Q30 | andaaz se · andaze se · अंदाज़ से | phrase kept ("by estimate") | vague |
| Q31 | jitna chahiye · zarurat ke hisaab se | phrase kept | vague |
| Q32 | bahut saara · zyada · kaafi · बहुत सारा | phrase kept | vague |
| Q33 | chutki bhar · mutthi bhar (no number) | phrase kept | vague |
| Q34 | ek-aadh · ek aadh | phrase kept ("one or so") | vague (deliberately not turned into 1–2) |
| Q35 | das-bees | phrase kept ("ten or twenty", meaning "some") | vague (not adjacent numbers) |

**Not a quantity**

| # | Spoken form | Expected | Rule |
|---|---|---|---|
| N1 | namak daal do · kar do · rakh do · mila do · chala do · nikaal do | none | *do* straight after a verb stem is the verb "do/give", not "two" |
| N2 | ek baar · ek taraf · ek dum · ek saath · ek din | none | *ek* + these words is an idiom |
| N3 | ke saath · saath mein · sath me | none | *saath/sath* means "with"; only *saat* + a unit or ingredient is 7 |
| N4 | pav bhaji · pav ke saath serve karo | none | *pav/paav* with no following unit is bread |
| N5 | aadha pak jaaye · half boil | none | *aadha/half* + a verb or state is a state |
| N6 | medium flame · tez aanch | none (a heat word) | Heat words aren't quantities |
| N7 | do minute pakao · 2-3 minute · teen seeti | none (a **duration**, used for *Time*) | Time units and whistles |
| N8 | 4 log ke liye · chaar logon ke liye · चार लोगों के लिए | none, `reason: serving_count` | *log/logon ke liye* = servings, not an ingredient amount |
| N9 | ek do teen... (counting aloud) | none | A run of numbers with no unit or ingredient |
| N10 | number one recipe · 100% pure | none | No unit or ingredient follows |

**Ambiguous: no number**

| # | Spoken form | Expected | Reason |
|---|---|---|---|
| A1 | aadha-aadha cup | ambiguous | "Half a cup each", which depends on context |
| A2 | do-do chammach | ambiguous | "Two spoons each" |
| A3 | ek do (with no unit or ingredient next to it) | ambiguous | Could be "1–2", counting aloud, or "ek … do" (verb) |
| A4 | paune (with no unit or number) | ambiguous | |
| A5 | ek cup se thoda kam | ambiguous; phrase kept | "A bit less than a cup": an amount plus a vague adjustment |
| A6 | Transcribe output with a number inside an unclear phrase (word confidence below 0.6) | ambiguous + "may be misheard" | Low confidence from the speech recognizer |

**English forms** (proposed in 3.2.10)

| # | Spoken forms (variants) | Expected | Type | Notes |
|---|---|---|---|---|
| Q36 | some · some oil · some salt | phrase kept | vague | Never 1, and never rewritten as "a little" |
| Q37 | a little · a bit · a little bit · little bit | phrase kept | vague | The *a* guard: never 1 |
| Q38 | a few · a few cloves · few | phrase kept | vague | Never 3 or a range |
| Q39 | a lot · a lot of · lots of · plenty of | phrase kept | vague | |
| Q40 | a handful · a handful of peanuts · handful of | phrase kept | vague | Like *mutthi bhar* (Q33) |
| Q41 | a pinch · a pinch of hing | 1 pinch (household) | exact | Like *ek chutki* (Q15) |
| Q42 | a cup of milk · one cup milk · a teaspoon of salt · an onion · a tomato · a medium onion | 1 cup · 1 teaspoon · 1 (count), size "medium" as said | exact | *a / an* is 1 only before a unit or ingredient word |
| Q43 | to taste · salt to taste · as needed · as required | phrase kept | vague | *as per taste* is Q29 |
| N11 | some time · for some time · a while · for a while · thodi der | none | none | A vague duration, not an amount |
| N12 | a minute · a few minutes · one minute | none (a duration, as N7) | none | Time units |
| N13 | one by one · ek-ek karke | none | none | How things are added, not how much |
| N14 | on a medium flame · a high flame · a low heat | none (heat) | none | The *a* guard; N6 |
| A7 | a bunch of coriander · a packet of cream | phrase kept; *Needs checking* | ambiguous | *bunch* and *packet* aren't units, and a packet's size isn't known |

---

## Appendix B. Cooking lexicon

**Rules.** Each spoken form has one action ID. Each gloss belongs to one ID. A gloss is never more specific or more general than the word heard. The five verbs marked *none (kept)* are always shown as the cook said them. Matches are whole words or listed phrases only. New common, non-identifying words may be added, each with a test.

| Spoken forms (examples) | Action ID | English gloss | Note |
|---|---|---|---|
| daal, daalo, daal do, daaliye, डालिए; *add* | `add` | add | Not "pour" or "sprinkle", which are more specific |
| chala, chalaiye, chalate rahiye, hila; *stir* | `stir` | stir |  |
| mila, milaiye, mix karo; *mix* | `mix` | mix |  |
| dho, dho lo; *wash* | `wash` | wash | Not "rinse" |
| bhigo, bhigo do; *soak* | `soak` | soak |  |
| kaat, kaat lo; *cut* | `cut` | cut | Not chop, slice or dice (more specific) |
| kaddukas, ghis; *grate* | `grate` | grate |  |
| pees, pees lo; *grind* | `grind` | grind | Not "blend" or "make a paste" |
| goondh; *knead* | `knead` | knead |  |
| ubaal, ubaal aane do, उबाल; *boil* | `boil` | boil |  |
| dhak, dhakkan laga do; *cover* | `cover` | cover |  |
| dhakkan hata do; *uncover* | `uncover` | uncover |  |
| nikaal, nikaal lo; *take out* | `take_out` | take out |  |
| chhaan; *strain* | `strain` | strain |  |
| chheel; *peel* | `peel` | peel |  |
| N seeti lagwa do; *whistles* | `pressure_cook_whistles` | pressure-cook | Shown only with the whistle count |
| pakao, pakaiye, pakne do; *cook* | `cook` | cook | Never simmer, fry, boil, bake or roast |
| garam karo; *heat* | `heat` | heat | A temperature word such as "warm" isn't this action |
| tal, talo, tal lo, तलो; *fry* | `fry` | fry | Says nothing about the amount of oil. Never "deep-fry" or "shallow-fry" |
| *shallow fry* (said in English) | `shallow_fry` | shallow-fry | Only when the cook says the English words |
| *deep fry* (said in English) | `deep_fry` | deep-fry | Only when the cook says the English words |
| *sauté* / *roast* / *bake* / *toast* / *simmer* / *steam* (said in English) | `saute` / `roast` / `bake` / `toast` / `simmer` / `steam` | the same word | Six separate IDs. Never a gloss for a Hindi verb |
| bhun, bhuno, bhun lo, bhunte rahiye, भूनो | `bhun` | **none (kept)** | Can mean sautéing, dry-roasting or browning |
| sek, seko, sek lo, सेंको | `sek` | **none (kept)** | Toasting on a tawa, roasting over a flame, sometimes baking |
| tadka lagao, chhaunk, baghaar, तड़का | `tadka` | **none (kept)** | "Temper" is uncertain and regional |
| dum pe rakho, dum pe rakh do, dum do | `dum` | **none (kept)** | Not "steam" or "slow-cook". Bare *dum* isn't matched |
| chadha do, chadhao | `chadha` | **none (kept)** | "Put on the heat or stove" adds equipment |
| bana lo | `make` | make |  |
| kar lo, kar do, aise karo | `do_generic` | none | Too general to gloss |
| bare *lagao*, *rakh do* with an unclear object | none | none | Not mapped. Only the sentence is shown |

**Caution cues:** negation — *mat, nahi, na, don't, do not, not, never, without, bina*; condition — *agar, if, warna, otherwise*; option — *ya, or, chaho to, optional*. *Jab tak … na* and *until* are end-point patterns and are matched first.

**Heat:** *dheemi aanch, madhyam aanch, tez aanch, low, medium* or *high* followed by *flame* or *heat*, and their Devanagari forms.

**Starter ingredients:** about 80 common Indian cooking ingredients, each with its Hindi, Hinglish and English forms and one English name. The list is written on Day 2 as data, with one test per entry. Compound names (*garam masala*, *hari mirch*) are matched before their parts.

*End of the proposed design, revision 3.2.15. PROPOSED — AWAITING REVIEW. Not approved, implemented, deployed or tested.*
