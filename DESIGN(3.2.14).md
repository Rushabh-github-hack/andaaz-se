# Andaaz Se: technical design, revision 3.2.14

**PROPOSED. Not approved, implemented, deployed or tested.**

| | |
|---|---|
| Date | 2026-12-16 |
| Project | Andaaz Se, a solo entry for AWS Winter Hacks, 17–20 December 2026 |
| Authoritative design | `DESIGN(3.2.5).md`, until the user explicitly approves a newer one |
| Written from | `DESIGN(3.2.5).md`, `DESIGN(3.2.13).md` and its changelog, `PRD for AWS.txt`, `CLAUDE.md`, the `.claude/` files |
| Companion files | `REVISION_3.2.14_CHANGELOG.md`, `DESIGN_3.2.14_REVIEW_CHECKLIST.md` |

This is a complete design. You don't need an earlier revision to build from it. Section references (§) are to this file unless another file is named.

**Contents:** 1 Status and authority · 2 Executive summary · 3 Objectives and non-goals · 4 Requirements · 5 Architecture overview · 6 AWS service responsibilities · 7 Frontend · 8 Backend · 9 Upload and storage · 10 Transcription · 11 Transcript processing · 12 Strands and Gemini · 13 Vision · 14 Evidence and grounding · 15 State machine · 16 Failure and recovery · 17 Security and IAM · 18 Synthetic provenance · 19 AWS retention gate · 20 Source integrity · 21 Privacy and retention · 22 Monitoring · 23 API and schemas · 24 Testing · 25 Deployment · 26 Four-day plan · 27 Cost and quotas · 28 Threat model · 29 Known limitations · 30 Verification register · 31 Open decisions · 32 Acceptance criteria · Appendix A Parser test rows · Appendix B Cooking lexicon

---

## 1. Document status and authority

### 1.1 What this document is

A proposal. `DESIGN(3.2.5).md` stays authoritative, and 3.2.6–3.2.13 stay unapproved proposals. `CLAUDE.md` and the `.claude/` files still describe 3.2.5; they change only after approval (§31, O43).

### 1.2 How statements are marked

| Marker | Meaning |
|---|---|
| **Approved** | The user approved this decision earlier. Listed in §31.1 |
| **Proposed** | New or changed here. Everything not marked Approved is proposed |
| **Documented** | An official page says so. The page and date are in §30. Nobody has tested it here |
| **(verify)** | Not established. A test or a source is named in §30 |
| **(estimate)** | A tunable number, chosen by judgment |
| **Open** | Waiting for a decision (§31) |

Three words are kept apart for work: *specified* (described here), *written* (exists as code), *executed* (run, with a result to show). **Today everything is only specified.** No code, AWS resource, Google project or API key exists for this project, and no test has been run.

### 1.3 Approved decisions this proposal would change

Each needs explicit approval (§31, O31–O42). The reason for each is in §5.5.

| # | Approved today | Proposed here |
|---|---|---|
| CH1 | Authorized external videos are the main real-world test input (3.2.5 §12.5; U1–U5) | **This build processes registered synthetic files only.** External videos need a later revision |
| CH2 | The model writes simplified English sentences and translations, checked by rules G-A to G-N (3.2.5 §6.2–§6.3, §18 items 8 and 13) | The text agent returns **sentence IDs only**. The recipe shows the cook's own words, with fixed glosses from code |
| CH3 | Visual evidence includes counts, measured estimates and action intervals (3.2.5 §7.3–§7.4) | Vision answers closed questions about single frames. No counts, quantities or intervals |
| CH4 | Five Lambdas | Four: `create_job` and `job_api` become `api` |
| CH5 | Nine statuses, with `EXTRACTING_FRAMES` and `ASSEMBLING` | Seven |
| CH6 | 500 MB, 20 minutes, `ffprobe` before Transcribe | 200 MB, 10 minutes, duration declared by the operator at registration |
| CH7 | Freeze checked with CRC64NVME or a streamed SHA-256 fallback | Freeze checked with one value: the registered SHA-256 |
| CH8 | Unrestricted `s3:ListBucket` for three roles, accepted as a temporary trade-off | No role has `s3:ListBucket` |
| CH9 | Heartbeat item, three alarms, three-state `recovery.status` in the UI | Two alarms on built-in Lambda metrics, and a "taking longer than usual" notice |
| CH10 | Per-IP limits and a lockout | Deferred. The daily cap and the one-job-per-registered-file rule bound cost |
| CH11 | Text agent: one answer and one repair (B2); up to three vision agents at once (B3) | One answer, no repair; one vision agent at a time |
| CH12 | `PURGE_DEADLINE` in every worker (C1, U4) | Not built, because it only governs external videos |
| CH13 | `recipe.json` schema version 4 | Version 5, smaller |

---

## 2. Executive summary

**What it does.** A person uploads a cooking video. Amazon Transcribe turns the speech into timed words. Code turns the words into a step-by-step recipe in the cook's own words, with ingredients, spoken amounts, and a link from every item to the moment it was said. Anything the cook didn't say is shown as *not stated*.

**What the AI does.** Two small, optional Strands agents use the Google Gemini API:
- The **text agent** groups transcript sentences into steps. It returns sentence IDs and nothing else.
- The **vision agent** answers closed questions about a few frames per step. It writes no free text.

**What makes it dependable.** Code builds and saves a complete recipe **before** any model is called. A model can only replace the grouping or add a separate visual layer. If Gemini is off, slow, wrong or unreachable, the recipe is already there.

**What makes it safe to demonstrate.** The build processes only files the operator registered by SHA-256. An unregistered file is uploaded to S3 and read by a Lambda, then refused and deleted before it reaches Transcribe or Google. The registration is the operator's statement that the file is synthetic. The system can't check that statement.

**What changed from 3.2.13.** 3.2.13 protected a wide product with many overlapping mechanisms and added 20–26.5 hours to an already full four-day plan. This revision narrows the product and then removes the mechanisms the narrower product doesn't need.

**Fit with the event.** The event page asks for something built for winter and the festive season, and says "One feature that runs beats five that almost do" (V28). This design takes the second line seriously. For the first, the test videos should show winter dishes such as *gajar ka halwa*, and the pitch should be about saving a family's winter recipes (O44).

**The main risks:** how good Transcribe is on Hinglish; how the synthetic test video is made (O9, undecided); AWS account restrictions; and one person's time. None of them has been tested.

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
| FR-01 existing videos as input | MP4 or MOV upload | Registered synthetic files only (CH1) |
| FR-02 spoken information | Transcribe, then code (§10, §11) | Hinglish quality unknown |
| FR-03 visual information | Frames and closed-list observations (§13) | Optional; may be cut |
| FR-04 speech and visuals related | Each frame belongs to a step and to what was said in it | Step level only |
| FR-05 preserve instructions and tips | Cook's words verbatim; *Tips* when the text agent runs | Without the agent, tips appear under *Other things the cook said* |
| FR-06 missing or ambiguous information | *Not stated*, *Needs checking* and gaps (§14) | Only for things code looks for |
| FR-07 structured output | `recipe.json` version 5 (§23.4) | |
| FR-08 link to the source | Every item cites an utterance or a frame | |

### 4.2 Input limits

| Limit | Value | Enforced by |
|---|---|---|
| Type | MP4 or MOV | Presigned POST condition on `Content-Type`. This checks the label, not the content |
| Size | 1 byte to 200 MB (estimate) | `content-length-range` in the POST policy |
| Duration | 10 minutes (estimate) | The registry entry's `duration_s`, read by the operator from the file. The application doesn't measure it |
| Audio | Needed | Transcribe. A file with no speech ends as `NO_SPEECH` or `TRANSCRIBE_FAILED` |
| Language choice | `hi_mixed` or `en` | `POST /jobs` validation |
| Registration | Exact SHA-256 match | `start_transcription` (§18, §19) |

### 4.3 Quality targets (all estimates; none measured)

| Quality | Target |
|---|---|
| Accuracy | Zero invented quantities, times, actions or quotes in the test set. This is a hard rule, not a percentage |
| Spoken quantities | Every form in Appendix A gives its expected result |
| Time to recipe | Under 5 minutes for a 5-minute video, with no crash |
| Crash recovery | No job waits for a person. A lost worker is picked up within about 12 minutes |
| Cost | About $0.10 per 10-minute job (§27) |

---

## 5. Architecture overview

### 5.1 System architecture

```mermaid
flowchart LR
  subgraph Browser
    UI["React app<br/>upload, progress, recipe"]
  end
  subgraph AWS
    AMP["Amplify Hosting<br/>static files"]
    API["Lambda: api<br/>Function URL"]
    S3[("S3, one private bucket<br/>uploads / sources /<br/>transcripts / work")]
    ST["Lambda:<br/>start_transcription"]
    TR["Amazon Transcribe"]
    BR["Lambda: build_recipe<br/>FFmpeg only for vision"]
    DB[("DynamoDB<br/>one table")]
    PS["Parameter Store<br/>control parameter, Gemini key"]
    SCH["EventBridge Scheduler<br/>every minute"]
    RJ["Lambda:<br/>recover_jobs"]
    CW["CloudWatch<br/>logs, 2 alarms"]
    SNS["SNS email"]
  end
  GEM["Google Gemini API<br/>via Strands, optional"]
  OP(["Operator<br/>by hand, AWS console"])

  AMP --> UI
  UI -->|"POST /jobs, GET, retry"| API
  UI -->|"presigned POST"| S3
  S3 -->|"presigned GET"| UI
  S3 -->|"uploads/ event"| ST
  ST -->|"StartTranscriptionJob"| TR
  TR -->|"reads sources/, writes transcripts/"| S3
  S3 -->|"transcripts/ event"| BR
  BR --> S3
  BR -.->|"IDs and text, or frames"| GEM
  API --> DB
  ST --> DB
  BR --> DB
  RJ --> DB
  SCH --> RJ
  RJ -->|"re-invoke"| ST
  RJ -->|"re-invoke"| BR
  RJ -->|"GetTranscriptionJob"| TR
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
  O->>P: Add the entry, turn jobs on
  U->>A: POST /jobs (demo code, size, type, language)
  A->>P: Is jobs on?
  A-->>U: job_id, job_token, presigned POST
  U->>S: Upload to uploads/
  S->>T: Event (may repeat)
  T->>S: Read and hash the upload
  T->>P: Read the control parameter
  alt Not registered, expired, used, or jobs off
    T->>S: Delete the upload
    T-->>U: FAILED, SOURCE_NOT_ALLOWED (seen by polling)
  else Registered and claimed for this job
    T->>S: Create-only copy to sources/, check SHA-256
    T->>P: Check again just before starting
    T->>X: Start the job on sources/
    X->>S: Write transcripts/{job}-{n}.json
    S->>B: Event (may repeat)
    B->>S: Write recipe.json built by code
    U->>A: GET /jobs/{id} now returns a recipe
    opt text_model is on
      B->>G: One request: sentence IDs and text
      B->>S: Replace recipe.json if the answer is valid
    end
    opt vision_model is on
      B->>G: One request per step, at most 6 steps
      B->>S: Write visuals.json
    end
    B->>A: Status DONE (through DynamoDB)
  end
```

### 5.3 The five ideas that hold it together

1. **The recipe exists before any model is called** (§11.5, §12).
2. **One admission check, in one place, before any content leaves our bucket** (§19).
3. **Every state change is a conditional write by the worker that holds the lease** (§15).
4. **Models return identifiers from closed sets.** Code owns all text, times and numbers (§12, §13, §14).
5. **One operator control parameter** holds the three switches and the list of registered files. It's read again before each outside call, and changing it needs no redeploy (§18).

### 5.4 Component evaluation

| Component | Why it's needed | If it fails | Something simpler? | Realistic in four days? |
|---|---|---|---|---|
| React + Amplify Hosting | The judges see this. Amplify serves static files over HTTPS | The page doesn't load. A local build and the recorded video remain | An S3 website: no HTTPS without CloudFront. Keep Amplify | Yes |
| Direct browser-to-S3 upload | Lambda can't take a 200 MB body | The upload fails; the user starts again | None | Yes |
| S3 | Video, transcript and recipe storage, and the two triggers | Nothing works | None | Yes |
| Transcribe | The core AWS AI service here. Gives timed words | `TRANSCRIBE_FAILED`, one retry, then the static sample | None within AWS | Yes; quality is the risk |
| FFmpeg | Frames for vision only | Visuals `unavailable` | **Removed from the speech path.** Cut with vision | Yes, if reached |
| Lambda (4) | Runs the code with no servers | Recovery re-invokes it | Fewer functions would put a public URL and an S3 trigger on the same role | Yes |
| DynamoDB | Job state, conditional writes, the daily counter | Requests fail; nothing proceeds | S3 objects as state: no conditional counters or scans | Yes |
| EventBridge Scheduler | Wakes recovery when nobody is watching | Stalled jobs stay stalled; an alarm fires | Recovery only on polling: fails when the tab is closed | Yes |
| CloudWatch | Logs and two alarms | Failures go unnoticed | Already present with Lambda | Yes |
| SNS | Alarm email | Alarms are visible only in the console | Watching the console. First item to drop if it costs time | Yes |
| Parameter Store | The control parameter and the Gemini key | Checks fail closed | Environment variables: need a redeploy to stop, and would expose the key | Yes |
| Gemini API | Groups sentences; reads frames | The code-built recipe stands | Leaving it off, which is a supported mode | Yes for text; vision only if time allows |
| Strands Agents | The chosen orchestration layer for the two agents | As Gemini | Direct SDK calls: fewer unknowns, but outside the agreed layer | Yes, with two single-turn agents |

### 5.5 What was simplified, and what that costs

| # | Removed | Why that's safe | Risk added | Lost | Delivery |
|---|---|---|---|---|---|
| S1 (CH2) | AI-written sentences and translations, the G-A to G-N checks, 73 grounding tests, template titles, the repair call | Unchecked wording can't appear, because the model writes none | None to accuracy | English sentences for readers who don't know Hindi. Fixed glosses help only partly | Large gain: the biggest single block of work is gone |
| S2 (CH1, CH12) | The external-video path: the open state of `AWS_RETENTION_GATE`, `PURGE_DEADLINE` in five functions, acquisition and permission records | There's no setting that lets an unregistered file through | None | No real-world evidence. The demo must say so | Large gain |
| S3 (CH3) | Counts, measurements, estimated quantities, intervals, promotion rules, free-text observations | Fewer kinds of claim; a closed list can't name something new | None | "About ½ cup, from a marked cup" | Large gain; vision becomes a 3-hour option |
| S4 (CH7, CH6) | CRC64NVME, the checksum fallback paths, `ffprobe`, the second download for hashing | One registered SHA-256 replaces them | A wrongly declared duration. The operator and the size limit bound it | Files up to 20 minutes | Gain |
| S5 (CH4, CH5) | One Lambda, two statuses, self-invocation, continuations | The removed statuses had no outside effect of their own | `api` can now both issue uploads and sign downloads | Finer progress labels | Gain |
| S6 (CH9) | Heartbeat item, custom metrics, one alarm, three-state UI status | The two alarms cover "didn't run" and "ran and failed" | A run that succeeds but skips a job isn't noticed by an alarm; the job deadline still ends it | A recovery-health notice | Gain |
| S7 (CH8) | `s3:ListBucket` on all roles | Code never needs to tell "missing" from "denied": both mean "don't proceed" | A wrong permission looks like a missing object. The smoke test catches it | Nothing | Small gain, and **tighter** security |
| S8 (CH10) | Per-IP counters, lockout, IP hashing | The demo code is random and long; a file works once; the daily cap stays | A flood costs Lambda requests | Per-visitor fairness | Gain |
| S9 | The per-job call reservation, kill-switch environment variables, cutoff margins, parallel vision | Single-use run markers bound calls more simply (§12.6) | None found | Speed of vision | Gain |

**Not removed:** the demo code, the job token, one role per function, the registry, the create-only frozen copy, leases, recovery, the spoken-quantity parser, the rule that cooking techniques are never merged, safe logging, and the manual purge.

---

## 6. AWS service responsibilities

| Service | Does | Doesn't do |
|---|---|---|
| Amplify Hosting | Serves the built frontend and the static sample recipe | Hold secrets, job data or AI calls |
| S3 | Stores objects, sends events for `uploads/` and `transcripts/*.json` | Decide anything. Its events can repeat (documented) |
| Lambda | Runs the four functions | Keep state between invocations |
| Transcribe | Turns `sources/{job}/video` into timed words | Report which object bytes it read (§20) |
| DynamoDB | Job items, single-use claims, the daily counter | Store transcripts, recipes or hashes of refused files |
| EventBridge Scheduler | Invokes `recover_jobs` every minute | Guarantee exactly one run. Recovery tolerates repeats |
| Parameter Store | Holds the control parameter (String) and the Gemini key (SecureString) | Get written by any Lambda |
| CloudWatch | Logs with 3-day retention; two alarms | Hold content, tokens or keys |
| SNS | Emails the two alarms to the developer | Anything else |
| IAM | One role per Lambda (§17.2) | Control calls to Google. Those are outbound HTTPS with a key |

**Not used:** Bedrock, SQS, Step Functions, DynamoDB Streams, API Gateway (a fallback only, if Function URLs are blocked), WAF, CloudFront, Cognito, Secrets Manager, VPC, S3 versioning, SageMaker.

---

## 7. Frontend architecture

React with Vite, hosted on Amplify. Three screens and no state library.

### 7.1 Upload
- Demo code (kept in `sessionStorage`), file picker, the question "What language does the cook mostly speak?" (*Hindi or Hindi–English* / *English*), and the limits.
- A plain notice: "This demo only processes test videos registered by its developer. Don't upload personal or family recordings: the file would be stored briefly before being refused."
- A link to the **sample recipe**, which needs no backend.

Browser checks are for convenience. Nothing depends on them.

### 7.2 Progress
- Polls `GET /jobs/{id}` every 5 seconds.
- Labels: *Waiting for upload → Checking the file → Listening to the cook → Writing the recipe → Looking at the frames → Ready.*
- **As soon as `recipe_ready` is true, the recipe is shown**, with "Still improving the step grouping" or "Still looking at the frames" while work continues.
- If `slow` is true: "This is taking longer than usual. Your progress is saved." It makes no claim about whether recovery is healthy.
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

**Job token:** where the browser keeps it is open (O42). The proposal is `sessionStorage`: it survives a reload, ends with the tab, and a script injected into the page could still read it.

---

## 8. Backend architecture

Python 3.13 (documented as an available runtime). Each handler is thin. The logic sits in plain modules that run locally on saved transcripts.

| Function | Trigger | Memory, timeout, lease (estimates) | Async retries | Job |
|---|---|---|---|---|
| `api` | Function URL | 256 MB, 10 s, none | — | `POST /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/retry`. Never invokes a function or calls Transcribe or Google |
| `start_transcription` | S3 `uploads/`; `recover_jobs` | 1024 MB, 180 s, 240 s | 2 (default) | Admission, frozen copy, Transcribe start |
| `build_recipe` | S3 `transcripts/*.json`; `recover_jobs` | 2048 MB, 600 s, 660 s | 0 | The code-built recipe, then optional text and vision runs |
| `recover_jobs` | Scheduler, every minute | 256 MB, 50 s, none | 0 | Finds stalled jobs, re-invokes, ends overdue ones |

**Modules** (proposed layout):

```
backend/
  template.yaml
  src/common/     jobstate.py  control.py  auth.py  validate.py  logsafe.py  keys.py
  src/api.py
  src/start_transcription.py     admission, freeze, start
  src/recover_jobs.py
  src/build_recipe/
    handler.py      stage control only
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

`control.py` is the only parser of the control parameter. `agents.py` has two entry points, `run_text_agent` and `run_vision_agent`. Each makes its own authorization check first (§12.4), so a stage, a retry or a test harness all get the same check.

---

## 9. Upload and storage flow

### 9.1 Storage layout (one private bucket)

| Prefix | Holds | Written by | Trigger | Lifecycle backstop |
|---|---|---|---|---|
| `uploads/{job}` | The file as uploaded | The browser, through one presigned POST | `start_transcription` | 1 day |
| `sources/{job}/video` | The frozen copy | `start_transcription` only | None | 5 days |
| `transcripts/{job}-{n}.json` | Transcribe's output, `n` = 1 or 2 | Transcribe, using `start_transcription`'s permissions (verify) | `build_recipe` | 5 days |
| `work/{job}/` | `recipe.json`, `visuals.json`, `frames/*.jpg` | `build_recipe` | None | 5 days |

Unfinished multipart uploads are aborted after 1 day. Versioning and replication are off.

### 9.2 Creating a job (`api`)

1. Check the body: at most 2 KB, exactly `file_size`, `content_type` and `language_mode`, no other field.
2. Compare the SHA-256 of `X-Demo-Code` with the stored hash, in constant time.
3. Read the control parameter. If it's unreadable, invalid, or `jobs` isn't `true`: `503 JOBS_DISABLED`.
4. Add one to the daily counter, on the condition that it's below 30. Otherwise `429 DAILY_LIMIT_REACHED`.
5. Write the job item as `CREATED`, with `expires_at` = now + 2 hours.
6. Return the job ID, the job token (256 random bits, stored only as a hash) and a presigned POST: one exact key, the size range, the content type, 10 minutes.

**The API can't see the file**, so it can't tell whether the file is registered.

### 9.3 Admitting and freezing the file (`start_transcription`)

Every run goes through these steps, whatever started it.

| Step | Action | If it doesn't hold |
|---|---|---|
| 1 | The key matches `uploads/{uuid}` exactly, and the job exists | Ignore the event |
| 2 | The job is `CREATED` or `UPLOADED`. From `CREATED`, read the upload's ETag; with no upload, exit without claiming. Claim the lease (§15.3). From `CREATED`: record `upload_etag`, set `UPLOADED`, `expires_at` = now + 5 days, `deadline_at` = now + 60 minutes | Lease held, or the job is past this stage: exit. If the job was refused or is already frozen, delete the stray upload |
| 3 | If `sources/{job}/video` already exists, go to step 7 | — |
| 4 | Read the upload with `IfMatch` = `upload_etag` and compute its SHA-256 | Changed since acceptance: `UPLOAD_CHANGED` |
| 5 | **Admission** (§19.3): read the control parameter; require `jobs` on and a valid entry with this SHA-256; claim the entry for this job | **Refuse:** set `FAILED / SOURCE_NOT_ALLOWED`, then delete the upload. No copy, no Transcribe |
| 6 | Copy to `sources/{job}/video` with `CopySourceIfMatch` = `upload_etag`, `IfNoneMatch` = `*`, and SHA-256 as the checksum algorithm | Upload changed: `UPLOAD_CHANGED`. Destination exists: step 7 |
| 7 | **The frozen object's SHA-256 must equal the hash of the entry this job claimed.** Use the checksum S3 reports if it's marked full-object; otherwise read the object and hash it. Record `source_etag`, `source_last_modified` and `source_sha256` | `SOURCE_MISMATCH` |
| 8 | **Just before starting:** read the control parameter again (same conditions), and `HeadObject` the source again (same three values) | As step 5 or 7. A frozen copy already made stays until the lifecycle rule or the purge, because no Lambda may delete from `sources/` |
| 9 | Start the Transcribe job `andaaz-{job}-{n}` on `sources/{job}/video` | The name already exists: it was started by an earlier run; go on. Other errors: handled error (§16.1) |
| 10 | Set `TRANSCRIBING`, release the lease, delete the upload | A failed delete is left to the lifecycle rule |

When a job ends as `UPLOAD_CHANGED` or `SOURCE_MISMATCH`, the upload is deleted as well. If recovery ends the job instead, the 1-day lifecycle rule removes it, because `recover_jobs` has no S3 access.

Errors while reading the control parameter, S3 or DynamoDB aren't refusals. They're handled errors: nothing starts, and the step is tried again up to three times.

**What has already happened when a file is refused:** S3 stored it, a Lambda read every byte, and it was then deleted. §19.2 says this plainly.

---

## 10. Transcription flow

| Setting | Value |
|---|---|
| Input | `sources/{job}/video` (MP4 or MOV) |
| Output | Our bucket, `transcripts/{job}-{n}.json`. Not Transcribe's own storage |
| Language, `en` | `en-IN` |
| Language, `hi_mixed` | Chosen on Day 1 by the trial below; held in `TRANSCRIBE_HI_MIXED_SETTING` |
| Documented limits | 2 GB, 8 hours, 250 jobs at once; job records kept 90 days (V10) |

**Day-1 language trial (1 hour).** Run one synthetic Hinglish clip through three settings: A `hi-IN`; B `en-IN`; C multi-language identification limited to `hi-IN` and `en-IN`. Compare each with the script the clip was made from. Pick the setting with the most spoken quantities right, then the most ingredient names right. Targets (estimates): 90% of quantities, 80% of ingredients. If none reaches them, keep the best one, say so in the demo, and lead with the English clip.

**On arrival,** `build_recipe` accepts a transcript only if the key's job and `n` match the job item and the `jobName` inside the file equals the recorded job name. (`jobName` appears in AWS's example output, not in a field definition: **verify**, V9.) It then repeats the source check of §9.3 step 8. A changed source ends the job as `SOURCE_MISMATCH`, because the transcript may not match the registered file.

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

## 12. Strands and Gemini integration

### 12.1 What the agents are for

| | Text agent | Vision agent |
|---|---|---|
| Stage | `SEGMENTING`, after the code-built recipe is saved | `ANALYZING_VISUALS` |
| Runs | At most 1 per job, ever | At most 1 per step, at most 6 steps, one after another |
| Input | A fixed prompt and lines of `u14: text` | A fixed prompt, one step's candidate list (§13.2) and up to 3 JPEG frames |
| Output | Lists of sentence IDs | Choices from closed lists, for frame IDs it was given |
| Tools | None, apart from the structured-output mechanism Strands creates | The same |
| Value added | Better step boundaries; tips and stories told apart from instructions | What a frame shows, in a fixed vocabulary |

Code keeps: state transitions, validation, timestamps, quotes, evidence links, quantities, file access, writes, retries, cost limits and completion. No agent sees a job ID, token, key, URL or S3 path, and none can call anything.

**Text agent answer:**

```json
{"steps": [["u3", "u4"], ["u5", "u7", "u8"]],
 "tips": ["u6"], "context": ["u1", "u2"], "chatter": ["u9"]}
```

The meaning of an ID comes only from the list it's in. The answer has no text, label, time or number.

### 12.2 Processing and authorization

```mermaid
flowchart TD
  A["recipe.json built by code is saved<br/>recipe_ready = true"] --> B{"text_model on, entry valid<br/>and claimed by this job,<br/>source unchanged?"}
  B -- no --> V
  B -- yes --> C{"Single-use marker text_run<br/>written just now?"}
  C -- "no, already used" --> V
  C -- yes --> D["One agent run, 75 s deadline"]
  D --> E{"Success and all<br/>code checks pass?"}
  E -- no --> V
  E -- yes --> F["Regroup, recompute, replace<br/>recipe.json: organized_by = model"]
  F --> V{"vision_model on, and same checks?"}
  V -- no --> Z["DONE"]
  V -- yes --> W["For each step, up to 6:<br/>check again, mark the step, one run"]
  W --> X{"Valid closed-list answer?"}
  X -- yes --> Y["Keep the frame readings"]
  X -- no --> N["Step: unavailable"]
  Y --> M{"More steps, and time left?"}
  N --> M
  M -- yes --> W
  M -- no --> S["Write visuals.json"]
  S --> Z
```

### 12.3 Configuration

| Setting | Value | Basis |
|---|---|---|
| Provider | `GeminiModel` from `strands.models.gemini`, package `strands-agents[gemini]` | Documented (V20) |
| Model | `TEXT_MODEL_ID`, `VISION_MODEL_ID`. No default. Suggested: `gemini-3.5-flash-lite` for both (O19) | Documented as stable, with text and image input, structured output and function calling (V14) |
| Client | Built by code for every run, `HttpOptions(timeout=60000, retry_options=HttpRetryOptions(attempts=1))` | Names read in source on 2026-12-14; effect untested (V24, V25) |
| Strands retries | `retry_strategy=None` | Documented (V22) |
| Structured-output attempts | `limits={"structured_output_attempts": 1}` | The parameter is documented; the value 1 isn't shown in an example (V21) |
| Call counter | A hook before each model call cancels a second call in the same run | Source read; untested (V23) |
| Run deadline | `asyncio.timeout`: 75 s for text, 60 s per vision step (estimates) | Python documentation (V26) |
| Start condition | At least 150 s left in the invocation for text, 90 s for a vision step | Estimate |
| Output limit | 4,096 tokens for text, 1,024 for vision (estimates). Thinking at the model's lowest level; field name (verify) | — |
| Input limit | Text agent skipped above 20,000 characters | Estimate. The model's documented limit is 1,048,576 tokens |
| Console output, telemetry, sessions | `callback_handler=None`; no telemetry extra; a new agent and client for each run | Documented (V27); (verify) that nothing prints |
| Versions | One exact `strands-agents` and one exact `google-genai` below 3.0.0, with hashes | The extra requires `<3.0.0` (V20) |
| Package | Function ZIP plus layers must stay under 250 MB unzipped. If not, a container image (10 GB limit) | Documented (V6); size unmeasured |

**How many requests does one run make?** One is intended. The documentation suggests Strands may *force* the structured-output tool with a further model call if the model first answers in plain text, and whether the hook sees that call is untested. **So the stated ceiling is 2 requests per run until test IT-10 measures it:** 2 for text and 12 for vision per job.

### 12.4 The check before every run

`run_text_agent` and `run_vision_agent` each do this first, in this order. Any "no" or any error means no run, no key read and no request.

1. Read the control parameter now. It parses; `jobs` and the agent's own switch are `true`.
2. The entry this job claimed is still in it, unexpired, with the same hash.
3. The claim item names this job.
4. `HeadObject` on the source returns the recorded ETag, `Last-Modified` and SHA-256.
5. Write the single-use marker: `text_run`, or this step's number in `vision_steps`, on the condition that it isn't there yet.
6. Only then read the Gemini key (cached in memory for the life of the execution environment) and build the client.

The marker is written **before** the call. If the worker dies mid-call, the run isn't repeated; the job keeps what it has.

### 12.5 Removing an entry, and stopping

| Action | What it stops | What it doesn't stop |
|---|---|---|
| Remove an entry, or let it expire | New Transcribe starts and new agent runs for that job, from their next check. A manual retry can't bring them back | A Transcribe job already running. An agent run already past its check: up to 2 requests and its deadline. Code-only work on a transcript we already hold |
| Set `text_model` or `vision_model` to `false` | New runs of that agent, for every job | A run already past its check |
| Set `jobs` to `false` | New jobs, Transcribe starts and agent runs | Work already started |
| Disable the Gemini key in Google's console | Requests Google receives after the change takes effect. It doesn't depend on our code | Requests already accepted. **How long disabling takes isn't documented** in the pages read (V17) |

**None of these is an immediate emergency stop.** The closest is: `jobs: false`, then disable the key, then set the reserved concurrency of `build_recipe` and `start_transcription` to 0. Even then, a request already sent can't be recalled.

- **Can an authorized run finish?** Yes.
- **Can a retry start after removal?** No. Each run checks again, and the run markers are single-use anyway.
- **Concurrent vision runs?** None within a job. Two different jobs can each have one run in progress.
- **Unverified:** whether a read straight after an edit returns the new value (V18); how the key's disabling propagates (V17); the hidden second request above (V21, V23).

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
| Model ID or key missing; authorization check fails; too little time | No run | Step `not_analyzed` |
| 400, 401, 402, 403, 404, 429, 5xx, connection error | Answer dropped | Step `unavailable`. On 401, 402, 403 or 429, the remaining steps are skipped |
| Timeout or run deadline | The same | Step `unavailable` |
| Invalid, truncated, filtered or empty answer | The same | Step `unavailable` |
| Any other exception | The same | Step `unavailable` |

None of these fails the job. Logs hold only the agent kind, the step number, a fixed outcome code, the HTTP status, the duration and token counts. Never a message, a body or a traceback: `google-genai` errors include the response body (source, 2026-12-14).

### 12.8 The API key

- Stored as a standard SecureString in Parameter Store, encrypted with `aws/ssm`. Typed in by hand in the AWS console. The template holds only its name.
- Read by `build_recipe` only. The role needs `ssm:GetParameter` on that parameter, and `kms:Decrypt` (documented, V19), limited to that parameter with the encryption-context condition **(verify)**.
- Never in an environment variable, the repository, a log, a prompt, the frontend or a command line. `GEMINI_API_KEY` and `GOOGLE_API_KEY` are never set.
- Restricted to the Gemini API, in a Google project on the paid tier with a small prepaid balance and no automatic top-up (O17). At a zero balance, all its requests stop with `402` (V16).
- **Rotation:** create a new key, replace the parameter value, force new execution environments by updating the function's configuration, check one run, then disable the old key.

---

## 13. Vision processing (optional)

Off by default. Started only if the core gate on Day 3 is passed (§26). It writes `visuals.json` and **never changes `recipe.json`**.

### 13.1 Frames
- Up to 6 steps: the first 6 that have at least one recognized action or ingredient.
- Up to 3 frames each: 1 s before the first sentence, the midpoint, and 2 s after the last one (clamped to the video and to the next step's start + 3 s).
- Code downloads `sources/{job}/video` with `IfMatch`, then runs FFmpeg once per frame with a 20 s timeout, scaled to 768 px wide. A missing or tiny file is marked `missing`. The FFmpeg build's licence is recorded and credited, as the event rules require.
- Frame times are the times code asked for. The true frame is within about one frame interval **(verify on the test file)**.

### 13.2 What the agent is asked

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

### 13.3 What code does with it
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
  UPLOADED --> TRANSCRIBING: admitted, frozen, job started
  UPLOADED --> FAILED: refused, changed, or attempts used up
  TRANSCRIBING --> SEGMENTING: matching transcript arrived
  TRANSCRIBING --> FAILED: Transcribe failed or timed out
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

### 15.2 Transitions and their owners

| From → to | Owner | Condition on the write |
|---|---|---|
| — → `CREATED` | `api` | The item doesn't exist |
| `CREATED` → `UPLOADED` | `start_transcription` | Status is `CREATED` |
| `UPLOADED` → `TRANSCRIBING` | `start_transcription` | Status, and lease owner is this run |
| `UPLOADED` → `FAILED` | `start_transcription`; `recover_jobs` when attempts or time are used up | Lease owner; for recovery, the lease has expired |
| `TRANSCRIBING` → `SEGMENTING` | `build_recipe` | Status is `TRANSCRIBING`; the transcript's job and number match |
| `TRANSCRIBING` → `FAILED` | `recover_jobs` (`GetTranscriptionJob` says failed, or the deadline passed) | Status is `TRANSCRIBING` |
| `SEGMENTING` → `ANALYZING_VISUALS` or `DONE` | `build_recipe`; `recover_jobs` to `DONE` if `recipe_ready` and attempts are used up | Lease owner, or lease expired |
| `SEGMENTING` → `FAILED` | `build_recipe` (no speech, or the source changed); `recover_jobs` if there's no recipe and attempts are used up | The same |
| `ANALYZING_VISUALS` → `DONE` | `build_recipe`; `recover_jobs` when attempts or time are used up | The same |
| `CREATED` → gone | DynamoDB TTL; `api` hides it once `expires_at` has passed | No upload within 2 hours |
| `FAILED` → an earlier stage | `api`, on `POST /retry` | `FAILED`, retryable, `manual_retries` = 0 |

A job never goes to `FAILED` once `recipe_ready` is true.

### 15.3 Leases
- Claiming: `SET lease_owner, lease_until = now + lease, attempts = attempts + 1`, only if the status matches, no live lease exists, `next_attempt_at` has passed and `attempts` < 3. If the condition fails, the run exits quietly.
- The lease is 60 s longer than the function's timeout, so a lease can't expire while its owner is still running (assuming Lambda enforces its timeout and clocks agree within 60 s).
- Finishing: the status changes only if `lease_owner` is this run. The same write clears the lease and resets `attempts`.
- `build_recipe` goes from `SEGMENTING` to `ANALYZING_VISUALS` in the same invocation, claiming a new lease. If it dies between the two, recovery continues.

### 15.4 DynamoDB items (one table, key `pk`)

| Item | Attributes |
|---|---|
| `job#{id}` | `status`, `token_hash`, `language_mode`, `created_at`, `updated_at`, `deadline_at`, `expires_at` (TTL); `lease_owner`, `lease_until`, `attempts`, `next_attempt_at`, `recovery_at`; `upload_etag`, `source_etag`, `source_last_modified`, `source_sha256`, `entry_id`; `transcribe_n`, `transcribe_job`; `recipe_ready`, `organized_by`, `text_run`, `vision_steps`, `visuals_status`; `error_code`, `failed_from`, `manual_retries` |
| `prov#{entry_id}` | `job_id`, `claimed_at`, `expires_at` |
| `quota#{date}` | `count`, `expires_at` |

No transcript, recipe, file name, IP address or hash of a refused file is stored.

---

## 16. Failure handling and recovery

### 16.1 Two kinds of failure
- **Handled error** (throttling, a storage error, an unreadable control parameter): release the lease, set `next_attempt_at` = now + 60 s × attempts, return normally. Recovery tries again.
- **Lost worker** (timeout, crash, out of memory): nothing is written. The lease expires, and recovery re-invokes the stage.

### 16.2 What `recover_jobs` does every minute
It scans job items that aren't `DONE` or `FAILED`, oldest first, stops after 40 s, and handles each one separately so that one bad item can't block the others. It skips a job it re-invoked in the last 2 minutes (`recovery_at`, a conditional write).

| Job | Action |
|---|---|
| `CREATED`, 3 minutes old, and again at 12 minutes | Re-invoke `start_transcription`, in case the S3 event was lost. It exits if there's no upload |
| `UPLOADED`, `SEGMENTING`, `ANALYZING_VISUALS` with no live lease and `next_attempt_at` passed | `attempts` < 3: re-invoke the owner. Otherwise end the stage as in §15.2 |
| `TRANSCRIBING` for over 2 minutes | `GetTranscriptionJob`: completed → invoke `build_recipe`; failed → `TRANSCRIBE_FAILED`; running → wait |
| Past `deadline_at` (60 minutes after acceptance) and no live lease | `DONE` if `recipe_ready`, otherwise `FAILED / TIMED_OUT` |

A re-invoked function repeats all its own checks. Recovery has no access to the control parameter, the key or S3, and can't approve anything.

### 16.3 Manual retry
One per job (Approved, B10), enforced by a conditional write on `manual_retries`. `api` only changes the item; recovery starts the work within about a minute.
- After `TRANSCRIBE_FAILED`: back to `UPLOADED`, with `transcribe_n` = 2. The frozen source is reused and admission is checked again. So a job can start **at most two** Transcribe jobs.
- After `TIMED_OUT` or `INTERNAL`: back to the stage in `failed_from`, with the same `transcribe_n`, so the same job name can't start twice.
- Refusals, changed uploads, mismatches and "no speech" aren't retryable.

### 16.4 Failure table

| # | Failure | Result |
|---|---|---|
| 1 | Duplicate or late S3 event | The status or lease condition fails; the run exits |
| 2 | Two invocations at once | One gets the lease; the other exits |
| 3 | Lost S3 event | Recovery finds the job at 3 or 12 minutes, or by asking Transcribe |
| 4 | Crash after the copy, before the Transcribe start | Re-run finds the copy, checks its hash, goes on |
| 5 | Crash after the Transcribe start, before the status write | The re-run gets "name already exists" and goes on. No second job |
| 6 | Transcribe fails | `FAILED / TRANSCRIBE_FAILED`, retryable once |
| 7 | Crash while building the recipe | Recovery re-runs it; the same input gives the same output |
| 8 | Crash during the text run | `text_run` is set, so no second run. The code-built recipe is already saved; recovery finishes the job |
| 9 | Crash during vision | Steps already marked aren't repeated. Unfinished ones are `unavailable` |
| 10 | Gemini down, slow, out of balance or rejecting the key | §12.7. The job ends `DONE` |
| 11 | Control parameter unreadable | No start, no model run; retried, then `FAILED / INTERNAL` if Transcribe hasn't started |
| 12 | Control parameter malformed | New jobs get `503`. Uploaded ones are refused |
| 13 | DynamoDB or S3 unavailable | Handled error, or the lease expires |
| 14 | Scheduler stopped | Jobs that don't crash still finish. Stalled ones wait; the alarm fires within about 10 minutes (estimate) |
| 15 | Everything in AWS is down during the demo | The static sample recipe and the recorded video |

### 16.5 Outside requests: who allows them, and what happens on failure

| Request | Allowed by | On failure |
|---|---|---|
| Browser → S3 upload | The presigned POST, after the demo code | Start again |
| `start_transcription` → Transcribe | Admission, checked again just before (§9.3) | Handled error, then `FAILED` |
| Transcribe → S3 | The caller's permissions (verify) | `TRANSCRIBE_FAILED` |
| `build_recipe` → Gemini | §12.4, before every run | The code-built recipe stands |
| Any function → Parameter Store | IAM on named parameters | Treated as "not allowed" or a handled error |
| CloudWatch → SNS | The topic policy | No email. The alarm still shows in the console |

---

## 17. Security and IAM

### 17.1 Access model
- **Demo code:** a random code of at least 24 characters, shared only with people who should create jobs. Only its SHA-256 is stored, through a NoEcho parameter.
- **Job token:** 256 random bits, returned once, stored only as a SHA-256. Needed to read a job, get media links or retry.
- A malformed ID, a malformed token, a missing job, a wrong token and an expired job all get the same `404`.
- Comparisons are constant-time. ID and token formats are checked before any database read.
- **This isn't user authentication.** Anyone with the token can see that job until it expires.

### 17.2 One role per function

| Role | Permission | Why |
|---|---|---|
| `api` | DynamoDB `GetItem`, `PutItem`, `UpdateItem` on the table | Jobs, the counter, retry |
| | `s3:PutObject` on `uploads/*` | A presigned POST carries the signer's rights |
| | `s3:GetObject` on `sources/*`, `work/*` | Recipe, frames, and the presigned video link |
| | `ssm:GetParameter` on the control parameter | `jobs` switch |
| `start_transcription` | DynamoDB `GetItem`, `PutItem`, `UpdateItem` | State and the single-use claim |
| | `s3:GetObject`, `s3:DeleteObject` on `uploads/*` | Hash, copy source, delete |
| | `s3:PutObject`, `s3:GetObject` on `sources/*` | Frozen copy; check it; Transcribe reads with the caller's rights (verify) |
| | `s3:PutObject` on `transcripts/*` | Transcribe writes with the caller's rights (verify) |
| | `transcribe:StartTranscriptionJob` | **The only role that has it** |
| | `ssm:GetParameter` on the control parameter | Admission |
| `build_recipe` | DynamoDB `GetItem`, `UpdateItem` | State and run markers |
| | `s3:GetObject` on `transcripts/*`, `sources/*`, `work/*`; `s3:PutObject` on `work/*` | Read inputs, write results |
| | `ssm:GetParameter` on the control parameter and the Gemini key; `kms:Decrypt` for the key | §12.4, §12.8 |
| `recover_jobs` | DynamoDB `Scan`, `GetItem`, `UpdateItem` | Find and end jobs |
| | `transcribe:GetTranscriptionJob` | Detect lost events and failures |
| | `lambda:InvokeFunction` on the two worker functions | Re-invoke |

Every role can also write its own log group. **No role has:** `s3:ListBucket`, any SSM write, `iam:*`, `s3:PutBucket*`, delete on `sources/`, `transcripts/` or `work/`, or a wildcard resource unless an action supports nothing narrower (Transcribe: verify).

**Two consequences to test on Day 1:**
- Without `s3:ListBucket`, S3 answers `403` instead of `404` for a missing object (documented, V3). Code treats both as "not available" and doesn't proceed.
- AWS's example policy for a Transcribe input bucket includes `s3:ListBucket` (V9). Whether a job started with the caller's permissions needs it is **(verify)**. If it does, add it to `start_transcription` only, limited to the `sources/` prefix, and record the change.

**Is this least privilege?** It's narrower than 3.2.5, but nobody has audited it. A compromised `start_transcription` or `build_recipe` role could still read every job's source, and `build_recipe` could send data anywhere, because a Lambda without a VPC has internet access.

### 17.3 Bucket
- Block Public Access on; SSE-S3; TLS-only bucket policy.
- CORS: the Amplify domain and `localhost`, for `POST` and `GET`.
- **`sources/*` statement:** deny `s3:PutObject` to every principal whose `aws:PrincipalArn` isn't `start_transcription`'s role. For an assumed role, that key holds the role's ARN (documented, V36). It guards against a later IAM mistake or a stray console write. An administrator can still change the policy. It doesn't block the operator's purge, because it doesn't cover deletes.
- **What it must not do:** require the `If-None-Match` header. AWS documents that a bucket policy which enforces conditional writes makes `CopyObject` fail with `501` (V2). Create-only is enforced by our request, not by the policy.
- If this statement breaks the copy on Day 1 and the cause isn't found in 30 minutes, leave it out and record that as an accepted risk. IAM already gives write access to one role.

### 17.4 Public endpoint
- One Function URL with `AuthType NONE`. Since October 2025, a new URL needs **both** `lambda:InvokeFunctionUrl` and `lambda:InvokeFunction` in the function's resource policy (documented, V7). Whether SAM adds both is **(verify)**.
- Bodies over 2 KB, unknown fields and wrong types are rejected.
- `Cache-Control: no-store` on every response.
- A flood still costs Lambda invocations. Daily job creation stays capped at 30.

### 17.5 Logging
- Allowed fields only: request ID, function, route, HTTP status, job ID, stage, attempt, duration, outcome code; for agents also the kind, step number, HTTP status and token counts.
- **Never:** raw events, headers, tokens, the demo code, presigned URLs, transcript text, prompts, model answers, the key, the control parameter's content, any SHA-256, or exception messages.
- Each handler catches everything at the top, logs the error type with a fixed code, and, where Lambda must see a failure, raises a new error with no original message attached. Whether the runtime can still print a sensitive traceback is tested by ST-09.

### 17.6 Secrets

| Secret | Where | Never |
|---|---|---|
| Gemini API key | Parameter Store SecureString | Environment, repository, logs, frontend |
| Demo code | With the developer. The hash goes in as a NoEcho parameter | Repository, video, README |
| Alarm email | NoEcho parameter | Repository |
| Job tokens | The browser, and a hash in DynamoDB | URLs, logs |
| AWS credentials | The developer's own profile or SSO | Repository, the Lambda package |

---

## 18. Synthetic provenance

### 18.1 What the registry proves

| | |
|---|---|
| **It proves** | That the bytes of this job equal the bytes of a file the operator registered, and that no other job used the entry |
| **It doesn't prove** | That the file is synthetic, that the operator inspected it, or that the right file was hashed |
| **The trust boundary** | The operator's inspection, and the operator's AWS console identity |

A hash, a signature or an AI detector wouldn't change this. A hash identifies bytes, a signature identifies who signed, and no detector is reliable enough to allow a file. None of them shows where the content came from.

**Synthetic** means: made by the developer for this project; not derived from any recording; no real person's voice, face or hands; no one else's footage, music or images, unless the licence allows this use and it's credited; nothing private.

### 18.2 Is Parameter Store the simplest defensible place?

| Option | Verdict |
|---|---|
| **Parameter Store String, edited by hand** | **Kept.** No Lambda can write it, it keeps versions, and a change needs no redeploy. The same parameter holds the switches |
| A list in the code or template | Simpler, but removal needs a redeploy, and running environments keep the old list |
| A DynamoDB item | The functions can write the table |
| A file in S3 | Works, but needs its own write protection |
| A checkbox or field sent by the browser | Controlled by the client. Never |

### 18.3 The control parameter

One standard String parameter. Documented limits: 4 KB and 100 versions (V18).

```json
{"v": 1,
 "jobs": false, "text_model": false, "vision_model": false,
 "entries": [
   {"id": "syn-01", "sha256": "<64 lowercase hex characters>",
    "duration_s": 312, "expires_at": 1797638400}]}
```

**Validation (strict).** Exactly these fields. `v` is 1. The three switches are JSON booleans. `id` is `syn-` and 1–32 characters of `a-z0-9-`, and is unique. `sha256` is 64 lowercase hex characters. `duration_s` is a whole number from 1 to 600. `expires_at` is whole seconds, later than now and at most 7 days ahead. **An entry that breaks the format makes the whole parameter invalid, and everything stops.** An entry that has only expired is ignored.

**Permissions.** `api`, `start_transcription` and `build_recipe` can read it. No Lambda role can write, delete or label it. Test ST-04 confirms that with the deployed roles.

### 18.4 One job per entry
Admission writes `prov#{entry_id}` with the job's ID, on the condition that the item doesn't exist. If it exists for the same job (a re-run), admission continues. If it belongs to another job, the file is refused. To run the same file again, add a new entry with a new ID.

`prov#` items carry an `expires_at` later than any entry's possible expiry (now + 14 days), so a deleted claim can't free an entry that's still valid.

### 18.5 Registering a file
One person does all of this, so the steps are ordered to make a mix-up unlikely.

1. **Make** the file in a folder used only for synthetic material. Note the tool, the script and every input, with licences.
2. **Export the final file.** Don't change, rename or convert it afterwards.
3. **Inspect that exact file.** Play it from start to end with sound. Check its metadata and duration. If any part of the §18.1 definition isn't clearly met, stop.
4. **Hash it twice with different tools** and compare the results by machine:

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath "<file>").Hash.ToLower()
```

```powershell
certutil -hashfile "<file>" SHA256
```

5. **Add the entry** in the AWS console: a new ID, the pasted hash, the duration rounded up, and an expiry no longer than the test needs. Save, reopen, copy the saved hash out, and compare it with step 4.
6. **Upload that same file** from that folder.
7. **Remove the entry** when the job has finished.

**Audit:** a private log outside the repository with the entry ID, date, how the file was made, "inspected: yes" and the result. No hashes in the log. The application logs only `admission:allow` or `admission:deny:<code>` and the parameter's version number. AWS keeps earlier parameter versions, which do contain the hashes; deleting the parameter at the purge removes them.

### 18.6 What each bad case does

| Case | Result |
|---|---|
| Parameter unreadable | Nothing new starts. Retried, then `INTERNAL` |
| Parameter malformed | `503` for new jobs; uploaded files refused |
| Entry expired or removed before admission | Refused |
| Entry expired or removed after admission | No new Transcribe start and no new agent run. Work on an existing transcript continues in code |
| Entry used by another job | Refused |
| File not registered | Refused |

### 18.7 If the wrong file is registered
Both gates let it through. Transcribe gets the audio. If the switches are on, Google gets the transcript text and up to 18 frames, and may keep them for up to 55 days. **Nothing detects this.** Then:
1. Set `jobs` to `false`, remove the entry, and disable the Gemini key.
2. Wait for running work to end, then run the purge (§21.5) for that job.
3. Write down what was sent, where and when. Google's copy can't be deleted by this project. Content that Transcribe stored can be raised with AWS Support (V11).
4. If it was someone else's material, tell them.

---

## 19. AWS retention gate

### 19.1 What replaces `AWS_RETENTION_GATE`

3.2.13 had a setting that could be `open` or `closed`. **This build has no open setting.** Every file must be registered, always. What remains is a **gate before Transcribe and Google**. It isn't a data-retention protection for AWS, and this document doesn't call it one.

Five separate things do the work:

| # | Part | Kind | What it covers | What it doesn't |
|---|---|---|---|---|
| 1 | **Policy:** no external, family or private recording is uploaded, at all, in this build | A rule people follow; a notice on the upload page | The moment before S3 | It can't be enforced by software |
| 2 | **Admission check:** registered, valid, unused, `jobs` on | Code in `start_transcription` | Transcribe, and everything after it | The S3 upload and the Lambda read |
| 3 | **What happens before a refusal** | A fact, not a control | — | S3 stores the file; a Lambda reads all of it into memory, a piece at a time |
| 4 | **Cleanup after a refusal** | Code: the upload is deleted at once, and again if the same form is reused | Our view of the object | S3's internal handling isn't visible to us. If the delete fails, the 1-day lifecycle rule is the backstop |
| 5 | **Lifecycle rules and the manual purge** | AWS settings and a runbook (§21) | Everything stored | Lifecycle is asynchronous. Only a checked purge counts |

### 19.2 What the gate doesn't do
- It **doesn't prevent the initial upload** to S3 or the Lambda read. An unregistered file is in our bucket until the check finishes: usually seconds, or longer if the event is late or the function is failing.
- It doesn't prove a file is synthetic (§18).
- It doesn't change what Transcribe or Google keep.
- Being "closed" doesn't make unverified processing safe. It only means no unregistered file goes further.

### 19.3 Fail-closed behavior by entry path

Every path reaches Transcribe through one function, and that function has one `StartTranscriptionJob` call, placed directly after the check.

| Path | What happens |
|---|---|
| S3 event | Full check |
| Direct invocation, with any payload | The payload can only name a job. Same check |
| Duplicate or replayed event | The job is past the stage, or leased: exit. If it isn't, the same check runs |
| Two invocations at once | One lease, one claim |
| Recovery | Re-invokes the same function. Recovery itself can't start Transcribe (no permission) |
| Manual retry | Same check. A removed or expired entry refuses it |
| Partial processing (copied, not started) | The check runs again just before the start |
| Failure inside the check | Nothing starts |
| Anything from the browser (fields, headers, metadata) | Never read for this decision |

### 19.4 Are synthetic videos subject to the same AWS retention?
**Yes.** AWS services treat them like any other content. Documentation (V11) says Transcribe "may temporarily store your content" to improve its models, that job records are kept 90 days, and that the AI opt-out is an Organizations policy. Whether the event account can apply that policy is unknown.

The difference is a **project** rule, not an AWS one: content that's synthetic and meant for publication does no harm if AWS keeps it. That holds only as far as the operator's inspection was right. **It's a decision for the user to accept (O33), not a fact to assume.** Until it's accepted, `jobs` stays `false`.

| Unknown | What to check | Evidence needed | Until then |
|---|---|---|---|
| Can this account apply the AI services opt-out? | The account's place in AWS Organizations; the opt-out policy page | A screenshot or CLI output showing the effective policy covering Transcribe | No external video. Synthetic only, if O33 is accepted |
| Does Transcribe keep audio or text outside our bucket, and for how long? | Transcribe data-protection pages; an AWS Support answer | A statement naming the service and the period | The same |
| Are S3 versioning, replication, DynamoDB recovery and backups off? | The bucket and table settings in the account | Recorded output from the account, not the template | `jobs` stays `false` |
| Is 3-day log retention set on every log group? | CloudWatch Logs in the account | Recorded output | `jobs` stays `false` |

### 19.5 External videos later
They need a new approved revision with at least: the first two rows above answered; written permission that covers AWS processing; a per-video deadline; a rehearsed purge; and a rule that their content never goes to Google, whose documentation describes 55-day retention (V15).

---

## 20. Source integrity

**Goal:** the bytes that were checked against the registry are the bytes Transcribe and the vision agent used.

### 20.1 What each mechanism shows

| Mechanism | Establishes | Can't establish |
|---|---|---|
| Presigned POST | One key, a size range, 10 minutes | That the file is sent once. The form can be reused until it expires |
| `upload_etag` with `IfMatch` and `CopySourceIfMatch` | The bytes hashed and the bytes copied are the same upload | Anything about the content |
| SHA-256 of the upload | Equality with the registered file | Origin |
| Create-only copy (`IfNoneMatch: *`) | Our code never replaces a frozen source | That another principal with write access doesn't |
| SHA-256 of the frozen object | The frozen bytes equal the registered file, at that moment | What happened later |
| ETag, `Last-Modified` and SHA-256, recorded, then compared before the start and after the transcript | No write is visible between those checks. S3 sets `Last-Modified` itself, so swapping the object and putting it back would normally show (V1) | A swap and restore within the same second as the recorded time, as `HeadObject` reports whole seconds (verify). Changes hidden by someone who can also edit our records |
| Transcribe job name, stored and compared | The transcript came from the job we started on that S3 key | **Which bytes that job read.** The API has no field for a version, ETag or checksum (V8) |
| Bucket policy on `sources/*` | Other roles can't write there | Administrators can change it |

### 20.2 What may be claimed
> The frozen object matched the registered file before Transcribe started and after it finished, and no change was visible in between.

**What may not be claimed:** that Transcribe's exact input is proven. It's an inference from the checks above and from who can write to the prefix.

### 20.3 Race conditions left

| Race | Outcome |
|---|---|
| The upload is replaced while it's being hashed | `IfMatch` fails: `UPLOAD_CHANGED` |
| The upload is replaced between hashing and copying | `CopySourceIfMatch` fails: `UPLOAD_CHANGED` |
| Two runs copy at once | The second gets `412` (or `409`) and checks the existing copy |
| The form is reused after acceptance | `uploads/` changes; `sources/` doesn't. The stray upload is deleted |
| An administrator or a compromised `start_transcription` role swaps the source during transcription | Usually detected afterwards, and then no recipe and no model call. Transcribe has already processed the swapped file. A compromised role could also hide it |

**Is the rest acceptable?** Yes, for this event (proposed, O36): one operator, synthetic content, and the only actors who could exploit it already control the AWS account or a Lambda role. It wouldn't be acceptable for other people's recordings without more work.

---

## 21. Privacy and retention

### 21.1 Rules
1. This build holds synthetic, publishable material only.
2. **Everything is purged within seven days anyway (proposed, O35).** The clock starts when the first video is uploaded to the deployed stack; that time is written down by the operator. The **cutoff** is day 6. The purge starts then and must be checked by day 7. With a first upload on 17 December, that's the 23rd and 24th.
3. For an external video, if a later revision allows one, the clock starts when the file is **obtained**, not uploaded (Approved, U1).
4. Public material (repository, video, README, writeup) contains only synthetic content. It isn't purged.

### 21.2 Lifecycle of stored data

```mermaid
flowchart TD
  A["First upload: write down T0"] --> B["uploads/"]
  B -->|"refused, or frozen"| D1["Deleted by code at once<br/>backstop: 1 day"]
  B -->|"registered"| C["sources/, transcripts/, work/"]
  C --> L["Lifecycle backstop: 5 days,<br/>then removed asynchronously"]
  A --> J["Job items, claims"]
  J --> K["Hidden after expires_at;<br/>TTL deletes within a few days"]
  A --> G["Logs: 3-day retention,<br/>deleted later by AWS"]
  A --> T["Transcribe job records:<br/>90 days unless deleted"]
  C -.->|"only if models are on"| X["Google: up to 55 days.<br/>We can't delete it"]
  D1 --> P
  L --> P
  K --> P
  G --> P
  T --> P["Manual purge: starts day 6,<br/>checked by day 7"]
  P --> V{"Every check passes?"}
  V -- yes --> E["Record: date, counts, pass"]
  V -- no --> F["Fix and repeat. If day 7 passes,<br/>record a miss"]
```

### 21.3 Every store, and who can delete it

| Data | Where | App deletes | AWS deletes by itself (late) | Separate operation in the purge | Can't be deleted by us |
|---|---|---|---|---|---|
| Original upload | `uploads/` | Yes, on refusal or after the freeze | 1-day rule | Check | |
| Frozen source | `sources/` | No | 5-day rule | Yes | |
| Transcript | `transcripts/` | No | 5-day rule | Yes | |
| Recipe, visuals, frames | `work/` | No | 5-day rule | Yes | |
| Unfinished multipart uploads | S3 | No | 1-day rule | Yes. The presigned POST doesn't create them; the console can | |
| Object versions, replicas | Should not exist | — | — | Check that both are off | |
| `/tmp` in Lambda (frames, video for vision) | Lambda | Yes, at the end of each run | With the environment | — | We can't inspect AWS's side |
| Job items, claims, counters | DynamoDB | No | TTL, within a few days | Yes: delete the table | |
| Table backups | Should not exist | — | — | Check recovery and backups are off | |
| Logs | CloudWatch | No | 3 days, then later | Yes: delete the log groups | |
| Transcribe jobs | Transcribe | No | 90 days | Yes: `DeleteTranscriptionJob`. The page doesn't say what it does to the output in our bucket, so that's deleted separately | Content AWS keeps for service improvement |
| Control parameter and its versions | Parameter Store | No | No | Yes | |
| Gemini key | Parameter Store and Google | No | No | Yes: delete the parameter and the key | |
| Text and frames sent to Gemini | Google | No | — | — | **Yes: up to 55 days for abuse monitoring** |
| Google AI Studio logs | Google | No | 7 to 55 days, by setting | Turned off before the first call | |
| Account activity records | CloudTrail event history | No | 90 days | — | Yes. Metadata only |
| Local files, browser cache, downloads | The developer's computer | No | No | Yes | |
| Permission records | None in this build | — | — | — | Synthetic inputs' licences are kept with the project |

### 21.4 Google
Read in Google's documentation on 2026-12-14 and 2026-12-16 (V15, V16); its practice can't be checked.
- Paid tier: prompts and responses aren't used to improve products. They're logged for a limited time to detect abuse; the usage-policies page says 55 days. Data may be cached in any country.
- Free tier: content may be used to improve products. **Not used here.**
- AI Studio logging is on by default for projects created since 26 October 2026. It must be turned off before the first call.
- Users must be 18 or older.
- What Google gets from this build: sentence IDs and text, candidate lists, and JPEG frames from registered files. Never job IDs, tokens, URLs or timestamps.

### 21.5 The purge (manual; never rehearsed)

| # | Do | Passes when |
|---|---|---|
| 1 | Set `jobs`, `text_model` and `vision_model` to `false`. Wait until no job is running, or 15 minutes | No Transcribe job in progress; no live lease |
| 2 | Disable the Scheduler schedule. Delete every object under the four prefixes; abort multipart uploads | Object and multipart listings are empty; versioning was never enabled |
| 3 | Delete every Transcribe job named `andaaz-…`, and any custom vocabulary | Listings are empty |
| 4 | Check that the table has no backups and recovery is off. Delete the stack | The stack and table are gone |
| 5 | Delete the log groups of all four functions | Listing is empty |
| 6 | Delete the control parameter and the key parameter. Delete the Gemini key in Google's console | Both parameters are gone; the key is gone |
| 7 | Delete local copies, downloads and browser site data, except the synthetic fixtures kept on purpose | Looked in each place |
| 8 | Write the record: date, time, each row's count, pass or fail. No job IDs, hashes or content | Complete |

Rows 1–5 pass only if every check was made. "Not listed any more" is the evidence available; deletion inside AWS can't be observed.

**Rehearsal** (45 minutes, Day 4): on the deployed stack, run rows 1–3 for one synthetic job while a second one stays, and check that only the first is gone. Then do the remaining rows after submission. Until then the purge is *specified*, not *executed*.

**After the purge** the live app no longer works. The rules say there's no live demo in judging. The static sample recipe on Amplify can stay, because it's synthetic.

---

## 22. Monitoring and alerting

| Alarm | Metric (built in) | Fires when | Means |
|---|---|---|---|
| `RecoveryNotRunning` | Lambda `Invocations` of `recover_jobs` | Fewer than 1 in 5 minutes, twice in a row. **Missing data counts as breaching** (documented option, V13) | The schedule stopped |
| `WorkerErrors` | Lambda `Errors`, summed over the three background functions | 1 or more in 5 minutes | A function threw or timed out |

Both go to one SNS topic with one email subscription, which must be confirmed by hand.

**What isn't alarmed:** handled errors, refusals, degraded AI, slow jobs, cost. They're visible in logs and in the job's status. An AWS Budget alert is a late backstop, not a guard.

**Deployment check:** the schedule is enabled, the email is confirmed, and one drill (disable the schedule, wait for the email, enable it) has been done. Nobody watches outside the event.

---

## 23. API and data schemas

All responses are JSON with `Cache-Control: no-store`. Errors: `{"error": {"code": "…", "message": "…"}}`.

### 23.1 `POST /jobs`
- Headers: `Content-Type: application/json`, `X-Demo-Code`.
- Body: `{"file_size": 41233715, "content_type": "video/mp4", "language_mode": "hi_mixed"}`. Types: integer 1–209,715,200; `video/mp4` or `video/quicktime`; `hi_mixed` or `en`.
- `201`: `{"job_id": "<uuid>", "job_token": "<43 characters>", "upload": {"url": "…", "fields": {…}, "expires_in": 600}}`
- Errors: `400 INVALID_REQUEST`, `401 BAD_DEMO_CODE`, `413 FILE_TOO_LARGE`, `415 UNSUPPORTED_TYPE`, `429 DAILY_LIMIT_REACHED`, `503 JOBS_DISABLED`.

### 23.2 `GET /jobs/{id}`
- Header: `Authorization: Bearer <job_token>`.
- `200`:

```json
{"job_id": "…", "status": "ANALYZING_VISUALS", "stage_label": "Looking at the frames",
 "recipe_ready": true, "organized_by": "model", "visuals_status": null,
 "slow": false, "updated_at": 1797555000,
 "error": null,
 "recipe": { "schema_version": 5 },
 "visuals": null,
 "media": {"video_url": "…", "frame_urls": {}, "expires_in": 3600}}
```

- `recipe` and `media` appear once `recipe_ready` is true; `visuals` when the status is `DONE` and vision ran. `slow` is true when a job that isn't finished hasn't changed for 12 minutes (estimate).
- On failure: `"error": {"code": "…", "message": "…", "retryable": true}`.
- Errors: `404 NOT_FOUND` for every bad ID, bad token, missing job or expired job.

### 23.3 `POST /jobs/{id}/retry`
- `202` when scheduled. `409 NOT_RETRYABLE`, `409 RETRY_LIMIT_REACHED`, `404 NOT_FOUND`.

**Job error codes**

| Code | Retryable | Message |
|---|---|---|
| `SOURCE_NOT_ALLOWED` | No | This demo only processes registered test videos. This file can't be processed. |
| `UPLOAD_CHANGED` | No | The file changed during upload. Please start again. |
| `SOURCE_MISMATCH` | No | Something went wrong preparing the video. Please start again. |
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

### 23.5 `visuals.json`

```json
{"status": "partial",
 "steps": [
   {"n": 3, "status": "analyzed", "frames": [
     {"id": "s3-f1", "t": 82.4, "file": "ok", "confidence": "medium",
      "checks": [{"item": "ghee", "seen": "seen"}],
      "appearance": ["melted"], "unnamed_item": false}]},
   {"n": 4, "status": "unavailable", "reason": "model_timeout", "frames": []}]}
```

`status`: `ok`, `partial` or `unavailable`. A step is `analyzed`, `unavailable` or `not_analyzed`.

### 23.6 Background events
`start_transcription` accepts an S3 event or `{"job_id"}`. `build_recipe` accepts an S3 event or `{"job_id"}`. Anything else is ignored. The job item, not the event, decides what happens.

---

## 24. Testing strategy

**No test below has been written or run.** "Needed" means needed before the demo. "AWS" means a real deployed stack. Costs are estimates.

### A. Unit tests (offline, free)

| ID | Objective | Preconditions | Procedure | Expected result | Needed | AWS | Cost |
|---|---|---|---|---|---|---|---|
| UT-01 | Spoken quantities | Appendix A table as test data | Run every variant | Each gives its row's result. No vague form gives a number | Yes | No | None |
| UT-02 | Utterances keep text and times | Saved synthetic transcript | Split; compare with the source words | Text identical; every time copied; nothing dropped | Yes | No | None |
| UT-03 | Lexicon safety | Appendix B data | Check the table | Each form has one action ID; the five kept verbs have no gloss; no gloss belongs to two IDs | Yes | No | None |
| UT-04 | Caution cues | "Don't add water", "paani mat daalo", "agar chaho to mirchi daal do", "jab tak gal na jaaye" | Organize | First three: no gloss, ingredient or amount; listed in *Needs checking*. Last: *Done when* is stated | Yes | No | None |
| UT-05 | Attaching amounts | "2 cups of milk and sugar"; "salt and a little water" | Organize | Milk 2 cups; sugar not stated; water "a little"; salt not stated | Yes | No | None |
| UT-06 | Vague wording | "Add some salt. Cook until done." | Organize | Salt *some*, no number; *Done when* "until done"; *Time* not stated | Yes | No | None |
| UT-07 | Low confidence | An amount with word confidence 0.4 | Organize | `ambiguous`; no number; flagged | Yes | No | None |
| UT-08 | Code-built recipe always works | Empty, one-word, punctuation-free and all-unknown transcripts | Organize | Valid `recipe.json`, or `NO_SPEECH` for the empty one | Yes | No | None |
| UT-09 | Same input, same output | One transcript | Run twice | Identical files | Yes | No | None |
| UT-10 | Save-time checks | A recipe with a changed quote, a changed time, an unknown ID, a number with no parse | Validate | Each rejected; the plain form is saved | Yes | No | None |
| UT-11 | Control parameter parsing | Valid; unknown field; string instead of boolean; 63-character hash; duplicate ID; 8-day expiry; expired entry | Parse | Only the valid one and the expired-entry one parse; the expired entry is ignored | Yes | No | None |
| UT-12 | Text answer checks | Unknown ID; repeated ID; empty step; extra field; interleaved steps; an instruction put in `chatter` | Check | First five: whole answer dropped. Last: accepted, and listed in *Needs checking* | If the agent ships | No | None |
| UT-13 | Vision answer checks | Unknown frame, item or value; a text field; low confidence | Check | Step `unavailable` for the first four; low confidence dropped | If vision ships | No | None |
| UT-14 | Request validation | Bad sizes, types, extra fields, long bodies | Call the validator | The right error code each time | Yes | No | None |

### B. Integration tests

| ID | Objective | Preconditions | Procedure | Expected result | Needed | AWS | Cost |
|---|---|---|---|---|---|---|---|
| IT-01 | Upload and admission | Stack; one registered file | Create a job, upload | `sources/` object with the registered SHA-256; one Transcribe job; upload deleted | Yes | Yes | About $0.03 |
| IT-02 | S3 reports a full-object SHA-256 after the copy | As IT-01 | `HeadObject` with checksum mode | SHA-256 present and marked full-object. If not, the read-and-hash path is used and recorded | Yes | Yes | None |
| IT-03 | Transcribe with these roles | No `s3:ListBucket` | As IT-01 | Job completes and writes to `transcripts/`. If it fails, apply §17.2 | Yes | Yes | About $0.03 |
| IT-04 | Transcript contents | IT-03 | Inspect the JSON | Word times, confidences, `jobName`; note whether Hindi has punctuation | Yes | Yes | None |
| IT-05 | Language settings | One synthetic Hinglish clip with its script | Settings A, B, C | A setting is chosen and the result recorded | Yes | Yes | About $0.10 |
| IT-06 | Function URL | Deployed `api` | Call from the Amplify page and from another origin | Works from the page; CORS blocks the other | Yes | Yes | None |
| IT-07 | Largest allowed file | A synthetic file near 200 MB | Upload | Hash, copy and start finish well inside 180 s | Yes | Yes | About $0.06 |
| IT-08 | Agents against a stub | A local stub server in place of Gemini | Valid answer; text only; invalid; 429; 503; 401; stalled stream; truncated | The §12.7 outcome each time | If the agent ships | No | None |
| IT-09 | Package size and start-up | Built package | Measure; one cold start | Under 250 MB unzipped, or a container image | If the agent ships | Yes | None |
| IT-10 | Requests per run | IT-08's stub counting requests | Each case | Never more than 2; record whether it's always 1 | If the agent ships | No | None |
| IT-11 | Live text run | Gemini set up; registered synthetic Hinglish transcript | One run with the deployed role | Valid answer; token counts recorded; requests compared with Google's count if shown | If the agent ships | Yes | Under $0.02 |
| IT-12 | Live vision run | As IT-11, vision on | One step | Valid answer for the given frames | If vision ships | Yes | Under $0.01 |

### C. Security tests

| ID | Objective | Preconditions | Procedure | Expected result | Needed | AWS | Cost |
|---|---|---|---|---|---|---|---|
| ST-01 | Unregistered file never reaches Transcribe | Stack; an unregistered synthetic stand-in | Upload; replay the event; invoke directly; let recovery run | `SOURCE_NOT_ALLOWED` each time; upload gone; no Transcribe job; no request to Google | Yes | Yes | None |
| ST-02 | Entry states | Expired, removed, used and malformed entries; unreadable parameter | Upload or re-run for each | The §18.6 result | Yes | Offline with stubs; one case on AWS | None |
| ST-03 | Client claims ignored | Unregistered file | Send a `synthetic` field, header and form field | `400`, ignored, or rejected by S3; never allowed | Yes | Yes | None |
| ST-04 | Roles can't write the control parameter or foreign prefixes | Deployed roles | IAM policy simulation, and one denied call per role | Denied | Yes | Yes | None |
| ST-05 | Tokens and IDs | Two jobs | Wrong token, other job's token, malformed, expired, missing | The same `404` body each time | Yes | Yes | None |
| ST-06 | Demo code and cap | Counter set near the cap | Wrong code; 31st job | `401`; `429` | Yes | Yes | None |
| ST-07 | Key stays hidden | A marker key and a stub | Force every failure; search logs, environment and frontend build | The marker appears only in the request header | If the agent ships | No | None |
| ST-08 | Removal during a run | Stub that waits | Remove the entry mid-run | The run finishes; no later run starts | If the agent ships | No | None |
| ST-09 | No content in logs | Marker text in the transcript and errors | Force failures, including an unhandled one | No marker in any log line | Yes | One case on AWS | None |
| ST-10 | Nothing secret in the repository | Before the first push and each later one | Search staged files and history | No key, code, token, email or account ID | Yes | No | None |
| ST-11 | Bucket is private | Stack | Anonymous GET; plain HTTP; write to `sources/` as another role | All denied; the normal copy works | Yes | Yes | None |

### D. Failure and recovery tests

| ID | Objective | Preconditions | Procedure | Expected result | Needed | AWS | Cost |
|---|---|---|---|---|---|---|---|
| FR-01 | Duplicate and simultaneous events | Stack | Send the same event twice at once | One copy, one Transcribe job | Yes | Yes | About $0.03 |
| FR-02 | Upload replaced | Stub S3 that can change an object between calls | Replace before the hash, between hash and copy, and after acceptance | `UPLOAD_CHANGED`, `UPLOAD_CHANGED`, no effect | Yes | Offline with stubs | None |
| FR-03 | Source swapped and restored | Admin access in a test job | Swap `sources/` after the start; restore it; let the transcript arrive | `SOURCE_MISMATCH`; no recipe; no model call. Transcribe did run | No | Yes | About $0.03 |
| FR-04 | Crash after the copy, and after the start | Crash switch | Crash at each point | Recovery continues; still one Transcribe job | Yes | Yes | About $0.03 |
| FR-05 | Crash during `SEGMENTING` with no browser open | Crash switch | Crash; wait | `DONE` within about 12 minutes | Yes | Yes | None |
| FR-06 | Lost S3 event | Notification removed | Upload | Recovery starts the job | No | Yes | About $0.03 |
| FR-07 | Transcribe failure and the one retry | A file with no valid audio, registered | Upload; retry; retry again | `TRANSCRIBE_FAILED`; second job; `RETRY_LIMIT_REACHED` | Yes | Yes | About $0.01 |
| FR-08 | One bad item doesn't block recovery | Stub table with a malformed item | Run recovery | Others are handled | Yes | No | None |
| FR-09 | AI failure keeps the recipe | Stub that fails, and one that crashes the worker | Run | `DONE`, `organized_by: "code"`, same recipe; `text_run` used once | If the agent ships | No | None |
| FR-10 | Alarm drill | Stack, confirmed email | Disable the schedule; wait; enable | Email arrives; alarm clears | Yes | Yes | None |
| FR-11 | Purge rehearsal | Two finished synthetic jobs | §21.5 rows 1–3 for one | Only that job's data is gone | Yes | Yes | None |

### E. End-to-end tests

| ID | Objective | Preconditions | Procedure | Expected result | Needed | AWS | Cost |
|---|---|---|---|---|---|---|---|
| E2E-01 | English video, AI off | Registered synthetic clip; switches off | Browser, start to finish | Recipe matches the script; every quote and time checked by hand; *Hear it* plays the right words | Yes | Yes | About $0.03 |
| E2E-02 | Hinglish video, AI off | As above | As above | No invented item; kept verbs unchanged; amounts as Appendix A | Yes | Yes | About $0.03 |
| E2E-03 | AI text grouping | `text_model` on | As above | Grouped by AI, labelled so; all quotes and times unchanged from E2E-02 | If the agent ships | Yes | About $0.05 |
| E2E-04 | Vision | `vision_model` on | As above | Readings beside frames; `recipe.json` unchanged by vision | If vision ships | Yes | About $0.08 |
| E2E-05 | AI broken during the demo | A disabled test key | As E2E-03 | `DONE` with the code-built recipe | If the agent ships | Yes | About $0.03 |
| E2E-06 | Demo repeatability | Final build | The demo path three times in a row | Works three times | Yes | Yes | About $0.10 |
| E2E-07 | Minimum demo | Backend switched off | Open the sample recipe | Full recipe screen works from static files | Yes | No | None |

FR-03 and FR-06 aren't in the day plan; run them only if time is left. Tests marked "Yes" aren't cut. If one can't be run, the submission says so.

---

## 25. Deployment strategy

**Nothing is deployed before 17 December, 8 AM IST, and not before the user says to start.**

### 25.1 Contents of the SAM template
One stack: the bucket with its policy, lifecycle, CORS and notifications; the table with TTL; four functions, roles and log groups (3-day retention); the Function URL with both permissions; the schedule; two alarms; the SNS topic and subscription.

Parameters: `DemoCodeSha256`, `AlarmEmail` (both NoEcho), `AllowedOrigins`, `TranscribeHiMixedSetting`, `TextModelId`, `VisionModelId`, `ControlParameterName`, `GeminiKeyParameterName`. The two SSM parameters are created by hand, and the template never holds their values.

Known traps: the bucket, its notifications and the function permissions can form a circular reference, so names are built with `!Sub` from a fixed prefix **(verify while building)**.

### 25.2 Order
1. Account checks (§26, Day 1).
2. Create the control parameter with every switch `false` and no entries.
3. `sam build`, then `sam deploy --guided`.
4. Record the settings listed in §19.4 from the live account.
5. Confirm the SNS email. Check that the schedule is enabled.
6. Run ST-01 with an unregistered stand-in. This needs `jobs: true` with no entries, so nothing can pass.
7. Register the first synthetic file and run IT-01.
8. Deploy the frontend on Amplify; put its domain in `AllowedOrigins`; redeploy.
9. Gemini, only after the core works: project, paid tier, small balance, logging off, restricted key, key parameter, model IDs, stub tests, then `text_model: true`.

### 25.3 Rollback
Redeploy the last good commit. Switches off first. Job data stays readable, because the schema doesn't change during the event.

### 25.4 What blocks turning things on

| Switch | Blocked until |
|---|---|
| `jobs` for a registered file | O33 accepted; §19.4 rows 3 and 4 recorded; ST-01 and ST-04 pass |
| `text_model` | O17 and O19 decided; Google logging off; UT-12, IT-08, IT-09, IT-10, ST-07, ST-08, FR-09 pass |
| `vision_model` | All of the above, plus UT-13, and the Day-3 core gate passed |

---

## 26. Four-day implementation plan

**Basis:** one person, about 10 working hours a day, 17 December 8 AM to 20 December midnight IST. All times are estimates. Each day keeps a buffer, and each day ends with a gate. **If a gate isn't met, the next day finishes it and something later is cut. Hours aren't added.**

### 26.1 Before the event (no project code)
- Decide §31, at least O31–O34 and O9.
- **Make two synthetic test videos** of 2–5 minutes, one English and one Hinglish, with their scripts (O9). Use winter dishes (O44). Without them there's no demo. This is test data, not code.
- Re-read the event rules. Ask the organizers about pre-event design documents (O7).
- Check that the AWS account works and which Region has every service.

### 26.2 Day 1 · Thursday 17: a registered video becomes a transcript

| | |
|---|---|
| Deliverables | Deployed stack; `api` create and read; admission, freeze and Transcribe start; a transcript in S3 |
| Depends on | O33 accepted; synthetic clips; account access |
| Tasks | Account checks: Function URL, role creation, Parameter Store, Transcribe, concurrency (1 h) · SAM base (2 h) · `api` create and read, token, cap (1.5 h) · `control.py`, admission, freeze, start (2.5 h) · language trial (1 h) · deployed checks (1 h) |
| Verify | UT-11, UT-14, ST-01, ST-02, ST-03, ST-04, ST-05, IT-01 to IT-05, FR-01 |
| Accept when | The registered clip gives exactly one transcript. The unregistered stand-in is refused, with no Transcribe job |
| Time | 9 h + 1 h buffer |
| Risks | Function URL or role creation blocked; Transcribe needs `s3:ListBucket`; poor Hinglish |
| Cut first | The `sources/*` policy statement (after 30 minutes); language setting C |

### 26.3 Day 2 · Friday 18: the transcript becomes a recipe, and nothing gets stuck

| | |
|---|---|
| Deliverables | The code-built recipe; `build_recipe` to `DONE`; recovery; alarms |
| Depends on | Day-1 gate, or a hand-written synthetic transcript if it slipped |
| Tasks | Utterances (1 h) · parser with Appendix A (2.5 h) · lexicon and organizer (2 h) · `build_recipe`, save-time checks, leases (1.5 h) · `recover_jobs`, schedule, alarms (1.5 h) · crash tests (0.5 h) |
| Verify | UT-01 to UT-10, FR-02, FR-04, FR-05, FR-07, FR-08, ST-09 |
| Accept when | Upload to `DONE` works from the command line for both clips. A crashed job finishes with nobody watching |
| Time | 9 h + 1 h buffer |
| Risks | Hindi without punctuation; lexicon gaps; lease bugs |
| Cut first | Rare parser forms (they become `ambiguous`); the SNS email |

### 26.4 Day 3 · Saturday 19: the recipe in the browser, then the AI

| | |
|---|---|
| Deliverables | The web app; the sample recipe; then the text agent |
| Depends on | Day-2 gate. For the agent: the Gemini setup (O17, O19) |
| Tasks | Upload, progress and recipe screens (4.5 h) · Amplify (0.5 h) · sample recipe (0.5 h) · **core gate, 14:00** · package measurement, `agents.py`, answer checks, stub tests (2.5 h) · live run (0.5 h) |
| Verify | E2E-01, E2E-02, E2E-07, IT-06, IT-07; then UT-12, IT-08 to IT-11, ST-07, ST-08, FR-09, E2E-03 |
| **Core gate** | Both clips give a correct recipe in the browser, with evidence, AI off |
| Accept when | Core gate met. The agent either passes its tests or stays off |
| Time | 8.5 h + 1.5 h buffer |
| Risks | Interface work overruns; Strands package size; SDK behavior differs from the documentation |
| Cut first | The text agent, if the core gate isn't met by 18:00. Then *Other things the cook said* as a separate panel |

### 26.5 Day 4 · Sunday 20: prove it, record it, submit it

| | |
|---|---|
| Deliverables | Passing final tests; the video; README; submission |
| Depends on | Core gate |
| Tasks | Deployed security and failure tests (1.5 h) · purge rehearsal (0.75 h) · **vision, only if everything else was green on Saturday night** (3 h, hard stop) · **freeze at 13:00** · video under three minutes (2 h) · README and writeup (1.5 h) · submit by 20:00 (0.25 h) |
| Verify | ST-06, ST-10, ST-11, FR-10, FR-11, E2E-06; E2E-05 if the agent ships; UT-13, IT-12 and E2E-04 if vision ships |
| Accept when | The demo path works three times in a row, and the form is submitted |
| Time | 9 h + 1 h buffer |
| Risks | Late breakage; video upload time; fatigue |
| Cut first | Vision. Nothing new after 13:00 |

### 26.6 Does it fit?

| | Hours (estimate) |
|---|---|
| Core: speech recipe, security, recovery, interface, submission | 29.5 |
| Text agent | 3 |
| Vision | 3 |
| Buffers | 4.5 |
| **Total** | **40** |

**The core fits, with room for one bad half-day. The text agent is likely. Vision is uncertain, and the plan assumes it may not ship.** This is judgment: no task has been timed.

### 26.7 The cut order
1. Vision. 2. The text agent. 3. SNS email. 4. The `sources/*` bucket-policy statement. 5. Separate panels (one list instead). 6. Rare parser forms.

**Never cut:** exact quotes and times; *not stated*; caution cues; the parser's vague and ambiguous rules; kept techniques; admission; the frozen copy; leases and recovery; the demo code, token and cap; safe logging.

### 26.8 The minimum demo

| Level | Works when | Shows |
|---|---|---|
| 1 | Everything works | Live upload, recipe, AI grouping, frames |
| 2 | Vision or Gemini fails | Live upload and the code-built recipe. **This is the MVP** |
| 3 | Transcribe or the upload fails | A recipe already processed on the stack |
| 4 | AWS is unreachable | The static sample, built from a real run on synthetic video and labelled so |

The submission is a recorded video, so level 1 or 2 only has to work while recording. The video says which parts are AWS (S3, Lambda, Transcribe, DynamoDB, EventBridge Scheduler, Parameter Store, CloudWatch, Amplify) and that the model is Google's. It says the footage is synthetic, and that real home cooking wasn't tested.

---

## 27. Cost and quota assumptions

All estimates. Recheck prices on Day 1.

| Item | Basis | Intended per 10-minute job | Ceiling per job |
|---|---|---|---|
| Transcribe | $0.006 per minute in AWS's US East example (V29); the price in the chosen Region wasn't read | $0.06 | $0.12 (two jobs, after a retry) |
| Text agent | 11,000 input and 4,096 output tokens per request, at $0.30 and $2.50 per million | $0.014 | $0.027 (2 requests) |
| Vision agent | 5,700 input and 1,024 output tokens per request, 6 steps | $0.026 | $0.051 (12 requests) |
| S3, Lambda, DynamoDB, other | Small at this scale; not calculated | under $0.01 | under $0.01 |
| **Total** | | **about $0.10** | **about $0.20** |

- **Daily ceiling:** 30 jobs × $0.20 = about $6. In practice, each job that costs money needs its own hand-made entry.
- The Gemini ceiling is provisional until IT-10 counts real requests. Google's prepaid balance is the hard limit on that side.
- Google's documentation says requests that end in a 4xx or 5xx error aren't billed (V16). It doesn't say how a client timeout is billed.

| Quota | Known | Unknown |
|---|---|---|
| Transcribe | 250 jobs at once, 2 GB, 8 hours (V10) | Whether the event account has the default |
| Lambda concurrency | 1,000 by default; "New AWS accounts have reduced concurrency and memory quotas" (V6) | This account's number. No reserved concurrency is set by default |
| Gemini requests and tokens per minute and day | Shown only in AI Studio for this model (V31) | This project's numbers. At most 7 intended requests per job |

---

## 28. Threat model

**In scope:** strangers on the internet; someone with the demo code; mistakes by the operator; hostile content in a video; failures of outside services. **Out of scope:** someone who controls the AWS account, the developer's computer, or AWS or Google themselves.

| # | Threat | What limits it | What remains |
|---|---|---|---|
| T1 | A stranger creates jobs | Random demo code; `jobs` off when not in use; cap of 30 | Request floods cost a little |
| T2 | Someone with the code uploads a private or external file | The notice; refusal; deletion | **S3 holds it and a Lambda reads it first** |
| T3 | Someone with the code uploads a registered file | One job per entry | It uses up the entry. Nothing new is exposed |
| T4 | Reading another person's job | 256-bit token; identical `404`s | A leaked token works until the job expires |
| T5 | Swapping the upload after the check | ETag conditions; frozen copy | None known within the threat model |
| T6 | Swapping the frozen source | One writing role; policy; checks before and after | §20.3 |
| T7 | Operator registers a wrong file | The procedure in §18.5 | **Undetectable by the system** |
| T8 | Speech or text on screen tries to instruct the model | No tools; IDs and closed lists only; strict checks | Bad grouping or a wrong reading |
| T9 | The model invents content | There's no field for it | A wrong choice from a closed list |
| T10 | The Gemini key leaks | One reader; never logged; restricted; small balance | Misuse up to the balance |
| T11 | Content in logs | Allowed fields only; ST-09 | Library or runtime output not yet tested |
| T12 | A worker is compromised through a dependency or a malformed video | Pinned versions; FFmpeg runs only for vision, on registered files | That role's permissions, and internet access |
| T13 | Script injection in the page | Text rendered as text; few dependencies | The token in `sessionStorage` could be read |
| T14 | Data kept after the event | The purge | AWS and Google copies outside our control |

---

## 29. Known limitations

1. Only registered synthetic videos work. **There's no evidence about real home cooking.**
2. The recipe is in the cook's words. Someone who can't read them gets only glosses.
3. Ingredients and actions outside the word lists aren't picked out.
4. Transcribe's Hinglish quality is unknown, and its errors pass into the recipe.
5. The code can't check Transcribe's timestamps, only copy them.
6. A frame reading can be wrong, and silent actions are mostly missed.
7. An unregistered file is stored and read before it's refused.
8. The system can't tell whether a registered file is synthetic.
9. What Transcribe read is inferred, not proven.
10. Stopping the AI isn't instant. Google may keep what it got for up to 55 days.
11. Recovery after a hard crash can take about 12 minutes.
12. The demo code and job token aren't user accounts.
13. The purge is manual, and deletion inside AWS can't be observed.
14. An alarm doesn't catch a recovery run that succeeds but skips a job.

---

## 30. Verification register

"Documented" means the page was read on the date shown, through a fetch tool that returns quotations or summaries. **Nothing has been tested.** "Source" means SDK source code read on that date. The register covers each outside claim the design relies on.

### 30.1 AWS

| # | Claim | Source, date | What it establishes | Practical test still needed |
|---|---|---|---|---|
| V1 | S3 sets `Last-Modified`; callers can't. Reads are consistent after writes | [Object metadata](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html), [S3 overview](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html), 2026-12-16 | Documented | FR-03; time granularity |
| V2 | `CopyObject` accepts `If-None-Match: *` (`412` if present, `409` on conflict). A bucket policy enforcing it makes copies fail with `501` | [Conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html), 2026-12-16 | Documented | IT-01: both conditions in one copy |
| V3 | A missing object gives `404` with `s3:ListBucket`, `403` without it | [HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html), 2026-12-16 | Documented | IT-03, with deployed roles |
| V4 | A copy with the SHA-256 algorithm stores a full-object SHA-256 that `HeadObject` returns | [CopyObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CopyObject.html), [Integrity](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html), 2026-12-16 | **Partly.** "The checksum of the object is a direct checksum of the full object" on copy. The pages don't state the result for a source with another checksum. Copies up to 5 GB are one atomic action | IT-02. The read-and-hash path covers a "no" |
| V5 | S3 events arrive at least once, typically in seconds, sometimes a minute or longer. Lifecycle removal is asynchronous | [Event notifications](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html), [Expiration](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html), 2026-12-16 | Documented | FR-01, FR-06 |
| V6 | Lambda: 250 MB unzipped with layers; 10 GB images; new accounts have lower quotas; Python 3.11–3.15 available | [Quotas](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html), [Runtimes](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html), 2026-12-16 | Documented. The reduced numbers aren't given | Account check; IT-09 |
| V7 | A public Function URL needs both `InvokeFunctionUrl` and `InvokeFunction` permission | [URL access](https://docs.aws.amazon.com/lambda/latest/dg/urls-auth.html), 2026-12-16 | Documented | IT-06: what SAM creates; whether the account allows it |
| V8 | Transcribe's input has no version, ETag or checksum field. A repeated job name is rejected | [Media](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_Media.html), [StartTranscriptionJob](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_StartTranscriptionJob.html), 2026-12-16 | Documented. **When** the job reads the object isn't stated | FR-01, FR-04 |
| V9 | The output includes `jobName`. Example input policies include `s3:GetObject` and `s3:ListBucket`; output, `s3:PutObject` | [How it works](https://docs.aws.amazon.com/transcribe/latest/dg/how-input.html), [IAM examples](https://docs.aws.amazon.com/transcribe/latest/dg/security_iam_id-based-policy-examples.html), 2026-12-16 | `jobName` only in an example. The policies shown are for a role passed to Transcribe | IT-03, IT-04 |
| V10 | 2 GB, 8 hours, 250 concurrent jobs, records kept 90 days. `hi-IN` and `en-IN` supported in batch; multi-language identification takes a list of at least two | [Quotas](https://docs.aws.amazon.com/general/latest/gr/transcribe.html), [Languages](https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html), [Identification](https://docs.aws.amazon.com/transcribe/latest/dg/lang-id-batch.html), 2026-12-16 | Documented. Says nothing about Hinglish quality | IT-05 |
| V11 | Transcribe may store content to improve its models; the opt-out is an Organizations policy and lists Transcribe | [How it works](https://docs.aws.amazon.com/transcribe/latest/dg/how-input.html), [Opt-out](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_ai-opt-out.html), 2026-12-16 | Documented. Nothing found for an account outside an organization | §19.4 |
| V12 | Lambda retries failed async calls twice by default and may deliver an event more than once. Scheduler has 60-second precision. TTL deletes within a few days | [Async errors](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html), [Schedules](https://docs.aws.amazon.com/scheduler/latest/UserGuide/schedule-types.html), [TTL](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html), 2026-12-16 | Documented. Setting retries to 0, and Scheduler's delivery guarantee, weren't on these pages | FR-05, FR-10 |
| V13 | An alarm can treat missing data as breaching | [Missing data](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/alarms-and-missing-data.html), 2026-12-16 | Documented | FR-10 |
| V18 | Standard parameters: 4 KB, 100 versions | [Tiers](https://docs.aws.amazon.com/systems-manager/latest/userguide/parameter-store-advanced-parameters.html), [Versions](https://docs.aws.amazon.com/systems-manager/latest/userguide/sysman-paramstore-versions.html), 2026-12-15 | Documented. Whether a read straight after an edit is current isn't stated | ST-02 |
| V19 | Reading a SecureString needs `kms:Decrypt` | [SecureString and KMS](https://docs.aws.amazon.com/systems-manager/latest/userguide/secure-string-parameter-kms-encryption.html), 2026-12-16 | Documented. Another page read on 2026-12-14 says the default key lets every principal in the account decrypt, so the parameter permission is the real limit | IT-11 |
| V29 | Transcribe: $0.006 per minute in a US East example; per-second billing, no minimum | [Pricing](https://aws.amazon.com/transcribe/pricing/), 2026-12-16 | The example only | Read the Region's price |
| V32 | A conditional write to one DynamoDB item lets only one of several writers succeed | [Working with items](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/WorkingWithItems.html), 2026-12-16 | Documented as the tool for several writers changing one item. The failed condition raises an error | FR-01 |
| V33 | A presigned POST rejects extra form fields and other sizes or types | Two S3 pages returned no text, 2026-12-16 | Nothing | ST-03 |
| V36 | `aws:PrincipalArn` holds the role's ARN for an assumed role | [Condition keys](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_condition-keys.html), 2026-12-16 | Documented | ST-11 |

### 30.2 Google Gemini

| # | Claim | Source, date | What it establishes | Practical test still needed |
|---|---|---|---|---|
| V14 | `gemini-3.5-flash-lite` is stable; text and image input; 1,048,576 input and 65,536 output tokens; structured output and function calling | [Model page](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite), 2026-12-16 | Documented. No shutdown date found. Says nothing about Hindi quality | IT-11, IT-12 |
| V15 | Paid tier: not used to improve products; logged for abuse detection; 55 days. Users 18 or older. Logging in AI Studio on by default for projects since 26 Oct 2026, 7–55 days, can be turned off | [Terms](https://aistudio.google.com/docs/terms), [Usage policies](https://aistudio.google.com/docs/usage-policies), [Logs](https://aistudio.google.com/docs/logs-policy), 2026-12-16 | Google's own statements | Record the project's settings |
| V16 | At a zero prepaid balance, requests stop with `402`. 4xx and 5xx responses aren't billed. $0.30 and $2.50 per million tokens | [Billing](https://aistudio.google.com/docs/billing), [Pricing](https://aistudio.google.com/docs/pricing), 2026-12-16 | Documented. Client timeouts aren't covered | IT-11 |
| V17 | A key can be disabled or deleted in the Cloud console | [API keys](https://aistudio.google.com/docs/api-key), 2026-12-16 | That it's possible. **How long it takes isn't stated** | Time it once with a test key |
| V30 | JPEG accepted; 20 MB inline request limit; up to 3,600 images. An image up to 384 px a side is 258 tokens; larger ones are tiled | [Images](https://aistudio.google.com/docs/image-understanding), 2026-12-16 | Documented, partly from a summary. Our 3 small frames are far below the limits. Tokens per frame uncertain | IT-12 |
| V31 | Rate limits for this model are shown in AI Studio | [Rate limits](https://aistudio.google.com/docs/rate-limits), 2026-12-16 | That no number is published there | Read them in the project |
| V34 | Valid structured output can still be wrong; some schema keywords are ignored | [Structured output](https://aistudio.google.com/docs/structured-output), 2026-12-16 (summary) | Why code validates everything again | IT-08 |

### 30.3 Strands, the Google SDK and Python

| # | Claim | Source, date | What it establishes | Practical test still needed |
|---|---|---|---|---|
| V20 | `GeminiModel`, installed with `strands-agents[gemini]`, accepts a ready-made client, and images. The extra needs `google-genai` below 3.0.0 | [Provider page](https://strandsagents.com/docs/user-guide/sdk/model-providers/google/), 2026-12-16; source, 2026-12-14 | Documented | IT-08, with pinned versions |
| V21 | Invalid structured output is fed back to the model; attempts can be limited; a failed forced attempt raises an error | [Structured output](https://strandsagents.com/docs/user-guide/sdk/agents/structured-output-behavior/), 2026-12-16 (summary) | The parameter name. **How a limit of 1 behaves isn't shown** | IT-08, IT-10 |
| V22 | `retry_strategy=None` turns off Strands' model retries | [Retries](https://strandsagents.com/docs/user-guide/sdk/agents/retry-strategies/), 2026-12-16 | Documented | IT-10 |
| V23 | A hook before each model call can cancel it, including a forced one | Strands source `hooks/events.py` and [provider source](https://raw.githubusercontent.com/strands-agents/harness-sdk/main/strands-py/src/strands/models/gemini.py), 2026-12-14. The [hooks page](https://strandsagents.com/docs/user-guide/sdk/agents/hooks/), 2026-12-16, didn't show it | Cancelling: source read. **Whether it runs before a forced call: unresolved** | IT-10 |
| V24 | `HttpOptions(timeout=…)` bounds a request | [SDK reference](https://googleapis.github.io/python-genai/) and its source, 2026-12-14; [httpx timeouts](https://www.python-httpx.org/advanced/timeouts/), 2026-12-15 | httpx limits each wait, not the total | IT-08, stalled stream |
| V25 | `HttpRetryOptions(attempts=1)` stops all SDK retries | [SDK reference](https://googleapis.github.io/python-genai/) and its source, 2026-12-14 | **Not proven.** An async connection retry was seen in a summary | IT-10 |
| V26 | `asyncio.timeout` cancels the task and raises `TimeoutError` | [Python docs](https://docs.python.org/3/library/asyncio-task.html), 2026-12-16 | Documented. It doesn't recall a sent request, and a blocked event loop would delay it | IT-08 |
| V27 | `callback_handler=None` prints nothing | [Callback handlers](https://strandsagents.com/docs/user-guide/sdk/streaming/callback-handlers/), 2026-12-16 (summary) | "If you want to disable all output, specify `None`" | ST-07, ST-09 |
| V35 | What an exception can contain | [SDK reference](https://googleapis.github.io/python-genai/) and its source, 2026-12-14 | Errors include the response body, so messages are never logged | ST-09 |

### 30.4 Event rules

| # | Claim | Source, date | What it establishes |
|---|---|---|---|
| V28 | Starts 17 December 8 AM IST; closes midnight IST on 20 December. Public repository; YouTube video under three minutes that shows AWS; a writeup listing AI tools. "If you began the project before the hackathon opened, it does not qualify". Repository history must match the dates. Open-source libraries and public APIs are allowed; third-party material needs credit and a licence. "There is no live demo and no call" | [Winter rules](https://www.wemakedevs.org/aws/winter/rules), [tour rules](https://www.wemakedevs.org/aws/rules), [overview](https://www.wemakedevs.org/aws/winter), 2026-12-16; both rules pages "last updated December 16, 2026" | Nothing found against a non-AWS model API. **Not stated:** whether pre-event design documents are allowed in the repository (O7). **Judging:** idea and impact; built on AWS; design and usability; the execution; the demo video. **Theme:** "Winter and the festive season". Using AWS is mandatory to win |

---

## 31. Open decisions

### 31.1 Approved earlier, and what happens to each

| Decision | Meaning | Here |
|---|---|---|
| P4 | 5-day and 3-day backstops; manual purge mandatory | Kept |
| U1 | The seven-day clock starts when an external file is obtained | Kept for later (§21.1) |
| U2, U3, U5, U6, U9 | Retention checks, permission records, no kept results, vocabulary rule and purge procedure for external videos | Kept as rules. Nothing to apply them to in this build |
| U4, C1 | `PURGE_DEADLINE` | **Not built** (CH12) |
| C2 | Safe logging; no job ID or IP hash in metric dimensions | Kept. There are no custom metrics |
| O2, and P2 and U8 as narrowed by it | Published material is synthetic only | Kept |
| D1–D6 | Scope and storage of records, synthetic fixtures, AWS-side retention checks | Kept where they apply |
| B1, B4, B5, B9 | Strands only as a bounded layer; no extra agent tools; code keeps control; no boundary refinement | Kept |
| B2, B3, B6 | Agent limits | Kept in direction. Tighter numbers, and no repair (CH11) |
| B7, B8 | No ungrounded titles; careful English vocabulary | Kept: titles are "Step n"; the vocabulary is used for detection |
| B10 | One manual retry per job | Kept |
| B11 | Gemini replaces Bedrock | Kept |

Of the open items O3–O30 in earlier revisions, none was approved except O15, which became B10. O7, O9, O16, O17, O19, O21 and O22 are still open and are asked below. This design makes the others unnecessary.

### 31.2 Decisions needed

| ID | Question | Recommendation | Blocks |
|---|---|---|---|
| O31 | Approve 3.2.14 as the new authoritative design? | Yes, after your review | Everything |
| O32 | Registered synthetic files only, and no external-video path in this build (CH1, CH12)? | Yes | Day 1 |
| O33 | Accept that Transcribe may keep synthetic content, and that Google may keep it for up to 55 days? | Yes, for content you'd publish anyway | `jobs`, `text_model`, `vision_model` |
| O34 | The recipe in the cook's own words, with the text agent returning only IDs (CH2)? | Yes | Day 2 |
| O35 | Purge synthetic job data within seven days as well? | Yes | — |
| O36 | Accept the remaining source-integrity risk (§20.3)? | Yes, for this event | — |
| O37 | The reduced vision scope (CH3)? | Yes | Day 4 |
| O38 | Four Lambdas, seven states, new limits, schema 5 (CH4–CH6, CH13)? | Yes | Day 1 |
| O39 | Registered SHA-256 instead of CRC64NVME, and no `s3:ListBucket` (CH7, CH8)? | Yes | Day 1 |
| O40 | Two alarms and no recovery-health status (CH9)? | Yes | Day 2 |
| O41 | Defer per-IP limits (CH10), and the tighter agent limits (CH11)? | Yes | — |
| O42 | Keep the job token in `sessionStorage`? | Yes | Day 3 |
| O43 | After approval, update `CLAUDE.md` and the `.claude/` files to match? | Yes, as a separate task | Build instructions |
| O7 | May pre-event design documents be in the public repository? | Ask the organizers. Until then, keep them out | First push |
| O9 | How are the synthetic videos made? | A text-to-speech tool and self-made visuals, with terms that allow publishing. A new AWS service for this, such as Amazon Polly, needs your approval | **Day 1** |
| O44 | Present the project as a winter and festive-season one, with winter dishes in the test videos? | Yes. It changes the content and the pitch, not the architecture | The videos |
| O16 | Parameter Store for the key, typed in by hand? | Yes | The text agent |
| O17 | Gemini paid tier, small prepaid balance, no automatic top-up? | Yes. Only you can set it up | The text agent |
| O19 | `gemini-3.5-flash-lite` for both agents? | Yes, if IT-11 passes | The text agent |
| O21 | The PRD lists Bedrock. Accept the difference and say so in the writeup? | Yes | Submission |
| O22 | Pin `google-genai` below 3.0.0? | Yes. The Strands extra requires it | The text agent |

---

## 32. Final acceptance criteria

The build is ready to submit when every **core** line has evidence.

**Core**
- [ ] A registered English clip and a registered Hinglish clip each go from browser upload to `DONE`.
- [ ] Every quote and timestamp in both recipes matches the transcript, checked by hand.
- [ ] Neither recipe has an amount, time, heat level, ingredient or action that wasn't said.
- [ ] What wasn't said is shown as *not stated*.
- [ ] An unregistered file is refused, with no Transcribe job, by every path in §19.3 that can be tested.
- [ ] A crashed job finishes without anyone watching.
- [ ] All tests marked "Needed: Yes" have been run and their results recorded.
- [ ] No secret, private recording or external material in the repository, its history, the logs or the video.
- [ ] The settings in §19.4 are recorded from the live account.
- [ ] The purge has been rehearsed, and a date is set for the real one.
- [ ] The sample recipe opens with the backend off.
- [ ] The video is under three minutes, shows AWS, names Gemini as Google's, and says the footage is synthetic.

**If the text agent ships:** its tests pass; the recipe survives a broken key; AI grouping is labelled.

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

---

*End of the proposed design, revision 3.2.14. Not approved, implemented, deployed or tested.*
