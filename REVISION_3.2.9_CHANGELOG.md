# Revision 3.2.9 changelog: no participant recordings, per-video retention, event rules

- **Previous revision:** `DESIGN(3.2.8).md` (proposed, never approved as a whole)
- **New revision:** `DESIGN(3.2.9).md`
- **Status: PROPOSED.** `DESIGN(3.2.5).md` stays authoritative until the user approves 3.2.9. Creating it doesn't authorize implementation.
- Documentation only. No code, infrastructure, IAM policy or AWS resource was changed, and no AWS command was run.

## 1. Decision register

| ID | Decision | Final status |
|---|---|---|
| U1 | Seven-day clock starts when the video file is obtained; an earlier permission deadline wins | Approved |
| U2 | AWS retention checks apply to external-video content; unverified means not sent | Approved; checks not done |
| U3 | Minimal permission record; 30 days after winners are published; 31 March 2027 long-stop | Approved |
| U4 | Workers stop at `PURGE_DEADLINE`; parameter mandatory, fails closed; PD8, PD9 | Approved; not written or tested |
| U5 | No source-derived results kept after the deadline | Approved |
| U6 | Common cooking words may enter the lexicon; no source speech | Approved |
| U7 | Consent-form destruction | Not applicable |
| U8 | Participant data in a live demonstration | Not applicable. Public video: synthetic material only (narrowed 2026-12-12) |
| U9 | §12.10 procedures, with participant ones removed | Approved as adjusted |
| U10 | Read and check the official rules | Read; unstated items unresolved |

## 2. Participant-recording procedures removed or marked not applicable

| Procedure in 3.2.8 | In 3.2.9 |
|---|---|
| Participant recordings as a test input | Removed; no recordings are collected from family or non-family people |
| Non-family definition and recruitment (P1) | Removed |
| Participant consent text (8 points) | Removed |
| Consent record: signed paper form, storage, access, shredding, proof (P3, U7) | Removed. A separate permission record for external videos replaces it (U3) |
| Recording log and capture of the recording time | Removed. An acquisition record for each video file replaces it |
| Comparing the phone's file metadata with the log | Removed |
| One recording batch and the earliest recording time | Removed; each video has its own deadline |
| Upload within 24 hours of recording | Removed as a participant rule. A *proposed* 24-hour upload guideline after obtaining a file remains |
| Participant data in a live demonstration (U8) | Removed |
| Recording-phone purge step (original, "recently deleted", cloud photo backup) | Replaced by the way the file arrived (mail or message attachment, shared copy, other device) |
| Demo cook and participant clips in the Hinglish experiment | Replaced by authorized external videos and synthetic material |
| "Copies participants hold" exemption | Now copies third parties hold independently |
| Keeping the result of the reference-transcript check | Removed for external transcripts (U5) |

## 3. Other changes

| Section | Change |
|---|---|
| Header, §0.12 heading, §0.13 (new), §29 heading, §30 (new) | Revision bookkeeping |
| §4.2, §4.4 | Worker cutoff notes now approved |
| §6.1, §6.5 | External and synthetic test inputs; results handling; synthetic reference transcript; experiment ordering |
| §7.6, §18 item 10 | The rules state no required framework |
| §12.5, §12.8, §12.9 | Demo-data conditions and lifecycle wording |
| §12.10 | Rewritten: two input types, permission record, acquisition record, per-video deadlines, one-cutoff rule, per-video purge with selective delete, rehearsal with two synthetic "videos", exemptions |
| §12.6, §12.11 | Mandatory parameter set to the earliest cutoff; check before each call and write; in-flight calls stated |
| §13, §15, §17, §18, §19 | Layout comment, event rules table, plan, risks, decisions, demo under three minutes |

Additions that go beyond the decision text, for review: the earliest-cutoff rule (needed because there's one parameter and several deadlines); "less than 24 hours left, don't upload"; getting another copy doesn't restart a clock *(proposed)*; synthetic material only in published items (first proposed as an interim rule, then decided by the user on 2026-12-12); removal of the channel name used as an example in 3.2.8.

## 4. Unresolved issues

**Event rules**
- **O1.** Entry is limited to university students in India, 18+, verified on AWS Builder Center **before 17 Dec, 8 AM IST**. **Answered 2026-12-12:** the user confirmed being verified.
- **O7.** The rules allow planning beforehand but disqualify projects begun earlier and histories that don't match the event dates. Whether these design documents may be in the public repository isn't stated.
- **O8.** Not stated: judging and winner dates, claim or dispute windows, retention duties, whether the repository or deployment must stay up, AWS account ownership. No longer retention period is stated, so no conflict was found on that point.

**Conflicts and design choices**
- **O2. Decided 2026-12-12:** synthetic material only in published items.
- **O3.** One cutoff blocks all processing when the first video reaches it; per-job deadlines need a schema change.
- **O4.** Keeping the `none` value.
- **O5.** Keeping the chosen Transcribe setting's name.
- **O6.** Keeping the creator's permission message.
- **O9.** How synthetic speech and footage are made.
- The purge rehearsal needs a deployed stack, so external clips can't reach Transcribe early on Day 1.
- No creator has been asked, and no video obtained.

**AWS verification (all outstanding):** Transcribe opt-out and job retention; Bedrock retention modes, inference-profile Regions and invocation logging; S3 versioning; DynamoDB backups; Lambda error logging; A13 checksums and the other §17.3–§17.4 rows; the purge runbook; PD1–PD9 and PL1–PL2.

The earlier §18 items (1–8 and 10–16) are still open.

## 5. Sources read on 2026-12-12

Through a page-fetch tool that returned quotations:
- https://www.wemakedevs.org/aws/winter
- https://www.wemakedevs.org/aws/winter/rules (last updated 8 December 2026)
- https://www.wemakedevs.org/aws/rules (last updated 8 December 2026)
- https://www.wemakedevs.org/terms and https://www.wemakedevs.org/privacy (last updated 1 December 2026)

The YouTube, Creative Commons and AWS pages are those listed in `REVISION_3.2.8_CHANGELOG.md` §4 and `REVISION_3.2.7_CHANGELOG.md` §5; they weren't re-read.

## 6. Consistency review

- Text search of 3.2.9 for participant, consent, non-family and recording-log wording: in the current requirements it appears only to say such material isn't collected or doesn't apply (§0.13, §12.5, §12.10, §18). The other hits are in history sections (§0.9–§0.12, §20, §27–§29), which §0.13 marks as not applying, and in Mermaid `participant` keywords.
- **The design no longer requires any participant recording.**
- File hashes before and after: only `DESIGN(3.2.9).md` and this changelog are new. Earlier design files, changelogs, `CLAUDE.md`, skills and agents are unchanged.
- The whole document wasn't re-read line by line after editing.

## 7. Stale outside this revision (not edited, as instructed)

`CLAUDE.md` §6 and §9, the skills and agents, and `PRD for AWS.txt` still describe 3.2.5: consenting test videos recorded with the cook's permission, an open clock start, and unread event rules.
