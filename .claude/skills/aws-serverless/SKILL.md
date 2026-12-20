---
name: aws-serverless
description: Workflow for building and reviewing Andaaz Se's AWS pieces as approved in DESIGN_HACKATHON.md - the two Lambdas (api and build_recipe), the private S3 bucket, the DynamoDB table with conditional writes, the HTTP API, Transcribe, Parameter Store, IAM, the template and deployment. Use for any backend or infrastructure work, only when CLAUDE.md §2 allows code.
---

# AWS serverless workflow

The architecture is fixed (`CLAUDE.md` §4). This is about building it correctly.

## Where each piece is specified

| Piece | Design | Tests |
|---|---|---|
| `api`: three routes, status logic | §8.1, §8.7, §11 | CF-01, SP-02, FH-07 |
| Upload copy and file check | §8.4 | SP-03, SP-09, FH-02 |
| `build_recipe` | §8.2, §8.5 | AW-05, AW-06 |
| Build ownership | §8.6, W1–W5 | FH-03, FH-04, FH-06 |
| Numbers (timeouts, limits) | §8.3 | |
| Table and recipe shape | §12 | |
| Permissions, Transcribe access | §14.3, §14.4, §15.1 | AW-01, AW-03, SP-06 |
| Template and commands | §15.2 | |
| Layout | §8 (file list) | |

## Rules to hold

- Plain Python 3.14, `boto3` only. Logic in plain modules that run offline; thin handlers.
- **`start` order:** `HEAD` upload → conditional `CREATED`→`TRANSCRIBING` → `CopyObject` to `videos/{id}.mp4` with `If-None-Match: *` → check the copy's first 32 bytes → start Transcribe on the copy. One function builds the key from the job ID.
- **Every state change is a conditional write** that names the state it starts from. A failed condition means ownership is lost: don't retry without the condition.
- **W2** also requires `run_at` to be at most 75 s old. **W4** requires `run` and `run_owner`. After a lost answer to W2, a consistent read decides.
- `RUN_LIMIT` (180 s) is computed from its parts in code, not typed.
- `build_recipe` async retries 0, event age 60 s. Recovery happens only through `GET` polling. No schedule, queue or trigger.
- A request to AWS that fails changes nothing; only Transcribe's `FAILED` fails a job (§8.7).
- `build_recipe` makes the transcript key itself and never follows an address from Transcribe or its event.
- A missing object is `403` without list rights: treat `403` and `404` as "not there" where §8.4 and §8.5 say so.
- Gemini problems never fail a job: the fallback recipe is saved.
- **Known difference, not yours to fix:** design §8.1 says multi-language identification for `hi_mixed`; `backend/api.py` uses single-language identification. Leave it until AI-07 is reviewed and the user approves proposal A1. AWS's own pages disagree on whether `LanguageOptions` goes with `IdentifyMultipleLanguages` *(verify by test)*.
- Creating a Transcribe job, calling AWS or Gemini for an experiment, or deploying needs the user's say-so.

## IAM

Write each role exactly from §14.3, by hand, by the administrator. No role in the template; no `CAPABILITY_IAM`. `api` gets **no** `s3:ListBucket` unless AW-03 is refused (§14.4 step B), and no `PassRole`. If A and B fail, stop and ask. When a deploy is refused, add only the one action named, on the one resource, and record why; if our template doesn't need it, change the template.

Don't call these roles least privilege until SP-06 has passed, and say what it covers.

## Verify, then report

Every *(verify)* needs the official page read now (URL, date) or a run. Highest first: **AW-03** (Transcribe with `api`'s rights), the deploy policy on first deployment, copy time (SP-09), the boto3 annotation setting.

## Cost and safety

Daily limit on (`DAILY_JOB_CAP`), `JOBS_ENABLED` is the off switch, develop on saved transcripts, don't quote prices from memory. Video length isn't checked on the server (§16). Log only §14.7's fields.

## Checklist

- [ ] Matches the section; names exact.
- [ ] State changes conditional; names starting state.
- [ ] Only the copy in `videos/` is read after `start`.
- [ ] IAM exactly §14.3 / §15.1.
- [ ] Logs hold no content.
- [ ] The checklist test is written, and its status stated honestly.
