# Andaaz Se: Revision 3.2.5 changelog

- **Previous revision:** `DESIGN(3.2.4).md`
- **New revision:** `DESIGN(3.2.5).md`
- **Revision type:** wording-only security clarification
- **Status:** awaiting the user's review. `CLAUDE.md`, the skills and the agents still name `DESIGN(3.2.4).md`.

## Sections changed

| Section | Change |
|---|---|
| Header | Revision number 3.2.5 |
| §0.9 (new) | Change table for this revision |
| §2.1, IAM row | "Least-privilege roles" → "One role per function (not fully least privilege, §12.5)" |
| §12.5, roles line | "Least-privilege roles:" → states that this is not a least-privilege configuration while the `ListBucket` grant is in place. The role permissions listed under it are unchanged. |
| §12.5, "Why `s3:ListBucket`" bullet | The 3.2.4 trade-off text is replaced by a pointer to the three blocks below. The rest of the bullet is unchanged. |
| §12.5, new text before §12.6 | Risk statement, temporary demo trade-off, mandatory demo-data conditions |
| §17.4 (new) | Verification status: outstanding / not verified |
| §26 (new) | Revision summary |
| §12.9, §18 item 9 | Changed by the correction below |

## Security-risk clarification

The three roles (`start_transcription`, `build_recipe`, `recover_jobs`) can list the bucket with no prefix condition, so a compromised role could find keys for other jobs. Listing alone doesn't allow reading or changing an object. The impact depends on each role's existing permissions, now shown per role. Compared with 3.2.4, the text also mentions the **write and delete** permissions (not only reads), and that `recover_jobs` can also learn job IDs from its table scan.

## Temporary demo trade-off

Unrestricted listing is consciously accepted for the current demo only. It isn't the production security architecture and isn't least privilege. A tighter IAM design is a future improvement. The configuration hasn't been independently verified or security-audited.

## Mandatory demo-data conditions

1. Consenting test videos only.
2. No real family recordings or private personal recordings while this permission model is in place.
3. Delete test videos and their associated stored data after seven days.

The revision doesn't claim that automatic deletion works.

## AWS verification

All AWS verification tests, including A13, F18 and the deployed-role smoke tests, are **outstanding**. None was executed. No existing requirement or open question was removed or weakened.

## Not changed

**No application implementation, IAM policy or AWS resource was changed**, and no AWS command was run. No IAM permission in the design changed. No other project file was modified.

## Correction after review: seven-day retention

3.2.5 made seven-day deletion mandatory in §12.5, while §12.9 still marked seven-day retention **(decision)** and §18 item 9 listed it as awaiting approval. Corrected in the 3.2.5 draft before approval. **The mandatory condition is not weakened.**

| Section | Correction |
|---|---|
| §0.9, demo-data row | Adds: deletion not verified, starting point to be decided; now points to §12.5, §12.9, §18 |
| §12.5, paragraph after the conditions | Replaced: mandatory; nothing implemented or verified; starting point must be decided before implementation; lifecycle and TTL don't prove complete deletion; other data must be accounted for |
| §12.9, lifecycle bullet | **(decision: 7-day retention)** removed. The lifecycle periods are unchanged |
| §12.9, new bullets | Mandatory status, the undecided starting point, and the data to account for: local copies, backups, Transcribe job records, CloudWatch logs, anything else |
| §17.4 | New outstanding row for demo-data deletion; intro sentence mentions it |
| §18 item 9 | Seven days recorded as mandatory and settled; the starting point and coverage recorded as still to decide; a shorter period stays open |
| §26 | Summary mentions §12.9 and §18 |

No lifecycle period, deletion behavior or AWS verification requirement was removed or changed. No IAM policy, application code or AWS resource was changed.

## Open points for review

- The seven-day clock's starting point is undecided.
- Whether CloudWatch logs (14 days) count as associated data is undecided.
- How data outside the lifecycle rules and TTL is deleted and checked isn't designed.
- "Least-privilege" still appears in `CLAUDE.md` §6, which is outside this revision.
