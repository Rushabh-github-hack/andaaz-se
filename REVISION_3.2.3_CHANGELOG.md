# Andaaz Se: Revision 3.2.3 changelog

**From:** `DESIGN(3.2.2).md` · **To:** `DESIGN(3.2.3).md` · **Type:** one targeted correction (S3 permissions). Approved by the user on 2026-12-12, because it widens IAM. No application or infrastructure code.

## Problem

Without `s3:ListBucket`, S3 returns `403 Forbidden`, not `404`, for a missing object ([HeadObject API reference](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html), read 2026-12-12). No role in §12.5 had it, so the freeze's "destination missing → copy" branch could not work. Reading §12.5 against the flows also showed two missing grants.

## Changes

| Section | Change | Reason |
|---|---|---|
| Header, §0.7 (new), §24 (new) | Revision 3.2.3, change table and summary | Record of this revision |
| §12.5 | `s3:ListBucket` for `start_transcription`, `build_recipe`, `recover_jobs` | These test whether an object exists |
| §12.5 | Put on `work/*/probe.json` for `start_transcription` | §5.2 D.1 writes it |
| §12.5 | Get on `transcripts/*` for `recover_jobs` | §4.4 checks "transcript exists" |
| §12.5 (new bullet) | Only `404` means "missing"; `403` and other errors are handled errors. Trade-off stated | A permission error must never look like a missing object |
| §5.2 A.2, C.3 | A deleted upload (`404`) exits; "Missing" means `404` only | Same rule in the freeze |
| §5.5 | **F18** (403 is not missing) | Regression test, specified only |
| §14.4 | Permission smoke test | Checks the deployed roles |
| §17.3 | Verify `404` behavior with deployed roles, and the `CopyObject` annotation permissions | Still open |

## Trade-off

The three roles can list every key in the bucket. Keys contain job IDs, which grant nothing without the job token. `create_job` and `job_api` don't get the permission.

## Not changed

The checksum mechanism, the fallback rules, `SOURCE_MISMATCH` behavior, every other section and every other test. A13 is still undecided.

## Unresolved

- The `404` behavior is confirmed in documentation for `HeadObject` only, and no experiment has been run.
- Whether `CopyObject`'s default annotation copy needs extra permissions.
- A13 (tests T1–T3 in `A13-S3-CHECKSUM-VERIFICATION.md`).
- `CLAUDE.md`, the skills and the agents still name `DESIGN(3.2.2).md` as authoritative, and list freeze tests as F1–F17.
