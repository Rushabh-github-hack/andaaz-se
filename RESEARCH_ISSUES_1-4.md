# Andaaz Se: research decisions for Issues 1–5

> **Note, 17 December:** the five decisions were approved and written into `DESIGN_HACKATHON.md`. This file is now supporting evidence. **Where it differs from the design or the checklist, they win.** The status lines and test IDs below are from before the approval.

| | |
|---|---|
| Date | 17 December 2026. Second version; replaces the first one, which covered Issues 1–4 |
| Status | **Research only.** Not a design version, not approved, nothing implemented. **Every test in this file: NOT RUN** |
| Checked against | `DESIGN_HACKATHON.md` (PROPOSED), `HACKATHON_TEST_CHECKLIST.md`, `HACKATHON_DESIGN_CHANGELOG.md`, `CLAUDE.md`, Appendix A of `DESIGN(3.2.16).md`. The repository has no source code yet |
| Not done | No AWS command was run. No parser was written. No other project file was changed |

**Labels**

| Label | Meaning |
|---|---|
| `[DOCUMENTED]` | A source says so. Appendix A lists them: E1–E31, and L1–L10 for language |
| `[INFERRED]` | A conclusion from documented facts |
| `[VERIFY IN AWS]` | Needs a real AWS test |
| `[VERIFY IN CODE]` | Needs the code and a unit test |
| `[ASSUMPTION]` | A chosen value, with no guarantee behind it |

**Contents:** 1 Verdict · 2 What changed · 3 Video integrity · 4 Permissions · 5 MP4 validation · 6 Late runs · 7 Amount parser · 8 Verification register · 9 Claims · 10 Open questions · 11 Order and effort · 12 Settled decisions · Appendix A Evidence · Appendix B Supplied files · Appendix C Options compared · Appendix D Amount data

---

## 1. Verdict

| Issue | Proposed solution | Evidence strength | Remaining uncertainty | Required verification | Final recommendation |
|---|---|---|---|---|---|
| **1. Video integrity** | At `start`, copy the upload once to `videos/{id}.mp4`. Check, transcribe and play **only the copy** | Strong: S3's documentation | How long 100 MB takes | VI-01 to VI-03, VI-05 | Adopt. **`RESEARCH RESOLVED`** |
| **2. Permissions** | Three identities. Transcribe works with the **`api` role's own rights**; no extra role | Strong for the matrix. For Transcribe: two AWS statements and three AWS samples in favor, one AWS sentence against | Whether `s3:ListBucket` is needed. Whether the deploy list is complete | AW-03, PM-02, PM-04 | Adopt. **`PROVISIONALLY ACCEPTED`** |
| **3. MP4 validation** | 32-byte check on the copy, the browser opens the file first, Transcribe decides about sound | Strong: the ISO standard and the HTML standard | What Transcribe does with a file without sound | MV-01, MV-02, MV-06 | Adopt. **`RESEARCH RESOLVED`** |
| **4. Late runs** | Keep the fencing. **A run must claim within 75 s.** A run is replaced after **180 s**, not 165 s | Strong for the fencing. AWS gives no exact discard time, so the code sets its own | Clock differences between machines | RC-01 to RC-03, RC-09 | Adopt with 180 s. **`PROVISIONALLY ACCEPTED`** |
| **5. Amount parser** | The specification in §7, with its own test data in one JSON file | Strong for the fraction words (a dictionary, a linguistics paper, an industry grammar). Weak for Latin spellings | How Transcribe writes Hindi amounts | AM-01, AM-03 | Adopt. **`PROVISIONALLY ACCEPTED`** |

---

## 2. What changed since the first version

Five things in the first version were wrong, or weaker than they sounded.

| First version | Now | Why |
|---|---|---|
| Check the upload, then copy it if the ETag still matches. "Exactly the bytes that were checked" | **Copy first, then check the copy.** The ETag isn't needed any more | An ETag is at best an MD5 value (E2), and MD5 isn't collision-resistant (E3). Checking the copy leaves nothing to compare |
| A separate Transcribe role as step C | **No separate role** | AWS's own samples work without one (E9–E11) |
| Limit 165 s = 60 + 90 + 15 | **180 s = 75 + 90 + 15**, with a claim deadline in the code | 165 left out two delays. Added up, a healthy run could live for 175 s (§6) |
| Test RC-04: set the concurrency to 0 and see whether the event expires after 60 s | **That test proved nothing.** Replaced | With concurrency 0, Lambda discards the event at once (E17). The test would have passed even if the 60-second limit didn't work |
| Detach the deploy policy at gate G5 | **Detach it after the submission** | On the last evening, a blocked fix is the bigger risk (§4.2, question 12) |

---

## 3. Issue 1: video integrity

### 3.1 Decision

```
start:  1. HEAD uploads/{id}.mp4             missing -> "not uploaded", the job stays CREATED
        2. CREATED -> TRANSCRIBING           conditional write; only one request wins
        3. CopyObject to videos/{id}.mp4     with If-None-Match: *   (never overwrites)
        4. read 32 bytes of the COPY         not an MP4 -> FAILED / FILE_REFUSED
        5. start Transcribe on the COPY
later:  6. the player's link points to the COPY
```

**The browser can write to `uploads/{id}.mp4`, and nowhere else. After step 3, nothing reads that key again.**

This is the proposed design with one change: the check moves from the upload to the copy. The same number of calls, less to explain, and `VIDEO_CHANGED` isn't needed any more.

### 3.2 The questions

| # | Question | Answer |
|---|---|---|
| 1 | Does the ETag condition tie the copy to that ETag? | **Yes.** S3 copies only if the source's ETag matches, otherwise `412` `[DOCUMENTED]` E1 |
| 2 | Does that guarantee the exact bytes we inspected? | **Nearly, but not as a proof.** Equal ETags mean equal MD5 values at best (E2). Someone can prepare two different files with the same MD5 (E3). Accidents are out of the question; a determined demo-code holder isn't. In the new order it doesn't matter |
| 3 | The source is replaced between `HEAD` and the copy? | With the condition: `412`. In the new order: we copy whichever complete version is there and check *that*. S3 gives either the old or the new data, never a mixture `[DOCUMENTED]` E4 |
| 4 | Is an ETag a reliable cryptographic identifier? | **No.** It may or may not be an MD5 value, depending on encryption and the kind of upload `[DOCUMENTED]` E2 |
| 5 | ETag, checksum, SHA-256, version ID | See the next table |
| 6 | Does multipart change the ETag? | **Yes.** It's then no longer the MD5 of the file `[DOCUMENTED]` E2. Our form upload and a single copy (up to 5 GB) aren't multipart |
| 7 | Would versioning materially improve this? | **No.** It would help if we kept reading `uploads/`. Transcribe has no documented version field (E5), the bucket could never be unversioned again, and the cleanup would have to delete every version |
| 8 | Is the copy into a protected prefix enough? | **Yes, for this threat:** someone holding an upload form. Not against someone who controls the `api` role or the AWS account |
| 9 | Do we need SHA-256 as well? | **No.** It would show that two copies are equal, but there's only one object in use. It costs reading up to 100 MB in `api` |
| 10 | The copy works, then a DynamoDB write fails? | See the failure table. The state is written **before** the copy, so the dangerous order can't happen |
| 11 | How do Transcribe and the player always use the same object? | **One small function makes the key from the job ID**, and both use it. The key isn't stored, sent or accepted from outside. `If-None-Match: *` keeps a second copy from replacing the first |

| | What it is | What it's good for | What it isn't |
|---|---|---|---|
| **ETag** | S3's tag for this content | "Has this object changed?" | A cryptographic checksum |
| **S3 checksum** | A value S3 computes or checks on upload, for example CRC-64/NVME, which it adds by itself (E6) | Finding damage in transfer or storage | CRCs don't protect against intent |
| **SHA-256** | A cryptographic hash | Showing that two files are identical | Proof of origin, truth or permission |
| **Version ID** | A name for one stored version | Reading exactly that version again | A statement about the content |

### 3.3 When something fails

| What fails | Result |
|---|---|
| Two `start` requests at once | One wins step 2. Only that one copies and checks |
| Step 2's answer is lost | Treated as lost. Nobody copies. The existing 1-minute "not found" rule ends the job. Nothing wrong is ever shown |
| The copy fails, or `api` stops during it | The job is `TRANSCRIBING` without a Transcribe job. The same 1-minute rule ends it |
| The SDK repeats a copy that had already worked | `412`: the copy exists. Go on with step 4 |
| `409` from the copy | Another operation ran at the same time. Try again, as S3 advises (E7) |
| The copy works, but `FAILED` can't be saved | The job stays `TRANSCRIBING`; the 1-minute rule ends it. The unused copy expires after 3 days |
| The copy is too slow | `api`'s time limit stops it: as above. First remedy: raise the limit from 15 s to at most 25 s (the HTTP API allows 30). Second: lower the 100 MB |

### 3.4 What it guarantees, in words for the design

> **Use this:** "The video you play is the same stored object that we checked and gave to Transcribe. Uploading again with the same form doesn't change it."

> **Don't use:** "tamper-proof", "cryptographically verified", "guarantees the original video", "the ETag proves the content".

It **doesn't** guarantee that the video is genuine or licensed, that the first upload was the right one, that Transcribe's times are exact, or anything against the administrator.

**Two rules for the bucket.** Don't add a bucket *policy* that demands `If-None-Match`: AWS says copies into such a prefix then fail (E7). And use the copy setting that leaves out annotations (`EXCLUDE`); AWS's default copies them, and names two extra rights for it. `[VERIFY IN AWS]` that Lambda's boto3 knows that setting.

### 3.5 Tests

| ID | Test | Expected | Kind |
|---|---|---|---|
| **VI-01** | C1 from start to finish. Compare the addresses | Transcribe's input and the player's link both name `videos/{id}.mp4` | Deployed app |
| **VI-02** | Start C1, upload C3 with the same form while Transcribe runs | The job is about C1 and plays C1 | Deployed app |
| **VI-03** | The same, after the job is finished | Recipe and player still show C1 | Deployed app |
| **VI-04a** | Replace the source **before** `start` | The new file is copied, checked and used, all the same one | Deployed app |
| **VI-04b** | Replace the source **between `HEAD` and the copy**, with a pause built into the test | As VI-04a. Never a mixture | Offline with a stub. Once on real S3 if there's time |
| **VI-05** | `start` with a 100 MB file, five times | Each request under 10 s | Deployed app |
| **VI-06** | With a valid form: upload to `videos/{id}.mp4`; add an unlisted field | Both refused | Real S3 |
| **VI-07** | The copy works, then every DynamoDB write fails | The job ends within about a minute. No recipe | Offline with a stub |
| **VI-08** | Copy twice to the same key | The second gets `412`, the first copy is unchanged | Real S3 |

---

## 4. Issue 2: permissions and Transcribe's access

### 4.1 Decision: Transcribe uses the caller's rights

**`api` starts the job. Transcribe reads and writes the bucket with the rights of `api`'s role. No `DataAccessRoleArn`, no extra role, no `iam:PassRole` for `api`.**

| Evidence | Says | |
|---|---|---|
| API reference, E8 | A data-access role is required only together with `JobExecutionSettings`, which is job queueing. We don't use that | For |
| IAM page, E8 | Transcribe supports *forward access sessions*: it calls other services with the caller's rights | For |
| **Three AWS samples, E9–E11** | Each starts a batch job with input **and output in its own bucket**, without that role. One spells out the whole policy: the role trusts only Lambda, and has `s3:GetObject`, `s3:PutObject` and `s3:ListBucket` | For, in working code |
| IAM policy examples, E12 | "The IAM entity you use to make your transcription request" must trust Transcribe | **Against.** The samples don't do this |

Three working samples outweigh one general sentence, so I recommend this **definitively**. It still has to run once in your account: AW-03, on the first day. `[VERIFY IN AWS]`

**The one open detail is `s3:ListBucket`.** All the samples and AWS's example policy grant it; nothing says whether a job for one known key needs it. Start without it. If Transcribe is refused, add `s3:ListBucket` on `<data-bucket>`, and nothing else. **Know the price:** `api` could then list file names, and S3 would answer `404` instead of `403` for a missing file (the design handles both).

| Configuration | Works? | Extra parts | Verdict |
|---|---|---|---|
| **Caller's rights, our output bucket** | Yes, by the samples | None | **Choose** |
| Separate role as `DataAccessRoleArn` | AWS documents it for job queueing. Alone, it isn't clear | A role, a trust policy, `PassRole`, and `AllowDeferredExecution` in the request | **Emergency plan only,** if AW-03 fails even with `ListBucket` |
| Transcribe keeps the output | Yes (E13). `s3:PutObject` on `transcripts/*` falls away | A temporary 15-minute address, and a copy at AWS for up to 90 days, outside our expiry | Reject: the design reads the transcript from our own bucket (its §8.5), and the deletion plan would miss the copy at AWS |

### 4.2 The questions

| # | Question | Answer |
|---|---|---|
| 1 | What does `StartTranscriptionJob` need? | The action itself, on `*`. To read: `s3:GetObject` on the copy. To write: `s3:PutObject` on `transcripts/*`. With your own KMS key, also rights on that key; **we use none** (the output gets S3's standard encryption, E8) |
| 2 | When is `DataAccessRoleArn` required? | Only with `JobExecutionSettings` `[DOCUMENTED]` E8 |
| 3 | Caller's rights, or a service role? | Caller's rights are enough here: §4.1 |
| 4 | With AWS's own output location? | No write right needed, but see the table above |
| 5 | Caller's rights and Transcribe's rights: what's the difference? | With forward access, AWS checks the caller's role **twice**: for the Transcribe call, and again when Transcribe reads or writes S3 (E14). With a service role, S3 checks *that* role, and the caller needs `PassRole` |
| 6, 7 | Which action belongs where, and how narrow? | §4.3 |
| 8 | The exact `PassRole` limit? | Only `andaaz-dev`: the two exact role ARNs, and `iam:PassedToService` = `lambda.amazonaws.com`. `api` gets none |
| 9 | Can `andaaz-dev` deploy without creating roles? | **Yes.** The administrator makes the roles by hand; the template only names them. `PassRole` is its only `iam:` right |
| 10 | What does CloudFormation need? | The rights of whoever deploys, unless there's a service role (E15). The matrix lists them per resource type |
| 11 | What's easy to miss? | Delete rights, for the rollback of a failed first deployment · the SAM transform's own ARN · the read-back rights after "create" · reading the code bucket · `kms:Decrypt` for the Gemini key · `logs:DescribeLogGroups`, which only works on `*` · the function's permission for API Gateway |
| 12 | Does detaching the deploy policy cause a problem late on Sunday? | **It can.** Attaching it again takes the administrator's sign-in, and no fix is possible until then. So: **detach after the submission is in**, not at G5. The app keeps running either way, because the runtime roles don't change |

### 4.3 Permission matrix

Placeholders: `<region>`, `<account-id>`, `<data-bucket>`, `<code-bucket>`, `<table>`, `<build-function>`, `<api-role>`, `<build-role>`, `<key-id>`, `<api-id>`. Where the resource is `*`, the action supports nothing narrower, or the reason says why (service authorization reference, E16).

**Runtime**

| Principal | AWS service | IAM action | Resource scope | Conditions | Reason |
|---|---|---|---|---|---|
| `api` role | DynamoDB | `dynamodb:GetItem` | `table/<table>` | — | Read the job |
| | | `dynamodb:PutItem` | the same | — | Create the job |
| | | `dynamodb:UpdateItem` | the same | — | Change its state; add to the daily count |
| | S3 | `s3:PutObject` | `<data-bucket>/uploads/*` | — | The upload form works with the signer's rights |
| | | `s3:GetObject` | `<data-bucket>/uploads/*` | — | `HEAD`, and the source of the copy |
| | | `s3:PutObject` | `<data-bucket>/videos/*` | `s3:x-amz-copy-source` like `<data-bucket>/uploads/*` | Write the copy, **and only by copying** (E18) |
| | | `s3:GetObject` | `<data-bucket>/videos/*` | — | Check the copy; sign the player's link; Transcribe's read |
| | | `s3:PutObject` | `<data-bucket>/transcripts/*` | — | Transcribe's write |
| | | `s3:ListBucket` | `<data-bucket>` | — | **Only if AW-03 shows that it's needed** |
| | Transcribe | `transcribe:StartTranscriptionJob` | `*` | `transcribe:OutputBucketName` = `<data-bucket>`; `transcribe:OutputKey` like `transcripts/*` | Start the job. **No resource type exists for it**; the conditions do the limiting |
| | | `transcribe:GetTranscriptionJob` | `transcription-job/andaaz-*` | — | Ask for the status |
| | Lambda | `lambda:InvokeFunction` | `<build-function>` | — | Start a build |
| | Logs | `logs:CreateLogStream`, `logs:PutLogEvents` | Its own log group | — | Write logs |
| `build_recipe` role | DynamoDB | `dynamodb:GetItem` | `table/<table>` | — | Read the job after a refused claim |
| | | `dynamodb:UpdateItem` | the same | — | Claim (W2) and finish (W4) |
| | S3 | `s3:GetObject` | `<data-bucket>/transcripts/*` | — | Read the transcript. **No right to any video** |
| | Parameter Store | `ssm:GetParameter` | `parameter/andaaz/gemini-key` | — | Read the Gemini key |
| | KMS | `kms:Decrypt` | `key/<key-id>` (the `aws/ssm` key) | `kms:ViaService` = `ssm.<region>.amazonaws.com` | Decrypt that key (E19) |
| | Logs | `logs:CreateLogStream`, `logs:PutLogEvents` | Its own log group | — | Write logs |
| Transcribe | — | none | — | — | It has no role of its own in this design |

**Deployment: `andaaz-dev`**

| Principal | AWS service | IAM action | Resource scope | Conditions | Reason |
|---|---|---|---|---|---|
| `andaaz-dev` | CloudFormation | `cloudformation:CreateChangeSet`, `cloudformation:DescribeChangeSet`, `cloudformation:ExecuteChangeSet`, `cloudformation:DeleteChangeSet` | `stack/andaaz/*` | — | `aws cloudformation deploy` works only with change sets (E20). So `CreateStack` and `UpdateStack` are left out |
| | | `cloudformation:CreateChangeSet` | `arn:aws:cloudformation:<region>:aws:transform/Serverless-2016-10-31` | — | The SAM transform (E15) |
| | | `cloudformation:DescribeStacks`, `cloudformation:DescribeStackEvents`, `cloudformation:DescribeStackResources`, `cloudformation:GetTemplateSummary` | `stack/andaaz/*` | — | Follow a deployment; find the resource that failed |
| | | `cloudformation:DeleteStack` | `stack/andaaz/*` | — | Remove a failed first deployment |
| | S3, data bucket | `s3:CreateBucket`, `s3:DeleteBucket`, `s3:ListBucket` | `<data-bucket>` | — | Create, roll back, look at test files |
| | | `s3:PutBucketPublicAccessBlock`, `s3:PutEncryptionConfiguration`, `s3:PutBucketCORS`, `s3:PutLifecycleConfiguration` | the same | — | The four settings in the template |
| | | `s3:PutBucketPolicy`, `s3:GetBucketPolicy`, `s3:DeleteBucketPolicy` | the same | — | The HTTPS-only policy |
| | | The read-only settings in the note below | the same | — | CloudFormation reads the bucket back |
| | | `s3:GetObject` | `<data-bucket>/*` | — | Look at test results. **No write right** |
| | S3, code bucket | `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject`, `s3:ListBucket` | `<code-bucket>` and its objects | — | Upload the code; CloudFormation reads it with the same rights; tidy up |
| | Lambda | `lambda:CreateFunction`, `lambda:UpdateFunctionCode`, `lambda:UpdateFunctionConfiguration`, `lambda:DeleteFunction` | `function:andaaz-*` | — | The two functions |
| | | `lambda:GetFunction`, `lambda:GetFunctionConfiguration`, `lambda:GetPolicy`, `lambda:GetFunctionCodeSigningConfig`, `lambda:GetFunctionRecursionConfig`, `lambda:GetRuntimeManagementConfig`, `lambda:GetFunctionScalingConfig` | the same | — | Read-back |
| | | `lambda:TagResource` | the same | — | SAM adds tags |
| | | `lambda:AddPermission` | the same | `lambda:Principal` = `apigateway.amazonaws.com` | Let API Gateway call `api`, and nobody else |
| | | `lambda:RemovePermission` | the same | — | Roll that back |
| | | `lambda:PutFunctionEventInvokeConfig`, `lambda:GetFunctionEventInvokeConfig`, `lambda:UpdateFunctionEventInvokeConfig`, `lambda:DeleteFunctionEventInvokeConfig` | the same | — | Retries 0 and the event age |
| | DynamoDB | `dynamodb:CreateTable`, `dynamodb:UpdateTable`, `dynamodb:DeleteTable`, `dynamodb:UpdateTimeToLive`, `dynamodb:TagResource` | `table/andaaz-*` | — | The table and its expiry |
| | | `dynamodb:DescribeTable`, `dynamodb:DescribeTimeToLive`, `dynamodb:ListTagsOfResource`, `dynamodb:DescribeContinuousBackups`, `dynamodb:DescribeContributorInsights`, `dynamodb:DescribeKinesisStreamingDestination`, `dynamodb:GetResourcePolicy` | the same | — | Read-back |
| | | `dynamodb:GetItem`, `dynamodb:PutItem`, `dynamodb:UpdateItem` | the same | — | The race tests run from the laptop (RC-01, RC-02) |
| | API Gateway | `apigateway:GET`, `apigateway:POST`, `apigateway:PUT`, `apigateway:PATCH`, `apigateway:DELETE` | `/apis`, `/apis/*`, `/tags/*` | — | The HTTP API. AWS makes its ID, so narrow it to `/apis/<api-id>` after the first deployment |
| | Logs | `logs:CreateLogGroup`, `logs:PutRetentionPolicy`, `logs:DeleteLogGroup`, `logs:TagResource`, `logs:ListTagsForResource` | `/aws/lambda/andaaz-*` | — | The two log groups |
| | | `logs:DescribeLogStreams`, `logs:FilterLogEvents`, `logs:GetLogEvents` | the same | — | Read logs while testing |
| | | `logs:DescribeLogGroups` | `*` | — | CloudFormation calls it. **No resource type exists** |
| | Transcribe | `transcribe:StartTranscriptionJob` | `*` | `transcribe:OutputBucketName` = `<code-bucket>` | Test AW-02. **No resource type exists** |
| | | `transcribe:GetTranscriptionJob` | `transcription-job/andaaz-*` | — | Read test results |
| | | `transcribe:ListTranscriptionJobs` | `*` | — | Names only. **No resource type exists** |
| | Parameter Store | `ssm:DescribeParameters` | `*` | — | See that the key exists, not its value. **No resource type exists** |
| | Amplify | `amplify:ListApps` | `*` | — | Names only. **No resource type exists** |
| | IAM | `iam:PassRole` | **Exactly** `<api-role>` and `<build-role>` | `iam:PassedToService` = `lambda.amazonaws.com` | Attach the roles to the functions |

*Read-only bucket settings:* `s3:GetBucketPublicAccessBlock`, `s3:GetEncryptionConfiguration`, `s3:GetBucketCORS`, `s3:GetLifecycleConfiguration`, `s3:GetBucketVersioning`, `s3:GetBucketNotification`, `s3:GetBucketLogging`, `s3:GetBucketWebsite`, `s3:GetBucketTagging`, `s3:GetBucketOwnershipControls`, `s3:GetAccelerateConfiguration`, `s3:GetAnalyticsConfiguration`, `s3:GetInventoryConfiguration`, `s3:GetMetricsConfiguration`, `s3:GetReplicationConfiguration`, `s3:GetIntelligentTieringConfiguration`, `s3:GetBucketObjectLockConfiguration`.

**The administrator** creates the two roles, the deploy policy, the code bucket, the Gemini parameter and the Amplify app, and does the cleanup. That identity isn't limited here.

**`iam:GetRole`**, which the design grants, isn't in any of AWS's lists for these resources (E16). Leave it out.

### 4.4 What can't be proven before the first deployment

1. Whether CloudFormation insists on a read action from its list that we don't need, such as `logs:DescribeResourcePolicies`.
2. Whether it also tags the bucket (`s3:PutBucketTagging`, `s3:TagResource`).
3. Whether the API's tags need more than `/tags/*`.
4. Whether `s3:ListBucket` is needed for Transcribe.
5. Whether the copy needs an annotation right.
6. The exact form of the log-group ARN.

**The rule for an "access denied".** Read the action and the resource in the error. Is the action in AWS's list for a resource in our template? Do we use that feature? Can it be limited to one resource? If any answer is "no", change the template, not the policy. Write down each addition with its reason. Never add an `iam:` right or a `*` inside an action.

**What no policy can fix:** whoever can change `build_recipe`'s code can read the Gemini key through it. Treat `andaaz-dev`'s access key like the Gemini key.

### 4.5 Tests

| ID | Test | Expected | Kind |
|---|---|---|---|
| **AW-03** (in the checklist) | One real job with `api`'s role, without `ListBucket`, without a data-access role | The transcript is at `transcripts/{id}.json`. If refused: add `ListBucket`, repeat | AWS account |
| **PM-01** | Open each policy in the IAM editor | No errors. Each warning explained | AWS account |
| **PM-02** | Policy simulator, as `andaaz-dev`: create a role, edit an unrelated role, attach a policy, pass another role, pass `<api-role>` to EC2, read the Gemini key, write to `<data-bucket>` | All denied | AWS account |
| **PM-03** | Simulator: `build` reads `videos/*` and `uploads/*`; `api` reads the Gemini key or another prefix; both delete | All denied | AWS account |
| **PM-04** | First deployment, an update, then delete a throwaway copy of the stack | All work. Additions are recorded | AWS account |
| **PM-05** | First deployment of a template with a deliberate mistake | The rollback finishes and leaves nothing | AWS account |
| **PM-06** | After the submission, detach the deploy policy; try an update | Refused. The app still works | Deployed app |
| **PM-07** | Take away `s3:GetObject` on `videos/*`, then start a job | Transcribe is refused; the job ends as `TRANSCRIBE_FAILED`. Give the right back | Deployed app |
| **PM-08** | As `api`, start a job with another output prefix | Refused by the condition | AWS account |

---

## 5. Issue 3: MP4 validation

### 5.1 Decision

**On the server,** read the first 32 bytes **of the copy** and apply six rules. **In the browser,** open the file before the upload. **Transcribe** decides whether the sound can be used. No FFprobe, no box parser.

| Rule | Where it comes from |
|---|---|
| Bytes 4–7 are `ftyp` | ISO/IEC 14496-12, 4.2.2 and 5.2 `[DOCUMENTED]` E21 |
| Box size is at least 16: 8 for the header, 4 for the main brand, 4 for the minor version | 5.2.2 `[DOCUMENTED]` E21 |
| Box size is a multiple of 4: after that come only 4-byte brands | 5.2.2 `[DOCUMENTED]` E21 |
| At least 8 bytes follow the box | Follows from 8.2.1: a movie file also needs a `moov` box `[INFERRED]` |
| Box size 0 or 1 is refused | **Our choice.** Both are legal (4.2.2), but have no use in so small a box |
| The main brand isn't `qt` plus two spaces | **Our choice.** That brand is registered for QuickTime (E22) |

### 5.2 The questions

| # | Question | Answer |
|---|---|---|
| 1 | What does the standard say about `ftyp`? | It names the main brand, a version and a list of compatible brands. It comes as early as possible, before any box of variable size. Files without it exist, and may be read as older ones |
| 2 | Is the minimum of 16 justified? | **Yes**, for a normal 32-bit header, from the syntax. An empty brand list is legal there |
| 3 | Divisible by 4? | **Yes**, from the same syntax. It isn't a separate sentence in the standard |
| 4 | Refuse sizes 0 and 1? | **Appropriate.** 1 means "a 64-bit size follows", 0 means "up to the end of the file". A real file would hardly use either for `ftyp`. Say that it's our limit, not the standard's |
| 5 | Do 8 more bytes prove a `moov`? | **No.** They show only that there's room for another box header |
| 6 | The smallest useful check? | These rules. They catch the wrong kind of file for one small read |
| 7 | Does refusing `qt` tell MP4 from MOV? | **For files that name themselves correctly.** A MOV without `ftyp` is refused too. A MOV relabeled as MP4 passes; then Transcribe decides |
| 8 | A whitelist of brands? | **No.** Gloe et al. found different brands on nearly every device. Brands are only a claim |
| 9 | What does the browser's check show? | That *this* browser could read the length and the size of the picture (E23) |
| 10 | Can that work with a bad codec or damaged media? | **Yes.** The HTML standard tells browsers to play what they can and ignore the rest (E23). Damage further on isn't seen |
| 11 | A valid MP4 without usable sound? | **Not documented.** It isn't among Transcribe's listed failure reasons (E24). Either the job fails, or the transcript is empty; the design handles both `[VERIFY IN AWS]` MV-06. The page can't reliably tell either: the browser feature for audio tracks is missing in widely used browsers (E25) |
| 12 | Who should catch what? | Next table |
| 13 | Are 100 MB and 5 minutes sensible? | **Yes, for prepared clips.** Transcribe allows 2 GB and 8 hours (E24), so our limits are about cost and waiting time. The size limit usually comes first: 100 MB over 5 minutes is about 2.7 Mbit/s, less than phones normally record in full HD `[general knowledge]`. **Compress the demo clips first** |

### 5.3 Who can say what

| Layer | Says | Doesn't say |
|---|---|---|
| **Signature** (server, 32 bytes) | The file starts like an MP4-type file and isn't marked as QuickTime | Anything about the rest |
| **Structure** | Nobody checks it | Complete? `moov` present? Not cut off? |
| **Playback** (browser) | This browser could read the length and the picture size | The whole file plays. Anyone can bypass this |
| **Sound** | Only a transcript with words shows it | — |
| **Transcribe** | The job finished, or why it failed | That the words are right |

> **Use this:** "We check that the file looks like an MP4 and is under 100 MB. Files that can't be processed are reported; we don't repair or certify them."

> **Don't use:** "validates the video", "ensures a safe file", "checks for corruption".

| File | Caught by |
|---|---|
| Another format, an empty file, a MOV | Server |
| Over 100 MB | The upload form. S3 enforces it |
| Over 5 minutes | The page. Someone who bypasses it costs you up to 100 MB of audio time, within 20 jobs a day |
| Cut off, or no `moov` | Usually the page; otherwise Transcribe |
| Damaged later on | Transcribe, or nobody. Then the recipe holds only what was heard |
| A picture codec the browser can't show | The page, if the picture size is 0. Otherwise the player shows a message; the recipe is still right |

### 5.4 Tests

| ID | Test | Expected | Kind |
|---|---|---|---|
| **MV-01** | C1, and a real phone MP4 with permission | Accepted | Unit |
| **MV-02** | `ftyp` size 0, 1, 12, 15, 17, larger than the file; a file that holds only `ftyp`; 11 bytes; text named `.mp4`; a MOV | All refused, no crash | Unit |
| **MV-02b** | `ftyp` with size 1 and a correct 64-bit size | Refused. **Known limit, not an error in the file** | Unit |
| **MV-03** | C1 cut in half, with its `moov` at the end. On the page, then past the page | The page refuses. Past it: `TRANSCRIBE_FAILED` | Browser + AWS |
| **MV-04** | A sound-only file named `.mp4` | "This file has no picture" | Browser |
| **MV-05** | A codec this browser can't show, past the page | The recipe appears, with a message from the player | Browser + deployed app |
| **MV-06** | A valid MP4 **without sound** | `TRANSCRIBE_FAILED` or `NO_SPEECH`. **Write down which.** Never a recipe | AWS account |
| **MV-07** | A file over 100 MB; a file over 5 minutes | S3 refuses the first, the page the second | Real S3 / browser |

---

## 6. Issue 4: late and duplicate runs

### 6.1 Verdict on 165 seconds

**Reject it. Use 180 seconds, together with a claim deadline of 75 seconds in the code.** The mechanism is fine; the number left things out. 180 is a provisional engineering value: AWS doesn't confirm it, and correct arithmetic doesn't prove it.

**What 165 left out**

| Part | Longest time | Source |
|---|---|---|
| `api` writes the start time, then invokes. It can take until its own time limit | 15 s | The design |
| The event waits in Lambda's queue | About 60 s, **not exactly** | E26 |
| Lambda starts the environment. This doesn't count toward the 90 s | 10 s | E27 |
| The function works | 90 s | The design |
| **Sum** | **175 s, more than 165** | |

**The better way is not to depend on AWS's discard time at all:**

```
W2 (claim):  status = BUILDING  and  run = mine  and  no run_owner
             and  run_at > now - 75 s        <- new
```

| Constant | Value | Reason |
|---|---|---|
| `CLAIM_DEADLINE` | 75 s `[ASSUMPTION]` | 15 for `api` + 60 in the queue |
| Function time limit | 90 s | Lambda stops the function then |
| `MARGIN` | 15 s `[ASSUMPTION]` | Clock differences between two machines. AWS gives no number |
| **`RUN_LIMIT`** | **180 s** = the sum | Computed in the code, never typed in |

A run that has claimed began at 75 s at the latest, so it's over at 165 s. `api` replaces it at 180 s. A run that comes later refuses itself. **So a healthy run isn't replaced, whatever the queue does,** as long as the clocks agree within 15 seconds.

Keep `MaximumEventAgeInSeconds` = 60 and retries = 0. They only save useless starts now. The page stops polling after 22 minutes: 15 for Transcribe + 2 × 3 = 21.

### 6.2 The questions

| # | Question | Answer |
|---|---|---|
| 1, 2 | Is an event discarded after exactly 60 s? | **Not guaranteed.** AWS calls it "the maximum amount of time" that Lambda keeps the event in the queue. There's no promise about the moment `[DOCUMENTED]` E26 |
| 3 | Throttled, or no capacity? | The event goes back to the queue and is tried again, first after 1 s, then at growing distances of up to 5 minutes, until its age limit `[DOCUMENTED]` E28 |
| 4 | Reserved concurrency 0? | New events are **discarded at once**, without retries `[DOCUMENTED]` E17 |
| 5 | Can it wait longer than expected? | Yes: 6 hours by default. With our setting about 60 s, but see 1 |
| 6 | Do 0 retries rule out repeated runs? | **No.** They only cover errors of the function. Throttling, AWS errors and the queue itself can still repeat an event (E28). So can our own SDK, which tries up to 3 times (E29) |
| 7 | The same event twice? | **Yes**, even when the function had no error `[DOCUMENTED]` E28 |
| 8 | Is the 15 s margin documented? | **No.** `[ASSUMPTION]` |
| 9 | Is 165 s defensible? | No: §6.1 |
| 10 | Can a new run start while the old one is working? | Within the limits above, no. If the clocks are wrong: yes, and then the fencing protects the data |
| 11 | Are `run` and `run_owner` enough against stale writes? | **Yes.** DynamoDB checks the condition against the newest version of the item `[DOCUMENTED]` E30 |
| 12 | Must every write prove ownership? | **Every write of `build_recipe`: yes.** It has two, W2 and W4, and W4 saves recipe and status together. `api`'s writes don't own a run, so they must name the state they start from |
| 13 | Does a strongly consistent read settle an unclear answer? | **For DynamoDB writes, yes.** Claim: `run_owner` is my value, so I own it. Finish: the status is `DONE` and `run_owner` is mine, so it was saved. **For an invocation, no:** the table can't show whether an event is waiting. Invoking again is harmless, because W2 lets only one through |
| 14 | Safe when run 1 is delayed and run 2 starts? | **Yes.** Run 1's claim fails three ways: wrong run number, owner present, too late |
| 15 | Still right for a hackathon? | **Yes.** One more condition and one constant. SQS, Step Functions or a heartbeat would add parts without adding a guarantee we need |

### 6.3 Corrections to the design's writes

| Write | Change |
|---|---|
| `FILE_REFUSED` | Now from `TRANSCRIBING`, only by the request that won step 2 (§3.1). Two overlapping `start` requests can't hurt each other any more |
| Transcribe failed, timed out | Only from `TRANSCRIBING`, not "`CREATED` or `TRANSCRIBING`" |
| W2 | Plus `run_at > now − 75 s` |
| W3, W5 | 180 s instead of 120 s |
| The read after a failed W2 | `ConsistentRead`. A normal read may be out of date (E30) |

**What goes wrong today, with 120 s:** a healthy run that waited 30 s gets replaced. The user then sees the plain transcript instead of the AI recipe. Nothing is ever overwritten.

### 6.4 Test procedure

**Write down for every test:** the job ID · `run_at` and the claim time from the item · the item before and after · the log lines `claimed`, `claim_refused` with its reason, `lost_ownership`, `done` · Lambda's `START` and `REPORT` lines · for the function: `AsyncEventsReceived`, `AsyncEventAge`, `AsyncEventsDropped`, `Throttles`, `Invocations`, `Errors` (E31). Metrics arrive some minutes late.

**Part 1: offline, or against a real table with a clock the test controls. This part decides.**

| ID | Steps | Expected |
|---|---|---|
| **RC-01** | Run 1 waits. At 180 s `api` starts run 2, which finishes. Then run 1 tries to claim | Refused. No request to Gemini. The item is unchanged |
| **RC-02** | Run 1 claims and pauses. Run 2 takes over. Run 1 tries to save `DONE`, then `FAILED`, both before and after run 2 saves | All four refused |
| **RC-03** | Run 1 claims at 74 s and finishes at 164 s. `api` polls all the time | Never replaced. `DONE` with the AI recipe |
| **RC-05** | The same event twice at once | One claim, one refusal |
| **RC-06** | Two `start` requests at once | One copy, one check, one job |
| **RC-07** | W2 works, its answer is lost, the retry is refused. The same for W4 | The run reads consistently, finds its own value and goes on, or reports success |
| **RC-08** | Both runs die | Run 2 at 180 s, `BUILD_FAILED` at 360 s, before the page stops |
| **RC-09** | Run 1 tries to claim at 76 s, while run 1 is still current | **Refused as too late.** `api` starts run 2 at 180 s |

**Part 2: in AWS, with the deployed function**

| ID | Steps | Expected |
|---|---|---|
| **RC-10, a lost run** | 1. The administrator sets `build_recipe`'s reserved concurrency to **0**. 2. Finish a transcription, so that run 1 is dispatched. 3. After 60 s, remove the limit. 4. Keep the page open | Run 1 never runs; `AsyncEventsDropped` rises. At about 180 s run 2 starts and finishes, without the AI, as designed. **This tests the recovery. It says nothing about the 60-second age** |
| **RC-11, a late original** | After RC-10, invoke the function by hand with run 1's event | `claim_refused`. The item is unchanged |
| **RC-12, a duplicate** | Make a test job with a fresh `run_at`. Invoke the function twice within a second with its event | One `claimed`, one `claim_refused`, one recipe |
| **RC-04, the 60-second age** *(optional)* | A small throwaway function that sleeps 80 s. Set its reserved concurrency to 1. Invoke it twice, asynchronously | The second call is throttled. It's either discarded, or starts after about 80 s. **Write down which.** A new account with a quota of 10 refuses a reservation of 1 (a re:Post answer, not AWS documentation); then skip this test |

RC-04 isn't a blocker, because the design doesn't rely on its result any more. The administrator changes the concurrency and makes the calls by hand (RC-04, RC-10 to RC-12); `andaaz-dev` gets neither right.

---

## 7. Issue 5: the spoken-amount parser

### 7.1 Strategy

**A small set of fixed rules over a word list, in plain Python. Gemini points at the phrase; the code reads it.** If any word in the phrase isn't understood, there's no number.

| Option | Repeatable | Cost, speed | Testable offline | Can explain itself | Verdict |
|---|---|---|---|---|---|
| **Rules and a word list** | Yes | Free, instant | Yes | Yes: a status and a reason | **Choose** |
| Finite-state grammar, for example NeMo's Hindi one (L6) | Yes | Free, but a package and a build step | Yes | Less easily | Reject as a dependency. **Its data was used to check ours.** It also reads a bare *sava* as ¼, which a cook doesn't mean (L1) |
| A trained language model for recipes | No | Needs training | Partly | No | Reject: the project trains nothing |
| The LLM decides the number | No | A request for each test | No | No | Reject. In one study on recipe phrases, prompted LLMs did much worse than trained models (L8) |
| **Hybrid: the LLM finds, the rules decide** | The number: yes | No extra request | Yes | Yes | **This is what the design already does** |

### 7.2 Input and output

**Input:** the sentence, the model's phrase (`amount_heard`), the ingredient as heard, the language setting (`hi_mixed` or `en`), and the lowest confidence of the words used.

**Output**

| Field | Type | Meaning |
|---|---|---|
| `status` | text | `stated`, `approximate`, `vague`, `ambiguous`, `not_stated`, as in §9.5 of the design |
| `reason` | text or null | Only for `ambiguous` and `not_stated`: §7.5 |
| `heard` | text or null | The cook's phrase, **widened** by rule 3. Null for `not_stated` |
| `value` | text or null | An exact fraction as text: `"5/2"`. Only for `stated` and `approximate`. Text avoids rounding |
| `value_max` | text or null | The upper end of a range |
| `unit` | text or null | A code from the word list. Null if no unit was said |
| `size` | text or null | `small`, `medium`, `large`, if said |

`value_max`, `size` and `reason` are **new** compared with §12.2 of the design, so they need your approval. Without `value_max`, a range such as *teen-chaar* can't be stored as two numbers.

### 7.3 Normalization, in this order

Applied to a working copy. The page always shows the cook's original text.

1. Replace ½ ¼ ¾ ⅓ ⅔ by `1/2`, `1/4` and so on, with a space before. **Never use Unicode NFKC:** it turns `1½` into `11⁄2` (checked on this PC; L9).
2. Unicode NFC, then lower case. ढ़ has two encodings; NFC makes them equal (L9).
3. Remove the nukta dot and invisible joiners, and replace *chandrabindu* (ँ) by *anusvara* (ं). So डेढ and डेढ़ are the same, and पाँच and पांच.
4. Devanagari digits become 0–9. `1,000` becomes `1000`.
5. Split `250g` into `250 g`.
6. A hyphen or dash between digits means a range. Between words it becomes a space.
7. Compare **whole words**, longest entry first. Spelling variants count only if they're **in the list**. There's no similarity matching, because Hindi has no standard Latin spelling (L5), and one letter separates *saat* (7) from *saath* (with).

### 7.4 Rules, in this order

| # | Rule |
|---|---|
| 1 | **Find the phrase** in the sentence. If it occurs more than once, take the one directly before the ingredient, otherwise the nearest one. Two equally near: `ambiguous` |
| 2 | **Not an amount?** Time unit next to it → `time`. *log, people* → `people`. A heat word → `heat`. *ek baar, ek taraf, aadha pak jaaye, ek-ek karke* → `other_use`. *Do* right after a verb stem (*daal do*) → `verb`, but if a unit or the ingredient follows (*daal do cup paani*) → `ambiguous`, `unclear`. *Saath* is never a number: with a unit after it → `unclear`, otherwise `other_use` |
| 3 | **Widen the phrase** to the left and right over neighboring number words, units, sizes, hedges, limits and vague words; and over a correction or *ya* if another amount follows. So if the model returns "sau gram" from "dhai sau gram", the result is 250 g, not 100 g. The ingredient's own words stop it, and so do *aur*, *and*, and every unlisted word |
| 4 | **Low confidence:** a word under 0.6 → `ambiguous`, `misheard` |
| 5 | **Every word in the phrase must be understood,** otherwise `ambiguous`, `unclear` |
| 6 | **Vague list** (*thoda sa, swaad anusaar, some, a few, ek-aadh, do-chaar, das-bees*): `vague`. Vague next to a number: `ambiguous` |
| 7 | **Whole numbers:** 1–99, *sau*, and *do sau pachaas* = 250. Digits too. *Hazaar* isn't in the list, so it's `ambiguous` |
| 8 | **Fractions:** *aadha* ½, *tihai* ⅓, *chauthai* ¼, *teen chauthai* ¾, *dedh* 1½, *dhai* 2½. A whole number plus a fraction below 1 is added: `1 1/2`, *one and a half*, *a cup and a half* |
| 9 | ***Sava, paune, saadhe* + number:** +¼, −¼ (number ≥ 2), +½ (number ≥ 3; L3). **Before *sau* the fraction is worked out first:** *saadhe teen sau* = 3½ × 100 = 350. More digits after that → `ambiguous` |
| 10 | ***Sava sau*** = 125 and ***paune sau*** = 75: a quarter *of the hundred* (L1) |
| 11 | ***Sava* + unit** = 1¼, ***paune* + unit** = ¾, ***paav* + unit** = ¼. Without a unit: `ambiguous` |
| 12 | **Number + *paav*** (*ek paav paneer*): the unit is `paav`. It isn't turned into 250 g |
| 13 | ***A, an*** = 1 only directly before a unit or the ingredient |
| 14 | **A number without a unit** counts only if the ingredient follows directly. Only a size or a listed word (*hari, laal*) may stand between. "Ek kadhai mein pyaaz" isn't one onion |
| 15 | **A unit without a number:** `ambiguous`, `no_number` |
| 16 | **Ranges:** *a se b*, `a-b`, with a < b. Two bare words only if they're at most 1 apart (*teen-chaar, dedh-do*) and written the same way: both words or both digits. *To* counts only between digits or English numbers, because in Hindi it means "then" |
| 17 | **Hedges** (*lagbhag, kareeb, about, andaaz se* + amount): `approximate` |
| 18 | **Limits** (*kam se kam, se zyada, at least, se thoda kam*): `ambiguous`, `limit` |
| 19 | **The same number twice** (*do-do*): "two each" (L4) → `ambiguous`, `each` |
| 20 | **Two amounts side by side:** `two_amounts`. With *nahi, sorry, matlab* between them: `correction`. The parser never picks one, and never adds. A comma inside a number (*dhai, sau gram*) → `unclear` |
| 21 | **A choice** (*ek ya do*): `option` |
| 22 | **Inches** only as a length (*ek inch adrak*). "Ek inch ke tukde" is a cut size → `unclear` |
| 23 | **23, 34, 45, 56, 67, 78, 89 without a unit** → `unclear`. Transcribe may have joined "teen chaar" |
| 24 | **In `en` videos** *do, char* and *bees* aren't numbers |

**Units** stay as said. *Chammach* is `spoon`, because its size isn't known; *bada chammach* is `spoon` with size `large`, not a tablespoon. Nothing is converted and nothing is added up.

**"Don't", "if" and "or" aren't the parser's job.** In "do chammach namak mat daalna" it reads 2 spoons, correctly. Check V6 then keeps the line out of the ingredient list. Rows S1–S3 test both together.

### 7.5 When it refuses

| `ambiguous` because | Example |
|---|---|
| `no_unit` | *sade teen*; "do" with something unlisted after it |
| `no_number` | *cup doodh* |
| `each` | *do-do chammach* |
| `limit` | *kam se kam do cup* |
| `option` | *ek ya do mirchi* |
| `correction` | *do cup nahi teen cup* |
| `two_amounts` | *ek cup 200 gram* |
| `misheard` | Word confidence under 0.6 |
| `unclear` | Everything else: *saath gram*, *a packet* |

| `not_stated` because | Example |
|---|---|
| `none` | No amount phrase was given |
| `verb`, `time`, `people`, `heat`, `other_use` | *daal do, do minute, chaar log, medium flame, ek baar* |

**Three limits the rules can't fix**
- A wrong word with high confidence. If Transcribe writes "do" for "dho", the parser sees 2.
- "12" may be *baarah* or "ek do". Rule 23 leaves it out, because 12 is a common real number.
- Which ingredient an amount belongs to. V8 covers part of that.

### 7.6 Review of the old table

All 64 old rows have a successor with the same ID, and every spoken form in them is still tested.

| Result | Rows | Reason |
|---|---|---|
| **Valid, same result** | 44 rows | The fraction values match a dictionary, a textbook page and NeMo's grammar (L1, L2, L6) |
| **Valid, with more spoken forms** | Q1, Q2, Q7, Q11–Q14, Q18, Q20–Q22 | Digits, glyphs, Devanagari, missing spellings |
| **Mathematically wrong** | **Q8** | "sade teen" gave 3.5 **cup**, though nobody said a cup. Now 3½ only with a unit (Q8); alone it's `ambiguous` (A8) |
| **Underspecified** | Q15, Q16, Q24, Q26, Q42 | One row held several different results, or no ingredient. Split |
| **Changed to `ambiguous`** | N4 (*pav bhaji*), N9 (*ek do teen*), N10 (*number one*) | The old row said "not an amount". The parser has no list of dishes, so it can't know. Still no number |
| **Removed** | None | |
| **New** | 54 rows | *paav* as a unit, *saadhe teen sau*, *sava sau*, *tihai*, *chauthai*; widening; limits, corrections, choices; *saath*; two ingredients in one sentence; a "don't" beside an amount |

Two rows look like mistakes but are right: **Q4** (*sava kilo* = 1¼, not ¼) and **Q34/Q35** (*ek-aadh, das-bees* mean "some").

**Names:** the old `exact` is `stated`; `approximate` and `range` are `approximate`; `none` is `not_stated`.

### 7.7 Where the data lives

| Option | Advantage | Problem | Verdict |
|---|---|---|---|
| The full table in the design | Easy to read | Nothing ties it to the test. **That's how today's dependency arose** | Reject |
| A separate Markdown file | Versioned | Someone has to retype it for the test | Reject |
| **One JSON file, read by the unit test** | What's reviewed is what's tested | Harder to read | **Choose** |

- **The file:** `backend/tests/fixtures/amounts.json`, with the two blocks of Appendix D. The parser reads its word list from a file of its own; the test reads only the cases.
- **The design** keeps the rules (§7.2–§7.5) and one sentence: "The expected results are in `amounts.json`." No rows.
- **The checklist** names the file and the number of rows.
- **Against silent changes,** the test also checks: 127 rows, 319 sentences, no ID twice, and only known statuses, reasons and units. Deleting a row makes the test fail.
- **Until you approve this, Appendix D of this document is the only valid copy.**

**Moving off `DESIGN(3.2.16).md`, after your approval**

| Step | File | Change |
|---|---|---|
| 1 | `amounts.json` (new) | Copy Appendix D. It's data, but it belongs to the build: after the go-ahead |
| 2 | `DESIGN_HACKATHON.md` §9.5 | Replace the sentence about Appendix A by the rules here |
| 3 | `DESIGN_HACKATHON.md` §12.2 | Add `value_max`, `size`, `reason` to the amount |
| 4 | Checklist, AI-02 | Replace the row list by "rows with `must: true` give the listed result; the others give it or `ambiguous`" |
| 5 | Changelog | One entry. Old entries stay |
| 6 | `DESIGN_HACKATHON.md` §9.7 | It also refers to Appendix **B** of 3.2.16, for O1 only. If O1 is dropped, this goes too |
| 7 | Check | Search for `3.2.16` in the design and checklist. Only mentions of its history may remain |

`DESIGN(3.2.16).md` itself stays unchanged, as history.

### 7.8 Tests

| ID | Test | Expected | Kind |
|---|---|---|---|
| **AM-01** | All 127 rows. The 74 rows with `must` first | `must`: exactly as listed. Others: as listed, or `ambiguous` **without a number**. Never another number | Unit |
| **AM-02** | The guards of §7.7 | They pass. Delete one row: they fail | Unit |
| **AM-03** | One synthetic recording with 20 spoken amounts: *teen chaar mirchi, dhai sau gram, dedh cup, do-do chammach, paune do cup* … Transcribe it with both language settings | Write down exactly how each one is written. Add real spellings to the word list; add a row for each | AWS account |
| **AM-04** | S1–S3 through the parser **and** V6 | The line is marked and isn't in the ingredient list | Unit |

**No parser exists and none of these rows has been run.** What was checked: the data is valid JSON, no ID occurs twice, every phrase occurs in its sentence, the arithmetic, and that no old row is missing.

---

## 8. Verification register

**Everything here is NOT RUN.** ● = blocks the MVP. Full steps are in the sections above.

### 8.1 Offline: unit tests and stubs

| Test ID | Issue | Test objective | Test type | Required setup | Expected result | Evidence to retain |
|---|---|---|---|---|---|---|
| ● AM-01 | 5 | Amounts are right, or refused | Unit | `amounts.json` | `must` rows exact; never a wrong number | Output with the row count |
| ● AM-04 | 5 | "Don't" beside an amount | Unit | Rows S1–S3 | Marked, not in the list | Output |
| ● MV-01 | 3 | Real MP4s are accepted | Unit | C1, one phone MP4 | Accepted | Output, main brands |
| ● MV-02 | 3 | Bad files are refused | Unit | Ten small files | Refused, no crash | Output |
| ● RC-01 | 4 | A late original run | Stub or real table | Controlled clock | Claim refused, no model request | Item before and after, log |
| ● RC-02 | 4 | A stale run can't save | Stub or real table | Two runs | All four writes refused | The same |
| ● RC-03 | 4 | A slow, healthy run isn't replaced | Stub | Controlled clock | `DONE` by run 1 | The same |
| ● RC-05 | 4 | The same event twice | Stub or real table | — | One claim | The same |
| ● RC-06 | 1, 4 | Two `start` requests | Stub or real table | — | One copy, one job | Calls made |
| ● RC-07 | 4 | Lost answers to W2 and W4 | Stub | Simulated errors | Own value found; goes on | Log |
| ● RC-08 | 4 | Both runs die | Stub | Controlled clock | `BUILD_FAILED` at 360 s | Item history |
| ● RC-09 | 4 | Claim after 76 s | Stub or real table | Controlled clock | Refused as too late | Item, log |
| ● VI-07 | 1 | Database fails after the copy | Stub | Simulated error | The job ends; no recipe | Item history |
| VI-04b | 1 | Swap between `HEAD` and copy | Stub | Pause in the test | Copy, check and job agree | Calls made |
| AM-02 | 5 | The data can't change silently | Unit | — | Guards work | Output |
| MV-02b | 3 | Known limit: 64-bit size | Unit | One small file | Refused | Output |

### 8.2 Browser

| Test ID | Issue | Test objective | Test type | Required setup | Expected result | Evidence to retain |
|---|---|---|---|---|---|---|
| MV-03 | 3 | A cut-off file | Browser, then AWS | Half of C1 | Page refuses; past it, `TRANSCRIBE_FAILED` | Screenshot, `FailureReason` |
| MV-04 | 3 | A file without a picture | Browser | Sound-only MP4 | Refused with a message | Screenshot |
| MV-05 | 3 | An unsupported picture codec | Browser, deployed app | One such clip | Recipe with a player message | Screenshot, browser version |
| MV-07b | 3 | Over 5 minutes | Browser | A long clip | The page refuses | Screenshot |

### 8.3 AWS account

| Test ID | Issue | Test objective | Test type | Required setup | Expected result | Evidence to retain |
|---|---|---|---|---|---|---|
| ● **AW-03** | 2 | **Transcribe works with the caller's rights** | Real Transcribe | `api` role, C1 | Transcript in our bucket | Job status, role policy, any error |
| ● PM-04 | 2 | Deploy, update, delete | Real deployment | Throwaway stack | All work | Stack events, policy additions |
| ● PM-02 | 2 | `andaaz-dev` can't touch IAM, foreign roles or secrets | Policy simulator | The policies | All denied | Screenshots |
| ● PM-03 | 2 | Runtime roles can't reach other prefixes | Policy simulator | The policies | All denied | Screenshots |
| ● VI-06 | 1 | The form can't reach `videos/` | Real S3 | A valid form | Refused twice | S3's answers |
| ● AM-03 | 5 | How Transcribe writes amounts | Real Transcribe | Synthetic recording | Written down for both settings | Both transcripts |
| VI-08 | 1 | A copy never overwrites | Real S3 | One object | `412` | S3's answer |
| PM-01 | 2 | Policies are well-formed | IAM editor | The policies | No errors | Screenshot |
| PM-05 | 2 | Rollback | Real deployment | A faulty template | Nothing is left | Stack events |
| PM-08 | 2 | Output only to `transcripts/` | Simulator or real call | `api` role | Refused | The error |
| MV-06 | 3 | No sound at all | Real Transcribe | An MP4 without a sound track | Failed or empty; write down which | `FailureReason` or transcript |
| MV-07a | 3 | Over 100 MB | Real S3 | A large file | S3 refuses | S3's answer |
| RC-04 | 4 | The 60-second age | Real Lambda | Throwaway function, quota over 100 | Discarded or late; write down which | Metrics, log times |

### 8.4 Deployed app

| Test ID | Issue | Test objective | Test type | Required setup | Expected result | Evidence to retain |
|---|---|---|---|---|---|---|
| ● VI-01 | 1 | One object for Transcribe and player | End to end | C1 | Same key | Job details, link without its signature |
| ● VI-02 | 1 | Swap during the job | End to end | C1, C3 | Still C1 | Screenshots, both ETags |
| ● VI-05 | 1 | Copy time | Measurement | 100 MB file, five runs | Each under 10 s | Five times |
| VI-03 | 1 | Swap after the job | End to end | The same form | Still C1 | Screenshot |
| VI-04a | 1 | Swap before `start` | End to end | C1, C3 | C3 everywhere | Screenshot |
| PM-07 | 2 | Transcribe without read rights | Real failure | One right removed | `TRANSCRIBE_FAILED` | Job reason. The right restored |
| PM-06 | 2 | Detaching the deploy policy | Real account | After the submission | Deploy refused, app works | The error, a finished job |
| RC-10 | 4 | Recovery from a lost run | Real Lambda | Concurrency 0, then removed | Run 2 finishes | Item, metrics, log |
| RC-11 | 4 | Late original by hand | Real Lambda | Run 1's event | Refused | Log, item |
| RC-12 | 4 | A duplicate by hand | Real Lambda | Two calls | One recipe | Log, item |

For the links and events, save **no signature, token or transcript text**.

---

## 9. What the design may claim

### 9.1 Safe to include

1. "The browser can write only to the upload key of its own job. The app uses a separate copy." (Once VI-06 has passed, also in public.)
2. "Check, transcription and playback use the same stored copy."
3. "A late run can't overwrite a newer one: every save checks the run number and the owner."
4. "Lambda may deliver an event more than once. The design allows for that."
5. "A run that claims more than 75 seconds after its dispatch is refused by our code."
6. "The upload check reads the file's signature and size. It doesn't inspect the whole video."
7. "Amounts are read by fixed rules from the cook's words. Anything unclear is shown as the cook said it, without a number."
8. "`andaaz-dev` can't create or change roles. It can pass exactly two roles, and only to Lambda."

### 9.2 Weaken

| Instead of | Write |
|---|---|
| "The player shows exactly the video that was transcribed" | "… the same stored copy that was given to Transcribe" |
| "Least privilege" | "Limited to what we derived from AWS's lists. It still has to be tested in the first deployment" |
| "Queued events expire after 60 seconds" | "We ask Lambda to keep events for at most 60 seconds. AWS gives no exact moment" |
| "180 seconds is safe" | "180 = 75 + 90 + 15, if the clocks agree within 15 seconds" |
| "Reads Hindi amounts" | "Reads the listed Hindi, Hinglish and English amounts" |
| "Maximum 5 minutes" | "The page refuses longer videos. The server limits the size" |

### 9.3 Remove

- "ETag" as a checksum, fingerprint or proof.
- "Exactly the bytes whose ETag was checked", from the first version of this document.
- `VIDEO_CHANGED`, once the copy comes first.
- 120 s and 165 s.
- "Needs a Transcribe role", as an open option. It's an emergency plan now.
- Any sentence that the event age was tested by setting the concurrency to 0.
- The references to Appendix A of `DESIGN(3.2.16).md`.
- "Validates the video", "tamper-proof", "secure video".

---

## 10. What research can't answer

| Question | Why not | Answered by |
|---|---|---|
| Does Transcribe need `s3:ListBucket` for a known key? | AWS doesn't say; every sample grants it | AW-03 |
| Is the deploy policy complete? | CloudFormation's lists are longer than what it calls | PM-04 |
| How long does copying 100 MB take? | AWS gives no number | VI-05 |
| How does Transcribe write *teen chaar* or *dhai sau*? | AWS says Hindi numbers are supported, with English examples only (L7) | AM-03 |
| What happens to a video without sound? | Not among the documented reasons | MV-06 |
| When exactly does Lambda discard an old event? | AWS names no exact moment | RC-04, if you want to know. The design doesn't need it |
| Does your demo clip play in the judges' browsers? | Depends on codec and browser | Use H.264 and AAC; try two browsers |

**Your decisions**
1. Do you approve the five solutions for the design?
2. Do you approve the three new amount fields (§7.2)?
3. Drop O1? I recommend it (§11).

---

## 11. Order and effort

Estimates for one developer, **on top of** the present plan.

| Order | Work | Extra | When | Then test |
|---|---|---|---|---|
| 1 | Names, two roles, the deploy policy from §4.3 | +10 min | D1.1 | PM-01 to PM-03 |
| 2 | First deployment | 0 | D1.4 | PM-04 |
| 3 | `start`: copy first, then check; key function | +25 min | D1.5 | MV-01, MV-02, RC-06, VI-07 |
| 4 | **Transcribe from the deployed function** | 0 | D1.6 | **AW-03**, VI-01, VI-05, VI-06 |
| 5 | Claim deadline, 180 s | +15 min | D2.1 | RC-01 to RC-09 |
| 6 | Amount parser: `must` rows first | +30 min | D2.3 | AM-01, AM-02, AM-04 |
| 7 | Record the 20 amounts together with the Hinglish clip | +15 min | D2.7 | AM-03 |
| 8 | The page opens the file first | +20 min | D3.1 | MV-04, MV-07b |
| 9 | Swap, recovery and the rest | +15 min | D3.8, D4.1 | VI-02, VI-03, RC-10 to RC-12 |
| | **Sum** | **+130 min** | | |

**The buffer falls from 4.4 to about 2.2 hours (6%). That's too little.** Dropping O1 brings it to about 3.2 hours, and also removes the reference to Appendix B. **So drop O1.**

**If time gets short,** leave out in this order: RC-04, PM-05, PM-08, MV-05, MV-02b, VI-08, then step 8. **Don't leave out** AW-03, VI-02, RC-01, RC-02 or the `must` rows.

Already settled here, so no design work is needed for it: the parser's test data.

---

## 12. Settled decisions

Settled as research. They take effect in the design only with your approval.

1. One protected copy per job. Check, Transcribe and player use only that copy.
2. No SHA-256, no versioning, no Object Lock.
3. An ETag is a change marker, not a proof.
4. Transcribe uses `api`'s rights. No data-access role.
5. Three identities, roles made by hand, `PassRole` for exactly two roles.
6. The deploy policy is detached after the submission.
7. A 32-byte check, the browser's check, then Transcribe. No FFprobe, no brand whitelist.
8. Fencing by `run` and `run_owner` stays. Claim within 75 s, replace after 180 s.
9. No SQS, no Step Functions, no heartbeat.
10. Amounts are read by fixed rules. The model only points at the phrase.
11. One JSON file holds the expected results.
12. Unclear means no number.

---

## Appendix A. Evidence

Read on 17 December 2026. AWS's web pages show no "last updated" date, so none is given. "Doesn't show" is as important as "shows".

### A1. AWS, S3 and IAM

| | Source (organization), section | Shows | Doesn't show |
|---|---|---|---|
| **E1** | [CopyObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CopyObject.html) (AWS), `x-amz-copy-source-if-match`, `If-None-Match` | Copies only if the ETag matches, otherwise `412`. Up to 5 GB in one step | That equal ETags mean equal bytes |
| **E2** | [Object](https://docs.aws.amazon.com/AmazonS3/latest/API/API_Object.html) (AWS), `ETag` | "May or may not be an MD5 digest", depending on encryption and upload kind. Never for multipart | Any security property |
| **E3** | [RFC 6151](https://www.rfc-editor.org/rfc/rfc6151.txt) (S. Turner, L. Chen, IETF, March 2011), section 2 | MD5 isn't acceptable where collision resistance is needed | Anything about S3 |
| **E4** | [What is Amazon S3?](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html) (AWS), data consistency model | Updates to one key are atomic; a read gives the old or the new data. No locking | How a copy behaves during an overwrite, in so many words. That's `[INFERRED]` |
| **E5** | [Media](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_Media.html) (AWS) | Input is given as a bucket and key address | What an added version would do |
| **E6** | [Checking object integrity](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html) (AWS) | Default CRC-64/NVME; which checksums work with multipart | Protection against intent |
| **E7** | [Conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) and [enforcing them](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html) (AWS) | `412`, `409` and when to retry. Copies fail in a bucket that enforces the header by policy | — |
| **E8** | [StartTranscriptionJob](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_StartTranscriptionJob.html), `JobExecutionSettings`, `OutputBucketName`; [Transcribe and IAM](https://docs.aws.amazon.com/transcribe/latest/dg/security_iam_service-with-iam.html), forward access sessions (AWS) | The role belongs to job queueing. Transcribe supports caller's rights | The exact S3 actions for our case |
| **E9** | [s3-to-lambda-patterns](https://github.com/aws-samples/s3-to-lambda-patterns), `transcription` (AWS samples, last commit October 2026) | Lambda starts a job with input and output in its own buckets, without a data-access role | That it ran in your account. SAM's `S3CrudPolicy` includes `ListBucket` |
| **E10** | [step-functions-workflows-collection](https://github.com/aws-samples/step-functions-workflows-collection), `script-generator` (AWS samples, August 2022) | The same, with `OutputKey` | As E9 |
| **E11** | [transcribe-comprehend-quicksight-demo](https://github.com/aws-samples/transcribe-comprehend-quicksight-demo) (AWS samples, September 2020) | The same, with the policy written out: trusts only Lambda; get, put and list | As E9; it's old |
| **E12** | [Policy examples](https://docs.aws.amazon.com/transcribe/latest/dg/security_iam_id-based-policy-examples.html) (AWS) | Example role: get and list for input, put for output. **Also the sentence that speaks against us** | Which case that sentence means |
| **E13** | [Data input and output](https://docs.aws.amazon.com/transcribe/latest/dg/how-input.html) (AWS) | The service's own output bucket: a 15-minute address, deleted after 90 days at most | — |
| **E14** | [Forward access sessions](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_forward_access_sessions.html) (AWS) | The service asks with the caller's identity; the caller needs both rights | Which Transcribe calls do it |
| **E15** | *CloudFormation User Guide* (AWS, supplied PDF), pp. 1302, 1321–1324 | Without a service role, the caller's rights count. The transform has its own ARN | A finished action list |
| **E16** | [Actions for Amazon Transcribe](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazontranscribe.html), and the [machine-readable lists](https://servicereference.us-east-1.amazonaws.com/) for each service (AWS); resource schemas, for example [AWS::Lambda::Function](https://schema.cloudformation.us-east-1.amazonaws.com/aws-lambda-function.json) | Every action in §4.3 exists; which ones support no resource; what CloudFormation's handlers may call | Which of them it really calls |
| **E18** | [S3 policy examples](https://docs.aws.amazon.com/AmazonS3/latest/userguide/amazon-s3-policy-keys.html) (AWS), `s3:x-amz-copy-source` | A write right can be limited to copies from a prefix | — |
| **E19** | [Parameter Store and KMS](https://docs.aws.amazon.com/kms/latest/developerguide/services-parameter-store.html) (AWS) | Reading a SecureString needs `kms:Decrypt` | — |
| **E20** | [AWS CLI, deployer.py](https://github.com/aws/aws-cli/blob/v2/awscli/customizations/cloudformation/deployer.py) (AWS, source code) | `deploy` uses change sets | — |

### A2. AWS, Lambda and DynamoDB

| | Source (organization), section | Shows | Doesn't show |
|---|---|---|---|
| **E17** | [Retaining records](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-retain-records.html) and [metrics](https://docs.aws.amazon.com/lambda/latest/dg/monitoring-metrics-types.html), `AsyncEventsDropped` (AWS) | With concurrency 0, new events go "without any retries" to the failure target. We have none, so they're gone | What happens to events that were already waiting |
| **E26** | [PutFunctionEventInvokeConfig](https://docs.aws.amazon.com/lambda/latest/api/API_PutFunctionEventInvokeConfig.html), `MaximumEventAgeInSeconds`; [an AWS support article](https://repost.aws/articles/ARuvuaND0aS_Wq2gvhFv3I0w/why-aren-t-my-failed-lambda-asynchronous-invocation-events-reaching-my-on-failure-destination-or-dead-letter-queue) (AWS re:Post, 2026) | A maximum, 60 to 21,600 s. The article says that Lambda may give up **before** the full age | An exact moment, or that no run ever starts after it |
| **E27** | [Runtime environment](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtime-environment.html) (AWS), init phase | 10 seconds for init | That every start stays within it |
| **E28** | [Async error handling](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html) (AWS) | Throttled events return to the queue for up to 6 h. Duplicates can occur even without an error | How often |
| **E29** | [Boto3 retries](https://docs.aws.amazon.com/boto3/latest/guide/retries.html) (AWS) | Standard mode: 3 attempts; DynamoDB: 4 | — |
| **E30** | [Conditional writes](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/WorkingWithItems.html), [read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html) (AWS) | Conditions are checked against the newest version. Normal reads can be old; consistent ones aren't | Whether an event is waiting in Lambda |
| **E31** | [Lambda metrics](https://docs.aws.amazon.com/lambda/latest/dg/monitoring-metrics-types.html) (AWS) | The names in §6.4 | — |
| — | [Quota of 10 and concurrency 0](https://repost.aws/questions/QUkMsf2yOGQiO7SRIJABSziw/can-aws-lambda-reserved-concurrency-be-set-to-zero-with-a-regional-quota-of-10) (a re:Post answer) | 0 is accepted, 1 is refused | It's not official documentation |

### A3. Media

| | Source (organization), section | Shows | Doesn't show |
|---|---|---|---|
| **E21** | ISO/IEC 14496-12:2026 (ISO/IEC, supplied PDF), 4.2.2, 5.2, 7.2.1, 8.2.1, Annex E | Box sizes, the layout of `ftyp`, one `moov`, brands as claims | What Transcribe or a browser can decode |
| **E22** | [Registered brands](https://mp4ra.org/registered-types/brands) (MP4 Registration Authority) | `qt` with two spaces is QuickTime. [Apple](https://developer.apple.com/documentation/quicktime-file-format/file_type_compatibility_atom) describes the same box | That a file says the truth |
| **E23** | [HTML Standard](https://html.spec.whatwg.org/multipage/media.html) (WHATWG, updated 16 December 2026), media elements | Unsupported media gives an error. Partly supported media is played as far as possible | What a given browser supports |
| **E24** | [TranscriptionJob](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_TranscriptionJob.html), `FailureReason` (AWS); [FAQ](https://aws.amazon.com/transcribe/faqs/) and [quotas](https://docs.aws.amazon.com/general/latest/gr/transcribe.html) | Five listed reasons; 2 GB; 8 hours | Anything about missing sound |
| **E25** | [audioTracks](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/audioTracks) (MDN, 27 May 2025) | Limited availability across browsers | — |

### A4. Hindi amounts

| | Source (organization), section | Shows | Doesn't show |
|---|---|---|---|
| **L1** | John T. Platts, *A Dictionary of Urdu, Classical Hindi, and English*, 1884 ([University of Chicago](https://dsal.uchicago.edu/dictionaries/platts/)), pp. 33, 114, 222, 281, 570, 690 | *Sava* +¼, *paune* −¼, *dhai* 2½; *sava sau* 125, *paune sau* 75; *sava ser* 1¼; *ek-aadh* "some few" | Today's kitchen use; Latin spellings |
| **L2** | [Fractional numerals](https://tplsites.s3.amazonaws.com/resources/HINin-ENGus/grammar/Fractional_Numerals.htm) (a Hindi course page, undated) | All seven fraction words | Who wrote it. Used only as a second opinion |
| **L3** | Phadnis, ["And-a-half" numeral constructions in Hindi](https://ojs.ub.uni-konstanz.de/jsal/index.php/fasal/article/view/293) (FASAL 12, 2023), pp. 183–192 | *Saadhe* can't stand alone; *saadhe teen hazaar* is 3,500 and takes no more digits | Cooking speech |
| **L4** | Chaturvedi, [Sub-type readings in Hindi numerical reduplication](https://glowlinguistics.org/47/wp-content/uploads/sites/11/2025/02/Chaturvedi.pdf) (GLOW 47) | *Do-do* means "two each" or "in twos" | What a cook's total is. That's the point |
| **L5** | Roark et al., [Dakshina dataset](https://arxiv.org/abs/2007.01176) (LREC 2020), pp. 2413–2414 | No standard Latin spelling; several per word | How often each one occurs in recipes |
| **L6** | [NeMo text processing](https://github.com/NVIDIA/NeMo-text-processing) (NVIDIA), Hindi grammar and tests; [CLDR number words](https://github.com/unicode-org/cldr/blob/main/common/rbnf/hi.xml) (Unicode) | Values of the fraction words; spellings of 0–99. **Both lists agree for 10–99** (compared here) | It reads a bare *sava* as ¼ and a bare *saadhe* as ½. Against L1 and L3, so not followed |
| **L7** | [Numbers](https://docs.aws.amazon.com/transcribe/latest/dg/how-numbers.html), [languages](https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html) (AWS) | `hi-IN` and `en-IN` support numbers, so digits **and** words can occur | Any Hindi example |
| **L8** | Goel et al., [Named entity recognition models for recipes](https://arxiv.org/abs/2402.17447) (2024) | Few-shot LLMs were clearly worse than trained models at labeling recipe phrases | Newer models, Hindi, Gemini |
| **L9** | [Unicode Annex 15](https://www.unicode.org/reports/tr15/) (Unicode Consortium) | NFC and NFKC. The two examples in §7.3 were run on this PC | — |
| **L10** | Diwan et al., *MUCS 2021*, and Wiesner et al., *Training hybrid models on noisy transliterated transcripts* (both Interspeech 2021) | Hindi-English transcripts mix both scripts | How Transcribe writes them |

**Not found, so not cited:** a study of spoken *kitchen* amounts in Hindi or Hinglish.

---

## Appendix B. The 18 supplied files

The 18 files hold **14 different works**: four are the same IAM guide, two the same Lambda guide.

| Work | Used for | Support |
|---|---|---|
| *ISO/IEC 14496-12:2026* (`ISO_IEC_14496-12_2026(en)`) | Issue 3, byte rules | **Decisive** |
| AWS, *IAM User Guide* (`paper 5`, `8`, `9`, `10`), pp. 506–507 | Issue 2, `PassRole` | **Decisive** |
| AWS, *CloudFormation User Guide* (`paper 7`) | Issue 2, deployment | **Decisive** |
| AWS, *Lambda Developer Guide* (`paper 6`, `16`) | Issue 4, the queue | **Decisive** |
| Guttman et al., *Digital Evidence Preservation*, NIST IR 8387, 2022 (`Paper 3`) | Issue 1: work from a controlled copy; a hash detects, it doesn't prevent | Strong |
| Gloe et al., *Forensic analysis of video file formats*, 2014 (`paper 11`), Table 2 | Issue 3: no brand whitelist | Strong |
| Gray, Cheriton, *Leases*, 1989 (`paper 18`), §3.1, §5 | Issue 4: a time limit must cover delay, work and clock error. **No fencing tokens in it** | Strong, as a principle |
| Brooker, *Timeouts, retries, and backoff with jitter*, 2019 (`paper 14`) | Issue 4: timeouts that leave out setup time | Strong, as a principle |
| Herlihy, Wing, *Linearizability*, 1990 (`paper 17`) | Issue 4: why all build state is in one item. **Nothing about DynamoDB** | Background |
| SWGDE, *Digital Video Authentication*, 2024, a draft (`paper 12`) | Issues 1, 3: what not to claim | Moderate |
| *Powertools for AWS Lambda: Idempotency* (`paper 15`) | Issue 4: a package we don't need | Comparison |
| Ahmed-Rengers, *FrameProv*, 2019 (`paper 1`) | Issue 1: proof of origin is a different problem | Not usable |
| Milani et al., *An overview on video forensics*, 2012 | Issues 1, 3: stay out of forensics | Not usable |
| Chandramouli, *NIST SP 800-204*, 2019 (`paper 4`) | Issue 2 | Weak |

---

## Appendix C. Options compared

| Issue | Option | Verdict |
|---|---|---|
| 1 | SHA-256 only | Detects, doesn't prevent |
| | S3 Versioning | Works, if every reader uses the version. Transcribe has no documented way. Second choice |
| | **A copy at `start`, then the check** | **Chosen** |
| | Create-only upload | Not documented for upload forms |
| | Compare again before signing the link | The file can change after that |
| | Object Lock | Blocks our own cleanup |
| 2 | `PowerUserAccess` | Far too broad |
| | Start empty, add each error | Slow, and nobody asks why. Only as a last resort, with the rule in §4.4 |
| | **A policy derived from AWS's lists** | **Chosen** |
| | CloudFormation service role | Whoever runs the stack can use it, even without `PassRole` (E15) |
| | Separate pipeline | Wrong size |
| 3 | **Signature + browser + Transcribe** | **Chosen** |
| | Walk through the boxes | 60–90 minutes for failures that Transcribe reports anyway |
| | FFprobe in Lambda | A large binary and a parser for untrusted files |
| 4 | 120 s or 165 s from dispatch | Too short: §6.1 |
| | **180 s with a claim deadline** | **Chosen** |
| | Count from the claim | Sound, but needs a new field and more branches. Not needed now |
| | Heartbeat, SQS, Step Functions, Powertools | More parts, no guarantee we need |
| 5 | See §7.1 and §7.7 | |

---

## Appendix D. Amount data

**The only valid copy until it moves to `amounts.json`.** It's test data, not a parser.

### D1. Word list

- `numbers` holds Latin and common Devanagari spellings. Devanagari 1–99 is in full in `devanagari_1_to_99`, in order.
- `plus_number` applies before a number, `before_unit_only` before a unit.
- `limit`, `vague` and other phrases are compared longest first.
- The Latin spellings are a **first selection**. They're not from a study. AM-03 will add real ones.

```json
{
"numbers":{"1":"ek one एक","2":"do two दो","3":"teen three तीन","4":"chaar char four चार","5":"paanch panch paach five पांच","6":"chhe chhah chah cheh six छह छः छे","7":"saat sat seven सात","8":"aath ath eight आठ","9":"nau nine नौ","10":"das ten दस","11":"gyarah gyaarah eleven","12":"barah baarah twelve","13":"terah","14":"chaudah","15":"pandrah pandra fifteen पंद्रह","16":"solah","17":"satrah","18":"atharah","19":"unnis","20":"bees twenty","25":"pachees pachis","30":"tees thirty","40":"chaalis chalis forty","50":"pachaas pachas fifty","60":"sixty","70":"sattar","75":"pachhattar","80":"assi","90":"nabbe"},
"hundred":"sau hundred सौ",
"whole_fraction":{"1/2":"aadha adha aadhaa aadhi aadhe half आधा आधी आधे","3/2":"dedh derh deedh डेढ़","5/2":"dhai dhaai adhai ढाई अढ़ाई"},
"part":{"1/3":"tihai third तिहाई","1/4":"chauthai quarter चौथाई"},
"part_plural":{"1/3":"thirds","1/4":"quarters"},
"before_unit_only":{"5/4":"sava sawa savaa सवा","3/4":"paune pauna pauni pone paun पौने पौना पौनी पौन"},
"plus_number":{"+1/4":"sava sawa savaa सवा","-1/4":"paune pone पौने","+1/2":"saadhe sadhe sade saade sarhe साढ़े"},
"paav":"paav pav pao पाव",
"article":"a an",
"add_after":{"1/2":["and a half"],"1/4":["and a quarter"],"3/4":["and three quarters"]},
"hedge":["lagbhag","kareeb","kareeb-kareeb","takreeban","about","around","approximately","roughly","nearly","almost","लगभग","करीब","तकरीबन"],
"hedge_after":["ke kareeb","ke aaspaas","or so","के करीब","के आसपास"],
"estimate":["andaaz se","andaze se","andaaze se","अंदाज से","अंदाजे से"],
"range_word":["se","to","से"],
"or_word":["ya","or","या"],
"limit":["se zyada","se kam","se thoda kam","se thoda zyada","kam se kam","zyada se zyada","tak","at least","at most","up to","more than","less than","से ज्यादा","से कम","से थोड़ा कम","कम से कम","तक"],
"correction":["nahi","nahin","sorry","matlab","balki","oops","no","wait","i mean","नहीं","सॉरी","मतलब","बल्कि"],
"vague":["thoda","thodi","thode","thoda sa","thodi si","thode se","thoda aur","aur thoda","zara sa","zara si","bahut saara","bahut sara","zyada","kaafi","kam","swaad anusaar","swad anusar","taste ke hisaab se","jitna chahiye","zarurat ke hisaab se","ek aadh","do chaar","das bees","some","a little","a little bit","little bit","a bit","a few","few","a lot","a lot of","lots of","plenty of","to taste","as per taste","as needed","as required","थोड़ा","थोड़ी","थोड़े","थोड़ा सा","थोड़ी सी","थोड़ा और","जरा सा","बहुत सारा","ज्यादा","काफी","स्वादानुसार","स्वाद अनुसार","जरूरत के हिसाब से","एक आध","दो चार","दस बीस"],
"units":{"g":["g","gm","gms","gram","grams","ग्राम"],"kg":["kg","kilo","kilogram","किलो","किलोग्राम"],"ml":["ml","एमएल","मिलीलीटर"],"l":["l","litre","liter","litres","लीटर"],"cup":["cup","cups","kap","कप"],"tsp":["tsp","teaspoon","teaspoons","tea spoon","टीस्पून","टी स्पून"],"tbsp":["tbsp","tablespoon","tablespoons","table spoon","टेबलस्पून","टेबल स्पून"],"spoon":["chammach","chamach","chamche","spoon","spoons","चम्मच"],"katori":["katori","कटोरी"],"glass":["glass","gilaas","गिलास"],"handful":["mutthi","muthi","handful","मुट्ठी"],"pinch":["chutki","pinch","pinches","चुटकी"],"paav":["paav","pav","pao","पाव"],"inch":["inch","inches","इंच"],"clove":["clove","cloves","kaliyan","kaliyaan","कली","कलियां"],"dozen":["dozen","darjan","दर्जन"]},
"vague_unless_counted":["chutki bhar","mutthi bhar","a handful","a handful of","handful","handful of","चुटकी भर","मुट्ठी भर"],
"size":{"small":["chhota","chhote","chhoti","small","छोटा","छोटे","छोटी"],"medium":["medium","medium size","medium sized","मीडियम","मध्यम"],"large":["bada","bade","badi","large","big","बड़ा","बड़े","बड़ी"]},
"describing":["hari","hare","hara","laal","taaza","taaze","fresh","red","green","हरी","हरे","लाल","ताजा"],
"verb_stem":["daal","dal","kar","rakh","mila","chala","nikaal","nikal","de","chhod","laga","hata","bana","डाल","कर","रख","मिला","चला","निकाल","दे","छोड़","लगा","हटा","बना"],
"time":["second","seconds","sec","minute","minutes","min","ghanta","ghante","hour","hours","din","day","days","der","time","while","seeti","seetiyan","whistle","whistles","सेकंड","मिनट","घंटा","घंटे","दिन","देर","सीटी","सीटियां"],
"people":["log","logon","people","persons","servings","लोग","लोगों"],
"heat":["aanch","flame","heat","gas","आंच","गैस"],
"heat_level":["tez","dheemi","halki","high","low","medium","तेज","धीमी","हल्की","मध्यम","मीडियम"],
"other_use_after_ek":["baar","taraf","dum","saath","jaisa","बार","तरफ","दम","साथ","जैसा"],
"other_use":["saath","sath","साथ","ek ek karke","ek ek kar ke","one by one","एक एक करके"],
"not_a_number_in_en":["do","char","bees"],
"cooked_state":["pak","paka","pakne","boil","boiled","cooked","kachcha","पक","पका"],
"cut":["ka","ke","ki","pieces","cubes","long","thick","का","के","की"],
"devanagari_1_to_99":["एक","दो","तीन","चार","पाँच","छह","सात","आठ","नौ","दस","ग्यारह","बारह","तेरह","चौदह","पन्द्रह","सोलह","सत्रह","अठारह","उन्नीस","बीस","इक्कीस","बाईस","तेईस","चौबीस","पच्चीस","छब्बीस","सत्ताईस","अट्ठाईस","उनतीस","तीस","इकतीस","बत्तीस","तैंतीस","चौंतीस","पैंतीस","छत्तीस","सैंतीस","अड़तीस","उनतालीस","चालीस","इकतालीस","बयालीस","तैंतालीस","चौवालीस","पैंतालीस","छियालीस","सैंतालीस","अड़तालीस","उनचास","पचास","इक्यावन","बावन","तिरेपन","चौवन","पचपन","छप्पन","सत्तावन","अट्ठावन","उनसठ","साठ","इकसठ","बासठ","तिरेसठ","चौंसठ","पैंसठ","छियासठ","सड़सठ","अड़सठ","उनहत्तर","सत्तर","इकहत्तर","बहत्तर","तिहत्तर","चौहत्तर","पचहत्तर","छिहत्तर","सतहत्तर","अठहत्तर","उनासी","अस्सी","इक्यासी","बयासी","तिरासी","चौरासी","पचासी","छियासी","सत्तासी","अट्ठासी","नवासी","नब्बे","इक्यानबे","बानबे","तिरानबे","चौरानबे","पंचानबे","छियानबे","सत्तानबे","अट्ठानबे","निन्यानबे"]
}
```

### D2. Test cases: 127 rows, 319 sentences, 74 rows required

How to read a row:
- `say`: a list of `[sentence, phrase from the model, ingredient]`. A fourth entry is the widened phrase expected in `heard`; without it, `heard` is the phrase itself.
- `must`: `true` means that exactly this result is required. `false` means this result, or `ambiguous` without a number.
- `want`: the expected fields. Fields not listed are null.
- `low_confidence`: one word is under 0.6. `language`: `en`; otherwise `hi_mixed`. `v6`: what check V6 must find in the sentence.

| Group | Rows |
|---|---|
| `stated` | 54 |
| `approximate` | 11 |
| `vague` | 17 |
| `not_stated` | 15 |
| `ambiguous` | 30 |

```json
[
{"id":"Q1","must":true,"say":[["aadha cup doodh daalo","aadha cup","doodh"],["adha cup doodh","adha cup","doodh"],["aadhaa cup doodh","aadhaa cup","doodh"],["aadhe cup doodh mein","aadhe cup","doodh"],["आधा कप दूध","आधा कप","दूध"],["half cup milk","half cup","milk"],["½ cup milk","½ cup","milk"],["1/2 cup milk","1/2 cup","milk"]],"want":{"status":"stated","value":"1/2","unit":"cup"}},
{"id":"Q2","must":true,"say":[["dedh cup paani","dedh cup","paani"],["derh cup paani","derh cup","paani"],["dedh kap paani","dedh kap","paani"],["डेढ़ कप पानी","डेढ़ कप","पानी"],["डेढ़ कप पानी","डेढ़ कप","पानी"],["डेढ कप पानी","डेढ कप","पानी"],["1.5 cup paani","1.5 cup","paani"]],"want":{"status":"stated","value":"3/2","unit":"cup"}},
{"id":"Q3","must":true,"say":[["dhai chammach cheeni","dhai chammach","cheeni"],["dhaai chammach cheeni","dhaai chammach","cheeni"],["adhai chammach cheeni","adhai chammach","cheeni"],["ढाई चम्मच चीनी","ढाई चम्मच","चीनी"]],"want":{"status":"stated","value":"5/2","unit":"spoon"}},
{"id":"Q4","must":true,"say":[["sava kilo aata","sava kilo","aata"],["sawa kilo aata","sawa kilo","aata"],["savaa kilo aata","savaa kilo","aata"],["सवा किलो आटा","सवा किलो","आटा"]],"want":{"status":"stated","value":"5/4","unit":"kg"}},
{"id":"Q5","must":true,"say":[["sava do cup paani","sava do cup","paani"],["सवा दो कप पानी","सवा दो कप","पानी"]],"want":{"status":"stated","value":"9/4","unit":"cup"}},
{"id":"Q6","must":true,"say":[["paune do cup paani","paune do cup","paani"],["pone do cup paani","pone do cup","paani"],["पौने दो कप पानी","पौने दो कप","पानी"]],"want":{"status":"stated","value":"7/4","unit":"cup"}},
{"id":"Q7","must":true,"say":[["paune kilo aloo","paune kilo","aloo"],["paun kilo aloo","paun kilo","aloo"],["पौने किलो आलू","पौने किलो","आलू"],["पौन किलो आलू","पौन किलो","आलू"]],"want":{"status":"stated","value":"3/4","unit":"kg"}},
{"id":"Q8","must":true,"say":[["saadhe teen cup paani","saadhe teen cup","paani"],["sadhe teen cup paani","sadhe teen cup","paani"],["sade teen cup paani","sade teen cup","paani"],["साढ़े तीन कप पानी","साढ़े तीन कप","पानी"]],"want":{"status":"stated","value":"7/2","unit":"cup"}},
{"id":"Q9","must":true,"say":[["paav kilo paneer","paav kilo","paneer"],["pav kilo paneer","pav kilo","paneer"],["पाव किलो पनीर","पाव किलो","पनीर"]],"want":{"status":"stated","value":"1/4","unit":"kg"}},
{"id":"Q10","must":true,"say":[["dhai sau gram maida","dhai sau gram","maida"],["ढाई सौ ग्राम मैदा","ढाई सौ ग्राम","मैदा"],["250 gram maida","250 gram","maida"],["250 gm maida","250 gm","maida"],["250g maida","250g","maida"]],"want":{"status":"stated","value":"250","unit":"g"}},
{"id":"Q11","must":true,"say":[["dedh sau ml doodh","dedh sau ml","doodh"],["डेढ़ सौ एमएल दूध","डेढ़ सौ एमएल","दूध"],["150 ml doodh","150 ml","doodh"]],"want":{"status":"stated","value":"150","unit":"ml"}},
{"id":"Q44","must":true,"say":[["aadhi katori dahi","aadhi katori","dahi"],["आधी कटोरी दही","आधी कटोरी","दही"]],"want":{"status":"stated","value":"1/2","unit":"katori"}},
{"id":"Q45","must":true,"say":[["paune teen cup paani","paune teen cup","paani"],["पौने तीन कप पानी","पौने तीन कप","पानी"]],"want":{"status":"stated","value":"11/4","unit":"cup"}},
{"id":"Q46","must":true,"say":[["saadhe teen sau gram aata","saadhe teen sau gram","aata"],["साढ़े तीन सौ ग्राम आटा","साढ़े तीन सौ ग्राम","आटा"]],"want":{"status":"stated","value":"350","unit":"g"}},
{"id":"Q47","must":false,"say":[["sava do sau gram aata","sava do sau gram","aata"],["सवा दो सौ ग्राम आटा","सवा दो सौ ग्राम","आटा"]],"want":{"status":"stated","value":"225","unit":"g"}},
{"id":"Q48","must":false,"say":[["paune do sau gram aata","paune do sau gram","aata"],["पौने दो सौ ग्राम आटा","पौने दो सौ ग्राम","आटा"]],"want":{"status":"stated","value":"175","unit":"g"}},
{"id":"Q49","must":false,"say":[["sava sau gram aata","sava sau gram","aata"],["सवा सौ ग्राम आटा","सवा सौ ग्राम","आटा"]],"want":{"status":"stated","value":"125","unit":"g"}},
{"id":"Q50","must":false,"say":[["paune sau gram aata","paune sau gram","aata"],["पौने सौ ग्राम आटा","पौने सौ ग्राम","आटा"]],"want":{"status":"stated","value":"75","unit":"g"}},
{"id":"Q51","must":true,"say":[["ek paav paneer","ek paav","paneer"],["एक पाव पनीर","एक पाव","पनीर"]],"want":{"status":"stated","value":"1","unit":"paav"}},
{"id":"Q52","must":false,"say":[["aadha paav paneer","aadha paav","paneer"],["आधा पाव पनीर","आधा पाव","पनीर"]],"want":{"status":"stated","value":"1/2","unit":"paav"}},
{"id":"Q53","must":true,"say":[["one and a half cups milk","one and a half cups","milk"],["1½ cups milk","1½ cups","milk"],["1 1/2 cups milk","1 1/2 cups","milk"]],"want":{"status":"stated","value":"3/2","unit":"cup"}},
{"id":"Q54","must":false,"say":[["a cup and a half of milk","a cup and a half","milk"]],"want":{"status":"stated","value":"3/2","unit":"cup"}},
{"id":"Q55","must":false,"say":[["teen chauthai cup doodh","teen chauthai cup","doodh"],["तीन चौथाई कप दूध","तीन चौथाई कप","दूध"],["three quarter cup milk","three quarter cup","milk"],["¾ cup milk","¾ cup","milk"]],"want":{"status":"stated","value":"3/4","unit":"cup"}},
{"id":"Q56","must":false,"say":[["ek tihai cup doodh","ek tihai cup","doodh"],["एक तिहाई कप दूध","एक तिहाई कप","दूध"],["one third cup milk","one third cup","milk"],["⅓ cup milk","⅓ cup","milk"]],"want":{"status":"stated","value":"1/3","unit":"cup"}},
{"id":"Q12","must":true,"say":[["do cup doodh","do cup","doodh"],["2 cup milk","2 cup","milk"],["two cups milk","two cups","milk"],["दो कप दूध","दो कप","दूध"],["२ कप दूध","२ कप","दूध"]],"want":{"status":"stated","value":"2","unit":"cup"}},
{"id":"Q13","must":true,"say":[["ek chammach haldi","ek chammach","haldi"],["ek chamach haldi","ek chamach","haldi"],["haldi ek chammach","ek chammach","haldi"],["1 spoon haldi","1 spoon","haldi"],["एक चम्मच हल्दी","एक चम्मच","हल्दी"]],"want":{"status":"stated","value":"1","unit":"spoon"}},
{"id":"Q14","must":true,"say":[["half teaspoon jeera","half teaspoon","jeera"],["aadha teaspoon jeera","aadha teaspoon","jeera"],["1/2 tsp jeera","1/2 tsp","jeera"],["आधा टी-स्पून जीरा","आधा टी-स्पून","जीरा"]],"want":{"status":"stated","value":"1/2","unit":"tsp"}},
{"id":"Q15","must":true,"say":[["ek chutki hing","ek chutki","hing"],["एक चुटकी हींग","एक चुटकी","हींग"]],"want":{"status":"stated","value":"1","unit":"pinch"}},
{"id":"Q15b","must":true,"say":[["do pinch hing","do pinch","hing"],["do chutki hing","do chutki","hing"]],"want":{"status":"stated","value":"2","unit":"pinch"}},
{"id":"Q16","must":true,"say":[["do pyaaz daal do","do","pyaaz"],["दो प्याज़ डाल दो","दो","प्याज़"],["two onions","two","onions"],["do hari mirch","do","mirch"]],"want":{"status":"stated","value":"2","unit":null}},
{"id":"Q16b","must":true,"say":[["teen tamatar","teen","tamatar"],["3 tamatar","3","tamatar"],["three tomatoes","three","tomatoes"]],"want":{"status":"stated","value":"3","unit":null}},
{"id":"Q16c","must":true,"say":[["ek nimbu","ek","nimbu"],["one lemon","one","lemon"]],"want":{"status":"stated","value":"1","unit":null}},
{"id":"Q17","must":false,"say":[["ek medium size pyaaz","ek medium size","pyaaz"],["ek medium pyaaz","ek medium","pyaaz"],["एक मीडियम प्याज़","एक मीडियम","प्याज़"]],"want":{"status":"stated","value":"1","unit":null,"size":"medium"}},
{"id":"Q18","must":false,"say":[["ek inch adrak","ek inch","adrak"],["एक इंच अदरक","एक इंच","अदरक"],["one inch ginger","one inch","ginger"]],"want":{"status":"stated","value":"1","unit":"inch"}},
{"id":"Q19","must":true,"say":[["ek katori dahi","ek katori","dahi"],["एक कटोरी दही","एक कटोरी","दही"]],"want":{"status":"stated","value":"1","unit":"katori"}},
{"id":"Q57","must":false,"say":[["do chhote tamatar","do chhote","tamatar"],["two small tomatoes","two small","tomatoes"]],"want":{"status":"stated","value":"2","unit":null,"size":"small"}},
{"id":"Q58","must":true,"say":[["ek bada chammach ghee","ek bada chammach","ghee"],["एक बड़ा चम्मच घी","एक बड़ा चम्मच","घी"]],"want":{"status":"stated","value":"1","unit":"spoon","size":"large"}},
{"id":"Q59","must":false,"say":[["ek mutthi dhania","ek mutthi","dhania"],["ek mutthi bhar dhania","ek mutthi bhar","dhania"],["एक मुट्ठी धनिया","एक मुट्ठी","धनिया"]],"want":{"status":"stated","value":"1","unit":"handful"}},
{"id":"Q60","must":false,"say":[["chaar kaliyan lehsun","chaar kaliyan","lehsun"],["चार कलियां लहसुन","चार कलियां","लहसुन"],["4 cloves garlic","4 cloves","garlic"]],"want":{"status":"stated","value":"4","unit":"clove"}},
{"id":"Q61","must":false,"say":[["ek dozen ande","ek dozen","ande"],["a dozen eggs","a dozen","eggs"]],"want":{"status":"stated","value":"1","unit":"dozen"}},
{"id":"Q62","must":true,"say":[["do sau pachaas gram maida","do sau pachaas gram","maida"],["दो सौ पचास ग्राम मैदा","दो सौ पचास ग्राम","मैदा"]],"want":{"status":"stated","value":"250","unit":"g"}},
{"id":"Q63","must":false,"say":[["पचपन ग्राम घी","पचपन ग्राम","घी"]],"want":{"status":"stated","value":"55","unit":"g"}},
{"id":"Q64","must":true,"say":[["dhai sau gram maida daalo","sau gram","maida","dhai sau gram"],["ढाई सौ ग्राम मैदा डालो","सौ ग्राम","मैदा","ढाई सौ ग्राम"]],"want":{"status":"stated","value":"250","unit":"g"}},
{"id":"Q65","must":true,"say":[["do chammach haldi","do","haldi","do chammach"],["do chammach haldi","chammach","haldi","do chammach"]],"want":{"status":"stated","value":"2","unit":"spoon"}},
{"id":"Q41","must":true,"say":[["a pinch of hing","a pinch","hing"]],"want":{"status":"stated","value":"1","unit":"pinch"}},
{"id":"Q42","must":true,"say":[["a cup of milk","a cup","milk"],["one cup milk","one cup","milk"]],"want":{"status":"stated","value":"1","unit":"cup"}},
{"id":"Q42b","must":true,"say":[["a teaspoon of salt","a teaspoon","salt"]],"want":{"status":"stated","value":"1","unit":"tsp"}},
{"id":"Q42c","must":true,"say":[["add an onion","an","onion"],["a tomato","a","tomato"]],"want":{"status":"stated","value":"1","unit":null}},
{"id":"Q42d","must":false,"say":[["a medium onion","a medium","onion"]],"want":{"status":"stated","value":"1","unit":null,"size":"medium"}},
{"id":"Q70","must":true,"say":[["do pyaaz aur teen tamatar","teen","tamatar"],["do pyaaz teen tamatar","teen","tamatar"]],"want":{"status":"stated","value":"3","unit":null}},
{"id":"Q71","must":true,"say":[["do cup doodh ek chammach cheeni","ek chammach","cheeni"]],"want":{"status":"stated","value":"1","unit":"spoon"}},
{"id":"Q72","must":true,"say":[["chauthai cup doodh","chauthai cup","doodh"],["ek chauthai cup doodh","ek chauthai cup","doodh"],["एक चौथाई कप दूध","एक चौथाई कप","दूध"],["quarter cup milk","quarter cup","milk"],["a quarter cup milk","a quarter cup","milk"],["¼ cup milk","¼ cup","milk"]],"want":{"status":"stated","value":"1/4","unit":"cup"}},
{"id":"Q20","must":true,"say":[["lagbhag do cup paani","lagbhag do cup","paani"],["about 2 cup paani","about 2 cup","paani"],["about 2 cups water","about 2 cups","water"],["करीब दो कप पानी","करीब दो कप","पानी"],["lagbhag do cup paani","do cup","paani","lagbhag do cup"]],"want":{"status":"approximate","value":"2","unit":"cup"}},
{"id":"Q66","must":false,"say":[["do cup ke kareeb paani","do cup ke kareeb","paani"],["andaaz se do cup paani","andaaz se do cup","paani"],["अंदाज़ से दो कप पानी","अंदाज़ से दो कप","पानी"]],"want":{"status":"approximate","value":"2","unit":"cup"}},
{"id":"Q21","must":true,"say":[["teen-chaar mirchi","teen-chaar","mirchi"],["teen chaar mirchi","teen chaar","mirchi"],["3-4 mirchi","3-4","mirchi"],["3 4 mirchi","3 4","mirchi"],["तीन-चार मिर्च","तीन-चार","मिर्च"]],"want":{"status":"approximate","value":"3","unit":null,"value_max":"4"}},
{"id":"Q22","must":true,"say":[["do-teen chammach cheeni","do-teen chammach","cheeni"],["2-3 spoon cheeni","2-3 spoon","cheeni"],["2–3 chammach cheeni","2–3 chammach","cheeni"]],"want":{"status":"approximate","value":"2","unit":"spoon","value_max":"3"}},
{"id":"Q23","must":false,"say":[["ek-do tamatar","ek-do","tamatar"],["ek do tamatar","ek do","tamatar"],["ek do lehsun","ek do","lehsun"]],"want":{"status":"approximate","value":"1","unit":null,"value_max":"2"}},
{"id":"Q24","must":true,"say":[["1 se 2 cup paani","1 se 2 cup","paani"],["ek se do cup paani","ek se do cup","paani"],["एक से दो कप पानी","एक से दो कप","पानी"],["1 to 2 cups water","1 to 2 cups","water"]],"want":{"status":"approximate","value":"1","unit":"cup","value_max":"2"}},
{"id":"Q24b","must":true,"say":[["do se teen cup paani","do se teen cup","paani"],["2–3 cups water","2–3 cups","water"]],"want":{"status":"approximate","value":"2","unit":"cup","value_max":"3"}},
{"id":"Q25","must":false,"say":[["dedh-do cup paani","dedh-do cup","paani"],["डेढ़-दो कप पानी","डेढ़-दो कप","पानी"]],"want":{"status":"approximate","value":"3/2","unit":"cup","value_max":"2"}},
{"id":"Q26","must":false,"say":[["chaar-paanch badaam","chaar-paanch","badaam"]],"want":{"status":"approximate","value":"4","unit":null,"value_max":"5"}},
{"id":"Q26b","must":false,"say":[["paanch-chhe badaam","paanch-chhe","badaam"]],"want":{"status":"approximate","value":"5","unit":null,"value_max":"6"}},
{"id":"Q67","must":false,"say":[["10-15 kaju","10-15","kaju"],["10 se 15 kaju","10 se 15","kaju"]],"want":{"status":"approximate","value":"10","unit":null,"value_max":"15"}},
{"id":"Q27","must":true,"say":[["thoda sa namak","thoda sa","namak"],["thoda namak","thoda","namak"],["thodi si haldi","thodi si","haldi"],["thoda-sa namak","thoda-sa","namak"],["थोड़ा सा नमक","थोड़ा सा","नमक"],["थोड़ी सी हल्दी","थोड़ी सी","हल्दी"]],"want":{"status":"vague"}},
{"id":"Q28","must":true,"say":[["thoda aur paani","thoda aur","paani"],["aur thoda paani","aur thoda","paani"],["थोड़ा और पानी","थोड़ा और","पानी"]],"want":{"status":"vague"}},
{"id":"Q29","must":true,"say":[["namak swaad anusaar","swaad anusaar","namak"],["swad anusar namak","swad anusar","namak"],["namak taste ke hisaab se","taste ke hisaab se","namak"],["स्वादानुसार नमक","स्वादानुसार","नमक"],["salt as per taste","as per taste","salt"]],"want":{"status":"vague"}},
{"id":"Q30","must":true,"say":[["andaaz se namak","andaaz se","namak"],["andaze se namak","andaze se","namak"],["अंदाज़ से नमक","अंदाज़ से","नमक"]],"want":{"status":"vague"}},
{"id":"Q31","must":false,"say":[["jitna chahiye paani","jitna chahiye","paani"],["zarurat ke hisaab se paani","zarurat ke hisaab se","paani"]],"want":{"status":"vague"}},
{"id":"Q32","must":false,"say":[["bahut saara dhania","bahut saara","dhania"],["zyada ghee","zyada","ghee"],["kaafi ghee","kaafi","ghee"],["बहुत सारा धनिया","बहुत सारा","धनिया"]],"want":{"status":"vague"}},
{"id":"Q33","must":true,"say":[["chutki bhar hing","chutki bhar","hing"],["mutthi bhar dhania","mutthi bhar","dhania"]],"want":{"status":"vague"}},
{"id":"Q34","must":false,"say":[["ek-aadh mirchi","ek-aadh","mirchi"],["ek aadh mirchi","ek aadh","mirchi"]],"want":{"status":"vague"}},
{"id":"Q35","must":false,"say":[["das-bees kaju","das-bees","kaju"]],"want":{"status":"vague"}},
{"id":"Q36","must":true,"say":[["some oil","some","oil"],["some salt","some","salt"]],"want":{"status":"vague"}},
{"id":"Q37","must":true,"say":[["a little oil","a little","oil"],["a bit of salt","a bit","salt"],["a little bit of salt","a little bit","salt"]],"want":{"status":"vague"}},
{"id":"Q38","must":true,"say":[["a few cloves","a few","cloves"],["few curry leaves","few","curry leaves"]],"want":{"status":"vague"}},
{"id":"Q39","must":false,"say":[["a lot of oil","a lot of","oil"],["lots of coriander","lots of","coriander"],["plenty of water","plenty of","water"]],"want":{"status":"vague"}},
{"id":"Q40","must":false,"say":[["a handful of peanuts","a handful","peanuts"],["handful of peanuts","handful","peanuts"]],"want":{"status":"vague"}},
{"id":"Q43","must":true,"say":[["salt to taste","to taste","salt"],["water as needed","as needed","water"],["water as required","as required","water"]],"want":{"status":"vague"}},
{"id":"Q68","must":false,"say":[["do-chaar kaju","do-chaar","kaju"],["दो-चार काजू","दो-चार","काजू"]],"want":{"status":"vague"}},
{"id":"Q69","must":false,"say":[["zara sa namak","zara sa","namak"],["ज़रा सा नमक","ज़रा सा","नमक"]],"want":{"status":"vague"}},
{"id":"N1","must":true,"say":[["namak daal do","do","namak"],["haldi mila do","do","haldi"],["pyaaz kar do","do","pyaaz"],["side mein rakh do","do",null],["chamach se chala do","do",null],["tel nikaal do","do","tel"],["नमक डाल दो","दो","नमक"]],"want":{"status":"not_stated","reason":"verb"}},
{"id":"N2","must":true,"say":[["ek baar chalao","ek",null],["ek taraf rakho","ek",null],["sab ek saath daalo","ek",null],["ek dum garam tel","ek","tel"]],"want":{"status":"not_stated","reason":"other_use"}},
{"id":"N3","must":false,"say":[["ghee ke saath khao","saath","ghee"],["saath mein paani","saath","paani"],["sath me paani","sath","paani"]],"want":{"status":"not_stated","reason":"other_use"}},
{"id":"N5","must":false,"say":[["jab aadha pak jaaye","aadha",null],["half boil the potato","half","potato"]],"want":{"status":"not_stated","reason":"other_use"}},
{"id":"N6","must":false,"say":[["medium flame par","medium flame",null],["tez aanch par","tez aanch",null],["मध्यम आंच पर","मध्यम आंच",null]],"want":{"status":"not_stated","reason":"heat"}},
{"id":"N7","must":true,"say":[["do minute pakao","do minute",null],["2-3 minute pakao","3",null],["teen seeti aane do","teen",null],["ek din baad","ek",null],["दो मिनट पकाओ","दो मिनट",null]],"want":{"status":"not_stated","reason":"time"}},
{"id":"N8","must":false,"say":[["4 log ke liye","4",null],["chaar logon ke liye","chaar",null],["चार लोगों के लिए","चार",null]],"want":{"status":"not_stated","reason":"people"}},
{"id":"N11","must":false,"say":[["thodi der pakao","thodi der",null],["cook for some time","some time",null],["wait for a while","a while",null]],"want":{"status":"not_stated","reason":"time"}},
{"id":"N12","must":false,"say":[["a minute baad","a minute",null],["a few minutes","a few minutes",null],["one minute","one minute",null]],"want":{"status":"not_stated","reason":"time"}},
{"id":"N13","must":false,"say":[["ek-ek karke daalo","ek-ek karke",null],["add one by one","one by one",null]],"want":{"status":"not_stated","reason":"other_use"}},
{"id":"N14","must":false,"say":[["on a medium flame","a medium flame",null],["on a high flame","a high flame",null],["on a low heat","a low heat",null]],"want":{"status":"not_stated","reason":"heat"}},
{"id":"N15","must":true,"say":[["namak daalo",null,"namak"],["नमक डालो",null,"नमक"],["namak mat daalna",null,"namak"]],"want":{"status":"not_stated","reason":"none"}},
{"id":"N16","must":true,"say":[["do ghante bhigoye hue chawal","do","chawal"],["दो घंटे भिगोए हुए चावल","दो","चावल"]],"want":{"status":"not_stated","reason":"time"}},
{"id":"N17","must":true,"say":[["do salt the water","do","salt"]],"want":{"status":"not_stated","reason":"verb"},"language":"en"},
{"id":"A1","must":true,"say":[["aadha-aadha cup doodh","aadha-aadha cup","doodh"]],"want":{"status":"ambiguous","reason":"each"}},
{"id":"A2","must":true,"say":[["do-do chammach ghee","do-do chammach","ghee"],["do do chammach ghee","do do chammach","ghee"],["दो-दो चम्मच घी","दो-दो चम्मच","घी"],["do-do chammach ghee","do chammach","ghee","do-do chammach"]],"want":{"status":"ambiguous","reason":"each"}},
{"id":"A3","must":false,"say":[["ek do","ek do",null]],"want":{"status":"ambiguous","reason":"no_unit"}},
{"id":"A4","must":false,"say":[["paune","paune",null]],"want":{"status":"ambiguous","reason":"no_unit"}},
{"id":"A5","must":true,"say":[["ek cup se thoda kam doodh","ek cup se thoda kam","doodh"],["ek cup se thoda kam doodh","ek cup","doodh","ek cup se thoda kam"]],"want":{"status":"ambiguous","reason":"limit"}},
{"id":"A6","must":true,"say":[["do cup doodh","do cup","doodh"]],"want":{"status":"ambiguous","reason":"misheard"},"low_confidence":true},
{"id":"A7","must":true,"say":[["a bunch of coriander","a bunch","coriander"],["a packet of cream","a packet","cream"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"N4","must":false,"say":[["pav bhaji","pav","bhaji"],["pav ke saath serve karo","pav",null]],"want":{"status":"ambiguous","reason":"no_unit"}},
{"id":"N9","must":false,"say":[["ek do teen","ek do teen",null]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"N10","must":false,"say":[["number one recipe","one",null],["100% pure ghee","100","ghee"]],"want":{"status":"ambiguous","reason":"no_unit"}},
{"id":"A8","must":true,"say":[["sade teen","sade teen",null]],"want":{"status":"ambiguous","reason":"no_unit"}},
{"id":"A9","must":true,"say":[["ek ya do mirchi","ek ya do","mirchi"],["एक या दो मिर्च","एक या दो","मिर्च"],["one or two chillies","one or two","chillies"]],"want":{"status":"ambiguous","reason":"option"}},
{"id":"A10","must":true,"say":[["do cup nahi teen cup doodh","teen cup","doodh","do cup nahi teen cup"],["do cup nahi teen cup doodh","do cup","doodh","do cup nahi teen cup"],["two cups, sorry, three cups milk","three cups","milk","two cups, sorry, three cups"]],"want":{"status":"ambiguous","reason":"correction"}},
{"id":"A11","must":true,"say":[["kam se kam do cup paani","do cup","paani","kam se kam do cup"],["do cup se zyada paani nahi","do cup","paani","do cup se zyada"],["at least 2 cups water","2 cups","water","at least 2 cups"]],"want":{"status":"ambiguous","reason":"limit"}},
{"id":"A12","must":true,"say":[["do cup do cup doodh","do cup","doodh","do cup do cup"],["ek cup 200 gram maida","ek cup","maida","ek cup 200 gram"]],"want":{"status":"ambiguous","reason":"two_amounts"}},
{"id":"A13","must":false,"say":[["ek aur chammach ghee","ek aur chammach","ghee"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A14","must":false,"say":[["do-ek chammach ghee","do-ek chammach","ghee"],["das-pandrah kaju","das-pandrah","kaju"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A15","must":true,"say":[["saath gram besan","saath gram","besan"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A16","must":true,"say":[["pateele mein daal do cup paani","do cup","paani"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A17","must":false,"say":[["saadhe cup paani","saadhe cup","paani"],["saadhe do cup paani","saadhe do cup","paani"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A18","must":false,"say":[["saadhe teen sau saat gram aata","saadhe teen sau saat gram","aata"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A19","must":true,"say":[["do teen sau gram aata","do teen sau gram","aata"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A20","must":true,"say":[["cup doodh","cup","doodh"]],"want":{"status":"ambiguous","reason":"no_number"}},
{"id":"A21","must":false,"say":[["adrak ek inch ke tukdon mein kaato","ek inch","adrak"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A22","must":true,"say":[["ek kadhai mein pyaaz bhuno","ek","pyaaz"],["pyaaz do","do","pyaaz"]],"want":{"status":"ambiguous","reason":"no_unit"}},
{"id":"A23","must":false,"say":[["34 mirchi","34","mirchi"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A24","must":false,"say":[["dhai, sau gram maida","sau gram","maida","dhai, sau gram"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A25","must":false,"say":[["do tola kesar","do","kesar"]],"want":{"status":"ambiguous","reason":"no_unit"}},
{"id":"A26","must":false,"say":[["this one 2 cups milk","2 cups","milk","one 2 cups"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"A27","must":false,"say":[["thoda sa ek chammach ghee","ek chammach","ghee","thoda sa ek chammach"]],"want":{"status":"ambiguous","reason":"unclear"}},
{"id":"S1","must":true,"say":[["do chammach namak mat daalna","do chammach","namak"]],"want":{"status":"stated","value":"2","unit":"spoon"},"v6":"negation"},
{"id":"S2","must":true,"say":[["agar zarurat ho to ek chammach paani","ek chammach","paani"]],"want":{"status":"stated","value":"1","unit":"spoon"},"v6":"condition"},
{"id":"S3","must":true,"say":[["agar zarurat ho to paani daalo",null,"paani"]],"want":{"status":"not_stated","reason":"none"},"v6":"condition"}
]
```
