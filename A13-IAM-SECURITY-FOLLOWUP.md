# A13 follow-up: can the `s3:ListBucket` grants be narrowed?

**Date:** 2026-12-12 · **Phase:** 0 (research only) · **Reviewed:** `DESIGN(3.2.3).md` §12.5 (not edited). No IAM policy, code or AWS resource was created or changed. The A13 checksum decision is untouched.

**Evidence classes used below**

| Class | Meaning |
|---|---|
| **Documented** | An official AWS page says it (quoted) |
| **Inferred** | My reasoning from documented statements; AWS doesn't state the conclusion |
| **Experimentally verified** | Observed in a real account. **Nothing in this report is in this class.** |
| **Unresolved** | No official statement found; only a test can answer |

---

## 1. Answer in short

1. **`StringLikeIfExists` does not restrict listing** (inferred from documented IAM rules). A `ListObjectsV2` call that omits `prefix` has no `s3:prefix` key, so the condition is true and the whole bucket can be listed.
2. **Strict `StringLike` does restrict listing**, but whether `HeadObject`/`GetObject` on a missing key still returns `404` under it is **unresolved**: no AWS page read says whether `s3:prefix` is present in their request context. If it is absent, the result is `403`.
3. **Narrowing by prefix would gain little here** (inferred). The same job IDs appear under every prefix, so listing any one prefix already reveals them. The meaningful difference is between "can list" and "cannot list".
4. **A correction to 3.2.3's trade-off text.** §12.5 says keys hold job IDs "which grant nothing on their own". That is true for the public API. It isn't true for a **compromised role**: listing turns "needs to know a job ID" into "can find every job", and the role's `GetObject` grant then reads the objects, including videos and transcripts.

---

## 2. What each function actually checks

From reading `DESIGN(3.2.3).md`. "Can be missing" means the operation is expected to hit an absent key in normal or designed-failure operation.

| Function | Operation and key | Spec | Can be missing? | When |
|---|---|---|---|---|
| `start_transcription` | `HeadObject sources/{id}/video` | §5.2 C.3 | **Yes, on every first freeze** | Before the copy |
| | `HeadObject uploads/{id}/video` | §5.2 A.2 | Yes | Late duplicate event after D.4 deleted it |
| | `HeadObject sources/{id}/video` (integrity) | §5.2 C.4 | No | Just copied |
| | `GetObject uploads/{id}/video` (hash fallback) | §5.2 C.2 | Not normally | `IfMatch` read |
| | put `work/{id}/probe.json` | §5.2 D.1 | n/a | Write only |
| `build_recipe` | read `work/{id}/segments.json`, `frames.json`, `visuals/step-NN.json`, `recipe.json` ("already done") | §4.1, §4.2 | **Yes, on every first run of a stage** | Before doing the work |
| | read `frames.json`, `visuals/*` in `ASSEMBLING` | §6.6, §7.5 | Yes | Visuals off or degraded |
| | read `transcripts/{id}.json` | §4.1 | Not normally | Trigger means it exists |
| | read `sources/{id}/video` | §7.1 | Only if deleted (F12) | Any failure degrades visuals |
| `recover_jobs` | `HeadObject uploads/{id}/video` | §4.4 | Yes | Job `CREATED`, nothing uploaded |
| | `HeadObject transcripts/{id}.json` | §4.4 | **Yes** | Transcription not finished or lost |

**Prefixes where a missing object must be told apart:**

| Function | Prefixes |
|---|---|
| `start_transcription` | `uploads/`, `sources/` |
| `build_recipe` | `work/` |
| `recover_jobs` | `uploads/`, `transcripts/` |

Related, outside this review: `job_api` reads `work/{id}/recipe.json` without `ListBucket`, so a recipe removed by the lifecycle rule would give `403`.

---

## 3. Documented facts the comparison rests on

| # | Statement | Source |
|---|---|---|
| D1 | Missing object: "If you have the `s3:ListBucket` permission on the bucket, Amazon S3 returns an HTTP status code `404 Not Found` error." Without it, `403`. | [HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html), [GetObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html) |
| D2 | Ordinary operator, key absent: "the values do not match and the condition is *false*." | [IAM condition operators](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_elements_condition_operators.html) |
| D3 | `...IfExists`: "If the key is not present, evaluate the condition element as true." | same |
| D4 | Negated operators such as `StringNotLike` are true when the key is absent. | same |
| D5 | `s3:prefix` limits the `ListObjectsV2` response to a key prefix. No page read says it applies to `HeadObject` or `GetObject`. | [S3 policy examples](https://docs.aws.amazon.com/AmazonS3/latest/userguide/amazon-s3-policy-keys.html) |
| D6 | "If you send a request without the `prefix` parameter, Amazon S3 returns all the object keys." | [Walkthrough](https://docs.aws.amazon.com/AmazonS3/latest/userguide/walkthrough1.html) |
| D7 | `ListObjectsV2` needs `s3:ListBucket`. | [ListObjectsV2](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectsV2.html) |

This closes a 3.2.3 "(verify)": `GetObject` also returns `404` with `ListBucket` (D1), as documentation. The deployed roles still need the test.

**A doc inconsistency to note:** the walkthrough says a `Null` condition makes sure requests include `prefix`. By the `Null` semantics in the IAM reference, the shown form may not do that. Don't copy that pattern without testing it.

---

## 4. Options

All use the **bucket** ARN `arn:aws:s3:::<BUCKET>`. Object permissions (`GetObject`, `PutObject`, `DeleteObject`) stay as in §12.5. The JSON is illustrative, **not a tested or applied policy**.

### O1. Unrestricted (current, 3.2.3)

```json
{"Effect": "Allow", "Action": "s3:ListBucket", "Resource": "arn:aws:s3:::<BUCKET>"}
```

| Item | Result | Class |
|---|---|---|
| Missing object | `404` | Documented (D1) |
| Existing object, allowed prefix | `200` | Documented |
| Listing | Whole bucket; `HeadBucket` also allowed | Documented |
| Security | A compromised role can enumerate every job, then read whatever its `GetObject` covers | Inferred |

### O2. Strict prefix condition

```json
{"Effect": "Allow", "Action": "s3:ListBucket", "Resource": "arn:aws:s3:::<BUCKET>",
 "Condition": {"StringLike": {"s3:prefix": ["uploads/*", "sources/*"]}}}
```
(`build_recipe`: `["work/*"]`; `recover_jobs`: `["uploads/*", "transcripts/*"]`.)

| Item | Result | Class |
|---|---|---|
| List without `prefix` | Denied | Inferred (D2) |
| List with a listed prefix | Allowed | Documented (D5) |
| Missing object | `403` if S3 sends no `s3:prefix` for `HeadObject`/`GetObject`; `404` if it sends a matching one | **Unresolved** |
| Risk | If `403`: the freeze never copies (only `404` is "missing"). It fails safe, but no job finishes. | Inferred |

### O3. `StringLikeIfExists`

Same as O2 with `"StringLikeIfExists"`.

| Item | Result | Class |
|---|---|---|
| Missing object | `404` in either case (absent key → true; matching key → true) | Inferred (D1, D3) |
| List without `prefix` | **Allowed, whole bucket** | Inferred (D3, D6). Depends on S3 sending no `s3:prefix` then: test L2. |
| List with a non-listed prefix | Denied | Inferred |
| Security | Practically the same as O1. **It looks restricted but isn't.** | Inferred |

**Other condition shapes.** Adding a second `Allow` with `"Null": {"s3:prefix": "true"}`, or using a `Deny` with `StringNotLike` guarded so it doesn't hit absent keys, has the same hole. If `HeadObject` and a prefix-less list both lack `s3:prefix`, **no condition on that key can allow one and deny the other** (inferred). `s3:max-keys` and `s3:delimiter` don't help, because the caller chooses whether to send them.

### O4. List-based existence check, strict condition

Keep the O2 policy, but stop relying on `404`: check existence with `ListObjectsV2(Prefix=<exact key>)` and compare the returned key **exactly**. `build_recipe` can list `work/{id}/` once.

| Item | Result | Class |
|---|---|---|
| Missing object | An empty (or non-matching) list. `403`/`404` no longer matters. | Inferred |
| Existing object | Key returned, then `HeadObject`/`GetObject` as before | Inferred |
| Listing | Only the listed prefixes; no prefix-less list | Inferred (D2, D5) |
| Security | Better than O1 on paper. Still enumerates every job within those prefixes. | Inferred |
| Cost of change | Design revision: §4.2, §4.4, §5.2, §12.5, F18, plus new code paths | — |

### O5. No `ListBucket`

Treat `403` on these existence checks as "not there", and add `If-None-Match: *` to the freeze copy so an existing object can't be overwritten (or copy first, and check the destination only after a `412`).

| Item | Result | Class |
|---|---|---|
| Missing object | `403` | Documented (D1) |
| Listing | None. A compromised role can't enumerate jobs. | Inferred |
| Downside | A real permission or policy error looks like "missing". `recover_jobs` could wait on a transcript until the deadline instead of failing loudly. | Inferred |
| Downside | A `412` could now mean "destination exists" or "source changed", which must be told apart | Inferred |
| Cost of change | Design revision: reverses the 3.2.3 "only `404` is missing" rule and F18 | — |

Moving the "already done" markers into DynamoDB would also remove most checks, but it is a larger redesign and isn't assessed here.

### Comparison

| | 404 behavior | Enumeration by a compromised role | Proven? | Design change |
|---|---|---|---|---|
| O1 | Yes (documented) | Whole bucket | Documentation only | None |
| O2 | **Unknown** | Allowed prefixes only | No | IAM only, if 404 works |
| O3 | Yes (inferred) | **Whole bucket** | No | IAM only, no real gain |
| O4 | Not needed | Allowed prefixes only | No | Design and code |
| O5 | No, by design | **None** | No | Design and code |

**How much O2 or O4 protect:** each function's allowed prefixes are ones it can already read, and job IDs repeat across prefixes. Restricting by prefix hides only the names of files under other prefixes. It doesn't stop a compromised `start_transcription` from finding and downloading every upload and source video, or `recover_jobs` every upload and transcript. (`recover_jobs` only needs `HEAD`, but IAM has no HEAD-only action; `s3:GetObject` also allows download. Inferred from HeadObject requiring `s3:GetObject`.)

---

## 5. Practical tests (specified only, **not run**)

Run after the phase gate opens, in a throwaway test stack, **from inside functions that carry the exact deployed role policies**. Admin credentials and the IAM policy simulator don't reproduce what S3 puts in the request context. Record status code and error code each time. Run the whole matrix once for each policy being considered (at least O1, O2, O3).

| # | Call | Keys / parameters |
|---|---|---|
| H1 | `HeadObject` | existing key, allowed prefix |
| H2 | `HeadObject` | missing key, allowed prefix |
| H3 | `HeadObject` with `ChecksumMode=ENABLED` | missing key, allowed prefix |
| H4 | `HeadObject` | missing key, **non-allowed** prefix |
| H5 | `HeadObject` with `IfMatch` | missing key, allowed prefix (§5.2 A.2) |
| G1 | `GetObject` | existing key |
| G2 | `GetObject` | missing key, allowed prefix |
| L1 | `ListObjectsV2` | allowed prefix |
| L2 | `ListObjectsV2` | **no `prefix` parameter** |
| L3 | `ListObjectsV2` | `prefix=""` |
| L4 | `ListObjectsV2` | non-allowed prefix |
| L5 | `ListObjectsV2` | partial prefix such as `u` |
| L6 | `ListObjects` (v1), no prefix | |
| B1 | `HeadBucket` | |

Prefixes per role: the table in §2. Also run one end-to-end job (first freeze, first run of every stage, a recovery of a `CREATED` job with no upload) and check for `AccessDenied` in the logs.

**Expected under O1:** H1/G1 `200`; H2/H3/H5/G2 `404`; H4 `403` (no `GetObject` there); L1–L6 and B1 succeed. **Under O2 the key result is H2.** Under O3 the key result is L2.

---

## 6. Recommendation

**Keep the current unrestricted grant (O1) for the hackathon, unless you want to stop job enumeration.** This is a recommendation, not a decision; nothing has been changed.

Reasons:
- O1 is the only option whose `404` behavior is documented.
- O3 adds complexity and looks safer than it is.
- O2 may break the freeze, and even if it works it protects little because job IDs repeat across prefixes.
- The data is a single presenter's consenting test videos (assumption A1), deleted after 7 days.

**If enumeration matters** (for example, before any real family recordings are used), the option that removes it is **O5**, at the price of masking permission errors. O4 is a middle ground with limited gain. Either needs a design revision.

**Separately, worth approving as a wording-only revision:** correct §12.5's trade-off sentence as described in §1 point 4, so the design doesn't understate the risk.

### Evidence needed before approving a change

| To approve | Required, all experimentally verified with the deployed roles |
|---|---|
| Keeping O1 (no revision) | H2, G2 return `404`; end-to-end run has no `AccessDenied` |
| O2 | H2, H3, H5, G2 return `404` **and** L2, L3, L4, L6 are denied, for all three roles. Without H2 = `404`, reject. |
| O3 | L2 and L6 are **denied**. If they succeed, reject. |
| O4 | L1 succeeds; L2–L6 behave as under O2; a written design for exact-key matching; updated F18 |
| O5 | H2 and G2 return `403`; `If-None-Match` copy onto an existing key fails distinguishably from a changed source; a rule for surfacing real permission errors |

---

## 7. Sources

**Official AWS (basis for "Documented"):** the six pages linked in §3, plus the [service authorization reference for S3](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazons3.html) (read in part; no condition-key list for `HeadObject`/`GetObject` found).

**Search leads, not used as evidence:** [re:Post article on 403 vs 404](https://repost.aws/articles/ARe3OTZ3SCTWWqGtiJ6aHn8Q/why-does-s-3-return-403-instead-of-404-when-the-object-doesnt-exist), [a blog on 403 for missing files](https://jamesthom.as/2021/02/aws-s3-iam-errors-with-missing-files-404-expected-403-returned/) (seen in search results only, not opened).
