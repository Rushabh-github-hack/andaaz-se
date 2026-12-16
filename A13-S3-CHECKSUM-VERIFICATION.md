# A13: S3 upload and frozen-copy integrity verification

**Date:** 2026-12-12 · **Phase:** 0 (research only) · **Design checked:** `DESIGN(3.2.2).md` (not modified)

**Method.** The `aws-architecture-researcher` agent read official AWS documentation. A second pass re-read the key pages for the main claims. Nothing was created, run or changed in AWS. **No experiment was performed**, so every "NEEDS PRACTICAL TEST" below is still open.

**Statuses:** CONFIRMED (official documentation says it) · NOT CONFIRMED (no official statement found or read) · NEEDS PRACTICAL TEST (documentation can't settle it for this design).
**†** = re-checked word for word in the second pass. Items without † rest on the researcher's reading only.

---

## 1. Executive summary

| Question | Answer |
|---|---|
| A13.1: CRC64NVME added to a **presigned POST** upload with no client checksum | **NEEDS PRACTICAL TEST.** Documentation says S3 adds it to objects uploaded without a checksum, but no page read says so for POST Object by name. |
| A13.2: `HeadObject` can return the checksum, type and length | **CONFIRMED** as an API capability; `s3:GetObject` is enough with SSE-S3 (that last part is inferred). |
| A13.3: `CopyObject` can request CRC64NVME and give a comparable destination value | Request: **CONFIRMED.** Comparable `FULL_OBJECT` value read back end to end: **NEEDS PRACTICAL TEST.** |
| 5 GB limit, atomicity | **CONFIRMED**, and the 500 MB upload cap is far inside it. |

**Two results:**

1. **A13 cannot yet be decided.** Nothing found contradicts the design's checksum plan. It needs tests T1–T4.
2. **The design needs a change anyway (IAM).** Without `s3:ListBucket`, `HeadObject` on a missing object returns **403, not 404** (†). §12.5 grants no `ListBucket`, while §5.2 C.3 branches on the destination being "missing". Read literally, the freeze would never copy. This needs your approval and a design revision (§10).

---

## 2. A13.1: presigned POST upload

| # | Finding | Status |
|---|---|---|
| 1 | S3 attaches full-object CRC64NVME when an object is uploaded without a checksum: "if objects are uploaded without a checksum, S3 automatically attaches the recommended full object CRC-64/NVME" ([upload integrity guide](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html)) † | **CONFIRMED** (generic statement) |
| 2 | Same statement applies to **browser presigned POST**. The guide mentions PostObject only in its ETag section; it has no checksum text for form uploads (†). PutObject behavior was not carried over to POST. | **NEEDS PRACTICAL TEST** |
| 3 | A CRC64NVME checksum is full-object only (same guide, algorithm table; "Objects that you upload using `PutObject` use the full object checksum type"). `ChecksumType=FULL_OBJECT` on a POSTed object is not stated. | **NEEDS PRACTICAL TEST** |
| 4 | Checksum form fields and policy conditions for POST. [POST Object](https://docs.aws.amazon.com/AmazonS3/latest/API/RESTObjectPOST.html) and [POST policy](https://docs.aws.amazon.com/AmazonS3/latest/API/sigv4-HTTPPOSTConstructPolicy.html) returned only an empty shell on both attempts (†). A search excerpt suggests `x-amz-checksum-algorithm` lists CRC32, CRC32C, SHA1 and SHA256; that is a lead, **not evidence**. | **NOT CONFIRMED** |

**Why it's supported but not proven.** Finding 1 is worded generically, but it sits in a section about multipart and full-object checksums. It names no upload API.

**Impact if false.** `upload_checksum` is absent, and the **already approved** streaming SHA-256 fallback applies to the upload (§5.2 C.2, F15). The design sends no checksum form field, so no change is needed for finding 4.

**To close finding 4:** open the two pages in a browser and read the checksum form fields.

---

## 3. A13.2: HeadObject

Source for this section: [API_HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html).

| # | Finding | Status |
|---|---|---|
| 5 | With `x-amz-checksum-mode: ENABLED` ("To retrieve the checksum, this parameter must be enabled." †), the response can carry `x-amz-checksum-crc64nvme` †, `x-amz-checksum-type` (`COMPOSITE \| FULL_OBJECT`) † and `Content-Length`. In SDK terms: `ChecksumCRC64NVME`, `ChecksumType`, `ContentLength`. | **CONFIRMED** (capability; whether our objects have values is A13.1 and A13.3) |
| 6 | Permission: "To use `HEAD`, you must have the `s3:GetObject` permission." | **CONFIRMED** |
| 7 | SSE-S3 needs no extra permission for checksum mode. The page states extra requirements only for SSE-KMS and SSE-C. | **NOT CONFIRMED explicitly** (inference from silence; test with the real role) |
| 8 | SSE-KMS: "you must have permission to use the `kms:Decrypt` action to retrieve the checksum." The page's Permissions section also mentions `kms:GenerateDataKey`. Not used: the design is SSE-S3. | **CONFIRMED** (not applicable) |
| 9 | Missing object **without** `s3:ListBucket`: "Amazon S3 returns an HTTP status code `403 Forbidden` error." † With it: 404. | **CONFIRMED; conflicts with the design's flow** (§7) |

---

## 4. A13.3: single-request CopyObject

Keep three things separate: the **algorithm** (which function), the **value** (the result), and the **type** (`FULL_OBJECT` or `COMPOSITE`).

| # | Finding | Status |
|---|---|---|
| 10 | **Algorithm requested:** `x-amz-checksum-algorithm` accepts `CRC64NVME` and `SHA256` ([API_CopyObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CopyObject.html)) † | **CONFIRMED** |
| 11 | **Algorithm omitted:** it is copied from the source; a source with none gets CRC64NVME. The design always sends the header, which avoids relying on this. | **CONFIRMED** |
| 12 | **Value recalculated or copied:** AWS pages disagree. CopyObject says a value "will be copied to the new object by default"; the [copy guide](https://docs.aws.amazon.com/AmazonS3/latest/userguide/copy-object.html) says "Amazon S3 doesn't directly copy the value of the checksum." For our single-part source both give the same number, but if it were merely carried over, the check would not show that S3 re-read the destination bytes. A black-box test can't fully settle this. §5.2 already says it trusts S3's checksums. | **NOT CONFIRMED** (documentation contradiction) |
| 13 | **Type:** "With a copy command, the checksum of the object is a direct checksum of the full object." † CRC64NVME supports full-object only ([at-rest integrity](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-at-rest.html), Batch Operations context). Neither sentence names the field `ChecksumType=FULL_OBJECT` for a copy destination. | **CONFIRMED in substance; the field value NEEDS PRACTICAL TEST** |
| 14 | **Read back with `HeadObject`:** the fields exist in [`CopyObjectResult`](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CopyObjectResult.html) and `HeadObject`. For SHA256 (fallback path), `HeadObject` says the checksum is present only if uploaded with the object, while the copy guide says a requested algorithm is computed. | **NEEDS PRACTICAL TEST** (both algorithms) |

**Comparable with the upload's checksum only if all hold:** same algorithm; both `FULL_OBJECT`; same object length; same encoding; copy pinned to the accepted ETag. §5.2 C.4 checks the first three and the pin covers the last.

**Implementation pitfall:** the fallback SHA-256 (C.2) must be stored as **Base64 of the raw digest**, the form S3 returns. A hex digest would fail every comparison. §5.2 doesn't state the encoding.

**Also confirmed:** `MetadataDirective=REPLACE` drops source metadata unless restated ([copy guide](https://docs.aws.amazon.com/AmazonS3/latest/userguide/copy-object.html)). §5.2 C.3 lists only the two `andaaz-*` labels, so set `ContentType` on the copy too (implementation detail).

---

## 5. CopyObject size, atomicity and preconditions

| # | Finding | Status |
|---|---|---|
| 16 | Single-request limit: "up to 5 GB in size in a single atomic action" † (CopyObject). The design's cap is 500 MB. | **CONFIRMED** |
| 17 | Above 5 GB: multipart with [`UploadPartCopy`](https://docs.aws.amazon.com/AmazonS3/latest/API/API_UploadPartCopy.html). SHA256 would then be composite only (fails C.4); CRC64NVME full-object only. | **CONFIRMED; not applicable** |
| 18 | Atomic: no partial destination. Copy guide: "up to 5 GB in a single atomic operation"; [consistency model](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html): "either the old data or the new data, but never partial or corrupt data." Strong read-after-write, including `HEAD`. Supports A8 and F6. | **CONFIRMED** |
| 19 | "A `200 OK` response can contain either a success or an error." † The AWS SDKs detect and retry this. After an ambiguous failure the object may or may not exist; the next run's `HeadObject` plus integrity check covers it (once finding 9 is fixed). | **CONFIRMED** |
| 20 | `CopySourceIfMatch` copies only if the source ETag matches. The status for a failed `copy-source-if-match` is not stated on the page; `412 PreconditionFailed` is expected. | Behavior **CONFIRMED**; error code **NEEDS PRACTICAL TEST** |
| 21 | Conditional writes (`If-None-Match`) work for CopyObject: "You can use conditional writes for PutObject, CompleteMultipartUpload, or CopyObject requests." ([conditional requests](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-requests.html)) † This closes the §5.2 "(verify)" on the optional hardening. If adopted, a 412 no longer means only "source changed", so it must not map straight to `UPLOAD_CHANGED`. | **CONFIRMED** |
| 22 | **Annotation permissions.** CopyObject has `x-amz-object-annotation-directive` (`COPY \| EXCLUDE`), default `COPY`: "When set to `COPY`, you must have `s3:GetObjectAnnotation` permission on the source object and `s3:PutObjectAnnotation` permission on the destination." † The page does not say whether this applies when the source has **no** annotations. §12.5 grants neither permission. Using `EXCLUDE` would need no IAM change (check the Lambda boto3 version supports it). | Requirement **CONFIRMED**; effect on our copy **NEEDS PRACTICAL TEST** |

---

## 6. ETag, checksum semantics, and comparison

**Why ETag equality is not the integrity check**

- "If an object is created by the PutObject, PostObject, or CopyObject operation ... and that object is also plaintext or encrypted by ... (SSE-S3), that object has an ETag that is an MD5 digest of its object data." † ([upload guide](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html))
- It is **not** MD5 for SSE-KMS or SSE-C (†), nor for multipart or `UploadPartCopy` objects "regardless of the method of encryption" (†).
- MD5 is collision-prone, so even where it is MD5 it is no defense against a deliberate attacker.
- This supports F4 and the first half of A8 (single-part SSE-S3 POST: identical bytes give the same ETag), and closes the §17.3 "single-part ETag = MD5" item. The design's choice to compare full-object checksums stands.

**Single-part vs multipart** (same guide): CRC64NVME is full-object only; CRC32 and CRC32C allow full-object or composite; SHA1, SHA256, SHA512, MD5 and XXHash are composite only for multipart. One sentence in the [multipart overview](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html) suggests CRC64NVME may be a "checksum of the checksums", which conflicts with the table. The design's uploads and copy are single requests, so composite values should not arise.

**Note on F14:** a plain upload without a checksum now receives a default CRC64NVME, so the §5.5 test "put an object there with no full-object checksum" may not be reproducible literally. Use a composite multipart object or a different algorithm instead.

---

## 7. IAM and KMS requirements

**For A13 as designed (SSE-S3):**

| Operation | Permission | Status in §12.5 |
|---|---|---|
| `HeadObject` with checksum mode (`uploads/`, `sources/`) | `s3:GetObject` | granted to `start_transcription` |
| `CopyObject` | read on `uploads/*`, write on `sources/*` (not re-quoted here) | granted |
| `CopyObject` annotation copy (default) | `s3:GetObjectAnnotation`, `s3:PutObjectAnnotation` | **not granted** (finding 22) |
| Telling "missing" apart from "denied" | `s3:ListBucket` | **not granted** (finding 9) |
| KMS | none | not applicable |

**The 403-vs-404 problem reaches further than the freeze.** From reading §12.5 against the flows (**my analysis, not tested**, and outside the A13 questions):

- `start_transcription`: `HeadObject(sources/…)` before the first copy (§5.2 C.3), and `HeadObject(uploads/…)` after the upload was deleted (late duplicate event, §5.2 A.2).
- `recover_jobs`: "upload object exists" check for `CREATED` jobs (§4.4).
- `build_recipe`: the "already done" completion-marker checks on `work/*` (§4.1, §4.2) have no `ListBucket` either.
- **Separate missing grants found while checking:**
  - `start_transcription` saves `work/{id}/probe.json` (§5.2 D.1) but has **no permission on `work/*`**.
  - `recover_jobs` checks "transcript exists" (§4.4) but has **no read on `transcripts/*`**.

These deserve one pass through §12.5 when it is revised.

---

## 8. Evidence table

| Topic | Official page | Status |
|---|---|---|
| Default checksum on upload; copy checksum is full-object; ETag rules | [checking-object-integrity-upload](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html) † | CONFIRMED (generic); POST not named |
| Default checksum (API field text) | [API_Checksum](https://docs.aws.amazon.com/AmazonS3/latest/API/API_Checksum.html) | CONFIRMED (generic) |
| Default checksum on new objects | [SDK data-integrity reference](https://docs.aws.amazon.com/sdkref/latest/guide/feature-dataintegrity.html) | CONFIRMED (generic; concerns SDKs) |
| POST Object form fields | [RESTObjectPOST](https://docs.aws.amazon.com/AmazonS3/latest/API/RESTObjectPOST.html), [POST policy](https://docs.aws.amazon.com/AmazonS3/latest/API/sigv4-HTTPPOSTConstructPolicy.html) † | NOT RETRIEVED |
| HeadObject fields, permissions, 403 | [API_HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html) † | CONFIRMED |
| Copy algorithms, 5 GB, annotations, 200-with-error | [API_CopyObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CopyObject.html) † | CONFIRMED |
| Checksum copy vs recalculation, metadata replace | [copy-object guide](https://docs.aws.amazon.com/AmazonS3/latest/userguide/copy-object.html) | contradiction noted |
| Conditional writes | [conditional-requests](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-requests.html) † | CONFIRMED |
| Consistency / atomicity | [Welcome](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html) | CONFIRMED |
| Multipart copy | [API_UploadPartCopy](https://docs.aws.amazon.com/AmazonS3/latest/API/API_UploadPartCopy.html) | CONFIRMED (n/a) |

---

## 9. Remaining practical tests (specified only, **not run**)

Run in the real Region and bucket settings, with the **deployed least-privilege role**, not admin credentials.

| Test | Action | Pass condition |
|---|---|---|
| T1 | Browser presigned POST of an MP4 of about 500 MB, no checksum fields; `HeadObject` with `ChecksumMode=ENABLED`. Repeat with a small MOV. | `ChecksumCRC64NVME` present, `ChecksumType=FULL_OBJECT`, correct `ContentLength`, ETag without a `-N` suffix |
| T2 | Compute CRC64NVME and MD5 of the local file independently | Both match S3 |
| T3 | `CopyObject` with `CopySourceIfMatch`, `ChecksumAlgorithm=CRC64NVME`, `MetadataDirective=REPLACE`, labels and `ContentType`; then `HeadObject`. Record duration. | Same value, `FULL_OBJECT`, same size, labels and type present; runs on the Lambda runtime's boto3 |
| T4 | Fallback: copy the same upload with `ChecksumAlgorithm=SHA256` | `FULL_OBJECT` SHA256 equals the Base64 SHA-256 of the file |
| T5 | Copy with the §12.5 role and no annotation directive | Succeeds; if `AccessDenied`, retry with `EXCLUDE` |
| T6 | `HeadObject` on absent keys in `sources/`, `uploads/`, `work/`: without `ListBucket`, with it, and with a prefix condition | Record 403 or 404 for each |
| T7 | Overwrite the upload, then copy with the old ETag | Record status and code (412 expected) |
| T8 | F13 and F14 cases at `sources/` | `checksum_mismatch` / `checksum_unavailable`, object unchanged |
| T9 (only if `If-None-Match` is adopted) | Copy onto an existing destination | Error distinguishable from T7 |

T1–T3 decide A13. T6 confirms the 403 problem before a design revision. Still not checked: the S3 event `eTag` format and SHA-256 streaming throughput for 500 MB.

---

## 10. Final recommendation

| Part | Verdict |
|---|---|
| **Checksum mechanism (A13)** | **Cannot yet be decided.** Keep it provisionally; documentation doesn't justify a checksum change. Decide after T1–T3. |
| **"Missing object" detection and IAM** | **The design needs a change**, whatever A13 turns out to be. |

**If a test fails:**

- **T1 fails** (no default checksum on POST): the already approved SHA-256 fallback applies. No redesign, but every job pays one streaming read.
- **T3 fails** (no comparable full-object checksum on the copy): every freeze fails safely as `SOURCE_MISMATCH`. There is **no approved fallback**. It needs an explicit decision and a design revision. "Verify mode" (hashing both objects) is one candidate and is **not approved**.

**Options for the missing-object problem (both need your approval and a design revision):**

- **A (recommended):** grant `s3:ListBucket` on the bucket to the functions that test for existence (`start_transcription`, `recover_jobs`, `build_recipe`). Simplest logic, wider IAM. Test any `s3:prefix` condition first (T6).
- **B:** no IAM change; treat 403 as "missing", and add `If-None-Match: *` to the copy so a real `AccessDenied` can never cause an overwrite. This changes the §5.2 rules, hides genuine permission errors, and needs the 412 distinction in finding 21.

The same revision should cover the `work/*` and `transcripts/*` grants in §7, and the annotation question after T5.

**Assumptions:** one general-purpose bucket, SSE-S3, no versioning, same-Region copy, no checksum form field from the browser. A14 is a threat-model assumption that AWS documentation can't confirm.

`DESIGN(3.2.2).md`'s "(verify)" markers for A13 should stay until T1–T3 have run.
