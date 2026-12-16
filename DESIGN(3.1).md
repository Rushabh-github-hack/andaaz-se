# Andaaz Se: System Design for a Four-Day Solo Build

**Companion to:** `PRD for AWS.txt` · **Event:** AWS Winter Hacks, Thu 17 – Sun 20 Dec 2026 · **Builder:** 1 person · **Design revision:** 3.1 (targeted corrections to revision 3)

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

### 0.3 What changed from revision 3 (revision 3.1: five targeted corrections)

The architecture is unchanged: the same five Lambdas, one bucket, one table and one schedule. The only new pieces are three CloudWatch alarms and one SNS email topic (§4.7). The full summary is in §20.

| # | Issue | Fix | Main sections |
|---|---|---|---|
| 1 | A partly seen count could become the recipe quantity | Separate **`observed_counts`** (evidence from particular frames) from **`recipe_quantity`**. A count can become the recipe quantity only if **all six promotion conditions** hold. That promotion is **off for the MVP**. | §7.2, §7.4, §9.3, §11 |
| 2 | Freezing the upload wasn't fully safe under concurrent or repeated runs | A **freeze lease** in DynamoDB. The frozen copy carries **metadata recording the accepted upload**, which is checked before it's reused. An existing copy is **never overwritten**. Every crash point is defined. | §2.4, §3.1, §4.5, §5.2, §5.5 |
| 3 | Recovery depended on the schedule silently continuing to run | A **heartbeat record** written on every run, **3 CloudWatch alarms** sending email through SNS, deploy-time checks, a "recovery delayed" notice in the UI, per-job error isolation, and stated reliability limits | §4.4, §4.7, §10, §11, §14 |
| 4 | AI-simplified instructions could add facts that were never said | Instructions become **sentences that each cite utterances**. **Deterministic checks** cover numbers, durations, heat, completion conditions, equipment, ingredients and order, and a failing sentence is **replaced by the cook's own words**. Per-step "not stated" details are shown. | §6.2, §6.3, §8, §9.4, §11 |
| 5 | Hinglish quantity parsing was barely specified | A **deterministic spoken-quantity parser** with an expression type (exact, approximate, range, vague, ambiguous) and **51 specified test rows** (each with spelling and script variants), including false positives (N1–N10) and ambiguous cases (A1–A6) | §6.4, §7.4, §15 |

---

## 1. The idea in one paragraph

Someone uploads a cooking video. The upload is **frozen** as one unchangeable copy, and its length is checked. **Amazon Transcribe** turns the speech into text, with a timestamp for every word. Code splits the words into **utterances**, each with an ID and the speech timestamps exactly as Transcribe reported them. A **Bedrock** text model labels each utterance (instruction, tip, context, chatter, unresolved) and groups the instructions into steps, referring only to IDs. It writes simplified instruction sentences, **each citing the utterances it rephrases**. Code checks every sentence and **replaces any that add an unsupported number, duration, heat level, completion condition, ingredient or piece of equipment with the cook's own words**. A deterministic parser reads spoken quantities, including Hinglish forms like *dedh*, *sava* and *paune*, without forcing vague ones into numbers. **Code assembles a speech-only recipe**: the cook's own words, exact speech times, nothing dropped. That's the MVP. **As an enhancement**, FFmpeg takes keyframes and a Bedrock vision model labels each frame. It says whether the action is present, absent or unclear, what is visibly happening, and whether any amount can be read from a **calibrated** reference. Code turns those labels into **boundary intervals** and **evidence-labeled claims**: spoken, observed (in a particular frame), estimated, or not estimable. If visual analysis fails or takes too long, the job still finishes with the speech recipe. Nothing the system shows is invented: no instruction, quantity, timestamp or quote.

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
    RJ -- "scan active jobs,<br/>write heartbeat" --> DB
    RJ -. "re-invoke stuck stage" .-> BR
    RJ -. "re-invoke" .-> ST
    RJ -. "GetTranscriptionJob" .-> TR
    RJ -- "metrics (EMF logs)" --> CW["CloudWatch alarms (3)"]
    CW -- "alarm" --> SNS["SNS topic<br/>email to developer"]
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
| **CloudWatch alarms** (3) and **Amazon SNS** (one topic, one email subscription), **new in 3.1** | A schedule existing doesn't prove recovery is running. Something has to notice when it stops (§4.7). | Alarm when recovery isn't completing runs, is erroring, or jobs are stuck past their deadline. Email the developer. | Metrics published by `recover_jobs` through Embedded Metric Format log lines. Alarm notifications only. |

**Not added, and why:** SQS, Step Functions and DynamoDB Streams for recovery (§16). WAF, CloudFront and API Gateway for rate limiting (§12.7). Cognito (an upgrade path, §12.8). S3 versioning (§5.4). Secrets Manager: the demo code is stored only as a hash in an environment variable (§12.1).

### 2.2 Lambda functions

| Function | Trigger | Responsibility | Config (estimate) |
|---|---|---|---|
| `create_job` | Function URL `POST /jobs` | Validate the request, apply rate limits and daily caps, check the demo code, create a `CREATED` job, issue the job token and presigned POST | 128 MB, 10 s, reserved concurrency 2 |
| `start_transcription` | S3 `uploads/` ObjectCreated; direct invocation from `recover_jobs` | Accept the upload, then **under a lease**: freeze it, run `ffprobe` for duration and streams, start Transcribe (§5.2) | 512 MB, 180 s, ffmpeg layer (ffprobe), async retries 2, lease 240 s |
| `build_recipe` | S3 `transcripts/*.json`; self hand-off; `recover_jobs` | Run **one** stage, save its output, advance and hand off | 3008 MB, **600 s**, 2 GB `/tmp`, ffmpeg layer, reserved concurrency 3, **async retries 0** |
| `job_api` | Function URL `GET /jobs/{id}`, `POST /jobs/{id}/retry` | Token check; status, recipe and presigned URLs; mark a failed job for retry. **Doesn't invoke other functions.** | 256 MB, 10 s, reserved concurrency 5 |
| `recover_jobs` | EventBridge Scheduler, `rate(1 minute)` | Find stuck jobs, re-invoke them, fail them or degrade them; check Transcribe jobs; **write the heartbeat and emit metrics** (§4.7) | 256 MB, 60 s, reserved concurrency 1 |

Reserved concurrency needs enough account-level concurrency left unreserved. New accounts with a low concurrency quota may not be able to set it at all **(verify)**. If not, leave it unset; the daily caps (§12.3) still bound cost.

**Input limits** (enforced by the backend): MP4 or MOV, at most **500 MB**, at most **20 minutes** of video, and it must contain an audio stream.

### 2.3 S3 layout and trigger rules

```
uploads/{jobId}/video                 ← TRIGGER start_transcription  (prefix "uploads/")          deleted after freeze; lifecycle 1 day
sources/{jobId}/video                 ← no trigger; written only by start_transcription, never overwritten;
                                        metadata andaaz-job-id + andaaz-upload-etag (§5.2)          lifecycle 7 days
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
| `attempts`, `continuations` | `1`, `0` | Claims of the current stage (including `UPLOADED`, which `start_transcription` works under); hand-offs to itself within a stage |
| `lease_owner`, `lease_until` | request ID, epoch seconds | Stage lock (§4.3). Used by `start_transcription` while the status is `UPLOADED` (lease 240 s), and by `build_recipe` in its stages (660 s). Only one function ever works on a given status, so they never compete. |
| `recovery_errors` | `0` | How many `recover_jobs` runs failed while handling this job. At 3, the job is failed with `RECOVERY_ERROR` so it can't block recovery (§4.4). |
| `next_attempt_at`, `recovery_at` | epoch seconds | Backoff after a handled error; last time `recover_jobs` re-invoked the job |
| `upload_etag`, `upload_size` | `"9b2c…"`, `412337152` | The upload object that was **accepted**: written once, by the conditional update that wins acceptance. ETags are stored without quotes. |
| `source_key`, `source_etag`, `duration_s` | `sources/…/video`, `"9b2c…"`, `612.4` | The **frozen** source every stage uses. `source_etag` is written only after the frozen object has been checked (§5.2). Its presence means "freeze complete". |
| `language_mode`, `transcribe_attempt`, `transcribe_job`, `transcribe_checked_at` | `hi_mixed`, `1`, `andaaz-…-1`, epoch | Transcription tracking. A retry increments the attempt number, which goes into the job name. |
| `visuals_status` | `pending`, `ok`, `partial`, `unavailable`, `skipped` | Result of the visual enhancement |
| `failed_stage`, `error_code`, `error_message`, `retryable` | | Failure details |
| `created_at`, `updated_at`, `uploaded_at`, `deadline_at`, `visuals_deadline_at`, `expires_at` | epoch seconds | Timestamps, deadlines, TTL |
| `title`, `step_count`, `warnings` | | Summary for the UI |

**Rate-limit items** (`pk = rl#{scope}#{hmac(ip)}#{window}`, with `count` and `expires_at` as TTL) and **quota items** (`pk = quota#jobs#{YYYY-MM-DD}`, with `count`). IP addresses are stored only as an HMAC with a secret key, never in raw form.

**Recovery heartbeat item** (`pk = system#recover_jobs`, new in 3.1): `last_started_at`, `last_completed_at`, `consecutive_failures`, `last_error_code`. Written by `recover_jobs` on every run (§4.7). `job_api` reads it to tell the UI when background recovery is delayed.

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
    ST->>S3: HeadObject(uploads/, IfMatch=eTag): size, type
    ST->>DB: ACCEPT: CREATED→UPLOADED, upload_etag=eTag IF status=CREATED
    ST->>DB: CLAIM lease IF status=UPLOADED AND upload_etag=:etag AND lease free AND attempts<3
    ST->>S3: HeadObject(sources/{id}/video): exists?
    alt destination missing
        ST->>S3: CopyObject → sources/ (CopySourceIfMatch=upload_etag, metadata andaaz-upload-etag)
    end
    ST->>S3: HeadObject(sources/): verify metadata + size
    ST->>DB: SET source_key, source_etag IF status=UPLOADED AND lease_owner=me
    ST->>S3: ffprobe on presigned GET of sources/ (duration, streams)
    ST->>TR: StartTranscriptionJob(name=andaaz-{id}-{n}, media=sources/{id}/video)
    ST->>DB: UPLOADED→TRANSCRIBING, release lease IF lease_owner=me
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
    RJ->>DB: heartbeat: last_completed_at=now (every run)
```

If the loop above stops running (the schedule is disabled, or `recover_jobs` keeps failing), the heartbeat goes stale. The `RecoveryNotRunning` alarm emails the developer, and the UI shows that recovery is delayed (§4.7).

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
| `UPLOADED` | `start_transcription` (under a lease) | upload object (pinned to `upload_etag`) | `sources/` copy with metadata, job row | `source_etag` recorded (freeze done); Transcribe job exists (start done) |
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
- The same rule applies to `start_transcription`'s lease in `UPLOADED` (3.1): **240 s = 180 s timeout + 60 s**.
- The 60 s margin covers clock differences between the worker and `recover_jobs`. Both use their host's system clock, which is normally NTP-synchronized **(estimate)**.
- **The trade-off:** after a hard crash (out of memory, or a timeout), the job waits until the lease expires, up to about 11 minutes, before recovery begins. Handled errors release the lease straight away, and those are the common case. Lowering the function timeout to 600 s (it was 900 s) shortens that wait. It's safe because the long stage (`ANALYZING_VISUALS`) continues across invocations. **(decision)**
- **Rejected alternative:** short leases renewed by a heartbeat, plus fencing. Crash recovery would be faster, but a stalled worker whose lease was taken can keep writing. Handling that needs output paths per attempt and commit pointers, which is more code and more ways to be wrong. It's not worth it for a hackathon.

### 4.4 `recover_jobs`: the recovery mechanism

Runs every minute. It does a **Scan** of job items (`begins_with(pk, "job#")`) that are not terminal. That's fine for a hackathon-sized table. The upgrade path is a sparse GSI on an `active` attribute. Every write it makes is conditional on the status it saw, so it can never race a worker into a wrong state.

| Job condition | What `recover_jobs` does |
|---|---|
| `CREATED`, older than 2 min, and the upload object exists (`HeadObject`) | The S3 event was lost: invoke `start_transcription` with `{job_id}`. It accepts the upload's current ETag (§5.2). |
| `UPLOADED`, lease expired or absent, and no update for 3 min or `next_attempt_at` reached (after a manual retry) | If `attempts < 3`: invoke `start_transcription` with `{job_id}`. Every step in it is idempotent (§5.5). If `attempts ≥ 3`: `FAILED / INTERNAL` (retryable). |
| `TRANSCRIBING`, last check more than 1 min ago | `GetTranscriptionJob`. `FAILED` → job `FAILED` (`TRANSCRIBE_FAILED`; retryable unless the reason is unsupported media). `COMPLETED` and transcript exists, but no progress for 2 min → move to `SEGMENTING` conditionally and invoke `build_recipe`. `IN_PROGRESS` → check the deadline. |
| `build_recipe` stage, **lease live** | Skip. It's working. |
| `build_recipe` stage, lease expired or absent, `updated_at` older than 90 s, `next_attempt_at` reached | If `attempts < 3`: `SET recovery_at=:now IF status=:s AND lease expired AND (recovery_at absent OR recovery_at < now−180)`, then invoke `{job_id, stage}`. If `attempts ≥ 3`: visual stage → **degrade** to `ASSEMBLING` and invoke it. `SEGMENTING` or `ASSEMBLING` → `FAILED` (retryable). `SEGMENTING`'s third claim has already used the model-free fallback (§4.1), so failing there means storage or a code bug. |
| Visual stage past `visuals_deadline_at` (entering frames + 20 min, estimate) | Degrade to `ASSEMBLING` with whatever per-step results exist |
| Any other non-terminal job past `deadline_at` (`uploaded_at` + 60 min, estimate) | `FAILED / TIMED_OUT` (retryable; a retry extends the deadline). Visual stages are never failed this way; they degrade instead. |

**Per-job error isolation (new in 3.1):** `recover_jobs` handles each job inside its own error handler, oldest `updated_at` first, and stops taking new jobs after 45 s of its 60 s budget (estimate). An error while handling one job increments that job's `recovery_errors` and moves on, so one bad job can't block the others. At `recovery_errors ≥ 3`, the job leaves the active set so it stops being retried. In `UPLOADED`, `TRANSCRIBING`, `SEGMENTING` or `ASSEMBLING`, it becomes `FAILED / RECOVERY_ERROR` (retryable). A visual stage **degrades** to `ASSEMBLING` instead, keeping the rule that visual stages never fail a job. A `CREATED` job is left to expire, since nothing has been spent on it. Jobs not reached in this run are handled in the next.

**Why a job doesn't get stuck forever, and what that depends on:** every non-terminal job is looked at by each **successful** `recover_jobs` run. Each visit either sees progress (a live lease or a recent update), re-invokes the job (at most 3 attempts per stage, at least 3 minutes apart), degrades it, or fails it. There are a fixed number of stages, a fixed number of attempts and a deadline, so **while recovery is running**, every job reaches `DONE` or `FAILED` within a bounded time. **This is not an unconditional guarantee.** It depends on the Scheduler invoking `recover_jobs`, the function running successfully, and DynamoDB and Lambda being available. §4.7 explains how a failure of any of these is **detected and reported**, and what happens to jobs while recovery is down.

**Duplicates:** if Scheduler delivers the same tick twice **(verify: at-least-once delivery)**, or a `recover_jobs` run overlaps a hand-off, the result is two invocations of the same stage. One wins the claim and the other exits. The `recovery_at` guard stops `recover_jobs` piling up repeated invocations.

### 4.5 Retry behavior summary

| Function | Async retries | Why |
|---|---|---|
| `start_transcription` | 2 (Lambda default) | A retry helps when the first try fails **before** it has taken the lease (for example a transient error during acceptance). A retry that arrives while the lease is still live fails to claim it and exits. That's harmless, because `recover_jobs` re-invokes once the lease expires (§5.5). Every step is idempotent. |
| `build_recipe` | **0** | Avoids the used-up retry problem entirely. There's **one recovery path**: `recover_jobs`. Throttled async invocations are still queued and retried by Lambda, separately from error retries **(verify)**. |

**Manual retry** (`POST /jobs/{id}/retry`): `SET status=failed_stage, attempts=0, recovery_errors=0, next_attempt_at=:now, deadline_at=:now+3600 REMOVE error_code, error_message, recovery_at, lease_owner, lease_until IF status=FAILED AND retryable=true`. `upload_etag` and `source_etag` are **never** cleared by a retry, so a retried job always uses the same frozen source. `job_api` invokes nothing. `recover_jobs` starts the work within about a minute. Earlier outputs are reused. **A transcription failure goes back to `UPLOADED`, not `TRANSCRIBING`.** Otherwise `recover_jobs` would just find the old failed Transcribe job again. `start_transcription` then skips the freeze (because `source_etag` is already recorded) and starts the next Transcribe job name (`…-2`, tracked by a `transcribe_attempt` counter). A double-click fails the condition the second time.

### 4.6 Failure scenarios

| # | Scenario | What happens |
|---|---|---|
| 1 | **The scenario you raised:** a stage crashes, a Lambda retry arrives while the lease is still live, exits, and the retry is used up | Can't happen any more: `build_recipe` has async retries set to 0. The crashed stage's lease expires (≤ 660 s). `recover_jobs` sees it on its next run (≤ 60 s later) and re-invokes. **No user needed.** |
| 2 | A handled error inside a stage (Bedrock throttling after client retries) | Lease released, `next_attempt_at` set with backoff. `recover_jobs` re-invokes after the backoff. After 3 attempts: degrade, fall back or fail, depending on the stage (§4.1). |
| 3 | The stage times out at 600 s | Same as #1. A timeout in `ANALYZING_VISUALS` shouldn't happen, because of the continuation check. |
| 4 | The hand-off invocation is lost | The status has advanced and there's no lease. `recover_jobs` re-invokes after 90 s. |
| 5 | Duplicate S3 event for the transcript | The `TRANSCRIBING→SEGMENTING` condition fails, so the duplicate exits. |
| 6 | Duplicate S3 event for the upload, or an **overwrite after acceptance** | The status is past `CREATED`, or the event's ETag doesn't match `upload_etag`, so it's ignored. The frozen source is never affected (§5). |
| 7 | `start_transcription` crashes between steps, or two run at once | Only the lease holder freezes and starts Transcribe. After a crash, the lease expires (240 s) and `recover_jobs` re-invokes. Every step is idempotent, and the full case-by-case list is in §5.5. |
| 8 | Transcribe job fails | `recover_jobs` finds it with `GetTranscriptionJob` → `FAILED / TRANSCRIBE_FAILED`. |
| 9 | Transcribe finished but the S3 event was lost | `recover_jobs` finds `COMPLETED` with no progress and starts `SEGMENTING`. |
| 10 | Bedrock access missing or down for the whole run | Segmenting uses the deterministic fallback on its final attempt. Visuals degrade. The job finishes as a speech-only recipe with warnings. |
| 11 | The video can't be decoded for frames | Visuals degrade (`unavailable`). The speech recipe is still produced. |
| 12 | `ASSEMBLING` throws (a code bug) | After 3 attempts: `FAILED`, retryable. Fix, redeploy, press Retry. Earlier outputs are reused. |
| 13 | `recover_jobs` itself errors on one run | The next run a minute later tries again. Its writes are conditional, so a half-finished run does no harm. If it keeps failing, the `RecoveryErrors` and `RecoveryNotRunning` alarms email the developer (§4.7). |
| 14 | The Scheduler schedule is missing, disabled, or silently stops | **Jobs can stall until it's fixed.** It's detected within about 5–10 minutes by `RecoveryNotRunning`, which treats missing data as a breach. Users see a "background recovery is delayed" notice. Once the schedule runs again, the next run picks up every stalled job, because recovery works from stored state, not from events. Jobs that passed their deadline during the outage become `FAILED / TIMED_OUT` (retryable). |
| 15 | One job keeps making `recover_jobs` fail | Per-job error isolation. After 3 recovery errors the job becomes `FAILED / RECOVERY_ERROR`, and the other jobs are unaffected. |
| 16 | Recovery keeps re-invoking a job but it never finishes | Capped by attempts, then degraded or failed. If a job still isn't terminal 10 minutes after its deadline, the `JobsPastDeadline` alarm fires, because recovery is running but not working. |

### 4.7 Watching the recovery mechanism itself (new in 3.1)

A schedule existing doesn't mean recovery is happening. These pieces make a recovery failure **visible**. Fixing it is still a manual step.

**1. Heartbeat record.** At the start of each run, `recover_jobs` sets `last_started_at` on `pk = system#recover_jobs`. After the scan finishes (even if some jobs were isolated as errors), it sets `last_completed_at` and resets `consecutive_failures` to 0. On an unhandled error, it increments `consecutive_failures` and records `last_error_code`. This is one write per minute.

**2. Metrics** come from `recover_jobs` as Embedded Metric Format log lines, so no metrics API call or extra IAM permission is needed:
- `RecoveryRunCompleted` (1 per completed run)
- `ActiveJobs`
- `RecoveryInvocations` (re-invocations made)
- `JobsFailedByRecovery`
- `JobsPastDeadline`: non-terminal jobs more than 10 minutes past `deadline_at` (estimate)

Custom metrics cost a small monthly amount each **(verify current pricing)**.

**3. Three CloudWatch alarms**, all sending to one SNS topic with an email subscription to the developer:

| Alarm | Condition (estimate) | What it catches |
|---|---|---|
| `RecoveryNotRunning` | Sum of `RecoveryRunCompleted` below 3 over 5 minutes, for 2 periods; **missing data counts as breaching** | The schedule being disabled or deleted, the Scheduler not invoking, `recover_jobs` crashing or timing out before it finishes, broken permissions. This is the main safety net: it watches for **completed runs**, not just invocations. |
| `RecoveryErrors` | Lambda `Errors` for `recover_jobs` of 2 or more in 5 minutes | Repeated failures, with a quicker diagnosis than the first alarm |
| `JobsPastDeadline` | Maximum of `JobsPastDeadline` above 0 for 2 periods of 5 minutes | Recovery is running but jobs still aren't finishing, for example a degrade or fail path that's broken |

Alarms cost a small monthly amount each **(verify current pricing)**. CloudWatch publishing to an SNS topic in the same account is the standard setup, but check the topic's access policy **(verify)**. **The email subscription must be confirmed** before it delivers anything, and that's part of the deploy checklist.

**4. Notice in the UI.** `GET /jobs/{id}` returns `recovery_delayed: true` when `now − last_completed_at` is over 5 minutes (estimate). The processing screen then says: *"Background recovery is delayed. Your job is safe and will continue once it resumes."* This is only for display. Recovery never depends on anyone polling.

**5. Deploy-time checks** (§14.4): the schedule's state is `ENABLED`, the heartbeat's `last_completed_at` is under 2 minutes old, the alarms reach `OK` within about 10 minutes, and the SNS subscription is confirmed.

**What happens when recovery itself fails:**

| Failure | How it's detected | What happens to jobs | How it recovers |
|---|---|---|---|
| Schedule disabled or deleted by accident | `RecoveryNotRunning` (about 5–10 min); UI notice | Jobs that are working carry on. Jobs that crash or lose a hand-off wait. | Re-enable or redeploy. The next run handles every stalled job from stored state. |
| Scheduler stops invoking without any error | Same alarm (missing data counts as breaching) | Same | Same. If it doesn't come back, recreate the schedule. |
| `recover_jobs` failing repeatedly (code bug, permissions, timeout) | `RecoveryErrors` plus `RecoveryNotRunning`; `consecutive_failures` in the heartbeat | Same | Fix and redeploy. The next run resumes. |
| One job makes it fail | Per-job isolation; `recovery_errors` on that job | Other jobs unaffected; that job fails with `RECOVERY_ERROR` after 3 errors | The user can retry it after a fix |
| Recovery runs but a job stays stuck | `JobsPastDeadline` | Job stays non-terminal | Investigate. Manual action: mark the job `FAILED` from the console, then retry. |
| Recovery was down for longer than job deadlines | Any of the above | When recovery resumes, jobs past their deadline become `FAILED / TIMED_OUT`, retryable. Visual stages degrade instead. | The user presses Retry. Saved outputs are reused. |

**Reliability limits, stated plainly:**
- Recovery depends on EventBridge Scheduler, Lambda, DynamoDB and IAM, all in one region.
- Alerting depends on CloudWatch, SNS email delivery, and **a person reading the email**. During the hackathon, the developer is the only operator.
- Detection takes about 5–10 minutes. Repair is manual.
- Recovery isn't promised during a regional service outage. Nothing is promised once the event is over and nobody is watching.

**Post-MVP (not built now):** a dead-letter queue for failed Scheduler deliveries, alarms on the Scheduler's own metrics **(verify their names)**, a synthetic test job every hour, and a dashboard.

---

## 5. Upload integrity: one consistent source video

### 5.1 The problem

The presigned POST is valid for its whole expiry time. Anyone holding it, including the user's own browser retrying, could upload again and replace `uploads/{jobId}/video` while transcription or frame extraction is reading it.

### 5.2 The chosen mechanism: accept once, then freeze an ETag-pinned copy under a lease

Revision 3.1 keeps the S3 copy approach and makes every step safe when runs overlap or repeat. **Checking whether the destination exists is never relied on alone.** Four things are combined: a DynamoDB lease, a single pinned source ETag, metadata on the frozen copy, and a check before anything is reused.

`start_transcription` receives either an S3 event (`key`, `eTag`, `size`) or `{job_id}` from `recover_jobs`. ETags are compared without quotes, because the event's `eTag` has none and `HeadObject` returns one with quotes **(verify the event field)**.

**Step A: acceptance (exactly one winner).**
1. Get the job. If the job is missing or expired, or its key doesn't match the pattern: log and exit.
2. Work out the candidate ETag: the event's `eTag` for an S3 event, or for a recovery invocation in `CREATED`, the ETag from `HeadObject(uploads/…)`. Check the object with `HeadObject(IfMatch=candidate)`. If that fails because the object has changed since the event, this event is stale. Exit, since a newer event exists for the current object. Check size and type.
3. Conditional update: `SET status=UPLOADED, upload_etag=:c, upload_size=:s, uploaded_at=:now, attempts=0, expires_at=:now+7d IF status=CREATED`. **DynamoDB's conditional write means exactly one invocation can win this**, however many run at once.
4. If the condition fails, read the job again and decide:
   - `status = UPLOADED` and `upload_etag = candidate` (a duplicate of the accepted upload, or a recovery invocation): go on to Step B, which has its own lock.
   - `status = UPLOADED` or later, and `upload_etag ≠ candidate` (an overwrite or a later upload): **log and exit**. The job's state isn't touched.
   - Status past `UPLOADED`: exit. The work is already done.

**Step B: claim the lease** (the same lease attributes `build_recipe` uses, see §4.2; only one function works on a given status):
`SET lease_owner=:me, lease_until=:now+240, attempts=attempts+1 IF status=UPLOADED AND upload_etag=:c AND (attribute_not_exists(lease_until) OR lease_until < :now) AND attempts < :max`.
The lease is 240 s, which is the 180 s timeout plus a 60 s margin. As in §4.3, once it has expired, its holder can't still be running. **If the claim fails, exit.** Someone else holds the lease, or the job has moved on. `recover_jobs` makes sure the work happens later.

**Step C: freeze, which is idempotent and never overwrites.**
1. If `source_etag` is already recorded, the freeze is done. Go to Step D.
2. `HeadObject(sources/{id}/video)`:
   - **Exists:** check that its metadata `andaaz-upload-etag` equals `upload_etag`, `andaaz-job-id` equals the job ID, and its size equals `upload_size`. If they **match**, the object came from an earlier attempt for this exact upload, so reuse it. If they **don't match**: `FAILED / SOURCE_MISMATCH`, **not retryable**, logged as an error. The object is **never overwritten**. This "can't happen" case means a bug or manual tampering, and needs a look.
   - **Missing:** `CopyObject` from `uploads/{id}/video` with `CopySourceIfMatch=upload_etag`, `MetadataDirective=REPLACE` and metadata `{andaaz-job-id, andaaz-upload-etag}`. A source precondition failure means the upload was replaced after acceptance → `FAILED / UPLOAD_CHANGED` (permanent: "The video changed during upload. Please start again.").
3. **Check after the copy:** `HeadObject(sources/…)` again, with the same metadata and size check as above.
4. **Record:** `SET source_key, source_etag=:dest_etag, updated_at=:now IF status=UPLOADED AND lease_owner=:me`. If this condition fails, the lease was lost, which shouldn't happen inside the timeout. Exit without doing anything else.

**Why racing copies can't leave the source inconsistent:**
- Only the lease holder copies.
- Every copy that could ever happen for a job uses **the same pinned source ETag and the same metadata**. Even an unexpected double copy (for example a lease broken by clock skew) produces identical bytes and metadata.
- The destination is checked before it's reused, and a mismatch is never overwritten.
- Only `start_transcription`'s role can write to `sources/`.
- Optional extra hardening: a conditional create (`If-None-Match: *`) on the copy destination, **if S3 supports conditional writes on CopyObject (verify)**. It isn't needed for correctness.

**Step D: check and start, all idempotent.**
1. `ffprobe` on a short-lived presigned GET of `sources/` **(verify: ffprobe reads MP4/MOV metadata over HTTPS with range requests, including when the index is at the end of the file)**. Reject anything over 20 minutes (`VIDEO_TOO_LONG`), with no audio (`NO_AUDIO`), or undecodable (`VIDEO_UNREADABLE`), all permanent. Save the result as `work/{id}/probe.json`. That save is idempotent, since the same source always gives the same result. If the HTTPS approach fails in testing, download the video to `/tmp` instead (timeout and `/tmp` raised).
2. `StartTranscriptionJob(name = andaaz-{id}-{transcribe_attempt}, MediaFileUri = sources/{id}/video)`. `ConflictException` means it's already started **(verify)**, which counts as success.
3. Advance: `SET status=TRANSCRIBING, transcribe_job=:name, updated_at=:now REMOVE lease_owner, lease_until IF status=UPLOADED AND lease_owner=:me`.
4. Delete `uploads/{id}/video`. Deleting a missing object is fine. The 1-day lifecycle rule removes anything uploaded later.

**Handled errors** (transient S3, DynamoDB or Transcribe errors in Steps C–D): release the lease, set `next_attempt_at = now + 60 s × attempts` and `last_error`, then return normally, the same as §4.2. `recover_jobs` re-invokes. Permanent outcomes (`UPLOAD_CHANGED`, `SOURCE_MISMATCH`, `VIDEO_TOO_LONG`, `NO_AUDIO`, `VIDEO_UNREADABLE`) set `FAILED` with the condition `lease_owner = me`.

**Every reader uses the frozen copy.** Transcribe reads `sources/{id}/video`. `EXTRACTING_FRAMES` downloads with `GetObject(IfMatch=source_etag)`. If that ever fails, visuals degrade. The recipe records `source.video_etag`.

`CopyObject` of an object up to 500 MB is one atomic API call: the destination either appears complete or doesn't appear. The single-request copy limit is 5 GB **(verify)**. Its time isn't measured **(estimate: well under the 180 s timeout)**.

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
| Checking only whether the destination exists | Rejected. It can't tell a good copy from a leftover, and it races. It's always combined with the lease and the metadata check. |
| A separate "freeze lock" table or item | Rejected. The job item's existing lease attributes do the same job (§4.2). |

### 5.5 Freeze: failure scenarios and outcomes

| # | Scenario | Outcome |
|---|---|---|
| F1 | Two `start_transcription` runs at once for the same upload event | One wins acceptance (Step A.3). The other sees `UPLOADED` with the same ETag and tries to claim (Step B). Only one gets the lease; the other exits. **One copy, one Transcribe job.** |
| F2 | Duplicate S3 event after the freeze has finished | The claim fails (lease live), or `source_etag` is recorded and Step C is skipped, or the status is already `TRANSCRIBING` → exit. No change. |
| F3 | Event for an upload that **overwrote** the accepted one | `upload_etag ≠ candidate` → log and exit. The job's state doesn't change. |
| F4 | Overwrite between acceptance and copy | `CopySourceIfMatch` fails → `FAILED / UPLOAD_CHANGED` (permanent). The user starts again. A browser retrying with **identical bytes** normally keeps the same ETag, because a single-part upload's ETag is the MD5 of its content **(verify for SSE-S3)**. The copy then goes ahead. |
| F5 | Two **different** uploads race (A, then B) | Whichever wins acceptance pins its ETag. If the object in `uploads/` is now the other one, the copy fails → `UPLOAD_CHANGED`. **Never a mix of the two.** |
| F6 | Crash **during** the copy | The copy is atomic, so the destination is absent. The lease expires (240 s), and `recover_jobs` re-invokes (§4.4). The new run copies again. |
| F7 | Crash **after** the copy, **before** `source_etag` is recorded | The lease expires and recovery re-invokes. Step C finds the destination, **checks its metadata and size**, reuses it and records it. |
| F8 | Crash after recording, before Transcribe starts or before the advance | Recovery re-invokes. Step C is skipped. ffprobe runs again. `StartTranscriptionJob` either starts or returns `ConflictException`. The advance succeeds. |
| F9 | Destination exists but **doesn't match** (wrong metadata or size) | `FAILED / SOURCE_MISMATCH`, not retryable. The object isn't touched. Logged as an error for investigation. |
| F10 | Lambda's own async retry arrives while the lease is live | The claim fails and it exits. That retry is used up, which is harmless: `recover_jobs` handles it after the lease expires. |
| F11 | Freezing fails 3 times (for example S3 errors) | `recover_jobs` sets `FAILED / INTERNAL` (retryable). A manual retry starts again at Step B, and the checks in Step C make it safe. |
| F12 | Frozen object deleted later (by hand, or by lifecycle on a very old job) | `EXTRACTING_FRAMES` fails its `IfMatch` read, so visuals degrade. A Transcribe run reading it would fail → `TRANSCRIBE_FAILED`. The source is never silently re-created from a different upload. |

**Acceptance tests (freeze):**
- Invoke `start_transcription` twice at the same moment with the same event: exactly one `CopyObject` and one Transcribe job, and the final status is `TRANSCRIBING`.
- Kill it right after the copy (a test environment variable): recovery finishes the job, with no second copy and the same `source_etag`.
- Put a mismatching object at `sources/{id}/video` in a test bucket: `SOURCE_MISMATCH`, and the object is unchanged.
- Re-upload different bytes with the same presigned POST after acceptance: `upload_etag` and `source_etag` don't change, or the job goes to `UPLOAD_CHANGED` if this happened before the copy.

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

**Part 2: meaning (one Bedrock Converse call).** The model returns:
- utterance classes (`instruction`, `tip`, `context`, `chatter`, `unresolved`)
- optional labeled translations
- steps: a title, `utterance_ids`, `tip_ids`, and **instruction sentences**. Changed in 3.1: each sentence is `{text, utterance_ids}`. The text is a simplified rephrasing, and `utterance_ids` are the utterances it rephrases.
- ingredients (`name`, `name_as_spoken`, `utterance_ids`, `quantity_as_spoken`)
- `general_tip_ids` and `unresolved` notes

**Only IDs, never times or quotes.** The prompt includes the grounding rules in §6.3 and the examples of acceptable and unacceptable rewrites.

**Checks in code:**
- Every referenced ID exists.
- Utterances without a class become `unresolved`, never dropped.
- An `instruction` utterance outside any step becomes `unresolved`.
- Steps are re-sorted by `speech_start`.
- `quantity_as_spoken` must appear exactly in a referenced utterance, otherwise it's treated as not found. It's then parsed with the spoken-quantity parser (§6.4).
- **Every instruction sentence passes the grounding checks in §6.3.**
- **Translation check:** every number in a translation must match a number the parser finds in the original utterance. Otherwise the translation is dropped (only the original is shown) and the utterance is flagged in *Needs checking*.

**Deterministic fallback** (invalid output after one repair attempt, or the final attempt): group utterances at pauses of 3 s or more into rough steps and class every utterance `unresolved`. Each step's instruction sentences are the cook's own utterances (`by: "cook"`). Warn: "Couldn't organize this automatically. Showing the cook's words in order."

### 6.3 Instruction grounding: simplify, never add (new in 3.1)

**Rule:** an AI-simplified sentence may change **wording**, but never **facts**. Every instruction sentence must cite at least one utterance from this step or an earlier one. It may only state what those cited utterances say. **Instruction sentences only rephrase speech.** What was *seen* is never mixed into them. It stays as separate "Seen" claims (§7.4), so whether something was said or seen is never blurred.

**Checks every model-written sentence goes through (code, deterministic, run in ASSEMBLING):**

| Category | What's detected in the AI sentence (lexicons + the parser) | Allowed only if |
|---|---|---|
| Numbers and quantities | Any number, number word or fraction (parser, §6.4) | The same normalized value appears in a cited utterance (e.g. AI "1½ cups" ↔ cook "डेढ़ कप"). **Estimated quantities never appear in instruction text**; they live only in the ingredient list, with their label. |
| Durations | A number or range plus a time unit (*minute, min, minat, मिनट, second, ghanta, घंटा, hour*), or **pressure-cooker whistles** (*seeti, सीटी, whistle*) | A cited utterance contains a duration with the same normalized value |
| Heat and temperature | *low / medium / high* when next to *heat, flame, aanch, gas* (so "a medium onion" doesn't count); *sim, simmer, boil, °, degrees, warm, hot* (cooking verbs such as "fry" or "sauté" are actions, not heat levels) | A cited utterance contains a heat expression (*dheemi/tez/medium aanch, flame, gas, धीमी आंच, ubaal, तेज़*). A numeric temperature needs the same number in the cited utterance. |
| Completion conditions | *until, till, when it, once it, after it* | A cited utterance contains a completion cue (*jab tak, tak, ho jaye, hone tak, aane lage, chhodne lage, जब तक, until*). If the cook only said *"jab tak aisa na ho jaye"* ("until it's like this"), the sentence may only say "until it looks the way the cook shows". What it looks like is shown as a separate **Seen** claim. |
| Ingredients | Any word from the ingredient lexicon (about 150 common Indian ingredients in English and transliterated Hindi) | It's one of this step's ingredients, or appears in a cited utterance |
| Equipment | *kadhai, tawa, pressure cooker, cooker, pan, patila, oven, microwave, mixer, blender, whisk, lid, dhakkan…* | It appears in a cited utterance |
| Order and timing words | *meanwhile, beforehand, in advance, overnight, at the same time, pehle se, saath mein* | A cited utterance contains the same idea. Also, sentences within a step must be in time order of their first cited utterance. |
| Actions | Not reliably checkable by lexicon | The sentence must cite an `instruction` or `tip` utterance. An optional **grounding verifier** (see below) checks actions. |

**When a check fails**, the sentence is **replaced by the cited utterances' original text** (`by: "cook"`, `grounding: "replaced"`, with a reason). Where it applies, the step's `details` show the fact as "not stated". The job never fails because of this. All checks are deterministic and use the same parser and lexicons as everything else. The lexicons are configuration files with their own tests (§6.5).

**Per-step details (deterministic):** for each step, code looks in the step's utterances for three things a first-time cook needs: **duration**, **heat** and **done-when**. Each is either `stated` (with the cook's exact words and utterance IDs) or `not_stated`. The UI always shows all three, so a missing detail is visible instead of being quietly filled in.

**Optional grounding verifier** (should-have, time-boxed): one more Converse call per job. Given each AI sentence and its cited utterances, it lists any element not supported, especially actions. Anything it flags is replaced with the cook's words. It's a second model's judgment, not proof, and it only ever **removes** AI wording, never adds it.

**Examples**

| Cook said | Acceptable rewrite | Unacceptable rewrite | Why |
|---|---|---|---|
| "Doodh daal ke pakao" (add milk and cook it) | "Add the milk and cook it." | "Add the milk and simmer for 10 minutes until the mixture becomes thick." | Adds a duration, a heat level ("simmer") and a completion condition. The step shows *Time: not stated · Heat: not stated · Done when: not stated*. |
| "थोड़ा सा घी डाल के गाजर भूनो" | "Add a little ghee and sauté the carrots." | "Add 2 tablespoons of ghee and sauté the carrots." | Adds a quantity. "A little" keeps the cook's vagueness. |
| "धीमी आंच पर चलाते रहिए, जब तक गाजर गल न जाए" | "Keep stirring on low heat until the carrots turn soft." | "Stir on low heat for 15–20 minutes until soft." | Adds a duration |
| "Ab isme doodh daal do" | "Now add the milk." | "Now pour in the warm milk." · "Add the milk to the kadhai." | Adds a temperature; adds equipment that was never mentioned |
| "Elaichi daal do" | "Add the cardamom." | "Add the cardamom and a pinch of saffron." | Adds an ingredient |
| "Jab tak aisa na ho jaye" (until it's like this), with a frame showing golden color | "Cook until it looks the way the cook shows." plus a separate **Seen** claim: "Light golden at 2:20" | "Cook until golden brown." | Puts something seen into a spoken instruction. The color belongs in a labeled observation. |
| "Teen seeti lagwa do" (let it whistle three times) | "Pressure-cook for 3 whistles." | "Pressure-cook for 10 minutes." | Changes the cook's measure of time |
| "Pehle kaju bhun lo" in step 7 | "First, roast the cashews." (in step 7) | "Meanwhile, roast the cashews." (moved into step 2) | Changes the order |

**Acceptance criteria (grounding):** every unacceptable example above is **replaced** by the checks (or by the verifier, for action-only cases). Every acceptable example **passes**. No sentence in `recipe.json` with `by: "model"` lacks `utterance_ids`. No instruction sentence contains a number that the parser doesn't find in a cited utterance.

### 6.4 Spoken quantity parser (new in 3.1)

A deterministic parser in `spoken_quantity.py` reads the cook's own words: `quantity_as_spoken`, or the cited utterance. It's used for recipe quantities (§7.4), the grounding checks (§6.3) and the translation number check (§6.2). It **never rewrites or transliterates** the original. It returns:

```json
{"as_spoken": "डेढ़ कप", "type": "exact", "value": 1.5, "min": null, "max": null,
 "unit_as_said": "कप", "unit": "cup", "unit_kind": "measure", "qualifier": null}
```

| `type` | Meaning | What the recipe does |
|---|---|---|
| `exact` | A definite amount, possibly with a fraction word | `recipe_quantity.kind = spoken` with the normalized value **and** the original phrase |
| `approximate` | A definite amount with a hedge (*lagbhag, about, around, kareeb*) | `spoken`, with qualifier "about" |
| `range` | Two adjacent amounts (*teen-chaar*, *1 se 2*) | `spoken`, shown as a range |
| `vague` | No amount (*thoda sa, swaad anusaar, andaaz se*) | `not_estimable`; **the phrase is kept**; no number |
| `ambiguous` | Could be read in more than one way | `not_estimable`; the phrase is kept; added to *Needs checking* |
| `none` | Not a quantity (a verb, an idiom, a duration or a serving count) | Ignored as a quantity. Durations go to the step's `details`; servings go to the recipe's servings field. |

**Unit handling:** the unit is kept as said and never converted. `unit_kind` is `metric` (g, kg, ml, litre), `measure` (cup, teaspoon, tablespoon, said in English or Hindi), `household` (*chammach, katori, glass, mutthi, chutki*: the UI notes "household measure; size not standardized"), or `count` (*do pyaaz*, two onions). For a cup, the existing "Cup as said; size not confirmed" note stays.

**Matching rules:** lowercase; Unicode-normalize Devanagari, treating nukta variants (ढ़/ढ) as equal; hyphens, spaces and "se" between numbers count as range separators. "do", "ek", "saat" and "paav" have **context guards** (see the false positives below).

### 6.5 Test cases for the spoken quantity parser

Each row is a required unit test. The variants in a row must all give the same result.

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

**Whole numbers, units, and Hindi mixed with English**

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

**Vague: no number is ever produced**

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

**False positives: must return `none`, so they're never read as a quantity**

| # | Spoken form | Expected | Rule |
|---|---|---|---|
| N1 | namak daal do · kar do · rakh do · mila do · chala do · nikaal do | none | *do* straight after a verb stem is the verb "do/give", not "two" |
| N2 | ek baar · ek taraf · ek dum · ek saath · ek din | none | *ek* + these words is an idiom |
| N3 | ke saath · saath mein · sath me | none | *saath/sath* means "with"; only *saat* + a unit or ingredient is 7 |
| N4 | pav bhaji · pav ke saath serve karo | none | *pav/paav* with no following unit is bread |
| N5 | aadha pak jaaye · half boil | none | *aadha/half* + a verb or state is a state |
| N6 | medium flame · tez aanch | none (a heat detail) | Heat words aren't quantities |
| N7 | do minute pakao · 2-3 minute · teen seeti | none (a **duration**, sent to the step's `details`) | Time units and whistles |
| N8 | 4 log ke liye · chaar logon ke liye | none (a **serving count**: 4) | *log/logon ke liye* = servings |
| N9 | ek do teen... (counting aloud) | none | A run of numbers with no unit or ingredient |
| N10 | number one recipe · 100% pure | none | No unit or ingredient follows |

**Ambiguous: keep the phrase, flag it, don't guess a number**

| # | Spoken form | Expected | Reason |
|---|---|---|---|
| A1 | aadha-aadha cup | ambiguous | "Half a cup each", which depends on context |
| A2 | do-do chammach | ambiguous | "Two spoons each" |
| A3 | ek do (with no unit or ingredient next to it) | ambiguous | Could be "1–2", counting aloud, or "ek … do" (verb) |
| A4 | paune (with no unit or number) | ambiguous | |
| A5 | ek cup se thoda kam | ambiguous; phrase kept | "A bit less than a cup": an amount plus a vague adjustment |
| A6 | Transcribe output with a number inside an unclear phrase (word confidence below 0.6) | ambiguous + "may be misheard" | Low confidence from the speech recognizer |

**Acceptance criteria (parser):** every row above passes, with every variant in a row giving the same result. On the hand-typed Hinglish reference transcript (§6.1), every quantity expression is classified as it was labeled by hand, with **zero valid spoken quantities wrongly classed as `vague`, `none` or `ambiguous`** (target, estimate). Any new expression found in the demo clips is added as a test before the demo.

### 6.6 ASSEMBLING (code only)

Merges utterances, segments and, when present, the frame manifest and visual results into `recipe.json` (§9). It runs the **grounding checks** (§6.3) and the **spoken-quantity parser** (§6.4), applies the timestamp model (§7.3) and the quantity rules (§7.4), builds the per-step `details` (stated or not stated), `gaps` and `warnings`, and sets `DONE`. All of these are deterministic, so running ASSEMBLING again on the same inputs gives the same `recipe.json`. **With visuals off or degraded, this is the speech-only recipe, which is the MVP.**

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

Each step whose `visuals/step-NN.json` doesn't exist yet gets one call (3 at a time, with the continuation check). The input is the step's instruction sentences, the original utterances plus translations, the ingredients used in the step with their quantities as spoken, and **only frames with status `ok`**, each labeled with its ID and its time relative to the step.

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
  "count_observations": [
    {"item": "cashew pieces", "ingredient": "cashews", "count": 6, "frame": "s7-f3",
     "being_added": true, "all_items_distinct": true, "confidence": "high"}
  ],
  "view_breaks": [
    {"between": ["s7-f3", "s7-f4"], "kind": "camera_cut", "note": "Shot changes from pan to cook's face"}
  ],
  "more_added_signs": [],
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

New in 3.1:
- **`count_observations`**: **one entry per frame**, and the model counts only what's visible **in that frame**. The prompt says: "Count only what you can see in this frame. Do not estimate a total for the recipe."
- **`view_breaks`**: camera cuts, an obstructed view, or the pan going out of shot between two adjacent frames.
- **`more_added_signs`**: anything suggesting more of the ingredient was added than was counted (a second handful, a container still being emptied in the last frame).

These are the inputs to the conditions in §7.4. If the model leaves `view_breaks` empty, that is **not** proof that nothing was cut. Code adds its own checks, also in §7.4.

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
| 1 | **`spoken`** | The cook said an amount in an utterance referenced for this ingredient, and the **spoken-quantity parser** (§6.4) classes the cook's original phrase as `exact`, `approximate` or `range`. If it's `vague` or `ambiguous`, the result is `not_estimable` with the phrase kept (ambiguous ones are also added to *Needs checking*). It's **never** forced to a number. Units are kept **as said**: "cup", "katori", "chammach" and "glass" are **not converted**. Household units get a note: "household measure; size not standardized". | "2 cups (दो कप): said by the cook" · "1½ cups (डेढ़ कप): said by the cook" · "3–4 (तीन-चार): said by the cook" |
| 2 | **`observed`** (recipe-level; **off in the MVP**, behind `OBSERVED_QUANTITY_PROMOTION=false`) | **All six promotion conditions P1–P6 below hold.** | "3 green chillies: seen being added; the whole addition was visible (the cook didn't say an amount)" |
| 3 | **`estimated`** | A **calibrated reference** from the allow-list, visible in the cited frame: `marked_measuring_cup`, `marked_measuring_jug`, or a `marked_measuring_spoon` (size printed on it, or clearly part of a labeled set). A reading is given as a **range** (`min < max`) in the reference's unit, with confidence `medium` or `high`. | "≈ ½–¾ cup: estimated from a marked measuring cup (frame at 2:42)" |
| 4 | **`not_estimable`** | **Anything else: this is the default.** The original phrase is kept (`as_spoken`, e.g. "थोड़ा सा / a little"). Any frame observation goes in `seen` without becoming a quantity. | "A little (थोड़ा सा). The amount can't be determined from the video." |

**References that never count as calibration:** ordinary spoons, ladles, katoris, glasses, mugs, hands, pinches, fistfuls, and "looks like about a teaspoon". **Labeled packages** ("200 ml cream") are recorded as observations ("a 200 ml pack is poured in"), not quantities, because whether the whole pack went in usually can't be confirmed.

#### Observed count vs recipe quantity (rewritten in 3.1)

These are two different fields that are **never merged**:

| Field | What it claims | Where it's stored | Example |
|---|---|---|---|
| **`observed_counts[]`** | "In **this frame** (or this bounded span), N items were visible being added." A fact about the evidence. | `ingredients[].uses[].observed_counts` (§9.3) | `{count: 6, scope: "frame", frame: "s7-f3", t: 461.0}` → "6 cashew pieces seen being added at 7:41 (this frame only)" |
| **`quantity`** (the recipe quantity) | "This step **needs** this amount." A claim about the whole addition. | `ingredients[].uses[].quantity` | `{kind: "not_estimable", ...}` → "Amount not determined" |

**By default, an observed count is frame-specific evidence and the recipe quantity is `not_estimable`** (or `spoken`, if the cook said an amount). An observed count is shown **next to** the recipe quantity, never instead of it, and always with its scope and time.

**Promotion conditions.** An observed count becomes the recipe quantity (`kind: "observed"`) **only if all six hold**. Each is checked by code from the frame manifest, the frame labels and the model's per-frame output:

| # | Condition | How code checks it |
|---|---|---|
| **P1** | **The start of the adding action is bounded by visual evidence** | The action's `start_between` has **both** bounds (a usable `absent` frame before the first `present` one) |
| **P2** | **The end is bounded by visual evidence** | `end_between` has **both** bounds (a usable `absent` frame after the last `present` one), and that `absent` frame shows the addition **finished** (hand or container away from the pan), not merely out of shot |
| **P3** | **The whole action is visible: no unexplained gaps or cuts** | Over the span `[start_between.after, end_between.before]`: (a) every frame is `ok` and labeled `present` or `absent`, none `unclear` or `missing`; (b) no gap between consecutive usable frames is over **3 s** (estimate; normally only reached after the bisection frames of §7.3); (c) `view_breaks` is empty for every pair of frames; (d) a deterministic **scene-change check** with FFmpeg over the span finds no cut (threshold to calibrate; **verify** that it works acceptably on phone video); (e) no `present` → `absent` → `present` pattern, so a single continuous addition |
| **P4** | **The count is consistent** | Every `count_observations` entry for this ingredient in the span reports the **same** count, with `being_added` and `all_items_distinct` true and confidence `high`. At least one entry exists. Counts from different frames are **never added together**. |
| **P5** | **No contradiction in speech** | No utterance in this step mentions an amount for this ingredient (a spoken amount takes priority, row 1). No "more" cue for it (*thoda aur, aur daalo, phir se, more*) appears in this step or the next one. The ingredient isn't marked as added again in this step by segmentation. |
| **P6** | **No contradiction in the visuals** | `more_added_signs` is empty for this ingredient. No observation in this step describes the same ingredient being added at another time. |

**If any condition fails**, the count stays frame-specific (`scope: "frame"`) and the recipe quantity is `not_estimable`. The failed conditions are recorded (`promotion_failed: ["P3c"]`) and shown on request ("Why not?"). **Even when all conditions pass**, the label keeps the scope visible ("seen being added; the whole addition was visible"). It's still a visual observation, which is less reliable than the cook's words.

**Why it's off in the MVP:** P3 normally needs dense frames (bisection) and the scene-change check, and both are optional extras. In the MVP, **every count is frame-specific**. That's the conservative default, and it can't show a partial count as a total.

**Examples**

| # | Evidence | Observed count | Recipe quantity |
|---|---|---|---|
| X1 | 3 cashews seen in the hand going into the pan at 7:41; **the camera cuts to the cook's face** at 7:43 and returns at 7:50 with cashews already in the pan | "3 seen being added at 7:41 (this frame only)" | **Not determined.** P2 and P3c fail: more could have been added off camera |
| X2 | Usable frames at 2:07 (absent), 2:08.5 and 2:10 (present, 3 chillies each, high confidence), 2:11.5 (absent, hand away, 3 chillies in pan); no cut; nobody speaks; promotion enabled | "3 seen being added, 2:08–2:10" | **3 green chillies: seen being added** (all of P1–P6 pass) |
| X3 | Same as X2 but the first usable frame already shows the hand adding chillies | "3 seen being added at 2:08 (this frame only)" | Not determined (P1: start not observed) |
| X4 | 4 pieces visible in one frame, 5 in the next | Both listed, each with its time | Not determined (P4: counts differ) |
| X5 | 6 pieces seen; at 8:02 the cook says "thoda aur kaju daal do" | "6 seen being added at 7:41" | Not determined (P5: "more" cue) |
| X6 | 6 pieces seen; the cook says "das kaju" (ten cashews) | "6 seen being added at 7:41" plus *Needs checking*: "the cook said 10; 6 were visible" | **10, said by the cook** (`spoken`) |
| X7 | 8 s gap with no usable frame (steam) in the middle of the addition | Listed for the frames where it's visible | Not determined (P3a/b) |
| X8 | Count at `medium` confidence | Shown as frame-specific with "medium confidence" | Not determined (P4) |
| X9 | Count at `low` confidence | **Not shown** (dropped; kept only in the debug file) | Not determined |

**Acceptance criteria (observed counts):** each example X1–X9 is a unit test on synthetic `frame_states` and `count_observations`, giving exactly the outcome above. With `OBSERVED_QUANTITY_PROMOTION=false`, **no** test produces `kind: "observed"`. No `recipe.json` ever has a `quantity.kind = "observed"` without `promotion_checks` showing P1–P6 all true. The UI never shows an observed count without its time and scope.

**Confidence** (the model's own judgment, not a probability; shown as a word):

| Level | Meaning | Effect |
|---|---|---|
| `high` | Clear in at least one sharp frame: readable markings, distinct countable items | Can support an observation or estimate |
| `medium` | The reference is clear but the reading is approximate, or partly hidden | Can support an observation, an estimate, or a frame-specific count (never a recipe-level count) |
| `low` | Anything else | **Dropped:** observations aren't shown and quantities become `not_estimable`. The model's note is kept in the visuals file for debugging. |

**More rules:**
- A spoken amount always takes priority. If the video seems to disagree, the visual result becomes an observation plus a *Needs checking* note.
- An ingredient used in several steps gets one quantity per step. **Quantities are never added together.**
- An estimate never loses its label anywhere: not in the ingredient list, the step, or an export.
- With visuals off, every quantity is `spoken` or `not_estimable`. With visuals on and promotion off (the MVP setting), quantities can also be `estimated`, but never `observed`.
- Observed counts and quantities **never go into instruction sentences** (§6.3). They appear only in the ingredient list and the step's **Seen** claims, with their label.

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
| AI-simplified instruction sentences, each citing utterances (always labeled) | **The cook's text, exactly as transcribed**; **grounding checks** on every sentence, and replacing any that fail with the cook's words (§6.3); the per-step stated or not-stated details |
| Translations (always labeled) | The translation number check; frame times, files and statuses; which frames were analyzed |
| Which phrase is the quantity (`quantity_as_spoken`) | **Parsing the quantity** (§6.4): exact, approximate, range, vague, ambiguous or none, and its normalized value |
| Present/absent/unclear label for each frame | `first_seen`, `last_seen`, **boundary intervals** |
| Visual descriptions, counts **per frame**, view breaks, readings with reference type and confidence | **Evidence kind** for each claim, the **P1–P6 promotion checks** and quantity resolution (§7.4), the scene-change check, dropping low-confidence results, defaults, ordering, gaps, the final JSON |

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

## 9. Recipe JSON schema (version 4; changed in 3.1)

Changes from version 3:
- `instruction` (a single string) becomes `instruction_sentences[]`, each with its support (§6.3).
- New per-step `details` for duration, heat and done-when.
- Quantities gain `parse` (§6.4).
- Ingredient uses gain `observed_counts[]`, kept separate from `quantity` (§7.4).

Stored at `work/{jobId}/recipe.json`. Quotes and frames each live in **one list**. Everything else refers to them by ID.

### 9.1 Top level

```json
{
  "schema_version": 4,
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
   "class": "instruction", "asr_confidence": 0.91, "step": 3},
  {"id": "u15", "speech_start": 87.30, "speech_end": 93.85, "text": "गाजर को घी में धीमी आंच पर भूनते रहिए",
   "translation": "Keep sautéing the carrots in the ghee on low heat", "translation_by": "model",
   "class": "instruction", "asr_confidence": 0.88, "step": 3},
  {"id": "u16", "speech_start": 118.20, "speech_end": 123.40, "text": "फिर दो कप दूध और चीनी डाल दीजिए",
   "translation": "Then add two cups of milk and the sugar", "translation_by": "model",
   "class": "instruction", "asr_confidence": 0.93, "step": 3}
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
                             "parse": {"type": "exact", "value": 2, "unit_as_said": "कप", "unit": "cup", "unit_kind": "measure"},
                             "unit_note": "Cup as said by the cook; size not confirmed"},
     "observed_counts": []}]},
  {"name": "sugar", "name_as_spoken": "चीनी", "uses": [
    {"step": 3, "quantity": {"kind": "estimated", "min": 0.5, "max": 0.75, "unit": "cup", "confidence": "medium",
                             "reference": "marked_measuring_cup",
                             "basis": "Printed markings visible; filled to roughly two-thirds; top marking partly hidden",
                             "frames": ["s3-f5"]},
     "observed_counts": []}]},
  {"name": "ghee", "name_as_spoken": "घी", "uses": [
    {"step": 3, "quantity": {"kind": "not_estimable", "as_spoken": "थोड़ा सा", "as_spoken_translation": "a little",
                             "parse": {"type": "vague"},
                             "reason": "The cook gave no amount ('a little'); poured straight from the jar; no measuring tool visible",
                             "utterances": ["u14"], "frames": ["s3-f2"]},
     "observed_counts": []}]},
  {"name": "cashews", "uses": [
    {"step": 7, "quantity": {"kind": "not_estimable", "as_spoken": null,
                             "reason": "Amount not said; the whole addition wasn't visible"},
     "observed_counts": [
       {"count": 6, "item": "cashew pieces", "scope": "frame", "frame": "s7-f3", "t": 461.0, "confidence": "high",
        "promotion_failed": ["P2", "P3c"],
        "label": "6 pieces seen being added at 7:41 (this frame only; total not determined)"}]}]}
]
```

`observed_counts[].scope` is `"frame"`, or `"interval"` when the count holds across a bounded span (`interval: [a, b]`). A use whose quantity is `kind: "observed"` must have `promotion_checks: {P1..P6: true}` and refer to the count it was promoted from. That can only happen with `OBSERVED_QUANTITY_PROMOTION=true`. The P1–P6 checks are worked out and recorded (`promotion_failed`) even when promotion is off, so the UI can explain "why not a total". `parse.type` comes from §6.4.

### 9.4 One step showing every distinction

```json
{
  "n": 3,
  "title": "Cook the carrots in ghee, then add milk and sugar",
  "instruction_sentences": [
    {"text": "Now add a little ghee.", "by": "model", "utterances": ["u14"], "grounding": "passed"},
    {"text": "गाजर को घी में धीमी आंच पर भूनते रहिए", "by": "cook", "utterances": ["u15"], "grounding": "replaced",
     "replaced_reason": "The simplified wording added a completion condition ('until soft') that the cook didn't say"},
    {"text": "Then add 2 cups of milk and the sugar.", "by": "model", "utterances": ["u16"], "grounding": "passed"}
  ],
  "details": {
    "duration": {"status": "not_stated"},
    "heat":     {"status": "stated", "as_spoken": "धीमी आंच पर", "utterances": ["u15"]},
    "done_when":{"status": "not_stated"}
  },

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
    {"kind": "observed", "text": "The flame looks low", "frames": ["s3-f4"], "confidence": "medium", "unspoken": false},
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
- Each entry in `instruction_sentences` is either `by: "model"` (an AI simplification that **passed** grounding and has non-empty `utterances`) or `by: "cook"` (the original text, used when grounding failed or the fallback ran). There's no third option: an AI sentence that fails is never shown. The rejected text isn't stored in the recipe. Only the reason is kept.
- Instruction sentences contain **only spoken content**. What was seen stays in `claims` (`observed`) and quantities stay in `ingredients`, so the evidence kinds never blur.
- `details.*.status` is `stated` (with the cook's words and utterance IDs) or `not_stated`. It's **never** inferred from visuals or filled in by the model.
- In the example, "until soft" (once in revision 3's example instruction) is gone. Neither u15 nor any other utterance supports it. The softened carrots appear only as an `observed` claim (frame `s3-f6`), and `done_when` is `not_stated`.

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
| 200 | `{"job_id", "status", "stage_label", "visuals_status", "updated_at", "recovery_delayed": false, "warnings": [], "error": null \| {"code", "message", "retryable"}, "recipe": null \| {…}, "media": null \| {"video_url", "frame_urls": {"s3-f2": "…"}, "expires_in": 3600}}`. `recipe` and `media` are only included when the status is `DONE`. `recovery_delayed` (new in 3.1) is true when the heartbeat's `last_completed_at` is over 5 minutes old (§4.7). It's for display only, and it's false when the heartbeat can't be read. |
| Errors | `404 NOT_FOUND` for a malformed ID, malformed token, missing job, wrong token or expired job (**all the same**); `429 RATE_LIMITED` |

### `POST /jobs/{job_id}/retry` (`job_api`)

| | |
|---|---|
| Headers | `Authorization: Bearer <job_token>` |
| 202 | `{"status": "<failed stage>", "message": "Retry scheduled; it will start within about a minute."}` |
| Errors | `404 NOT_FOUND`, `409 NOT_RETRYABLE` (not `FAILED`, or `retryable = false`), `429 RATE_LIMITED` |

**Error codes** (`error.code` on a `FAILED` job). Added in 3.1: `SOURCE_MISMATCH` (not retryable: "Something went wrong preparing your video. Please start again."); `RECOVERY_ERROR` (retryable). Unchanged: `UPLOAD_CHANGED`, `VIDEO_TOO_LONG`, `NO_AUDIO`, `VIDEO_UNREADABLE` (permanent), and `TRANSCRIBE_FAILED`, `TIMED_OUT`, `INTERNAL` (retryable).

**Internal events** (no public access): `start_transcription` accepts an S3 event or `{"job_id"}` from `recover_jobs`. `build_recipe` accepts an S3 event or `{"job_id", "stage", "continuation"}`. Both check the job ID format and that the job is in the expected state.

---

## 11. Frontend (React + Vite on Amplify Hosting)

1. **Upload:** enter the demo code (first visit; kept in `sessionStorage`), choose a file, answer the language question, see the limits. Browser checks are only for convenience. Uses the presigned POST, with progress.
2. **Processing:** poll every 5 s. Stage labels: *Uploaded → Listening to the cook → Finding the steps → Picking key moments → Watching the video → Writing the recipe*. If visuals degrade, show "Video analysis was partial; the recipe uses speech for some steps". If `recovery_delayed` is true, show a neutral notice: "Background recovery is delayed. Your job is safe and will continue once it resumes." On `FAILED`: the plain message, plus **Retry** if retryable.
3. **Recipe:**
   - **Legend (five evidence categories, kept separate everywhere):** 🗣 **Said by the cook** · 👁 **Seen in the video** (in a specific frame or span) · ≈ **Estimated** (from a measuring tool) · ✎ **AI-simplified wording** (rephrases the cited words only; adds no facts) · ? **Not stated / couldn't determine**. Additional markers: 🌐 Machine translation · ⚠ May be misheard.
   - **Ingredients:** one line per use, with the kind badge. Spoken amounts show the normalized form **and the cook's original phrase**: "1½ cups (डेढ़ कप) 🗣". Ranges stay ranges ("3–4 (तीन-चार) 🗣"). Vague amounts show only the phrase, with no number ("थोड़ा सा / a little 🗣 · amount not given"). Ambiguous ones add "?" and appear in *Needs checking*. Estimates always show the range and the reference ("≈ ½–¾ cup, from a marked measuring cup"). **Observed counts appear on their own muted line under the quantity, always with their time and scope**: "👁 6 pieces seen being added at 7:41 (this frame only; total not determined)". A "Why not a total?" tooltip lists the failed P-conditions in plain words ("the camera cut away", "the start wasn't visible").
   - **Step card:** the **instruction sentences**, each with its badge: ✎ for AI-simplified (tap to show the cited original words), or 🗣 for the cook's own words where the simplification failed grounding (with a small note: "Shown in the cook's words: the simplified version added a detail the cook didn't say"). Below the sentences, a **details row that always shows all three**: *Time: 🗣 "…" / ? not stated* · *Heat: 🗣 "धीमी आंच पर" / ? not stated* · *Done when: 🗣 "…" / ? not stated*. Then *In the cook's words* (original text, labeled translation, ⚠ marks), **Seen** claims with 👁 badges (kept apart from the instructions), thumbnails (missing frames show a grey "Frame unavailable" tile; every thumbnail shows its sampled time), and the **timing block**:
     - **🗣 Said 1:23–2:11** [▶ Hear it]: "from the transcript"
     - **👁 First seen 1:36 · last seen 3:24** [▶ See it]: "times of video frames"
     - **Started between 1:17 and 1:36 · ended after 3:24 (end not observed)**: "estimated from frames; exact moment unknown"
     - Not observed: "The action wasn't identified in the analyzed frames." Not analyzed: "Video not analyzed for this step."
     - Optional: a small timeline with a solid bar for the speech, dots for frames (filled = present, hollow = absent, grey = unclear or missing), and hatched bands for the boundary intervals.
   - **Hear it** seeks to `speech_start − 1 s`. **See it** seeks to `first_seen`, an observed frame time, never an estimated boundary.
   - Panels: *Andaaz tips*, *Story and context*, *Needs checking*, *What the video didn't tell us*, a warnings banner, and the full transcript tab.
   - If a presigned URL gives a media error, fetch fresh URLs from `GET /jobs/{id}`.
   - **Display rules the frontend never breaks (3.1):** an ✎ sentence is never shown without a way to see its cited words. A number is never shown without its evidence badge. An observed count is never shown in the quantity position. A `not_stated` detail is never hidden.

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
  - `start_transcription`: the table; get and delete on `uploads/*`; get and put on `sources/*` (HeadObject comes under get); put on `transcripts/*`, because Transcribe writes using the caller's permissions **(verify)**; `transcribe:StartTranscriptionJob`. It is **the only role with put on `sources/*`**, which is part of the freeze guarantee (§5.2).
  - `build_recipe`: the table; get on `sources/*` and `transcripts/*`; get and put on `work/*`; `bedrock:InvokeModel` on the chosen model ARNs; invoke itself.
  - `job_api`: the table (including reading the heartbeat item); get on `work/*`, and presigned GETs for `sources/*` and `work/*`. **No invoke permission and no Transcribe access.**
  - `recover_jobs`: the table (including writing the heartbeat item); `s3:GetObject` (HEAD) on `uploads/*`; `transcribe:GetTranscriptionJob`; invoke `start_transcription` and `build_recipe`. Its metrics go out as log lines (EMF), so it needs **no `cloudwatch:PutMetricData`**.
  - **SNS topic** (alarms only): its access policy allows CloudWatch alarms in this account to publish **(verify the exact principal and conditions)**. No Lambda publishes to it. The subscription is the developer's email, given as a NoEcho parameter, so it's not in the repository.

### 12.6 Logging without secrets

- **Never log the raw event.** Function URL events include `Authorization` and `X-Demo-Code`.
- Log only a fixed set of fields: request ID, route, HTTP status, `job_id`, `hmac(ip)`, stage, attempt, duration, `error_code`.
- Never log tokens, the demo code, presigned URLs, transcript text, translations, prompts or model responses. Log sizes and validation error codes instead, and cut any error messages short. **Grounding failures** log only the category that failed (`duration`, `heat`, ...) and the sentence index, never the sentence. **Freeze** logs show only the job ID, the outcome code (`accepted`, `duplicate`, `stale_event`, `overwrite_ignored`, `lease_busy`, `reused_verified`, `copied`, `source_mismatch`) and ETag prefixes.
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
│  ├─ template.yaml                 # SAM: bucket, table (TTL), 5 Lambdas, schedule, IAM, log retention, 3 alarms + SNS topic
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
│  │  ├─ start_transcription.py     # accept, lease, freeze + verify metadata, ffprobe, Transcribe (§5.2)
│  │  ├─ job_api.py                 # GET status (+ recovery_delayed), POST retry (no invokes)
│  │  ├─ recover_jobs.py            # scheduled recovery, per-job isolation, heartbeat, EMF metrics
│  │  └─ build_recipe/
│  │     ├─ handler.py
│  │     ├─ stages/segmenting.py, extracting_frames.py, analyzing_visuals.py, assembling.py
│  │     ├─ utterances.py
│  │     ├─ bedrock.py              # client config, forced-tool calls, validate, repair
│  │     ├─ intervals.py            # boundary intervals from frame states
│  │     ├─ spoken_quantity.py      # §6.4 parser (exact/approximate/range/vague/ambiguous/none)
│  │     ├─ grounding.py            # §6.3 sentence checks, replacement, per-step details
│  │     ├─ lexicons/               # ingredients, equipment, heat, duration, completion, order cues (data files)
│  │     ├─ quantities.py           # §7.4 rules, P1–P6 promotion checks, unit notes
│  │     ├─ scenecheck.py           # optional FFmpeg scene-change check for P3d
│  │     ├─ agent.py                # optional Strands wrapper (only if required)
│  │     ├─ schema.py               # Pydantic models (model outputs + recipe v4)
│  │     └─ prompts/segment.md, visuals.md, verify_grounding.md (optional)
│  ├─ tests/                        # parser table §6.5, grounding examples §6.3, X1–X9 §7.4, freeze F1–F12 §5.5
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
- **Monitoring (new in 3.1):** one SNS topic plus an email subscription, and the three alarms from §4.7 (`RecoveryNotRunning` with missing data treated as breaching, `RecoveryErrors`, `JobsPastDeadline`). The metric namespace and dimensions match what `recover_jobs` writes **(verify the EMF format and how the alarm treats missing data)**. The schedule is declared with state `ENABLED`.
- **Parameters:** `DemoCodeSha256` (NoEcho), `IpHashKey` (NoEcho), `AlarmEmail` (NoEcho), `JobsEnabled`, `VisualsEnabled`, `ObservedQuantityPromotion` (default `false`), `TextModelId`, `VisionModelId`, `TranscribeHiMixedSetting`, `AllowedOrigins`.
- **Circular-dependency traps:** build the bucket name and function ARNs with `!Sub` from fixed names, instead of `!Ref`/`!GetAtt` in IAM policies, for the bucket ↔ notification and self-invoke cases. This is a common CloudFormation pitfall **(verify while building)**.

### 14.2 Environment variables

| Function | Variables |
|---|---|
| `create_job` | `TABLE`, `BUCKET`, `DEMO_CODE_SHA256`, `IP_HASH_KEY`, `JOBS_ENABLED`, `DAILY_JOB_CAP`, `MAX_UPLOAD_BYTES` |
| `start_transcription` | `TABLE`, `BUCKET`, `MAX_DURATION_S`, `TRANSCRIBE_HI_MIXED_SETTING`, `CUSTOM_VOCABULARY` (optional) |
| `build_recipe` | `TABLE`, `BUCKET`, `TEXT_MODEL_ID`, `VISION_MODEL_ID`, `VISUALS_ENABLED`, `OBSERVED_QUANTITY_PROMOTION` (default `false`), `GROUNDING_VERIFIER` (default `false`), `MAX_STEPS`, `MAX_FRAMES` |
| `job_api` | `TABLE`, `BUCKET`, `IP_HASH_KEY`, `RECOVERY_STALE_S` (300) |
| `recover_jobs` | `TABLE`, `BUCKET`, `START_TRANSCRIPTION_FN`, `BUILD_RECIPE_FN`, `METRICS_NAMESPACE`, `RUN_BUDGET_S` (45) |

### 14.3 Deploy steps

1. `sam build` and `sam deploy --guided` (the first time sets the parameters).
2. Amplify Hosting: connect the repository, or upload the `frontend` build manually. Set the API URLs as build-time environment variables.
3. Put the Amplify domain into `AllowedOrigins` and redeploy.
4. **Confirm the SNS email subscription** using the link in the confirmation email. Until it's confirmed, alarms send nothing.
5. **Check that the schedule is enabled** (after every deploy): `aws scheduler get-schedule --name <schedule-name>` shows `State: ENABLED` and the right target ARN **(verify the command and its output fields)**. Then wait about 2 minutes and check that the heartbeat item's `last_completed_at` is recent.

### 14.4 Smoke tests after every deploy

- [ ] Create a job with the correct code → 201. With a wrong code six times → lockout 429.
- [ ] Upload → `TRANSCRIBING` → … → `DONE`.
- [ ] **Re-send the same upload S3 event** → still only one Transcribe job.
- [ ] **Two `start_transcription` invocations at the same moment** with the same event → one copy, one Transcribe job (§5.5 F1).
- [ ] **Upload again with the same presigned POST after it's been accepted** → `source_etag` doesn't change.
- [ ] **Crash after the copy** (test environment variable) → recovery reuses the checked copy, with the same `source_etag` (§5.5 F7).
- [ ] **Recovery:** cause a crash during `SEGMENTING` (a test environment variable that makes it exit) → the job recovers **without the app open**, within about 12 minutes.
- [ ] Schedule `State: ENABLED`. The heartbeat's `last_completed_at` is under 2 minutes old. CloudWatch shows `RecoveryRunCompleted` about once a minute. All 3 alarms reach `OK`.
- [ ] **Alarm drill (once, before the demo day):** disable the schedule → `RecoveryNotRunning` email arrives within about 10 minutes and the UI shows "recovery delayed" → re-enable → the alarm returns to `OK` and a stalled test job finishes.
- [ ] **Grounding:** `local_run.py` with a saved segmentation output whose sentence adds "for 10 minutes" → that sentence is shown in the cook's words, and Time is "not stated".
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
| **1 · Thu 17** | **Video in, transcript out, nothing lost** | SAM base (bucket, lifecycle, table, TTL). `create_job` with demo-code hash, job token, presigned POST and the **global daily cap**. `start_transcription` with accept, **freeze lease, metadata check after copy**, ffprobe and Transcribe (§5.2). `job_api` GET with the token check. Safe logging from the start. Hinglish experiment (if not done) → choose the setting. `utterances.py` against a real transcript. Measure Lambda package size. | A `curl` flow reaches `TRANSCRIBING` and a transcript appears. The duplicate-event, concurrent-invocation (F1), overwrite and crash-after-copy (F7) tests pass. Samples saved. |
| **2 · Fri 18** | **Speech recipe backend, grounded, plus recovery** | `jobstate.py` (claim, advance, fail_attempt, degrade). **`spoken_quantity.py` and the §6.5 table tests first** (pure code, fast to test). `SEGMENTING` (prompt with sentence citations, checks, repair, deterministic fallback). **`grounding.py`** (lexicons, checks, replacement, per-step details) with the §6.3 examples as tests. Speech-only `ASSEMBLING`. **`recover_jobs` + schedule + heartbeat + per-job isolation; 3 alarms + SNS topic.** Recovery smoke test; check the schedule is enabled. | Upload → `DONE` with a speech-only `recipe.json` that passes grounding. A crashed stage recovers with nobody watching. The heartbeat is fresh, and the alarms are `OK`. |
| **3 · Sat 19** | **MVP in the browser by about 14:00**, then the visual groundwork | Morning: Upload, Processing (plus the recovery-delayed notice), Recipe (quotes, speech times, Hear it, **sentence badges with cited words, details row: time, heat, done-when**, classes, panels, gaps, legend with five categories, quantities with original phrase), Amplify deploy. **← MVP complete.** Afternoon: `EXTRACTING_FRAMES` and `ANALYZING_VISUALS` (direct Converse, frame states, observations, per-frame counts, view breaks) behind `VISUALS_ENABLED`, with degradation. | The browser shows a grounded recipe built from speech, with source evidence. Visual stages run on one sample. |
| **4 · Sun 20** | **Visual evidence, done honestly; demo** | Morning: `intervals.py`, `quantities.py` (strict rules; **P1–P6 worked out and recorded; promotion stays off**; X1–X9 tests), timing block and thumbnails, ingredient badges with frame-specific count lines. Per-IP limits and lockouts. Retry button. **Strands only if required, 2 hours at most.** **Feature freeze 13:00** (earlier if the deadline is earlier). Afternoon: smoke tests **including the alarm drill**, pre-process the demo job, record a backup video, README with diagrams, submit. If visuals aren't solid by the freeze: **ship with `VISUALS_ENABLED=false`.** | The demo works 3 times in a row. Submitted. |

**Priority changes in 3.1:** the freeze lease, grounding checks, the quantity parser and recovery monitoring are all **must-haves**. They protect the central principle, or make it possible to notice that the reliability argument has broken down. The time for them comes from moving the parser and grounding tests ahead of other work on Day 2, and from **dropping observed-count promotion from the MVP entirely**. The lexicons start small (the demo clips plus the most common items) and grow only when a test needs them.

### Must-have, should-have, optional

| Must-have (MVP) | Should-have | Optional extras |
|---|---|---|
| Demo code, job token, global daily cap, request checks, safe logging | Visual analysis via direct Converse, with degradation | Strands `look_at` agent (only if required) |
| Presigned POST upload, **freeze with lease and metadata check**, ffprobe duration check | Boundary intervals and timing block | Bisection boundary refinement |
| Transcription with the setting chosen by experiment | Strict visual quantity rules, with **frame-specific counts and recorded P1–P6** (**if visual quantities ship at all, these rules ship with them**) | **Observed-count promotion** (`OBSERVED_QUANTITY_PROMOTION=true`) and the scene-change check |
| Utterances with speech times, five classes, nothing dropped | Per-IP limits and lockouts | User transcript corrections |
| Segmenting with sentence citations, checks and deterministic fallback | Retry button | Cognito |
| **Grounding checks** with replacement; details row (time, heat, done-when) | **Grounding verifier** (one extra call) | Visual-only mode (no speech) |
| **Spoken-quantity parser** and its test table | Translations with the number check, "may be misheard" marks | Export, delete button, sparse GSI |
| Staged pipeline, leases, **`recover_jobs`, heartbeat, 3 alarms, schedule-enabled check** | Full transcript tab; custom vocabulary; the recovery-delayed notice in the UI | Mini timeline; Scheduler dead-letter queue; dashboard |
| Speech-only recipe with source evidence and five-category labels; Hear it; panels; gaps | | |

### If time gets tight, cut in this order

1. Strands, or keep only a minimal required wrapper.
2. Bisection refinement, the scene-change check and `look_at` (promotion is already off).
3. The grounding verifier. The deterministic checks stay.
4. Translations.
5. **Visual quantity estimates.** Every non-spoken quantity becomes `not_estimable`; observations and frame-specific counts stay.
6. Boundary intervals. Keep observations with their frame times and `first_seen`/`last_seen`.
7. Visual analysis entirely (`VISUALS_ENABLED=false`).
8. Per-IP limits. Keep the demo code and the global daily cap.
9. The recovery-delayed notice in the UI. The alarms stay.

**Never cut:** the speech recipe, exact quotes and speech times, evidence labels, the freeze (lease plus metadata check), `recover_jobs` with its heartbeat and alarms, **the grounding checks**, **the spoken-quantity parser**, the demo code with the daily cap, and safe logging. If the grounding lexicons aren't ready, the safe fallback is to **show the cook's words for every sentence** (`by: "cook"`), never unchecked AI wording.

---

## 16. Architectural decisions and rejected alternatives

| # | Decision | Chosen | Rejected alternatives and why |
|---|---|---|---|
| D1 | Stage orchestration | One stage per `build_recipe` invocation, with outputs in S3 and self hand-off | **Step Functions:** the most robust option, with built-in retries and timeouts, but a new service and new language to learn in four days, and earlier scoped out. **One invocation for the whole pipeline:** timeout risk. |
| D2 | Recovering stuck jobs | **Scheduled `recover_jobs`** plus leases that can't expire while running, and async retries off | **Lambda async retries alone:** the used-up-retry bug. **`job_api` watchdog:** only works while a user polls (removed). **SQS with visibility timeouts:** guaranteed redelivery, but re-plumbs every hand-off, needs visibility tuning and a dead-letter queue, and still needs something to mark jobs `FAILED` after the dead-letter queue. More moving parts for the same result. **DynamoDB Streams:** only fire when an item is written, so they can't notice time passing. TTL deletions arrive days late. **Heartbeat leases plus fencing:** faster crash recovery, but more code and subtle bugs (§4.3). |
| D3 | Where recovery runs | A separate fifth Lambda | **Inside `job_api`:** would give a public function permission to scan and invoke. **Inside `build_recipe`:** uses up its reserved concurrency and blurs responsibilities. |
| D4 | Source consistency | Accept once by ETag (DynamoDB conditional write), then freeze **under a lease** to an ETag-pinned copy carrying **metadata that identifies the accepted upload**, checked before reuse and never overwritten (revised in 3.1) | **Versioning:** Transcribe can't target a version **(verify)**. **Conditional presigned PUT:** unverified, and loses the size range (deferred). **Checking only that the destination exists:** can't tell a good copy from a stray one. **A separate lock table:** the job item's lease already does this. |
| D5 | Duration check | ffprobe before Transcribe | **After Transcribe:** pays for transcribing videos that are too long. Size doesn't limit duration. |
| D6 | Abuse control | DynamoDB counters, a global daily cap, a code lockout, per-job cost limits, a kill switch | **WAF + CloudFront:** cost and setup. **REST API keys:** not secret in a browser. **HTTP API throttling:** applies to everyone together (kept as a fallback). |
| D7 | Action timing | Boundary intervals from neighboring definite observations; `null` = unknown | **A single start/end with ± precision:** implied the boundary was at a frame. **A vision model guessing times:** made-up precision. |
| D8 | Quantities | Strict order, calibrated references only, **`observed_counts` kept separate from `quantity`**, promotion only under P1–P6 and **off in the MVP**, `not_estimable` by default (revised in 3.1) | **Generic utensils as references:** sizes vary too much. **Counts as recipe totals:** a frame shows what was there at that moment, not the recipe. **Revision 3's "bounded on both sides" rule:** it checked only the start bounds, and ignored camera cuts and gaps. |
| D9 | MVP scope | A speech-only recipe; visuals degrade and never fail a job | **Visuals in the MVP:** the riskiest part could block the whole product. |
| D10 | Agent framework | Direct Converse; Strands only if required | **Strands in the core:** adds package size, cold start and behavior risk, for no core benefit. |
| D11 | Video understanding | Keyframes chosen by code | **Sending raw video to a multimodal model:** less control over which moments are seen, and weaker evidence links. |
| D12 | Recipe storage | S3 (`recipe.json`) | **DynamoDB:** item size limits and cost. Job state is small; the recipe isn't. |
| D13 | Shorter `build_recipe` timeout (600 s) | Faster crash recovery; continuations cover long stages | **900 s:** about 15.5 minutes of waiting after a crash. **About 300 s:** more continuations and more risk to the segmenting call. |
| D14 | Watching recovery (3.1) | Heartbeat item, three CloudWatch alarms (one treating missing data as breaching), SNS email, a deploy check that the schedule is enabled, and a display-only notice in the UI | **Smoke test only (revision 3):** misses an outage after deploy. **A second schedule watching the first:** the same failure modes, plus complexity. **A dashboard:** nobody watches it; deferred. **Scheduler dead-letter queue:** useful, deferred. |
| D15 | Instruction grounding (3.1) | Sentence-level citations, **deterministic** checks by category, replacing failures with the cook's own words, and stated or not-stated details | **Trusting the prompt alone:** models add plausible details. **A model-only verifier:** a judgment, not proof (kept as an optional extra layer). **No AI wording at all:** safest, but hard to read for first-time cooks. Kept as the fallback. |
| D16 | Spoken quantities (3.1) | A deterministic parser with six result types (exact, approximate, range, vague, ambiguous, none), and the original phrase always kept | **The model normalizing quantities:** it might invent precision ("thoda sa" → "1 tsp"). **Revision 3's number-token check:** too coarse: "do" (the verb) passed, and "sava" or "paune" weren't understood. |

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
| Scheduler not running (misconfiguration, or disabled later) | Low | High (jobs stall until fixed) | Deploy check that it's enabled; heartbeat; `RecoveryNotRunning` alarm (missing data counts as breaching); UI notice; alarm drill. **Detection is about 5–10 min; the fix is manual.** |
| Alarm emails not delivered (subscription not confirmed, spam folder) | Medium | Medium | A deploy step to confirm the subscription; the alarm drill shows whether delivery works |
| The vision model mislabels present/absent | Medium | Medium | Confidence shown; intervals use only definite labels; low confidence dropped; frames available to check |
| Grounding lexicons miss an unsupported addition (e.g. an action verb, or an unfamiliar ingredient spelling) | Medium | Medium (a made-up detail could get through) | Categories with numbers are checked strictly; optional verifier; the cited words are always one tap away; lexicons grow from the demo clips. **Lexicon checks aren't complete. They catch the most damaging kinds of addition (numbers, time, heat, completion conditions).** |
| Grounding checks too strict, so many sentences fall back to the cook's words | Medium | Low (still correct, just less readable) | Accepted: correctness matters more than polish. Tune the lexicons using the demo clips. |
| Parser misreads a Hinglish form not in the table | Medium | Medium | Unknown forms come out as `ambiguous`, with the phrase kept and flagged. They're never turned into numbers. Add a test for each new form. |
| Clock skew between Lambda hosts breaking the freeze lease's 60 s margin | Very low | Low (the copy is the same either way) | The copy is deterministic and checked; the advance is conditional on the lease owner |
| Running out of time | High (solo, 4 days) | High | MVP by Saturday midday; visuals behind a flag; cut list |

### 17.2 Assumptions

- A1. The demo is for a single presenter with consenting test videos, not real users' private recordings.
- A2. Videos are at most 20 minutes, at most 500 MB, MP4 or MOV, with audio.
- A3. Lambda stops invocations at their configured timeout, and host clocks are within the 60 s lease margin.
- A4. S3 events can be duplicated or delayed, and very rarely lost. The design handles all three: idempotency, plus `recover_jobs` checks.
- A5. Fewer than about 30 jobs a day, so a full table Scan every minute is fine.
- A6. Present/absent labels and confidence are the model's judgment, not calibrated probabilities.
- A7. "Exact" speech times means copied unchanged from Transcribe, not that the speech recognizer's timing is perfectly accurate.
- A8 (3.1). A single-part S3 upload's ETag is stable for identical bytes under SSE-S3, and `CopyObject` writes the destination atomically, so a partial copy is never visible **(verify both)**. Correctness doesn't depend on the destination's ETag equalling the source's. The check uses metadata and size.
- A9 (3.1). The developer reads the alarm email during the event and can redeploy. Outside the event window, nobody responds.
- A10 (3.1). The grounding lexicons and parser forms cover the demo clips. Wider coverage is a best effort, and unknown forms fail safe (cook's words, or `ambiguous`).
- A11 (3.1). The scene-change score from FFmpeg can detect hard camera cuts on phone video with a threshold that can be tuned. This is only needed if promotion is ever turned on **(verify on sample clips)**.
- A12 (3.1). For a hackathon, roughly 5–10 minutes to detect a stopped recovery is acceptable.

### 17.3 AWS details to verify against current official documentation

| Area | Item |
|---|---|
| Lambda | Default async retry count and delays; that `MaximumRetryAttempts = 0` still lets Lambda retry throttled async invocations; timeout enforcement; requirements on unreserved concurrency; the account concurrency quota; that Function URLs with `AuthType NONE` are allowed (no service control policy blocking them); `sourceIp` taken from the connection; Function URL payload limits; the 250 MB unzipped limit with layers |
| S3 | That the S3 event includes `eTag` (and its quote format); `CopySourceIfMatch` behavior and its error code; single-request `CopyObject` size limit; **that `CopyObject` is atomic (the destination never appears partly written)**; **that `MetadataDirective=REPLACE` with user metadata works as described, and that HeadObject returns it**; **whether S3 conditional writes (`If-None-Match`) apply to `CopyObject`** (optional hardening); single-part ETag = MD5 under SSE-S3; whether presigned POST expiry is checked at the start of the request; behavior of conditional writes in presigned URLs (for the optional PUT hardening) |
| Transcribe | `hi-IN` and `en-IN` batch support in your region; multi-language identification with `[hi-IN, en-IN]` and its word-level timestamps; custom vocabulary for `hi-IN`; punctuation in `hi-IN` output; that `MediaFileUri` can't pin an object version; the write-access test file; that output is written with the caller's permissions; `ConflictException` for duplicate job names |
| Bedrock | Model access in your region; image input; Converse forced tool choice for the chosen models; requests-per-minute and tokens-per-minute quotas; image count and size limits per request |
| EventBridge Scheduler | `rate(1 minute)` minimum; delivery guarantees and retry behavior; which SAM event type to use; **the `get-schedule` command and its `State` field**; whether the Scheduler publishes its own CloudWatch metrics (post-MVP alarms) |
| CloudWatch, SNS (3.1) | **Embedded Metric Format** log lines producing custom metrics from Lambda; how alarms treat missing data (`breaching`); the minimum alarm period for custom metrics; current alarm and custom-metric pricing; the **SNS topic access policy** that lets CloudWatch alarms publish; that email subscriptions need confirmation |
| DynamoDB | How long TTL deletion takes |
| WAF, API Gateway | That WAF can't attach directly to Function URLs; WAF pricing; HTTP API throttling scope (only relevant if those options are reconsidered) |
| Billing | How delayed Budget alerts are |
| FFmpeg (not AWS) | ffprobe reading MP4/MOV over HTTPS with range requests; input-seek frame accuracy on variable-frame-rate phone video; scene-change detection reliability for P3d (only if promotion is enabled) |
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
11. **(3.1) Alarm emails:** add one SNS topic plus an email subscription, and three CloudWatch alarms *(recommended)*. The alternative is watching the console by hand: no extra service, but nothing notices an outage.
12. **(3.1) Observed-count promotion off for the MVP** *(recommended)*. Every count is frame-specific.
13. **(3.1) Grounding policy:** a sentence that fails is replaced with the cook's words *(recommended)*. The alternative is dropping AI wording completely.
14. **(3.1) Grounding verifier** (one extra Bedrock call per job): should-have, or skip.

---

## 19. How the design maps to the PRD

| PRD item | Where it's handled |
|---|---|
| FR-01 video input | Presigned POST, accept once, freeze, ffprobe (§5) |
| FR-02 spoken info | Transcribe setting chosen by experiment; utterances with speech times (§6.1, §6.2) |
| FR-03 visual info | Frame plan, per-frame labels, frame-scoped observations (§7) |
| FR-04 speech ↔ visual link | Speech times, sampled frame times and boundary intervals kept separate; Hear it and See it (§7.3, §11) |
| FR-05 preserve tips | `tip` and `context` classes, original text, never rewritten (§6.2) |
| FR-06 ambiguity | Strict quantity order, the spoken-quantity parser that keeps vague phrases vague, frame-specific counts, `not_estimable` default, unknown boundaries, "not stated" details, *Needs checking*, gaps (§6.3–§6.5, §7.3, §7.4) |
| FR-07 structured output | Recipe schema v4 (§9) with grounded instruction sentences (§6.3) |
| FR-08 link to source | Every claim refers to utterance and frame IDs with their times; `video_etag` (§9) |
| NFR 8.1 accuracy | Code owns quotes, times, intervals, evidence kinds, quantity parsing and grounding checks |
| NFR 8.2 reliability | Leases, freeze lease (§5.2), `recover_jobs`, heartbeat and alarms (§4.7), degradation, failure scenarios (§4.6, §5.5) |
| NFR 8.6 security | Demo code, tokens, limits, freeze, safe logging (§12) |
| NFR 8.7 cost | Duration check before Transcribe, per-job limits, global daily cap (§12.3) |
| Success criterion 7, AWS use | S3, Transcribe, Bedrock, Lambda, DynamoDB, Amplify, EventBridge Scheduler, CloudWatch alarms + SNS (plus Strands if required) |

### Suggested 3-minute demo

1. Play 15 seconds of the raw video: *"She says 'thoda sa ghee' and 'cook until it looks like this'. A plain transcript loses this."*
2. Show the pre-processed job's stages. Mention that crashed stages recover by themselves.
3. Open step 3. **Hear it** lands on the exact words. **See it** lands on the first frame where the action was seen. The timing block reads *"started between 1:17 and 1:36; end not observed"*. Point out the badges: *2 cups of milk* (said; cup size not confirmed), *carrots softened* (seen in a frame), *sugar ½–¾ cup* (estimated from a marked measuring cup), *ghee: a little, couldn't determine*. **"We don't invent a number she never gave, or a moment we never saw."**
4. Show the cashews line: *"6 pieces seen being added at 7:41 (this frame only; total not determined)"*, and open "Why not a total?": *the camera cut away*. A frame isn't the recipe.
5. Point at the details row: *Time: not stated · Heat: "धीमी आंच पर" · Done when: not stated*. Tap the second sentence to show it's in the cook's own words, because the simplified version had added "until soft". **"Simpler wording, never new facts."**
6. If the demo clip has a *dedh*, *sava* or *paune* amount, show it in the ingredients (for example *1½ cups (डेढ़ कप)*) next to *a little (थोड़ा सा): amount not given*.
7. End on the architecture diagram, the recovery sequence and the alarm that watches it.

---

## 20. Revision 3.1 summary

### 20.1 The five issues and how each was fixed

1. **Observed counts could be shown as recipe totals.** Revision 3's rule only checked the start of the adding action, and ignored camera cuts and gaps.
   - **Fix:** `observed_counts[]` (frame-specific or interval-specific evidence) is now a separate field from the recipe `quantity`.
   - A count becomes the recipe quantity only if all six conditions hold: start bounded (P1), end bounded and finished (P2), whole action visible with no gaps or cuts (P3), consistent count (P4), no contradiction in speech (P5), and no sign in the video that more was added (P6). Code checks all six.
   - Promotion is **off in the MVP**, so every count is frame-specific.
   - Examples X1–X9 serve as acceptance tests (§7.4, §9.3, §11).
2. **Freezing the upload wasn't fully safe when runs overlapped or repeated.**
   - **Fix:**
     - Acceptance is decided by the existing conditional write.
     - The freeze then runs under a **DynamoDB lease** on the job item (240 s = timeout + 60 s).
     - The copy is pinned to `upload_etag` and carries **`andaaz-upload-etag` / `andaaz-job-id` metadata**.
     - An existing destination is **checked by metadata and size**, then reused or failed as `SOURCE_MISMATCH`. It is **never overwritten**.
     - `source_etag` is recorded only after the check, on condition that this run holds the lease.
   - Losers, duplicates, stale events and overwrites exit without changing anything.
   - Every crash point recovers through `recover_jobs`.
   - Twelve failure scenarios (F1–F12) and their acceptance tests are in §5.2 and §5.5.
3. **Recovery depended on the schedule silently continuing to run.**
   - **Fix:**
     - a heartbeat item written on every run;
     - per-job error isolation, with a `RECOVERY_ERROR` cap;
     - EMF metrics and three CloudWatch alarms (`RecoveryNotRunning` treats missing data as breaching; `RecoveryErrors`; `JobsPastDeadline`), emailed through one SNS topic;
     - a deploy-time check that the schedule is enabled, and a check that the heartbeat is fresh;
     - a one-time alarm drill;
     - a display-only `recovery_delayed` flag in the UI.
   - The reliability limits are now stated plainly. Detection takes about 5–10 minutes, and the fix is manual (§4.4, §4.7).
4. **AI-simplified instructions could add facts.**
   - **Fix:**
     - Instructions are now **sentences that each cite utterances**.
     - Deterministic checks cover numbers, durations, heat, completion conditions, ingredients, equipment and order.
     - A failing sentence is **replaced by the cook's own words**.
     - Instruction sentences contain only spoken content. What was seen stays a separate claim.
     - The per-step details (time, heat, done when) are always shown as "stated" or "not stated".
     - The UI uses five evidence categories that are never mixed.
     - The acceptable and unacceptable examples double as tests (§6.3, §9.4, §11).
5. **Hinglish quantity parsing was barely specified.**
   - **Fix:** a deterministic parser that returns `exact`, `approximate`, `range`, `vague`, `ambiguous` or `none`, and always keeps the original phrase.
   - Vague amounts are never turned into numbers. Ambiguous ones are flagged.
   - 51 specified test rows, each with its spelling and script variants, cover:
     - fractions and multiples: dedh, dhai, sava, paune, saadhe, paav, aadha;
     - Hindi mixed with English, and Devanagari forms;
     - spelling variants;
     - ranges: teen-chaar, do se teen;
     - vague expressions: thoda sa, swaad anusaar;
     - **false positives (N1–N10)**: the verb "do", "ek baar", "saath", "pav bhaji", durations, servings;
     - **ambiguous cases (A1–A6)** (§6.4, §6.5).

### 20.2 Sections modified

- **Opening material:** header, §0.3 (new), §1
- **Architecture:** §2 diagram, §2.1, §2.2, §2.3, §2.4
- **Main flows:** §3.1, §3.3
- **Job lifecycle:** §4.1 table, §4.3, §4.4, §4.5, §4.6 (scenarios 6, 7, 13, 14, plus new 15 and 16), §4.7 (new)
- **Upload integrity:** §5.2 (rewritten), §5.4, §5.5 (new)
- **Speech path:** §6.2, §6.3–§6.5 (new), §6.6 (renumbered from §6.3)
- **Visual enhancement:** §7.2, §7.4
- **Ownership and schema:** §8, §9 (schema version 4; §9.2 adds u15 and u16, §9.3, §9.4 step 3 rewritten without "until soft")
- **API and frontend:** §10, §11
- **Security and layout:** §12.5, §12.6, §13
- **Deployment:** §14.1–§14.4
- **Four-day plan:** §15
- **Decisions and risks:** §16 (D4 and D8 revised; D14–D16 new), §17, §18 (items 11–14), §19

### 20.3 New assumptions

A8–A12 in §17.2:
- **A8:** S3 copies are atomic, and single-part ETags are stable.
- **A9:** the developer reads alarm emails during the event.
- **A10:** the lexicons and parser forms cover the demo clips.
- **A11:** scene-change detection works on phone video (only needed if promotion is enabled).
- **A12:** about 5–10 minutes to detect a stopped recovery is acceptable.

### 20.4 Unresolved technical risks

- **Grounding lexicons are incomplete.** Unsupported actions or unusual wording can get past the deterministic checks. The optional verifier and the always-visible cited words reduce this risk but don't remove it.
- **Strict grounding may make many sentences fall back to the cook's words.** That's correct, but less readable.
- **The parser can't cover every regional form.** Unknown forms fail safe, as `ambiguous`.
- **Recovery outages are detected but not fixed automatically.** Alerts depend on email delivery and a person reading it.
- **The freeze relies on S3 copy atomicity and the metadata behaving as described.** This hasn't been checked against AWS documentation.
- **Promotion (P3) is too strict to fire on typical cooking videos.** Accepted: it's off in the MVP.
- **Day 2 is now the heaviest day.** The cut list and the "cook's words for every sentence" fallback protect it.

### 20.5 AWS details still to verify (added in 3.1; full list in §17.3)

- **S3:**
  - atomicity of `CopyObject`;
  - `MetadataDirective=REPLACE` and user metadata returned by `HeadObject`;
  - the `CopySourceIfMatch` error code;
  - whether `If-None-Match` is supported on `CopyObject`;
  - single-part ETag equals MD5 under SSE-S3;
  - the event `eTag` format.
- **EventBridge Scheduler:** the `get-schedule` `State` field; whether the Scheduler publishes its own metrics.
- **CloudWatch:**
  - EMF custom metrics from Lambda;
  - how alarms treat missing data (`breaching`);
  - alarm periods;
  - alarm and metric pricing.
- **SNS:** the topic access policy for CloudWatch alarms; email subscription confirmation.
- **FFmpeg (not AWS):** reliability of scene-change detection.

### 20.6 Deferred until after the hackathon MVP

- **Observed-count promotion** and the FFmpeg scene-change check (`OBSERVED_QUANTITY_PROMOTION=false`).
- **Grounding verifier:** should-have, cut early if short of time.
- **Monitoring extras:** a Scheduler dead-letter queue, alarms on the Scheduler's own metrics, an hourly synthetic test job, and a dashboard.
- **Automatic recovery** from a disabled schedule. It stays manual.
- **Conditional create (`If-None-Match`) on the freeze copy:** optional hardening, not required for correctness.
- **Growing the lexicons and parser** beyond the demo clips, and user corrections to transcripts and quantities.
- Unchanged from revision 3: Cognito, Step Functions, WAF/CloudFront, and a sparse GSI.

### 20.7 Self-review checklist

| Check | Result |
|---|---|
| No partial count is shown as a recipe total | Promotion is off in the MVP. When enabled, it needs all of P1–P6. Counts always show their scope and time (§7.4, §11). |
| Concurrent acceptance can't produce an inconsistent source | One conditional acceptance, one pinned ETag, a lease, a metadata check, and no overwrites (§5.2, F1, F5) |
| Duplicates and retries are idempotent | F2, F3, F7, F8 and F10; a deterministic Transcribe name; conditional advance; retries never clear the ETags (§4.5, §5.5) |
| Recovery failures can be detected | Heartbeat, 3 alarms, UI notice, deploy checks, alarm drill (§4.7, §14) |
| AI instructions can't add unsupported facts | Citations required. Category checks replace failing sentences with the cook's words. Instruction sentences hold only spoken content. Remaining limit: lexicons can be incomplete (§20.4). |
| Hinglish tests are meaningful | Variants for each row, Devanagari forms, false positives and ambiguous cases, plus a test against the reference transcript (§6.5) |
| No architecture replaced unnecessarily | Same five Lambdas, bucket, table and schedule. The only additions are three alarms and one SNS topic. |
| No application code | Only design descriptions and condition expressions. No code, templates or config files were created. |
| No contradictions | Checked stale references: the "instruction" string field, the "counts" output, the number-token check, schema version 3, "until soft", the "optional alarm" risk, the visual-stage `RECOVERY_ERROR` (now degrades instead) |
