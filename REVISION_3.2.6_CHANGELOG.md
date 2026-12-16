# Andaaz Se: Revision 3.2.6 changelog (PROPOSED, NOT APPROVED)

- **Previous revision:** `DESIGN(3.2.5).md` (still authoritative)
- **Proposed revision:** `DESIGN(3.2.6).md`
- **Type:** design clarification: demo recordings and retention
- **Status:** awaiting the user's approval. Nothing is implemented.

## Changed sections

| Section | Change | Why |
|---|---|---|
| Header, §0.10 (new), §27 (new) | Marks the revision as proposed; summary | So it isn't mistaken for the approved design |
| §2.1 | Log retention 14 → 3 days | 14 days outlasts the seven-day condition |
| §2.3 | Lifecycle for `sources/`, `transcripts/`, `work/` 7 → 5 days | A 7-day rule rounds up to midnight and removes asynchronously, so it can run past 7 days |
| §5.2 step 3 | `expires_at` now+7d → now+5d. **This is a behavior change** | Same reason; recipes become unavailable after 5 days |
| §6.1 | Test speakers are consenting non-family participants; the reference transcript is participant data | Non-family decision; retention |
| §12.5 | "Non-family participants" added to condition 1; pointer to §12.10. Conditions 2 and 3 unchanged | The user confirmed non-family only |
| §12.6 | Log retention 3 days; logs in deletion scope; no unsafe tracebacks; no identifier dimensions on metrics | Logs hold job IDs and content-derived codes |
| §12.9 | New periods; the undecided-clock text is replaced by a pointer to §12.10; lifecycle, TTL and log retention called backstops | One place defines retention |
| §12.10 (new) | Participants, data classes, `samples/`, clock, deadline, purge and checks, exemptions, gaps | The requested resolution |
| §13 | `samples/` holds synthetic fixtures only | Participant data can't stay in a public repository or past the deadline |
| §14.1 | Log groups 3 days | Matches §12.6 |
| §15 | Non-family cook, record from 16 Dec, rehearse the purge; backup video is participant data | A clip recorded on 12 Dec would have to be deleted on 19 Dec, during the event |
| §17.2 A1 | Non-family participants | Consistency |
| §17.3, §17.4 | New items to verify; deletion row updated | Nothing is tested |
| §18 | Item 9 extended with proposals P1–P6 | Approval needed |

## Not changed

No IAM permission, route, state, schema field or AWS service. No historical revision, `CLAUDE.md`, skill or agent. No application code or AWS resource. Unrelated open decisions, including job-token storage, stay open.

## Evidence

AWS documentation read on 2026-12-12 (not tested in any account):

- [CloudWatch Logs retention](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_PutRetentionPolicy.html): 3 is an allowed value; deletion typically takes up to 72 hours after expiry.
- [S3 lifecycle rules](https://docs.aws.amazon.com/AmazonS3/latest/userguide/intro-lifecycle-rules.html): expiry rounds up to the next midnight UTC; removal is asynchronous.
- [DynamoDB TTL](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html): items are deleted within a few days.
- [CloudTrail Event history](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/view-cloudtrail-events.html) and [Transcribe logging](https://docs.aws.amazon.com/transcribe/latest/dg/monitoring-transcribe-cloud-trail.html): 90 days; job name logged, S3 URIs blanked.
- [AI services opt-out](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_ai-opt-out.html): content may be stored for service improvement without it.
- [Bedrock invocation logging](https://docs.aws.amazon.com/bedrock/latest/userguide/model-invocation-logging.html) (off by default) and [data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html).

## Retention gaps that remain

1. Purge not written as commands, not rehearsed.
2. Transcribe job record retention not found; opt-out availability on the event account unknown.
3. Bedrock retention mode for the chosen models unknown.
4. CloudTrail history can't be deleted (proposed exemption).
5. Submission and judging dates unknown; may conflict with the deadline.
6. Consent record retention period not set.
7. Nothing enforces the deadline automatically: if the manual purge is missed, the backstops can run past seven days.
8. Log group, unhandled-error and backup behavior unverified.
