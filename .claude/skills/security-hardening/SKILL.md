---
name: security-hardening
description: Repeatable security review of Andaaz Se against DESIGN_HACKATHON.md §14 and §15.1 - IAM, the bucket and upload form, demo code and job token, request checks, limits, secrets, logging and deployment. Use before a deploy, after changing a function, policy, bucket setting or logging, or when asked for a security check.
---

# Security hardening review

Review the **implementation** against `DESIGN_HACKATHON.md` §14, §15.1 and §11, and tests SP-01 to SP-09. Reading the design is not a passed review. If it isn't built yet, say so and stop.

State the scope. Mark each item **Confirmed in code** (file:line), **Finding** or **Not reviewed**.

**IAM (§14.3, §15.1; SP-06)**
- [ ] Exactly the two runtime roles, made by hand; only Lambda can assume them; none in the template.
- [ ] `api`: `videos/*` write only by copying from `uploads/*`; no `ListBucket` (unless AW-03 required it); no `PassRole`; Transcribe start limited to our bucket and `transcripts/*`.
- [ ] `build_recipe`: no right to any video; `ssm:GetParameter` on the one key; `kms:Decrypt` via Parameter Store.
- [ ] `andaaz-dev`: no `PowerUserAccess` or admin policy; only `PassRole` among `iam:` actions, on the two exact ARNs, to Lambda. Detached after submission.

**S3 and upload (§8.4, §14.2; SP-01, SP-03, SP-09)**
- [ ] All public access blocked, encryption, HTTPS only, CORS for the app and localhost.
- [ ] Form: one exact key, `video/mp4`, 1 byte to 100 MB, 10 minutes; key made by the server.
- [ ] Only the copy in `videos/` is used after `start`; 32-byte check on the copy.
- [ ] Expiry of 3 days on `uploads/`, `videos/`, `transcripts/`.

**Access and input (§11, §14.1; SP-02)**
- [ ] Demo code only as SHA-256, constant-time; job token 256-bit, stored hashed, `sessionStorage`, header only.
- [ ] Same `404` for wrong, malformed, missing or expired; unknown body fields refused; `Cache-Control: no-store`.
- [ ] Daily limit of 20 jobs by conditional write; `JOBS_ENABLED` works.

**Secrets and logs (§14.7; SP-04, SP-05)**
- [ ] Gemini key only in Parameter Store; nothing secret in code, settings, page, repository or history.
- [ ] Logs: only the listed fields. No transcript, prompt, answer, token, code or signed link.
- [ ] Error bodies have the design's codes; no stack traces or ARNs. All text shown as text, never HTML.

**Data (§14.5, §14.6)**
- [ ] Saved test evidence (transcripts, job descriptions) is outside the repository and out of logs; clips for experiments meet §14.5 (the user's confirmation for `C1.mp4`, `hinglish.mp4` and `new_video.mp4` is recorded in `AI07_EXPERIMENT_READINESS_REPORT.md` §1; not independently verified).
- [ ] Synthetic or licensed videos only. Cleanup (SP-08) is manual, on 22 December; report it NOT VERIFIED until its evidence exists.

Accepted for the prototype (§14.8), report as Info: floods can take the app down; a demo-code holder can use up the day; `build_recipe` could send data out if compromised; `andaaz-dev` can change code and so reach the key.

Severity: **Critical** (exposed secret, public bucket, others' recipes readable, unbounded spend) · **High** (IAM wider than written, bypassable check, content in logs) · **Medium** · **Low** · **Info**.

Report: Scope · Findings (evidence, design section, impact, fix, approval needed) · Confirmed in code · Not reviewed. Never print a secret; give its location. A fix that changes design needs approval. Delegate to `aws-security-specialist` only if the user asks.
