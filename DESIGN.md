# Andaaz Se: System Design for a Four-Day Solo Build

**Companion to:** `PRD for AWS.txt` · **Event:** AWS Winter Hacks, Thu 17 – Sun 20 Dec 2026 · **Builder:** 1 person · **Design revision:** 3

---

## 0. About this revision

### 0.1 How to read the markers

| Marker | Meaning |
|---|---|
| **(verify)** | AWS or tool behavior this design relies on that **must be checked against current official documentation** or tested before relying on it. Collected in §17. |
| **(estimate)** | A planning number such as a threshold, limit, timing or cost. It's a starting value, not a measured fact. Tune it. |
| **(decision)** | A choice that needs your approval. Collected in §18. |

Anything unmarked is either a design rule this project sets for itself or well-established behavior.

### 0.2 What changed from revision 2

| Area | Revision 2 | Revision 3 | Why |
|---|---|---|---|
| Stuck-job recovery | Lambda async retries plus a `job_api` watchdog that only ran while someone was polling | A **scheduled recovery function** (`recover_jobs`, every minute) plus leases that **can't expire while their holder is still running**. Async retries for `build_recipe` are turned off. | A retry could see a crashed invocation's lease, exit "successfully" and get used up, and then nothing would ever restart the job (§4.6). |
| Source video | Processing read `uploads/{jobId}/video`, which a reused presigned POST could overwrite | The accepted upload is **frozen**: copied, pinned to its ETag, to `sources/{jobId}/video`, which nobody else can write. Every stage reads only that copy. | One consistent source video, guaranteed (§5). |
| Duration check | After transcription ("the 500 MB limit keeps cost small") | **Before** transcription, with `ffprobe` | That earlier reasoning was wrong. File size doesn't limit duration, and Transcribe charges by duration. |
| Abuse protection | Demo code, CORS, reserved concurrency | Adds rate limits and **daily caps** stored in DynamoDB, lockout after repeated wrong codes, strict request checks, limits on cost per job, a kill switch, and logging that keeps secrets out | CORS and reserved concurrency are not rate limiting (§12). |
| Action timestamps | `action_start` = the first frame where the action is seen, ± precision | **Boundary intervals**, each set by the two nearest frames that disagree (absent then present), using the frames' real times. Unknown boundaries stay `null`. | The real boundary lies somewhere *between* two observations (§7.3). |
| Quantities | A "teaspoon-sized spoon" counted as a valid reference | Only **calibrated references** (marked measuring tools) count. Counts are scoped to the frame they were seen in. A recipe quantity only comes from a visual if strict conditions hold. | Seeing a spoon doesn't prove it's a teaspoon. Seeing 3 chillies doesn't prove the recipe uses 3 (§7.4). |
| Priorities | Visual analysis was part of the MVP | The MVP is a **speech-only recipe with source evidence**. Visual analysis is an enhancement, and it can **never fail a job**: it degrades instead. | Lowers the risk for one person in four days (§15). |
| Strands | Optional agent, still in the plan | **Not part of the MVP.** The core uses direct Bedrock Converse calls. Strands is used only if the event requires it. | It isn't needed for any core function (§7.6). |
| Lambda count | 4 | **5** (adds `recover_jobs`) plus one EventBridge Scheduler schedule | Recovery has to run whether or not anyone has the app open. |

Kept from revision 2: utterances and their five classes, the model refers only to IDs, code owns all timestamps and quotes, the frame plan, honest handling of missing frames, one stage per invocation, S3 trigger rules, the demo code plus job token approach, presigned GET refresh, TTL and lifecycle cleanup, SAM, and the Day-1 Hinglish test (now more rigorous).

---

## 1. The idea in one paragraph

Someone uploads a cooking video. The upload is **frozen** as one unchangeable copy, and its length is checked. **Amazon Transcribe** turns the speech into text, with a timestamp for every word. Code splits the words into **utterances**, each with an ID and the speech timestamps exactly as Transcribe reported them. A **Bedrock** text model labels each utterance (instruction, tip, context, chatter, unresolved) and groups the instructions into steps, referring only to IDs. **Code assembles a speech-only recipe**: the cook's own words, exact speech times, nothing dropped. That's the MVP. **As an enhancement**, FFmpeg takes keyframes and a Bedrock vision model labels each frame. It says whether the action is present, absent or unclear, what is visibly happening, and whether any amount can be read from a **calibrated** reference. Code turns those labels into **boundary intervals** and **evidence-labeled claims**: spoken, observed (in a particular frame), estimated, or not estimable. If visual analysis fails or takes too long, the job still finishes with the speech recipe. Nothing the system shows is invented: no instruction, quantity, timestamp or quote.

No model training anywhere.

---

## 2. Architecture

```mermaid
flowchart LR
    U["React app<br/>Amplify Hosting"] -- "POST /jobs<br/>(demo code)" --> CJ["λ create_job"]
    CJ -- "rate limits, job row" --> DB[("DynamoDB<br/>AndaazJobs")]
    CJ -- "job_id, job_token,<br/>presigned POST" --> U
    U -- "POST video" --> S3U[("S3 uploads/")]
    S3U -- "ObjectCreated" --> ST["λ start_transcription<br/>validate, freeze, ffprobe"]
    ST -- "copy, pinned to ETag" --> S3S[("S3 sources/<br/>frozen, no trigger")]
    ST --> TR["Amazon Transcribe"]
    TR -- "reads" --> S3S
    TR -- "transcript .json" --> S3T[("S3 transcripts/")]
    S3T -- "ObjectCreated<br/>suffix .json" --> BR["λ build_recipe<br/>one stage per invocation"]
    BR -- "async: next stage" --> BR
    BR <--> W[("S3 work/<br/>no trigger")]
    BR --> BED["Amazon Bedrock<br/>(Converse)"]
    BR -- "status, lease" --> DB
    SCH["EventBridge Scheduler<br/>every 1 min"] --> RJ["λ recover_jobs"]
    RJ -- "scan active jobs" --> DB
    RJ -. "re-invoke stuck stage" .-> BR
    RJ -. "re-invoke" .-> ST
    RJ -. "GetTranscriptionJob" .-> TR
    U -- "GET /jobs/id<br/>(job token)" --> JA["λ job_api"]
    JA --> DB
    JA -- "recipe + presigned GETs" --> U
```

### 2.1 Services and why each is kept

| Service | Why it's needed | What it's responsible for | Data it stores or processes |
|---|---|---|---|
| **Amazon S3** (one private bucket) | Videos and intermediate files are too big for a database. Two prefixes start the pipeline. | Uploads, frozen source videos, raw transcripts, stage outputs, keyframes, the recipe | `uploads/` (temporary), `sources/` (frozen video), `transcripts/`, `work/{jobId}/` |
| **Amazon Transcribe** | Speech-to-text with word timestamps, without training a model | Batch transcription | Reads `sources/{id}/video`, writes `transcripts/{id}.json` |
| **Amazon Bedrock** | Language and image understanding, without training a model | Utterance labels and step grouping, translations, per-frame visual labels | Text and JPEG frames go in, structured JSON comes out. Nothing is stored. |
| **AWS Lambda** (5 functions) | Serverless backend | API, upload freezing, pipeline stages, recovery | Nothing persistent. `/tmp` is scratch space during a stage. |
| **Amazon DynamoDB** (one table, on-demand) | Conditional writes make duplicates, retries and rate limits safe | Job state, leases, attempts, errors, token hash, rate-limit counters, daily quotas | Small items only. **No transcripts, frames or recipes.** |
| **Amazon EventBridge Scheduler** (one schedule) — **new** | The only thing that runs on a timer, so recovery doesn't depend on a user polling | Invoke `recover_jobs` every minute | Nothing |
| **AWS Amplify Hosting** | Hosting for the React build | Serving the static frontend over HTTPS | Static files only |
| IAM, CloudWatch Logs | They come with Lambda | Least-privilege roles; logs kept for 14 days | Logs with secrets removed (§12.6) |

**Not added, and why:** SQS, Step Functions and DynamoDB Streams for recovery (§16). WAF, CloudFront and API Gateway for rate limiting (§12.7). Cognito (an upgrade path, §12.8). S3 versioning (§5.4). Secrets Manager: the demo code is stored only as a hash in an environment variable (§12.1).

### 2.2 Lambda functions

| Function | Trigger | Responsibility | Config (estimate) |
|---|---|---|---|
| `create_job` | Function URL `POST /jobs` | Validate the request, apply rate limits and daily caps, check the demo code, create a `CREATED` job, issue the job token and presigned POST | 128 MB, 10 s, reserved concurrency 2 |
| `start_transcription` | S3 `uploads/` ObjectCreated; direct invocation from `recover_jobs` | Validate and **freeze** the upload, `ffprobe` duration and streams, start Transcribe | 512 MB, 180 s, ffmpeg layer (ffprobe), async retries 2 |
| `build_recipe` | S3 `transcripts/*.json`; self hand-off; `recover_jobs` | Run **one** stage, save its output, advance and hand off | 3008 MB, **600 s**, 2 GB `/tmp`, ffmpeg layer, reserved concurrency 3, **async retries 0** |
| `job_api` | Function URL `GET /jobs/{id}`, `POST /jobs/{id}/retry` | Token check; status, recipe and presigned URLs; mark a failed job for retry. **Doesn't invoke other functions.** | 256 MB, 10 s, reserved concurrency 5 |
| `recover_jobs` | EventBridge Scheduler, `rate(1 minute)` | Find stuck jobs, re-invoke them, fail them or degrade them; check Transcribe jobs | 256 MB, 60 s, reserved concurrency 1 |

Reserved concurrency needs enough account-level concurrency left unreserved. New accounts with a low concurrency quota may not be able to set it at all **(verify)**. If not, leave it unset; the daily caps (§12.3) still bound cost.

**Input limits** (enforced by the backend): MP4 or MOV, at most **500 MB**, at most **20 minutes** of video, and it must contain an audio stream.

### 2.3 S3 layout and trigger rules

```
uploads/{jobId}/video                 ← TRIGGER start_transcription  (prefix "uploads/")          deleted after freeze; lifecycle 1 day
sources/{jobId}/video                 ← no trigger; written only by start_transcription          lifecycle 7 days
transcripts/{jobId}.json              ← TRIGGER build_recipe (prefix "transcripts/", suffix ".json") lifecycle 7 days
work/{jobId}/utterances.json          ← no trigger
work/{jobId}/segments.json            ← no trigger
work/{jobId}/frames/s03-f2.jpg        ← no trigger
work/{jobId}/frames.json              ← no trigger (manifest, written last)
work/{jobId}/visuals/step-03.json     ← no trigger (one file per step)
work/{jobId}/recipe.json              ← no trigger                                                lifecycle 7 days
```

- Only `uploads/` and `transcripts/*.json` have triggers. Freezing, frames and recipes are written to prefixes that trigger nothing.
- The `.json` suffix filter is there because Transcribe writes a write-access test file to its output location **(verify)**.
- Handlers also match the key against an exact pattern and check that the job exists. Anything else is logged (key only) and ignored.

### 2.4 DynamoDB items (single table, partition key `pk`)

The partition key changes from `jobId` to a generic `pk`, so rate-limit and quota counters can live in the same table without adding a second one.

**Job item** (`pk = job#{jobId}`)

| Attribute | Example | Purpose |
|---|---|---|
| `token_hash` | SHA-256 of the job token | Access check |
| `status` | `ANALYZING_VISUALS` | Current state (§4.1) |
| `attempts`, `continuations` | `1`, `0` | Claims of the current stage; hand-offs to itself within a stage |
| `lease_owner`, `lease_until` | request ID, epoch seconds | Stage lock (§4.3) |
| `next_attempt_at`, `recovery_at` | epoch seconds | Backoff after a handled error; last time `recover_jobs` re-invoked the job |
| `upload_etag`, `upload_size` | `"9b2c…"`, `412337152` | The upload object that was **accepted** |
| `source_key`, `source_etag`, `duration_s` | `sources/…/video`, `"9b2c…"`, `612.4` | The **frozen** source every stage uses |
| `language_mode`, `transcribe_attempt`, `transcribe_job`, `transcribe_checked_at` | `hi_mixed`, `1`, `andaaz-…-1`, epoch | Transcription tracking. A retry increments the attempt number, which goes into the job name. |
| `visuals_status` | `pending`, `ok`, `partial`, `unavailable`, `skipped` | Result of the visual enhancement |
| `failed_stage`, `error_code`, `error_message`, `retryable` | | Failure details |
| `created_at`, `updated_at`, `uploaded_at`, `deadline_at`, `visuals_deadline_at`, `expires_at` | epoch seconds | Timestamps, deadlines, TTL |
| `title`, `step_count`, `warnings` | | Summary for the UI |

**Rate-limit items** (`pk = rl#{scope}#{hmac(ip)}#{window}`, with `count` and `expires_at` as TTL) and **quota items** (`pk = quota#jobs#{YYYY-MM-DD}`, with `count`). IP addresses are stored only as an HMAC with a secret key, never in raw form.

---

## 3. Main flows

### 3.1 Upload, freeze and transcription

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant CJ as create_job
    participant DB as DynamoDB
    participant S3 as S3
    participant ST as start_transcription
    participant TR as Transcribe
    B->>CJ: POST /jobs {file_size, content_type, language_mode} + X-Demo-Code
    CJ->>DB: lockout check, per-IP limit, daily cap (conditional ADD)
    CJ->>DB: Put job#{id} status=CREATED (IF not exists)
    CJ-->>B: job_id, job_token (once), presigned POST (10 min, exact key, ≤500 MB)
    B->>S3: POST uploads/{id}/video
    S3-->>ST: ObjectCreated {key, eTag, size}
    ST->>S3: HeadObject(IfMatch=eTag): size, type
    ST->>DB: CREATED→UPLOADED, upload_etag=eTag (conditional)
    ST->>S3: CopyObject → sources/{id}/video (CopySourceIfMatch=upload_etag)
    ST->>DB: record source_key, source_etag (IF status=UPLOADED)
    ST->>S3: ffprobe on presigned GET of sources/ (duration, streams)
    ST->>TR: StartTranscriptionJob(name=andaaz-{id}-1, media=sources/{id}/video)
    ST->>DB: UPLOADED→TRANSCRIBING (conditional)
    ST->>S3: delete uploads/{id}/video
    TR->>S3: transcripts/{id}.json
```

### 3.2 Stages and hand-off

```mermaid
sequenceDiagram
    autonumber
    participant S3 as S3
    participant BR as build_recipe
    participant DB as DynamoDB
    participant BED as Bedrock
    S3-->>BR: transcripts/{id}.json created
    BR->>DB: TRANSCRIBING→SEGMENTING (conditional)
    BR->>DB: claim SEGMENTING lease (conditional)
    BR->>S3: read transcript, write utterances.json
    BR->>BED: Converse (labels and groups)
    BR->>S3: write segments.json
    BR->>DB: advance → EXTRACTING_FRAMES (or ASSEMBLING if visuals off) IF lease_owner=me
    BR-->>BR: async invoke {job, next stage}
    Note over BR: ...same pattern for each stage...
    BR->>S3: write recipe.json
    BR->>DB: ASSEMBLING→DONE
```

### 3.3 Recovery (no user involved)

```mermaid
sequenceDiagram
    autonumber
    participant SCH as Scheduler
    participant RJ as recover_jobs
    participant DB as DynamoDB
    participant BR as build_recipe
    Note over BR: t=0 claims stage, lease_until = t+660
    Note over BR: t=200 out of memory, crashes (no code runs)
    loop every minute
      SCH->>RJ: invoke
      RJ->>DB: scan active jobs
      Note over RJ: t<660: lease still live → skip
    end
    Note over RJ: t≈660–720: lease expired, updated_at stale
    RJ->>DB: SET recovery_at=now IF lease expired AND recovery_at older than 3 min
    RJ-->>BR: async invoke {job, stage}
    BR->>DB: claim (attempts=2) → resume from saved output
```

---

## 4. Job lifecycle and reliability

### 4.1 States

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> UPLOADED: upload accepted (ETag recorded)
    UPLOADED --> TRANSCRIBING: frozen, length checked, Transcribe started
    TRANSCRIBING --> SEGMENTING: transcript arrived
    SEGMENTING --> EXTRACTING_FRAMES: visuals enabled
    SEGMENTING --> ASSEMBLING: visuals disabled
    EXTRACTING_FRAMES --> ANALYZING_VISUALS
    EXTRACTING_FRAMES --> ASSEMBLING: degrade (frames unavailable)
    ANALYZING_VISUALS --> ASSEMBLING: done, or degraded (partial / unavailable)
    ASSEMBLING --> DONE
    UPLOADED --> FAILED
    TRANSCRIBING --> FAILED
    SEGMENTING --> FAILED: only on a storage/database error after 3 attempts
    ASSEMBLING --> FAILED
    FAILED --> UPLOADED: retry (if retryable)
    FAILED --> SEGMENTING: retry
    FAILED --> ASSEMBLING: retry
    DONE --> [*]
```

**Rule: the visual stages never fail a job.** `EXTRACTING_FRAMES` and `ANALYZING_VISUALS` either succeed or **degrade**: the job advances to `ASSEMBLING` with `visuals_status = partial` or `unavailable`, and a warning. Once a transcript exists, the job ends with a recipe unless there's a code bug or AWS storage stops working.

**Rule: segmenting falls back instead of failing.** If Bedrock keeps failing (throttling, access denied, invalid output), the **last allowed attempt** skips the model and uses the deterministic fallback (§6.2). `SEGMENTING → FAILED` only happens if S3 or DynamoDB fails 3 times.

| Stage | Run by | Reads | Writes | "Already done" check |
|---|---|---|---|---|
| `UPLOADED` | `start_transcription` | upload metadata | job row, `sources/` copy | `source_etag` recorded |
| `TRANSCRIBING` | Transcribe | `sources/{id}/video` | `transcripts/{id}.json` | transcript exists |
| `SEGMENTING` | `build_recipe` | transcript | `utterances.json`, `segments.json` | `segments.json` exists and is valid |
| `EXTRACTING_FRAMES` | `build_recipe` | `sources/` (IfMatch `source_etag`), segments | `frames/*.jpg`, `frames.json` | `frames.json` exists (written last) |
| `ANALYZING_VISUALS` | `build_recipe` | segments, frames | `visuals/step-NN.json` | a file exists for every step being analyzed |
| `ASSEMBLING` | `build_recipe` | all of the above | `recipe.json` | `recipe.json` exists |

### 4.2 How a stage runs

Each `build_recipe` invocation receives `{job_id, stage, continuation?}`:

1. **Claim** (conditional update):
   `SET lease_owner=:me, lease_until=:now+660, attempts=attempts+1, updated_at=:now`
   `IF status=:stage AND (attribute_not_exists(lease_until) OR lease_until < :now) AND (attribute_not_exists(next_attempt_at) OR next_attempt_at <= :now) AND attempts < :max`
   A continuation increments `continuations` instead of `attempts`. **If the condition fails, exit.** This is safe because `recover_jobs`, not the duplicate invocation, is responsible for making sure the work happens later (§4.4).
2. **Skip if already done:** if the completion marker exists and is valid, go to step 4.
3. **Work:** write outputs under `work/{jobId}/`, with the completion marker last. Each S3 write is atomic, so a half-finished stage never looks finished.
4. **Advance:** `SET status=:next, attempts=0, continuations=0, updated_at=:now REMOVE lease_owner, lease_until, next_attempt_at IF status=:stage AND lease_owner=:me`.
5. **Hand off:** async invoke `{job_id, stage: next}`. If the hand-off is lost, `recover_jobs` picks it up.

**Handled errors** (the exception is caught): `REMOVE lease_owner, lease_until`, then `SET next_attempt_at = now + 60 s × attempts` (estimate), `last_error`. **Return normally.** Retries are never left to Lambda's async retry.

**Continuation** (only in `ANALYZING_VISUALS`): before each step, if `get_remaining_time_in_millis() < 120 000`, or `visuals_deadline_at` has passed, release the lease and self-invoke with `continuation: true`. The cap is 5 continuations (estimate); after that, degrade.

### 4.3 Why the lease is safe: no overlap by design

- **Lease length = function timeout (600 s) + 60 s margin.** Lambda stops an invocation when it reaches its timeout **(verify: documented behavior)**. So **once a lease has expired, the invocation that held it cannot still be running.** Two invocations never work on the same stage at the same time, and no fencing tokens or attempt-specific output paths are needed.
- The 60 s margin covers clock differences between the worker and `recover_jobs`. Both use their host's system clock, which is normally NTP-synchronized **(estimate)**.
- **The trade-off:** after a hard crash (out of memory, or a timeout), the job waits until the lease expires, up to about 11 minutes, before recovery begins. Handled errors release the lease straight away, and those are the common case. Lowering the function timeout to 600 s (it was 900 s) shortens that wait. It's safe because the long stage (`ANALYZING_VISUALS`) continues across invocations. **(decision)**
- **Rejected alternative:** short leases renewed by a heartbeat, plus fencing. Crash recovery would be faster, but a stalled worker whose lease was taken can keep writing. Handling that needs output paths per attempt and commit pointers, which is more code and more ways to be wrong. It's not worth it for a hackathon.

### 4.4 `recover_jobs`: the recovery mechanism

Runs every minute. It does a **Scan** of job items (`begins_with(pk, "job#")`) that are not terminal. That's fine for a hackathon-sized table. The upgrade path is a sparse GSI on an `active` attribute. Every write it makes is conditional on the status it saw, so it can never race a worker into a wrong state.

| Job condition | What `recover_jobs` does |
|---|---|
| `CREATED`, older than 2 min, and the upload object exists (`HeadObject`) | The S3 event was lost: invoke `start_transcription` with `{job_id}` |
| `UPLOADED` with no update for 3 min, or `next_attempt_at` reached (after a manual retry) | Invoke `start_transcription` with `{job_id}`. Every step in it is idempotent. |
| `TRANSCRIBING`, last check more than 1 min ago | `GetTranscriptionJob`. `FAILED` → job `FAILED` (`TRANSCRIBE_FAILED`; retryable unless the reason is unsupported media). `COMPLETED` and transcript exists, but no progress for 2 min → move to `SEGMENTING` conditionally and invoke `build_recipe`. `IN_PROGRESS` → check the deadline. |
| `build_recipe` stage, **lease live** | Skip. It's working. |
| `build_recipe` stage, lease expired or absent, `updated_at` older than 90 s, `next_attempt_at` reached | If `attempts < 3`: `SET recovery_at=:now IF status=:s AND lease expired AND (recovery_at absent OR recovery_at < now−180)`, then invoke `{job_id, stage}`. If `attempts ≥ 3`: visual stage → **degrade** to `ASSEMBLING` and invoke it. `SEGMENTING` or `ASSEMBLING` → `FAILED` (retryable). `SEGMENTING`'s third claim has already used the model-free fallback (§4.1), so failing there means storage or a code bug. |
| Visual stage past `visuals_deadline_at` (entering frames + 20 min, estimate) | Degrade to `ASSEMBLING` with whatever per-step results exist |
| Any other non-terminal job past `deadline_at` (`uploaded_at` + 60 min, estimate) | `FAILED / TIMED_OUT` (retryable; a retry extends the deadline). Visual stages are never failed this way; they degrade instead. |

**Why a job can't get stuck forever:** every non-terminal job is looked at every minute. Each visit either sees progress (a live lease or a recent update), re-invokes the job (at most 3 attempts per stage, at least 3 minutes apart), degrades it, or fails it. There are a fixed number of stages, a fixed number of attempts and a deadline, so every job reaches `DONE` or `FAILED` within a bounded time. The one thing this depends on is **the schedule actually running**. That's covered by a deploy smoke test, and optionally a CloudWatch alarm on `recover_jobs` errors or missing invocations.

**Duplicates:** if Scheduler delivers the same tick twice **(verify: at-least-once delivery)**, or a `recover_jobs` run overlaps a hand-off, the result is two invocations of the same stage. One wins the claim and the other exits. The `recovery_at` guard stops `recover_jobs` piling up repeated invocations.

### 4.5 Retry behavior summary

| Function | Async retries | Why |
|---|---|---|
| `start_transcription` | 2 (Lambda default) | Every step is idempotent and it holds no lease. `recover_jobs` covers anything retries miss. |
| `build_recipe` | **0** | Avoids the used-up retry problem entirely. There's **one recovery path**: `recover_jobs`. Throttled async invocations are still queued and retried by Lambda, separately from error retries **(verify)**. |

**Manual retry** (`POST /jobs/{id}/retry`): `SET status=failed_stage, attempts=0, next_attempt_at=:now, deadline_at=:now+3600 REMOVE error_code, error_message, recovery_at IF status=FAILED AND retryable=true`. `job_api` invokes nothing. `recover_jobs` starts the work within about a minute. Earlier outputs are reused. **A transcription failure goes back to `UPLOADED`, not `TRANSCRIBING`.** Otherwise `recover_jobs` would just find the old failed Transcribe job again. `start_transcription` then skips the freeze (because `source_etag` is already recorded) and starts the next Transcribe job name (`…-2`, tracked by a `transcribe_attempt` counter). A double-click fails the condition the second time.

### 4.6 Failure scenarios

| # | Scenario | What happens |
|---|---|---|
| 1 | **The scenario you raised:** a stage crashes, a Lambda retry arrives while the lease is still live, exits, and the retry is used up | Can't happen any more: `build_recipe` has async retries set to 0. The crashed stage's lease expires (≤ 660 s). `recover_jobs` sees it on its next run (≤ 60 s later) and re-invokes. **No user needed.** |
| 2 | A handled error inside a stage (Bedrock throttling after client retries) | Lease released, `next_attempt_at` set with backoff. `recover_jobs` re-invokes after the backoff. After 3 attempts: degrade, fall back or fail, depending on the stage (§4.1). |
| 3 | The stage times out at 600 s | Same as #1. A timeout in `ANALYZING_VISUALS` shouldn't happen, because of the continuation check. |
| 4 | The hand-off invocation is lost | The status has advanced and there's no lease. `recover_jobs` re-invokes after 90 s. |
| 5 | Duplicate S3 event for the transcript | The `TRANSCRIBING→SEGMENTING` condition fails, so the duplicate exits. |
| 6 | Duplicate S3 event for the upload, or an **overwrite after acceptance** | The status is past `CREATED`, or the event's ETag doesn't match `upload_etag`, so it's ignored. The frozen source is never affected (§5). |
| 7 | `start_transcription` crashes between steps | Lambda retries it (2 times) or `recover_jobs` re-invokes it (`UPLOADED` with no progress). Every step is idempotent: a conditional copy, recording the ETag again, a deterministic Transcribe name (`ConflictException` means already started). |
| 8 | Transcribe job fails | `recover_jobs` finds it with `GetTranscriptionJob` → `FAILED / TRANSCRIBE_FAILED`. |
| 9 | Transcribe finished but the S3 event was lost | `recover_jobs` finds `COMPLETED` with no progress and starts `SEGMENTING`. |
| 10 | Bedrock access missing or down for the whole run | Segmenting uses the deterministic fallback on its final attempt. Visuals degrade. The job finishes as a speech-only recipe with warnings. |
| 11 | The video can't be decoded for frames | Visuals degrade (`unavailable`). The speech recipe is still produced. |
| 12 | `ASSEMBLING` throws (a code bug) | After 3 attempts: `FAILED`, retryable. Fix, redeploy, press Retry. Earlier outputs are reused. |
| 13 | `recover_jobs` itself errors on one run | The next run a minute later tries again. Its writes are conditional, so a half-finished run does no harm. |
| 14 | The Scheduler schedule is missing or disabled | **Jobs can stall.** Covered by the deploy checklist (§14.4). This is the one assumption the reliability argument depends on. |

---

## 5. Upload integrity: one consistent source video

### 5.1 The problem

The presigned POST is valid for its whole expiry time. Anyone holding it, including the user's own browser retrying, could upload again and replace `uploads/{jobId}/video` while transcription or frame extraction is reading it.

### 5.2 The chosen mechanism: accept once, then freeze an ETag-pinned copy

1. **Accept exactly one upload.** On the S3 event, `start_transcription` reads the event's `eTag` and `size` **(verify: present in the event)**. It checks the object with `HeadObject(IfMatch=eTag)` and then makes a conditional update: `CREATED → UPLOADED, SET upload_etag=:etag, upload_size=:size IF status=CREATED`. Any later upload event, from a duplicate or an overwrite, either fails this condition or carries an ETag different from `upload_etag`. Either way it's ignored.
2. **Freeze.** `CopyObject` from `uploads/{id}/video` to `sources/{id}/video` with `CopySourceIfMatch = upload_etag`. If the upload was overwritten in the meantime, the copy fails with a precondition error and the job goes to `FAILED / UPLOAD_CHANGED` (permanent: "The video changed during upload. Please start again."). The copied object's ETag is recorded as `source_etag`.
3. **No one else can write to `sources/`.** Only `start_transcription`'s IAM role has `s3:PutObject` there. Presigned POSTs are only ever issued for `uploads/`. `sources/` has no trigger.
4. **Every reader uses the frozen copy.** Transcribe's `MediaFileUri` is `sources/{id}/video`. `EXTRACTING_FRAMES` downloads with `GetObject(IfMatch=source_etag)` as a belt-and-braces check. The recipe records `source.video_etag`.
5. **Clean up:** after `TRANSCRIBING`, delete `uploads/{id}/video`. A lifecycle rule (1 day) removes anything left over, such as later overwrite attempts.
6. **Check before paying for transcription:** run `ffprobe` on a short-lived presigned GET of `sources/` **(verify: ffprobe reads MP4/MOV metadata over HTTPS with range requests, including when the index is at the end of the file)**. Reject anything over 20 minutes (`VIDEO_TOO_LONG`), with no audio (`NO_AUDIO`), or undecodable (`VIDEO_UNREADABLE`), all permanent. Save the result as `work/{id}/probe.json` for later use. If the HTTPS approach fails in testing, download the video to `/tmp` in `start_transcription` instead (timeout and `/tmp` raised).

`CopyObject` of an object up to 500 MB is one API call (single-request copy limit is 5 GB) **(verify)**. Its time isn't measured **(estimate: well under the 180 s timeout)**.

### 5.3 Upload limits that are actually enforced

- The presigned POST policy sets an **exact key**, `content-length-range` from 1 byte to 500 MB, `Content-Type` limited to `video/mp4` or `video/quicktime`, and **expires in 10 minutes**. Whether S3 checks expiry at the start or the end of a long upload is something to confirm **(verify)**.
- One presigned POST per job. Jobs are rate-limited and capped per day (§12.3).
- The size is checked again with `HeadObject`. The real format, duration and streams are checked with `ffprobe`. The browser's `Content-Type` is not trusted on its own.

### 5.4 Alternatives considered

| Alternative | Verdict |
|---|---|
| **S3 versioning** and recording the `VersionId` | Rejected. Transcribe's `MediaFileUri` takes a bucket and key, apparently with no version **(verify)**, so it would read the latest version anyway. Versioning also keeps every overwrite as stored data. |
| **Presigned PUT with a signed `If-None-Match: *`**, making the URL create-only | Deferred, as optional hardening. S3 supports conditional writes on PutObject, but how a signed conditional header behaves in a presigned URL needs testing **(verify)**. A PUT also loses the POST policy's size range. The freeze already guarantees consistency. |
| Trusting the upload key and hoping it isn't reused | Rejected. That's the bug. |

---

## 6. Pipeline stages: the speech path (MVP)

Write the stage logic as plain Python modules that also run locally: `python local_run.py transcript.json [video]`. The Lambda handler is a thin wrapper.

### 6.1 TRANSCRIBING, and the Hinglish validation experiment

**The risk.** Mixing Hindi and English in one sentence is the main technical risk in this project. Choosing Hindi and English options in Transcribe **doesn't guarantee** accurate code-switching. Multi-language identification is designed for language changes between stretches of speech, and how well it handles a switch in the middle of a sentence is unknown **(verify)**.

**Language configuration.** The upload screen asks: *"What language does the cook mostly speak?"*

| UI choice | `language_mode` | Transcribe setting |
|---|---|---|
| Mostly Hindi / Hinglish | `hi_mixed` | **Decided by the experiment below:** `hi-IN`, or multi-language identification with `[hi-IN, en-IN]`, with or without a custom vocabulary |
| Mostly English (Indian) | `en` | `en-IN` |

**Experiment** (before the event in the console if the rules allow it, otherwise the first 2–3 hours of Day 1):

| Item | Plan |
|---|---|
| Test clips | 3 clips of 1–2 min each of realistic Hinglish cooking speech: ideally the demo cook, plus at least one other speaker or regional accent. Include ingredient names (*haldi, jeera, hing, besan, kasuri methi*), cooking terms (*tadka, bhunao, dum, kadhai*), quantities (*do chammach, aadha cup, thoda sa*) and English words in the middle of sentences ("ab isme **oil** daalo, **medium flame** pe"). |
| Reference | Type a careful reference transcript of **one** clip by hand (about 150–250 words, 30–45 min of work). This is test data, not project code. |
| Settings | (A) `hi-IN` (B) `en-IN` (C) multi-language `[hi-IN, en-IN]` (D) the best of A and C plus a custom vocabulary (if supported for `hi-IN`, verify) |
| Measures | (1) mid-sentence English words: correct, transliterated or lost; (2) ingredient names correct out of total; (3) cooking terms correct out of total; (4) **quantities and numbers correct out of total**; (5) regional pronunciations: where the second speaker differs; (6) **script**: Devanagari, Latin, or mixed, and whether it's consistent; (7) **word timestamps**: spot-check 10 words per clip against the video; (8) missing words (deletions) and invented words (insertions) compared with the reference; (9) whether word-level timestamps exist in the multi-language output **(verify)**. |
| Targets (estimate) | Quantities and numbers ≥ 90 % correct, ingredient names ≥ 80 %, no runs of missing speech, spot-checked timestamps within about 0.5 s. These are planning targets for "good enough to demo", not known Transcribe capabilities. |
| Record | Fill in the results table below and choose the `hi_mixed` setting. **(decision)** |

| Setting | Mid-sentence English | Ingredients | Terms | Quantities | Script | Timestamps | Missing / invented words | Verdict |
|---|---|---|---|---|---|---|---|---|
| A `hi-IN` | | | | | | | | |
| B `en-IN` | | | | | | | | |
| C multi-language | | | | | | | | |
| D best + vocabulary | | | | | | | | |

**If quality isn't good enough** (fallbacks, in order):
1. Use the best setting plus a custom vocabulary.
2. Mark low-confidence utterances (`asr_confidence` below 0.6, estimate) as "may be misheard" in the UI, and add them to *Needs checking*.
3. Choose demo videos that work acceptably, and **say openly in the demo** that mixed-language transcription is imperfect.
4. Optional extra: **user corrections**. The user can type a correction for one utterance. It's stored as `user_correction` next to the original, shown as "Corrected by user", and the job can re-run from `SEGMENTING`. The original text stays.
5. **Never:** let a model "fix" the transcript text, translate it in place, or transliterate it. A model may *suggest* a likely mishearing in *Needs checking*, labeled as a suggestion (optional).

**Keeping the original words:** the raw Transcribe JSON is never changed. Utterance `text` is Transcribe's words exactly as returned, in whatever script Transcribe used. Translations are stored separately with `translation_by: "model"` and always labeled. "Exact" speech timestamps means **copied unchanged from Transcribe**. How accurate those times are is Transcribe's own accuracy, which the experiment spot-checks.

### 6.2 SEGMENTING

**Part 1: utterances (code).** Unchanged from revision 2. Signals: sentence-ending punctuation (whether `hi-IN` output includes punctuation is unknown, **verify**), pauses of 1.5 s or more always split, pauses of 0.6–1.5 s split if the utterance already has at least 6 words, split anything over 30 words or 15 s at its largest gap, and join fragments under 3 words to a neighbor (all estimates). Each utterance gets `id`, `speech_start` (first word's `start_time`), `speech_end` (last word's `end_time`), the exact `text`, `asr_confidence` (lowest word confidence) and any cue words with their times. Cue words are pointing phrases like "like this", "itna", "aisa", "dekhiye".

**Part 2: meaning (one Bedrock Converse call).** Unchanged contract. The model returns utterance classes (`instruction`, `tip`, `context`, `chatter`, `unresolved`), optional labeled translations, steps (title, AI-simplified instruction, `utterance_ids`, `tip_ids`), ingredients (`name`, `name_as_spoken`, `utterance_ids`, `quantity_as_spoken`), `general_tip_ids` and `unresolved` notes. **Only IDs, never times or quotes.**

**Checks in code:** every referenced ID exists; utterances without a class become `unresolved`, never dropped; an `instruction` utterance outside any step becomes `unresolved`; steps are re-sorted by `speech_start`; `quantity_as_spoken` must appear exactly in a referenced utterance, otherwise the full utterance text replaces it. Spoken-quantity checks are in §7.4.

**Deterministic fallback** (invalid output after one repair attempt, or the final attempt): group utterances at pauses of 3 s or more into rough steps, class every utterance `unresolved`, set each `instruction` to the joined original text, and warn "Couldn't organize this automatically. Showing the cook's words in order."

### 6.3 ASSEMBLING (code only)

Merges utterances, segments and, when present, the frame manifest and visual results into `recipe.json` (§9). It applies the timestamp model (§7.3) and quantity rules (§7.4), builds `gaps` and `warnings`, and sets `DONE`. **With visuals off or degraded, this is the speech-only recipe, which is the MVP.**

---

## 7. Pipeline stages: the visual enhancement

Controlled by the `VISUALS_ENABLED` environment variable. When it's off, `SEGMENTING` goes straight to `ASSEMBLING`.

### 7.1 EXTRACTING_FRAMES

1. Download `sources/{id}/video` with `IfMatch=source_etag`. Reuse `probe.json`.
2. **Search window for each step:** `[speech_start − 6 s, next step's speech_start + 3 s]`, clamped to the video. This is only where frames are taken from; it says nothing about when the action happens.
3. **Frame plan** (estimates): at most 8 frames per step, at most 150 per job, at most 25 steps analyzed. Frames closer than 3 s are merged.

   | Role | Time | Why |
   |---|---|---|
   | `before` | window start | Gives an observation **before** the action, so the start can be bounded |
   | `cue` | each cue word + 1 s | The cook is showing something |
   | `fill` | evenly spaced, gaps of about 10 s or less, widening for long steps up to the cap | Gives boundary observations and catches silent actions |
   | `end` | window end − 2 s | The finished state; gives an observation **after** the action, so the end can be bounded |

4. **Extract** each frame on its own **by time in seconds** (correct for variable frame rate), with automatic rotation:
   `ffmpeg -ss <t> -i video -frames:v 1 -vf scale=768:-2 -q:v 4 -y out.jpg`. Clamp `t` to `[0, duration − 0.25]`. Run 4 at a time, each with a 20 s timeout.
5. **Frame timestamps:** the manifest stores the time that was asked for. With input seeking, FFmpeg returns the frame shown at or just after that time, so the true time is within about one frame interval (roughly 33–42 ms at 24–30 fps) **(verify for variable-frame-rate phone video)**. That's negligible compared with the gaps between frames, and the schema calls these "sampled times".
6. **Check:** the file exists and is larger than about 2 KB. If not, retry once at `t − 0.5 s`. If that also fails, record `status: "missing"` with a reason and carry on. Write `frames.json` last.
7. **Degrade:** if the video can't be decoded at all, `visuals_status = unavailable` and the job advances to `ASSEMBLING`. It never fails.

### 7.2 ANALYZING_VISUALS (direct Converse, one call per step)

Each step whose `visuals/step-NN.json` doesn't exist yet gets one call (3 at a time, with the continuation check). The input is the step instruction, the original utterances plus translations, the ingredients used in the step with their quantities as spoken, and **only frames with status `ok`**, each labeled with its ID and its time relative to the step.

The output, a forced-tool `record_step_visuals` call checked with Pydantic:

```json
{
  "frame_states": [
    {"frame": "s3-f1", "action": "absent"},
    {"frame": "s3-f2", "action": "present"},
    {"frame": "s3-f3", "action": "unclear", "note": "steam hides the pan"}
  ],
  "action_label_confidence": "medium",
  "observations": [
    {"text": "Carrots look softened and darker orange", "frames": ["s3-f6"], "confidence": "high", "unspoken": false},
    {"text": "The flame is turned down", "frames": ["s3-f4"], "confidence": "medium", "unspoken": true}
  ],
  "counts": [
    {"item": "cashew pieces", "ingredient": "cashews", "count": 6, "frames": ["s7-f3"],
     "being_added": true, "all_items_distinct": true, "confidence": "high"}
  ],
  "measurements": [
    {"ingredient": "sugar", "reference_type": "marked_measuring_cup", "reference_frames": ["s3-f5"],
     "reading": "Filled to roughly two-thirds; the top marking is partly hidden by the hand",
     "min": 0.5, "max": 0.75, "unit": "cup", "confidence": "medium"}
  ],
  "not_estimable": [{"ingredient": "ghee", "reason": "Poured straight from the jar; no measuring tool visible"}],
  "not_visible": ["the heat setting on the stove"]
}
```

The model **labels frames and describes them**. It never gives times, interval boundaries, recipe quantities or evidence kinds. Code works all of those out. Any frame in `frame_states` it leaves out counts as `unclear`. Frame IDs it invents are discarded.

### 7.3 Timestamp model: four kinds of time

| Kind | Fields | Meaning | Certainty |
|---|---|---|---|
| **Speech time** | `speech_start`, `speech_end` (step and utterance) | When the words were spoken | **Copied unchanged** from Transcribe's word times. Never adjusted. |
| **Sampled frame time** | `frames[].t`, `frame_states[].t` | When a frame was taken and what the model saw in it | **Observed.** The time is accurate to about one frame (§7.1). The present/absent label is the model's judgment, with its confidence. |
| **Seen span** | `action.first_seen`, `action.last_seen` | Times of the first and last frames labeled `present` | Observed sample times, **not** boundaries |
| **Boundary interval** | `action.start_between: [after, at_or_before]`, `action.end_between: [at_or_after, before]` | The action **started** after the last `absent` frame and at or before the first `present` frame, and **ended** at or after the last `present` frame and before the next `absent` frame | **Estimated interval.** Either side can be `null`, meaning **unknown**. |

**How code computes the boundary intervals** (deterministic, using real frame times, so uneven gaps between frames are handled automatically):
- Only frames labeled `present` or `absent` count as observations. `unclear` and `missing` frames are skipped, so they **widen** the interval rather than inventing a boundary.
- `start_between = [t of the last absent frame before first_seen, first_seen]`. If there's no earlier `absent` frame, the lower bound is `null` ("already happening in the first usable frame; start not observed").
- `end_between = [last_seen, t of the first absent frame after last_seen]`. If there's no later `absent` frame, the upper bound is `null` ("still happening in the last usable frame, or the frame after it is missing").
- `absent` frames *between* `present` ones (a hand leaving the shot while stirring) are kept in `frame_states` and shown as "seen on and off". They aren't treated as boundaries.
- No `present` frames: `action.status = "not_observed"`. Visuals not run or degraded: `action.status = "not_analyzed"`. Either way, no interval.
- The interval says nothing about speech. The ghee can be mentioned at 83.4 s and first seen being poured at 96.0 s.

**Optional extra: tightening a boundary by bisection** (deterministic, using direct Converse). For a boundary bounded on both sides, extract one frame at the midpoint of the interval and ask a single present-or-absent question. Up to 3 rounds per boundary cuts its width by up to 8 times. Code chooses the times and records each new frame in the manifest with `role: "refine"`. This is a better use of "looking again" than an agent, because it's predictable.

### 7.4 Quantity rules (code-enforced, strict)

**Principle:** a frame observation is a fact about **that frame**. A recipe quantity is a claim about **what the recipe requires**. They are kept separate. The first only becomes the second under the strict conditions below. **If the evidence isn't enough, the answer is `not_estimable`.**

Each time an ingredient is used, it gets **one recipe-level quantity**, decided in this order:

| Order | Kind | Required evidence (all must hold) | Shown as |
|---|---|---|---|
| 1 | **`spoken`** | The cook said an amount in an utterance referenced for this ingredient. **Code checks** that the utterance's original text contains a number token: a digit, or a word from a small Hindi/Hinglish/English number list such as *ek, do, teen, aadha, paav, dedh, one, two, half*. Otherwise the claim drops to `not_estimable` and is added to *Needs checking*. Units are kept **as said**. "cup", "katori", "chammach" and "glass" are **not converted**. Household units get a note: "household measure; size not standardized". | "2 cups (दो कप): said by the cook" |
| 2 | **`observed`** (recipe-level, rare) | A count of **separate, distinct items** (`all_items_distinct`), **seen being added** (`being_added`), confidence `high`, **and** the step's adding action is bounded on both sides (both `start_between` bounds known), **and** the count is the same in every frame that shows it, **and** nothing in speech contradicts it. | "3 green chillies: seen being added (the cook didn't say an amount)" |
| 3 | **`estimated`** | A **calibrated reference** from the allow-list, visible in the cited frame: `marked_measuring_cup`, `marked_measuring_jug`, or a `marked_measuring_spoon` (size printed on it, or clearly part of a labeled set). A reading is given as a **range** (`min < max`) in the reference's unit, with confidence `medium` or `high`. | "≈ ½–¾ cup: estimated from a marked measuring cup (frame at 2:42)" |
| 4 | **`not_estimable`** | **Anything else: this is the default.** The original phrase is kept (`as_spoken`, e.g. "थोड़ा सा / a little"). Any frame observation goes in `seen` without becoming a quantity. | "A little (थोड़ा सा). The amount can't be determined from the video." |

**References that never count as calibration:** ordinary spoons, ladles, katoris, glasses, mugs, hands, pinches, fistfuls, and "looks like about a teaspoon". **Labeled packages** ("200 ml cream") are recorded as observations ("a 200 ml pack is poured in"), not quantities, because whether the whole pack went in usually can't be confirmed.

**Counts are scoped to a frame by default.** "6 cashew pieces visible being added in this frame" is an `observed` claim on the step. The recipe quantity stays `not_estimable`, with `seen: "6 pieces seen being added at 7:41 (total not confirmed)"`, unless all of the conditions in row 2 hold.

**Confidence** (the model's own judgment, not a probability; shown as a word):

| Level | Meaning | Effect |
|---|---|---|
| `high` | Clear in at least one sharp frame: readable markings, distinct countable items | Can support an observation or estimate |
| `medium` | The reference is clear but the reading is approximate, or partly hidden | Can support an observation or estimate (not a recipe-level count) |
| `low` | Anything else | **Dropped:** observations aren't shown and quantities become `not_estimable`. The model's note is kept in the visuals file for debugging. |

**More rules:**
- A spoken amount always takes priority. If the video seems to disagree, the visual result becomes an observation plus a *Needs checking* note.
- An ingredient used in several steps gets one quantity per step. **Quantities are never added together.**
- An estimate never loses its label anywhere: not in the ingredient list, the step, or an export.
- With visuals off, every quantity is `spoken` or `not_estimable`.

### 7.5 What happens if visual analysis fails or takes too long

| Situation | Result |
|---|---|
| One step's call fails after repair | That step gets `visual_analysis: "unavailable"` with a reason. The other steps continue. |
| More than half the frames are missing | Warning: "Visual evidence is limited for this video" |
| The stage runs out of attempts, continuations or `visuals_deadline_at` | Degrade: `ASSEMBLING` with the steps that finished (`partial`) |
| The video can't be decoded | `unavailable` for the whole job; speech recipe |
| The visual feature isn't ready by the Day-4 freeze | Ship with `VISUALS_ENABLED=false`. The MVP doesn't change. |

### 7.6 Strands Agents: optional, not part of the MVP

- **What actually benefits from Strands:** an open-ended "look again" loop, where the model decides that a frame is blurry or hidden and asks for nearby frames through a `look_at(t)` tool, for at most 3 calls per step. Strands cuts the boilerplate of the tool-use loop and gives a structured-output helper. **That's the only place it adds anything.**
- **Why it isn't needed:** every core function is one structured call, which direct Converse with a forced tool handles. Boundary refinement is better done by deterministic bisection (§7.3). A manual Converse tool loop is about 40 lines (estimate) if a "look again" step is ever wanted.
- **The direct Converse version** (what gets built): `analyze_step(step) -> StepVisuals` makes one Converse call with the frames and a forced `record_step_visuals` tool, checks the result, repairs once, then marks the step `unavailable`.
- **If the event requires Strands (decision):** put a Strands agent behind the same `analyze_step` interface, time-boxed to 2 hours on Day 4. It can be a single-call agent with no tools at first. Its output goes through exactly the same checks. If it causes any trouble (package size, cold starts, behavior), switch back to direct Converse.

---

## 8. Models and code: who owns what

| The model interprets | Code decides (deterministically) |
|---|---|
| Utterance class, step grouping, titles | Utterance boundaries, IDs, **all speech times** |
| AI-simplified `instruction` (always labeled) | **The cook's text, exactly as transcribed** |
| Translations (always labeled) | Frame times, files and statuses; which frames were analyzed |
| Present/absent/unclear label for each frame | `first_seen`, `last_seen`, **boundary intervals** |
| Visual descriptions, counts, readings with reference type and confidence | **Evidence kind** for each claim, quantity resolution (§7.4), dropping low-confidence results, defaults, ordering, gaps, the final JSON |

**Bedrock calls:**
- botocore `retries={"mode": "adaptive", "max_attempts": 5}` and `read_timeout=120` (estimates).
- At most 3 vision calls at once.
- Model IDs come from environment variables.
- Forced tool choice if the model supports it **(verify)**; otherwise JSON-only output plus parsing.
- Pydantic checks, then semantic checks.
- One repair attempt that includes the validation errors.
- Then the fallback: deterministic segmenting, or the step marked `unavailable`.
- Prompts and responses are **not logged**, only their sizes and the validation error codes.

---

## 9. Recipe JSON schema (version 3)

Stored at `work/{jobId}/recipe.json`. Quotes and frames each live in **one list**. Everything else refers to them by ID.

### 9.1 Top level

```json
{
  "schema_version": 3,
  "job_id": "3f9c2e1a-…",
  "title": "Gajar ka Halwa",
  "source": {"duration_s": 612.4, "video_etag": "9b2c…", "language_mode": "hi_mixed", "transcribe_setting": "hi-IN"},
  "visuals_status": "partial",
  "utterances":  [ /* 9.2 */ ],
  "frames":      [ /* 9.2: every planned frame, including missing ones */ ],
  "ingredients": [ /* 9.3 */ ],
  "steps":       [ /* 9.4 */ ],
  "tips":        [{"utterance": "u41", "step": null}],
  "context":     ["u2", "u3"],
  "unresolved":  [{"utterance": "u18", "note": "'That one' is not identified"}],
  "gaps":        ["Number of servings never mentioned", "Amount of ghee can't be determined"],
  "warnings":    ["Visual analysis unavailable for step 5"]
}
```

### 9.2 Utterances and frames

```json
"utterances": [
  {"id": "u14", "speech_start": 83.42, "speech_end": 86.91, "text": "अब इसमें थोड़ा सा घी डालिए",
   "translation": "Now add a little ghee to this", "translation_by": "model",
   "class": "instruction", "asr_confidence": 0.91, "step": 3}
],
"frames": [
  {"id": "s3-f1", "t": 77.4,  "role": "before", "status": "ok", "key": "work/3f9c…/frames/s3-f1.jpg"},
  {"id": "s3-f8", "t": 214.5, "role": "end",    "status": "missing", "reason": "extraction failed twice"}
]
```

### 9.3 Ingredients (recipe-level quantities, one per use)

```json
[
  {"name": "milk", "name_as_spoken": "दूध", "uses": [
    {"step": 3, "quantity": {"kind": "spoken", "text": "2 cups", "as_spoken": "दो कप", "utterances": ["u16"],
                             "unit_note": "Cup as said by the cook; size not confirmed"}}]},
  {"name": "sugar", "name_as_spoken": "चीनी", "uses": [
    {"step": 3, "quantity": {"kind": "estimated", "min": 0.5, "max": 0.75, "unit": "cup", "confidence": "medium",
                             "reference": "marked_measuring_cup",
                             "basis": "Printed markings visible; filled to roughly two-thirds; top marking partly hidden",
                             "frames": ["s3-f5"]}}]},
  {"name": "ghee", "name_as_spoken": "घी", "uses": [
    {"step": 3, "quantity": {"kind": "not_estimable", "as_spoken": "थोड़ा सा", "as_spoken_translation": "a little",
                             "reason": "Poured straight from the jar; no measuring tool visible",
                             "utterances": ["u14"], "frames": ["s3-f2"]}}]},
  {"name": "cashews", "uses": [
    {"step": 7, "quantity": {"kind": "not_estimable", "as_spoken": null,
                             "reason": "Amount not said; only one frame shows them being added",
                             "seen": "6 pieces seen being added at 7:41 (total not confirmed)", "frames": ["s7-f3"]}}]}
]
```

### 9.4 One step showing every distinction

```json
{
  "n": 3,
  "title": "Cook the carrots in ghee, then add milk and sugar",
  "instruction": "Add ghee to the grated carrots and cook on low heat, stirring, until soft. Add the milk and the sugar.",

  "utterances": ["u14", "u15", "u16", "u17"],
  "speech_start": 83.42,
  "speech_end": 131.06,

  "visual_analysis": "partial",
  "frame_states": [
    {"frame": "s3-f1", "t": 77.4,  "action": "absent"},
    {"frame": "s3-f2", "t": 96.0,  "action": "present"},
    {"frame": "s3-f3", "t": 118.0, "action": "unclear"},
    {"frame": "s3-f4", "t": 140.0, "action": "present"},
    {"frame": "s3-f5", "t": 162.0, "action": "present"},
    {"frame": "s3-f6", "t": 184.0, "action": "present"},
    {"frame": "s3-f7", "t": 204.0, "action": "present"}
  ],
  "action": {
    "status": "observed",
    "first_seen": 96.0,
    "last_seen": 204.0,
    "start_between": [77.4, 96.0],
    "end_between": [204.0, null],
    "end_unknown_reason": "The next planned frame (214.5 s) could not be extracted",
    "label_confidence": "medium"
  },

  "claims": [
    {"kind": "spoken", "text": "Add 2 cups of milk", "utterances": ["u16"]},
    {"kind": "observed", "text": "Carrots look softened and darker orange", "frames": ["s3-f6"], "confidence": "high"},
    {"kind": "observed", "text": "The flame is turned down (not mentioned in speech)", "frames": ["s3-f4"], "confidence": "medium", "unspoken": true},
    {"kind": "estimated", "text": "Sugar: about ½–¾ cup, read from a marked measuring cup", "ingredient": "sugar", "frames": ["s3-f5"], "confidence": "medium"},
    {"kind": "not_estimable", "text": "Ghee: a little (थोड़ा सा). The amount can't be determined from the video", "ingredient": "ghee",
     "utterances": ["u14"], "frames": ["s3-f2"]}
  ],
  "tips": ["u17"]
}
```

**Field rules:**
- `speech_*` are copied from Transcribe. `frames[].t` and `frame_states[].t` are sampled times. `action.first_seen` and `last_seen` are sampled times of `present` frames. `start_between` and `end_between` are **estimated intervals**; a `null` side means **unknown**. There is no single "action start" number.
- In the example, `s3-f3` is `unclear` and doesn't affect the bounds. `s3-f8` is missing, so the end has no upper bound. `visual_analysis` is `partial` because a frame is missing.
- `spoken` claims need `utterances`. `observed` claims need `frames` and `confidence` (`medium` or higher). Estimated and not-estimable quantity claims point to an ingredient, whose `uses[].quantity` holds the full evidence (§9.3).
- `instruction` is always model-written and labeled. The cook's words are always the `utterances`.

---

## 10. API contracts

All responses use JSON, `Cache-Control: no-store`, and CORS from the Function URL configuration (the Amplify domain plus `localhost`). Error bodies look like `{"error": {"code": "…", "message": "…"}}`.

### `POST /jobs` (`create_job`)

| | |
|---|---|
| Headers | `Content-Type: application/json`, `X-Demo-Code: <code>` |
| Body (≤ 2 KB) | `{"file_size": 412337152, "content_type": "video/mp4", "language_mode": "hi_mixed"}` |
| Validation | `file_size` is an integer from 1 to 524 288 000; `content_type` is `video/mp4` or `video/quicktime`; `language_mode` is `hi_mixed` or `en`; **no other fields**; demo code 20–64 characters from a fixed set |
| 201 | `{"job_id": "<uuid>", "job_token": "<43-char base64url>", "upload": {"url": "…", "fields": {…}, "expires_in": 600}, "limits": {"max_mb": 500, "max_minutes": 20}}` |
| Errors | `400 INVALID_REQUEST`, `401 BAD_DEMO_CODE`, `413 FILE_TOO_LARGE`, `415 UNSUPPORTED_TYPE`, `429 RATE_LIMITED` (with `Retry-After`), `429 DAILY_LIMIT_REACHED`, `503 JOBS_DISABLED` |

### `GET /jobs/{job_id}` (`job_api`)

| | |
|---|---|
| Headers | `Authorization: Bearer <job_token>` |
| 200 | `{"job_id", "status", "stage_label", "visuals_status", "updated_at", "warnings": [], "error": null \| {"code", "message", "retryable"}, "recipe": null \| {…}, "media": null \| {"video_url", "frame_urls": {"s3-f2": "…"}, "expires_in": 3600}}`. `recipe` and `media` are only included when the status is `DONE`. |
| Errors | `404 NOT_FOUND` for a malformed ID, malformed token, missing job, wrong token or expired job (**all the same**); `429 RATE_LIMITED` |

### `POST /jobs/{job_id}/retry` (`job_api`)

| | |
|---|---|
| Headers | `Authorization: Bearer <job_token>` |
| 202 | `{"status": "<failed stage>", "message": "Retry scheduled; it will start within about a minute."}` |
| Errors | `404 NOT_FOUND`, `409 NOT_RETRYABLE` (not `FAILED`, or `retryable = false`), `429 RATE_LIMITED` |

**Internal events** (no public access): `start_transcription` accepts an S3 event or `{"job_id"}` from `recover_jobs`. `build_recipe` accepts an S3 event or `{"job_id", "stage", "continuation"}`. Both check the job ID format and that the job is in the expected state.

---

## 11. Frontend (React + Vite on Amplify Hosting)

1. **Upload:** enter the demo code (first visit; kept in `sessionStorage`), choose a file, answer the language question, see the limits. Browser checks are only for convenience. Uses the presigned POST, with progress.
2. **Processing:** poll every 5 s. Stage labels: *Uploaded → Listening to the cook → Finding the steps → Picking key moments → Watching the video → Writing the recipe*. If visuals degrade, show "Video analysis was partial; the recipe uses speech for some steps". On `FAILED`: the plain message, plus **Retry** if retryable.
3. **Recipe:**
   - **Legend:** 🗣 Said by the cook · 👁 Seen in the video (in a specific frame) · ≈ Estimated (from a measuring tool) · ? Couldn't determine · ✎ AI-simplified · 🌐 Machine translation · ⚠ May be misheard
   - **Ingredients:** one line per use, with the kind badge. Estimates always show the range and the reference ("≈ ½–¾ cup, from a marked measuring cup"). `not_estimable` shows the cook's phrase, plus any `seen` note in muted text ("6 pieces seen being added; total not confirmed").
   - **Step card:** instruction (✎), *In the cook's words* (original text, labeled translation, ⚠ marks), claims with badges, thumbnails (missing frames show a grey "Frame unavailable" tile; every thumbnail shows its sampled time), and the **timing block**:
     - **🗣 Said 1:23–2:11** [▶ Hear it]: "from the transcript"
     - **👁 First seen 1:36 · last seen 3:24** [▶ See it]: "times of video frames"
     - **Started between 1:17 and 1:36 · ended after 3:24 (end not observed)**: "estimated from frames; exact moment unknown"
     - Not observed: "The action wasn't identified in the analyzed frames." Not analyzed: "Video not analyzed for this step."
     - Optional: a small timeline with a solid bar for the speech, dots for frames (filled = present, hollow = absent, grey = unclear or missing), and hatched bands for the boundary intervals.
   - **Hear it** seeks to `speech_start − 1 s`. **See it** seeks to `first_seen`, an observed frame time, never an estimated boundary.
   - Panels: *Andaaz tips*, *Story and context*, *Needs checking*, *What the video didn't tell us*, a warnings banner, and the full transcript tab.
   - If a presigned URL gives a media error, fetch fresh URLs from `GET /jobs/{id}`.

---

## 12. Security, abuse protection and logging

### 12.1 Who can do what

| Action | Protection |
|---|---|
| Create a job (this costs money) | **Demo access code** typed by the user. The Lambda stores only `DEMO_CODE_SHA256` (a NoEcho SAM parameter put into an environment variable), so the code itself isn't readable even in the console. Constant-time comparison. Per-IP lockout. Per-IP and **global daily** caps. |
| Read a job or recipe, get media URLs, retry | **Job token** (256-bit random, returned once, stored as a SHA-256 hash). Constant-time comparison. Every failure returns the same 404. Per-IP limit on failed attempts. |
| Upload | A presigned POST tied to one key, with a size range, type, and 10-minute expiry, one per job. The freeze ignores everything after the first accepted upload. |
| Read media | Presigned GET URLs (1 hour), only issued after the token check |
| Write `sources/`, `transcripts/`, `work/` | Only the pipeline functions' IAM roles |

### 12.2 Defense against tampering

- **Job ID and token tampering:** strict format checks (UUIDv4, and 43-character base64url) **before** any database access. Lookups are by job ID only. The token is compared by hash. Wrong or malformed input gets the same 404 as a missing job, so there's nothing to learn. A 256-bit token can't be guessed. The job ID on its own grants nothing.
- **Request checks:** reject bodies over 2 KB, unknown fields, wrong types or out-of-range values. File names are never used; all keys are generated by the server. Path parameters are matched against exact patterns.
- **Source IP** comes from the Function URL's `requestContext.http.sourceIp` **(verify: taken from the connection, not a client header)**. `X-Forwarded-For` is never trusted.

### 12.3 Rate limits and caps (counters in DynamoDB)

Each check is one conditional `UpdateItem`: `ADD count :1` with `ConditionExpression: attribute_not_exists(count) OR count < :limit`, and a TTL on the item. Fixed windows (estimates; tune):

| Limit | Value (estimate) | When exceeded |
|---|---|---|
| Wrong demo codes per IP | 5 per 15 min | `429` for the rest of the window (lockout), checked **before** the code is compared |
| Jobs created per IP | 5 per hour | `429 RATE_LIMITED` |
| **Jobs created globally** | **30 per UTC day** | `429 DAILY_LIMIT_REACHED`. **This is the real cost bound.** |
| `job_api` requests per IP | 120 per min (one tab polling every 5 s uses 12) | `429` |
| Failed token checks per IP | 20 per 10 min | `429` |

**Limits on cost per job:** at most 20 minutes of audio (checked by ffprobe before Transcribe), at most 25 steps analyzed, 8 frames per step, 150 frames per job, at most 3 refine frames per boundary. **Daily spend ≤ daily job cap × cost ceiling per job.** Work out the per-job ceiling from current Transcribe and Bedrock prices on Day 1 **(estimate)**.

**Honest limits of this approach:** per-IP limits can be dodged by many IPs, and a shared NAT can throttle legitimate users together. Every request, even a rejected one, still invokes a Lambda and writes a counter. A flood therefore costs Lambda and DynamoDB request charges, which are small per request but not zero. Reserved concurrency limits how fast that can happen, but it isn't rate limiting. The **global daily cap** is what prevents expensive Transcribe and Bedrock usage. An AWS Budget alert is a backstop, not a real-time guard, because billing data arrives with a delay **(verify)**.

### 12.4 Kill switch (runbook)

- **Immediate:** set `create_job`'s reserved concurrency to 0 in the console. Every request is throttled.
- **Clean:** `JOBS_ENABLED=false` (SAM parameter → environment variable) → `503 JOBS_DISABLED`.
- Change the demo code by redeploying with a new hash. Turn off the Scheduler schedule only after all jobs have reached a terminal state.

### 12.5 Bucket and IAM

- Block Public Access, SSE-S3, a bucket policy that denies non-TLS requests, and CORS on the bucket for presigned POST and GET from the allowed origins only.
- Least-privilege roles:
  - `create_job`: the table, and a presigned POST for `uploads/*`.
  - `start_transcription`: the table; get and delete on `uploads/*`; get and put on `sources/*`; put on `transcripts/*`, because Transcribe writes using the caller's permissions **(verify)**; `transcribe:StartTranscriptionJob`.
  - `build_recipe`: the table; get on `sources/*` and `transcripts/*`; get and put on `work/*`; `bedrock:InvokeModel` on the chosen model ARNs; invoke itself.
  - `job_api`: the table; get on `work/*`, and presigned GETs for `sources/*` and `work/*`. **No invoke permission and no Transcribe access.**
  - `recover_jobs`: the table; `s3:GetObject` (HEAD) on `uploads/*`; `transcribe:GetTranscriptionJob`; invoke `start_transcription` and `build_recipe`.

### 12.6 Logging without secrets

- **Never log the raw event.** Function URL events include `Authorization` and `X-Demo-Code`.
- Log only a fixed set of fields: request ID, route, HTTP status, `job_id`, `hmac(ip)`, stage, attempt, duration, `error_code`.
- Never log tokens, the demo code, presigned URLs, transcript text, translations, prompts or model responses. Log sizes and validation error codes instead, and cut any error messages short.
- CloudWatch log retention is 14 days.

### 12.7 Rejected or deferred options

| Option | Why not, for now |
|---|---|
| **AWS WAF rate-based rules** | WAF can't be attached directly to Lambda Function URLs **(verify)**. It would need CloudFront in front, with origin access control for the Function URL. That's a monthly charge per web ACL plus per rule and per request **(verify current pricing)**, and half a day of setup and debugging. Not justified while there's a global cap. |
| **API Gateway REST API usage plans** | Their API keys would sit in the browser, so they wouldn't be secret. Limits apply per key, not per person. |
| **API Gateway HTTP API throttling** | Route-level throttling applies to everyone together, not per client **(verify)**. It stays the **fallback if Function URLs are blocked**, and then its throttling is a free extra global limit. |
| **Cognito** (§12.8) | About half a day. Deferred. |

### 12.8 The trade-off, stated plainly

This is **not user authentication**. The demo code is shared and identifies nobody. A job token is a bearer secret. Anyone who gets it, for example from `localStorage` or through a script injected into the site, can see the job until it expires. There's no revocation except deleting the job. That's acceptable for a single-person demo with consenting test videos. **It's not good enough for real family recordings from many users.** The upgrade path is a Cognito user pool through the Amplify Authenticator, a JWT check in Lambda, and an `owner_sub` on each job. That replaces the demo code and job tokens.

### 12.9 Data lifecycle

- `CREATED` jobs expire 2 hours after creation (estimate); `expires_at` is extended to 7 days when the upload is accepted.
- DynamoDB TTL deletion is delayed **(verify: can take a few days)**, so `job_api` treats anything past `expires_at` as not found.
- S3 lifecycle rules: `uploads/` after 1 day; `sources/`, `transcripts/` and `work/` after 7 days; abort incomplete multipart uploads after 1 day. **(decision: 7-day retention)**
- Optional: delete the Transcribe job record after `SEGMENTING`, and a "Delete this recipe" button.

---

## 13. Repository layout

```
andaaz-se/
├─ DESIGN.md
├─ backend/
│  ├─ template.yaml                 # SAM: bucket, table (TTL), 5 Lambdas, schedule, IAM, log retention
│  ├─ layers/ffmpeg/bin/            # static ffmpeg + ffprobe
│  ├─ src/
│  │  ├─ common/
│  │  │  ├─ jobstate.py             # claim / advance / fail_attempt / degrade / release
│  │  │  ├─ ratelimit.py            # conditional counters, quotas
│  │  │  ├─ auth.py                 # demo-code hash, token hash, format checks
│  │  │  ├─ validate.py             # request schemas
│  │  │  ├─ logsafe.py              # allow-listed structured logging
│  │  │  └─ s3keys.py               # key patterns
│  │  ├─ create_job.py
│  │  ├─ start_transcription.py     # accept, freeze, ffprobe, Transcribe
│  │  ├─ job_api.py                 # GET status, POST retry (no invokes)
│  │  ├─ recover_jobs.py            # scheduled recovery
│  │  └─ build_recipe/
│  │     ├─ handler.py
│  │     ├─ stages/segmenting.py, extracting_frames.py, analyzing_visuals.py, assembling.py
│  │     ├─ utterances.py
│  │     ├─ bedrock.py              # client config, forced-tool calls, validate, repair
│  │     ├─ intervals.py            # boundary intervals from frame states
│  │     ├─ quantities.py           # §7.4 rules, number-token check, unit notes
│  │     ├─ agent.py                # optional Strands wrapper (only if required)
│  │     ├─ schema.py               # Pydantic models (model outputs + recipe v3)
│  │     └─ prompts/segment.md, visuals.md
│  └─ local_run.py
├─ frontend/                        # Vite + React
│  └─ src/{Upload,Processing,Recipe,StepCard,TimingBlock,Ingredients,Transcript,Legend}.jsx
└─ samples/                         # demo videos, saved Transcribe JSON, Hinglish reference transcript
```

---

## 14. Deployment

### 14.1 SAM template contents (described here; not written yet)

- **Bucket:** notifications for `uploads/` → `start_transcription`, and `transcripts/` + `.json` → `build_recipe`; lifecycle rules (§12.9); CORS; Block Public Access; encryption; TLS-only policy.
- **Table:** on-demand, `pk` string, TTL on `expires_at`.
- **Five functions** with the settings in §2.2, the ffmpeg layer on `start_transcription` and `build_recipe`, and `EventInvokeConfig` (`build_recipe` MaximumRetryAttempts 0; `start_transcription` 2).
- **Function URLs** (`AuthType NONE`) with CORS on `create_job` and `job_api`.
- **Schedule:** `rate(1 minute)` → `recover_jobs`. SAM's schedule event types **(verify which one supports EventBridge Scheduler)**.
- **Log groups** with 14-day retention.
- **Parameters:** `DemoCodeSha256` (NoEcho), `IpHashKey` (NoEcho), `JobsEnabled`, `VisualsEnabled`, `TextModelId`, `VisionModelId`, `TranscribeHiMixedSetting`, `AllowedOrigins`.
- **Circular-dependency traps:** build the bucket name and function ARNs with `!Sub` from fixed names, instead of `!Ref`/`!GetAtt` in IAM policies, for the bucket ↔ notification and self-invoke cases. This is a common CloudFormation pitfall **(verify while building)**.

### 14.2 Environment variables

| Function | Variables |
|---|---|
| `create_job` | `TABLE`, `BUCKET`, `DEMO_CODE_SHA256`, `IP_HASH_KEY`, `JOBS_ENABLED`, `DAILY_JOB_CAP`, `MAX_UPLOAD_BYTES` |
| `start_transcription` | `TABLE`, `BUCKET`, `MAX_DURATION_S`, `TRANSCRIBE_HI_MIXED_SETTING`, `CUSTOM_VOCABULARY` (optional) |
| `build_recipe` | `TABLE`, `BUCKET`, `TEXT_MODEL_ID`, `VISION_MODEL_ID`, `VISUALS_ENABLED`, `MAX_STEPS`, `MAX_FRAMES` |
| `job_api` | `TABLE`, `BUCKET`, `IP_HASH_KEY` |
| `recover_jobs` | `TABLE`, `BUCKET`, `START_TRANSCRIPTION_FN`, `BUILD_RECIPE_FN` |

### 14.3 Deploy steps

1. `sam build` and `sam deploy --guided` (the first time sets the parameters).
2. Amplify Hosting: connect the repository, or upload the `frontend` build manually. Set the API URLs as build-time environment variables.
3. Put the Amplify domain into `AllowedOrigins` and redeploy.

### 14.4 Smoke tests after every deploy

- [ ] Create a job with the correct code → 201. With a wrong code six times → lockout 429.
- [ ] Upload → `TRANSCRIBING` → … → `DONE`.
- [ ] **Re-send the same upload S3 event** → still only one Transcribe job.
- [ ] **Upload again with the same presigned POST after it's been accepted** → `source_etag` doesn't change.
- [ ] **Recovery:** cause a crash during `SEGMENTING` (a test environment variable that makes it exit) → the job recovers **without the app open**, within about 12 minutes.
- [ ] `recover_jobs` shows one invocation per minute in CloudWatch.
- [ ] Wrong token → 404. Expired job → 404.
- [ ] Logs contain no tokens, codes or URLs (search for `Bearer`, `X-Amz-Signature`, the demo code).

---

## 15. Four-day plan (Thu 17 – Sun 20 Dec 2026)

### Before the event: planning, checks and test data only. No project code.

- Read the event rules: when code may start, whether Strands is required, the submission deadline.
- Work through the §17 checks: model access, quotas, Function URLs, concurrency.
- Install the tools. Choose demo videos, **recorded with the cook's permission**. Type the Hinglish reference transcript.
- If allowed: run the Hinglish experiment in the Transcribe console.

### Day by day

| Day | Goal | Work | Done when |
|---|---|---|---|
| **1 · Thu 17** | **Video in, transcript out, nothing lost** | SAM base (bucket, lifecycle, table, TTL). `create_job` with demo-code hash, job token, presigned POST and the **global daily cap**. `start_transcription` with accept, **freeze**, ffprobe and Transcribe. `job_api` GET with the token check. Safe logging from the start. Hinglish experiment (if not done) → choose the setting. `utterances.py` against a real transcript. Measure Lambda package size. | A `curl` flow reaches `TRANSCRIBING` and a transcript appears. The duplicate-event and overwrite smoke tests pass. Samples saved. |
| **2 · Fri 18** | **Speech recipe backend, plus recovery** | `jobstate.py` (claim, advance, fail_attempt, degrade). `SEGMENTING` (prompt, checks, repair, deterministic fallback). Speech-only `ASSEMBLING`. **`recover_jobs` + schedule**. Recovery smoke test. | Upload → `DONE` with a speech-only `recipe.json`. A crashed stage recovers with nobody watching. |
| **3 · Sat 19** | **MVP in the browser by about 14:00**, then the visual groundwork | Morning: Upload, Processing, Recipe (quotes, speech times, Hear it, classes, panels, gaps, legend), Amplify deploy. **← MVP complete.** Afternoon: `EXTRACTING_FRAMES` and `ANALYZING_VISUALS` (direct Converse, frame states, observations) behind `VISUALS_ENABLED`, with degradation. | The browser shows a recipe built from speech, with source evidence. Visual stages run on one sample. |
| **4 · Sun 20** | **Visual evidence, done honestly; demo** | Morning: `intervals.py`, `quantities.py` (strict rules), timing block and thumbnails, ingredient badges. Per-IP limits and lockouts. Retry button. **Strands only if required, 2 hours at most.** **Feature freeze 13:00** (earlier if the deadline is earlier). Afternoon: smoke tests, pre-process the demo job, record a backup video, README with diagrams, submit. If visuals aren't solid by the freeze: **ship with `VISUALS_ENABLED=false`.** | The demo works 3 times in a row. Submitted. |

### Must-have, should-have, optional

| Must-have (MVP) | Should-have | Optional extras |
|---|---|---|
| Demo code, job token, global daily cap, request checks, safe logging | Visual analysis via direct Converse, with degradation | Strands `look_at` agent (only if required) |
| Presigned POST upload, **freeze**, ffprobe duration check | Boundary intervals and timing block | Bisection boundary refinement |
| Transcription with the setting chosen by experiment | Strict visual quantity rules (**if visual quantities ship at all, these rules ship with them**) | User transcript corrections |
| Utterances with speech times, five classes, nothing dropped | Per-IP limits and lockouts | Cognito |
| Segmenting with checks and deterministic fallback | Retry button | Visual-only mode (no speech) |
| Staged pipeline, leases, **`recover_jobs`** | Translations, "may be misheard" marks | Export, delete button, sparse GSI |
| Speech-only recipe with source evidence; Hear it; panels; gaps | Full transcript tab; custom vocabulary | Mini timeline |

### If time gets tight, cut in this order

1. Strands, or keep only a minimal required wrapper.
2. Bisection refinement and `look_at`.
3. Translations.
4. **Visual quantity estimates.** Every non-spoken quantity becomes `not_estimable`; observations stay.
5. Boundary intervals. Keep observations with their frame times and `first_seen`/`last_seen`.
6. Visual analysis entirely (`VISUALS_ENABLED=false`).
7. Per-IP limits. Keep the demo code and the global daily cap.

**Never cut:** the speech recipe, exact quotes and speech times, evidence labels, the freeze, `recover_jobs`, the demo code with the daily cap, and safe logging.

---

## 16. Architectural decisions and rejected alternatives

| # | Decision | Chosen | Rejected alternatives and why |
|---|---|---|---|
| D1 | Stage orchestration | One stage per `build_recipe` invocation, with outputs in S3 and self hand-off | **Step Functions:** the most robust option, with built-in retries and timeouts, but a new service and new language to learn in four days, and earlier scoped out. **One invocation for the whole pipeline:** timeout risk. |
| D2 | Recovering stuck jobs | **Scheduled `recover_jobs`** plus leases that can't expire while running, and async retries off | **Lambda async retries alone:** the used-up-retry bug. **`job_api` watchdog:** only works while a user polls (removed). **SQS with visibility timeouts:** guaranteed redelivery, but re-plumbs every hand-off, needs visibility tuning and a dead-letter queue, and still needs something to mark jobs `FAILED` after the dead-letter queue. More moving parts for the same result. **DynamoDB Streams:** only fire when an item is written, so they can't notice time passing. TTL deletions arrive days late. **Heartbeat leases plus fencing:** faster crash recovery, but more code and subtle bugs (§4.3). |
| D3 | Where recovery runs | A separate fifth Lambda | **Inside `job_api`:** would give a public function permission to scan and invoke. **Inside `build_recipe`:** uses up its reserved concurrency and blurs responsibilities. |
| D4 | Source consistency | Accept once by ETag, then freeze an ETag-pinned copy to a key nobody else can write | **Versioning:** Transcribe can't target a version **(verify)**. **Conditional presigned PUT:** unverified, and loses the size range (deferred). |
| D5 | Duration check | ffprobe before Transcribe | **After Transcribe:** pays for transcribing videos that are too long. Size doesn't limit duration. |
| D6 | Abuse control | DynamoDB counters, a global daily cap, a code lockout, per-job cost limits, a kill switch | **WAF + CloudFront:** cost and setup. **REST API keys:** not secret in a browser. **HTTP API throttling:** applies to everyone together (kept as a fallback). |
| D7 | Action timing | Boundary intervals from neighboring definite observations; `null` = unknown | **A single start/end with ± precision:** implied the boundary was at a frame. **A vision model guessing times:** made-up precision. |
| D8 | Quantities | Strict order, calibrated references only, counts scoped to a frame, `not_estimable` by default | **Generic utensils as references:** sizes vary too much. **Counts as recipe totals:** a frame shows what was there at that moment, not the recipe. |
| D9 | MVP scope | A speech-only recipe; visuals degrade and never fail a job | **Visuals in the MVP:** the riskiest part could block the whole product. |
| D10 | Agent framework | Direct Converse; Strands only if required | **Strands in the core:** adds package size, cold start and behavior risk, for no core benefit. |
| D11 | Video understanding | Keyframes chosen by code | **Sending raw video to a multimodal model:** less control over which moments are seen, and weaker evidence links. |
| D12 | Recipe storage | S3 (`recipe.json`) | **DynamoDB:** item size limits and cost. Job state is small; the recipe isn't. |
| D13 | Shorter `build_recipe` timeout (600 s) | Faster crash recovery; continuations cover long stages | **900 s:** about 15.5 minutes of waiting after a crash. **About 300 s:** more continuations and more risk to the segmenting call. |

---

## 17. Unresolved risks, assumptions, and things to verify

### 17.1 Risks that could threaten the four-day build

| Risk | Likelihood (estimate) | Impact | Mitigation |
|---|---|---|---|
| Hinglish transcription not good enough | Medium–high | High (the core input) | Experiment, choose the setting, mark low confidence, choose demo clips carefully, disclose honestly, optional user corrections |
| Event account blocks public Function URLs, or creating IAM roles | Medium | High | Check before the event. Fallback: API Gateway HTTP API. Ask the organizers about IAM. |
| Low Lambda concurrency quota blocks reserved concurrency | Medium on new accounts | Medium | Remove reserved concurrency; rely on caps |
| Bedrock quota too low for vision calls | Medium | Medium | Concurrency 3, adaptive retries, degradation; the speech MVP doesn't need vision |
| ffprobe over HTTPS fails on some MP4/MOV files | Low–medium | Medium | Download to `/tmp` in `start_transcription` instead |
| Lambda package too big (ffmpeg + ffprobe, plus Strands if used) | Medium if Strands is used | Medium | Measure on Day 1. Leave Strands out, or use a container image (ECR). |
| Scheduler not running (misconfiguration) | Low | High (jobs stall) | Smoke test; optional alarm |
| The vision model mislabels present/absent | Medium | Medium | Confidence shown; intervals use only definite labels; low confidence dropped; frames available to check |
| Running out of time | High (solo, 4 days) | High | MVP by Saturday midday; visuals behind a flag; cut list |

### 17.2 Assumptions

- A1. The demo is for a single presenter with consenting test videos, not real users' private recordings.
- A2. Videos are at most 20 minutes, at most 500 MB, MP4 or MOV, with audio.
- A3. Lambda stops invocations at their configured timeout, and host clocks are within the 60 s lease margin.
- A4. S3 events can be duplicated or delayed, and very rarely lost. The design handles all three: idempotency, plus `recover_jobs` checks.
- A5. Fewer than about 30 jobs a day, so a full table Scan every minute is fine.
- A6. Present/absent labels and confidence are the model's judgment, not calibrated probabilities.
- A7. "Exact" speech times means copied unchanged from Transcribe, not that the speech recognizer's timing is perfectly accurate.

### 17.3 AWS details to verify against current official documentation

| Area | Item |
|---|---|
| Lambda | Default async retry count and delays; that `MaximumRetryAttempts = 0` still lets Lambda retry throttled async invocations; timeout enforcement; requirements on unreserved concurrency; the account concurrency quota; that Function URLs with `AuthType NONE` are allowed (no service control policy blocking them); `sourceIp` taken from the connection; Function URL payload limits; the 250 MB unzipped limit with layers |
| S3 | That the S3 event includes `eTag`; `CopySourceIfMatch` behavior; single-request `CopyObject` size limit; whether presigned POST expiry is checked at the start of the request; behavior of conditional writes in presigned URLs (for the optional PUT hardening) |
| Transcribe | `hi-IN` and `en-IN` batch support in your region; multi-language identification with `[hi-IN, en-IN]` and its word-level timestamps; custom vocabulary for `hi-IN`; punctuation in `hi-IN` output; that `MediaFileUri` can't pin an object version; the write-access test file; that output is written with the caller's permissions; `ConflictException` for duplicate job names |
| Bedrock | Model access in your region; image input; Converse forced tool choice for the chosen models; requests-per-minute and tokens-per-minute quotas; image count and size limits per request |
| EventBridge Scheduler | `rate(1 minute)` minimum; delivery guarantees and retry behavior; which SAM event type to use |
| DynamoDB | How long TTL deletion takes |
| WAF, API Gateway | That WAF can't attach directly to Function URLs; WAF pricing; HTTP API throttling scope (only relevant if those options are reconsidered) |
| Billing | How delayed Budget alerts are |
| FFmpeg (not AWS) | ffprobe reading MP4/MOV over HTTPS with range requests; input-seek frame accuracy on variable-frame-rate phone video |
| Strands (only if used) | Package size; works with the chosen model; tool results that carry images |
| Event rules | When code may start; whether Strands is required; the deadline |

---

## 18. Decisions awaiting approval

1. **Recovery:** add `recover_jobs` (a fifth Lambda) and one EventBridge Scheduler schedule (every minute), and turn off async retries for `build_recipe`. *(Recommended.)*
2. **`build_recipe` timeout of 600 s / lease of 660 s:** accept up to about 12 minutes of recovery after a hard crash. *(Recommended.)*
3. **Security limits:** demo code (hashed) plus job token, a global cap of **30 jobs per day**, 5 jobs per IP per hour, lockout after 5 wrong codes. Change any of these numbers if you like.
4. **Hinglish setting**, chosen from the experiment results, and whether to build **user transcript corrections** if quality is weak.
5. **Models:** which text model and vision model, depending on what's enabled in the event account.
6. **Visual quantity scope:** allow estimates only from marked measuring tools *(recommended)*, or skip visual estimates entirely, so every non-spoken quantity is `not_estimable`. That's simpler and safer, and cut item 4 already allows it.
7. **Visual stages degrade instead of failing the job.** *(Recommended.)*
8. **Instruction language:** English instructions plus the original quotes *(recommended)*.
9. **Retention:** 7 days, or shorter (for example 3 days) for family videos.
10. **Strands:** leave it out unless the event requires it *(recommended)*.

---

## 19. How the design maps to the PRD

| PRD item | Where it's handled |
|---|---|
| FR-01 video input | Presigned POST, accept once, freeze, ffprobe (§5) |
| FR-02 spoken info | Transcribe setting chosen by experiment; utterances with speech times (§6.1, §6.2) |
| FR-03 visual info | Frame plan, per-frame labels, frame-scoped observations (§7) |
| FR-04 speech ↔ visual link | Speech times, sampled frame times and boundary intervals kept separate; Hear it and See it (§7.3, §11) |
| FR-05 preserve tips | `tip` and `context` classes, original text, never rewritten (§6.2) |
| FR-06 ambiguity | Strict quantity order, `not_estimable` default, unknown boundaries, *Needs checking*, gaps (§7.3, §7.4) |
| FR-07 structured output | Recipe schema v3 (§9) |
| FR-08 link to source | Every claim refers to utterance and frame IDs with their times; `video_etag` (§9) |
| NFR 8.1 accuracy | Code owns quotes, times, intervals and evidence kinds |
| NFR 8.2 reliability | Leases, `recover_jobs`, degradation, failure scenarios (§4) |
| NFR 8.6 security | Demo code, tokens, limits, freeze, safe logging (§12) |
| NFR 8.7 cost | Duration check before Transcribe, per-job limits, global daily cap (§12.3) |
| Success criterion 7, AWS use | S3, Transcribe, Bedrock, Lambda, DynamoDB, Amplify, EventBridge Scheduler (plus Strands if required) |

### Suggested 3-minute demo

1. Play 15 seconds of the raw video: *"She says 'thoda sa ghee' and 'cook until it looks like this'. A plain transcript loses this."*
2. Show the pre-processed job's stages. Mention that crashed stages recover by themselves.
3. Open step 3. **Hear it** lands on the exact words. **See it** lands on the first frame where the action was seen. The timing block reads *"started between 1:17 and 1:36; end not observed"*. Point out the badges: *2 cups of milk* (said; household cup), *carrots softened* (seen in a frame), *sugar ½–¾ cup* (estimated from a marked measuring cup), *ghee: a little, couldn't determine*. **"We don't invent a number she never gave, or a moment we never saw."**
4. Show the cashews line: *"6 pieces seen being added; total not confirmed."* A frame isn't the recipe.
5. End on the architecture diagram and the recovery sequence.
