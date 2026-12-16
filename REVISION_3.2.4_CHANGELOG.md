# Andaaz Se: Revision 3.2.4 changelog

**From:** `DESIGN(3.2.3).md` · **To:** `DESIGN(3.2.4).md` · **Type:** wording only. Approved by the user on 2026-12-12. No permission, behavior, test or code changed.

## Problem

The 3.2.3 trade-off for `s3:ListBucket` said keys hold job IDs "which grant nothing on their own". That is true for the public API but understates the risk if a function role is compromised: it can list every job and read what its get permissions cover.

## Changes

| Section | Change |
|---|---|
| Header, §0.8 (new), §25 (new) | Record of this revision |
| §12.5, trade-off sentence | States what each compromised role could list and read, that `recover_jobs` can also download, and that the grant is kept for a demo with consenting test videos (A1), to be revisited before real family recordings |

The same old sentence remains in `REVISION_3.2.3_CHANGELOG.md`, which is history and isn't edited.

## Unresolved

- Nothing has been tested in AWS. The test matrix is in `A13-IAM-SECURITY-FOLLOWUP.md` §5.
- `CLAUDE.md`, the skills and the agents still name `DESIGN(3.2.3).md` as authoritative.
