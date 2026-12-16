# Revision 3.2.7 changelog — retention and deletion

**Status: PROPOSED, NOT APPROVED.** `DESIGN(3.2.5).md` stays authoritative. `DESIGN(3.2.7).md` was made from the proposed `DESIGN(3.2.6).md`. Neither 3.2.6 nor its changelog was modified. Documentation only: nothing implemented, deployed, rehearsed or verified.

## 1. Findings in 3.2.6

1. The clock started at recording, but nothing said how that time is obtained or what happens if it's missing or passed.
2. `expires_at` counted from upload acceptance, so it could end after the recording deadline. Shortening it to 5 days was also a behavior change nobody had approved.
3. §2.1 said Bedrock stores nothing, contradicting §12.10.
4. CloudTrail was listed as one exemption, without saying that a job ID can be linked to a participant indirectly, or that Bedrock calls are recorded too.
5. The consent record had no defined duration, contents, storage or deletion proof.
6. The submission video counted as participant data, which conflicted with keeping a submission online.
7. The plan still copied participant material into places that outlive the deadline: saved samples (§15), new test rows from demo clips (§6.5) and the demo script (§19).
8. The runbook missed DynamoDB backup order, the thumbnail cache, sync versions, custom vocabularies, invocation logs and AI tool session files, and had no defined success evidence.

## 2. Approved decisions recorded (2026-12-12)

| Label | Decision |
|---|---|
| P1 | Consenting non-family participants only; only synthetic, non-personal fixtures in `samples/`; delete within seven days of the recording time |
| P2 (Option B) | Separate submission video with nothing from participants; no retention exception |
| P3 (Option C) | Consent evidence kept until judging and a defined dispute period end, then deleted |
| P4 | 5-day S3 lifecycle and 3-day logs as backstops; manual purge mandatory |
| D1 | Dispute period: 30 days from the day after winners are published; the rules' longer period if any |

The labels P1–P6 in 3.2.6 are retired. Approving these five decisions doesn't approve the rest of 3.2.7.

## 3. Modified sections

| Section | Change | Why |
|---|---|---|
| Header, §0.11 (new), §0.10 | Status; change table; 3.2.6 marked as superseded in part | Say what is current and what is history |
| §2.1 | Bedrock and log-retention rows | Finding 3; P4 |
| §2.3 | Lifecycle wording: approved backstop | P4 |
| §5.2 step 3 | `expires_at` back to `+7d`, as in 3.2.5 | Finding 2; behavior change moved to C1 |
| §6.1 | Non-family wording approved; results hold no participant words; clips in the one batch | P1 |
| §6.5 | New expressions become synthetic rows; reference check runs before the deadline | Finding 7 |
| §12.5 | Conditions: non-family approved, clock decided, consent exception | P1, P3 |
| §12.6 | 3 days approved; two behavior rules removed to C2 | P4; change control |
| §12.9 | `expires_at` 7 days with its limit stated; recording-time deadline | Findings 1, 2 |
| §12.10 | Rewritten: participants, consent text, public video, data classes, clock, access, backstops, Transcribe and Bedrock, CloudTrail, runbook, evidence, consent record, exemptions | Findings 1–8 |
| §12.11 (new) | Changes needing approval, not applied | Change control |
| §13, §14.1 | Comment and backstop wording | P1, P4 |
| §15 | Retention checks and rehearsal gate; synthetic saved samples; submission video from non-participant material | P1, P2, finding 7 |
| §17.2 | A1 wording approved | P1 |
| §17.3, §17.4 | New outstanding checks | Verification |
| §18 | Approved P1–P4 and D1; open D2–D6, C1, C2 | Decisions |
| §19 | Published demo script uses no participant material | P2 |
| §27, §28 (new) | 3.2.6 marked; 3.2.7 summary | History |

Not changed: IAM permissions, the `s3:ListBucket` trade-off, services, routes, states, schema, tests' expected results.

## 4. Unresolved decisions

| ID | Question | Proposal |
|---|---|---|
| D2 | What if there is no judging date | Long-stop 31 March 2027 |
| D3 | Non-participant person in the public video | Synthetic only until decided |
| D4 | Keep short phrases from participant speech | No |
| D5 | Exemptions besides the consent record | §12.10 table |
| D6 | Transcribe opt-out, Bedrock mode `none`, and what if impossible | Send no participant data until settled |
| C1 | Operator-set purge deadline that caps `expires_at` and media URLs | Recommended |
| C2 | Traceback and metric-dimension logging rules | Recommended |

Proposed wording also awaits approval: non-family definition, consent text, recording log, runbook, consent-record handling.

## 5. AWS verification outstanding

Nothing below has been run.

- AI services opt-out policy can be applied to this account.
- Allowed retention modes of each chosen model; effective mode in every Region, including cross-Region destinations; how retention behaves under cross-Region inference.
- Model invocation logging off.
- Transcribe job record retention; service-managed output deletion.
- DynamoDB point-in-time recovery and backups off; TTL timing.
- S3 lifecycle and log retention behavior; log groups that survive stack deletion.
- What the Lambda runtime logs for an unhandled error.
- No CloudTrail trail; who else can see an event-provided account.

Documentation read on 2026-12-12 (documentation, not testing):

- https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/model-invocation-logging.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/logging-using-cloudtrail.html
- https://docs.aws.amazon.com/awscloudtrail/latest/userguide/view-cloudtrail-events.html
- https://docs.aws.amazon.com/transcribe/latest/dg/monitoring-transcribe-cloud-trail.html
- https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_ai-opt-out.html
- https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/PointInTimeRecovery_Howitworks.html
- https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html
- https://docs.aws.amazon.com/AmazonS3/latest/userguide/intro-lifecycle-rules.html
- https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_PutRetentionPolicy.html

## 6. Implications if approved

- **Operations:** a recording log, a signed paper form, a rehearsal and a purge with evidence. AWS account settings (opt-out, retention mode) need the user's action.
- **Without C1:** the purge alone enforces the deadline, and a job older than about 5 days may answer with an error instead of `404` once lifecycle removes its recipe.
- **With C1:** one deployment parameter and small changes to acceptance, job creation and media URL lifetime.
- **Instruction files:** `CLAUDE.md`, the skills and agents still describe 3.2.5, including "clock undecided" and 14-day logs; the security checklist still says 7-day lifecycle and 14-day logs. They were not updated in this task. Update them after approval.

## 7. Limits of this revision

- It can't make the deletion complete: CloudTrail history lasts 90 days, and AWS-side retention is unconfirmed.
- `T0` is self-reported and can't be independently validated.
- The runbook has never been run.
- Event rules haven't been read, so the judging and dispute dates may need changing.
- No legal review; these are project rules.
