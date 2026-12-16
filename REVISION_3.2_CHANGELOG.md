# Andaaz Se: Revision 3.2 changelog

**From:** `DESIGN(3.1).md` · **To:** `DESIGN(3.2).md` · **Type:** targeted corrections only (four issues). No change to the architecture, services or scope. No application code.

## 1. Frozen-object integrity

- **Problem:** revision 3.1 reused an existing `sources/{id}/video` if its metadata labels and size matched. That doesn't prove the bytes are the same.
- **Fix:**
  - At acceptance, `HeadObject(IfMatch=eTag, ChecksumMode=ENABLED)` reads the upload's S3 full-object checksum (CRC64NVME), which is stored in the conditional acceptance write as `upload_checksum`.
  - If S3 gives no checksum, a **fallback** runs under the freeze lease: one streaming SHA-256 read of the ETag-pinned upload.
  - The copy asks S3 for a checksum of the same algorithm.
  - A frozen copy is reused or recorded only if its **full-object checksum and its size match the reference**. Metadata labels must match too, but they're never enough on their own.
  - A mismatch, a missing or composite checksum, or a different algorithm → `SOURCE_MISMATCH` (with a reason). The copy is never reused or overwritten.
  - A transient error during the check → retry, never a pass.
- **Unchanged:** acceptance, the lease, idempotency, crash recovery, and never overwriting.
- **Sections:** §2.3, §2.4, §3.1, §4.1, §5.2, §5.4, §5.5 (F7 and F9 revised; F13–F17 new; new tests), §12.5, §12.6, §13, §14.4, §15, §16 D4, §17 (A8, A13, A14, the verify table).
- **Trade-offs and limits:**
  - **No downloads** in the primary path. The fallback costs one read of up to 500 MB (about 10–40 s, estimate, to be measured).
  - **CRC64NVME isn't cryptographic.** It catches accidental differences, but not a deliberately crafted collision. That's acceptable only because no outside party can write to `sources/` (A14). The fallback, SHA-256, is cryptographic.
  - The design **trusts S3's checksums**.
  - **Transcribe reads by key with no precondition.** That gap is unchanged and is stated in the document.

## 2. Three-state recovery status

- **Problem:** `recovery_delayed` was `false` when the heartbeat couldn't be read, which meant "unknown" was shown as "healthy".
- **Fix:**
  - `GET /jobs/{id}` returns `recovery: {status: healthy|delayed|unknown, reason, last_completed_at}`.
  - `healthy` only on a successful read of a valid heartbeat that is at most 300 s old.
  - `delayed` when the heartbeat is valid but stale.
  - `unknown` when the read fails or times out, the item is missing, the timestamp is invalid, or it's more than 60 s in the future. **`unknown` is never treated as `healthy`.**
  - A heartbeat problem never fails the request.
  - The UI shows nothing for `healthy`, an amber notice for `delayed`, and a neutral "can't confirm" notice for `unknown`. A missing or unexpected value is treated as `unknown`.
  - A `recover_jobs` run counts as completed only after its heartbeat write succeeds, which keeps the alarms and the UI consistent.
  - `job_api` logs and counts `unknown` results. No new alarm: the existing three don't depend on the heartbeat being readable.
- **Sections:** §2.4, §3.3, §4.6 (14), §4.7 (new rules, tests R1–R9, a new failure row), §10, §11, §13, §14.2, §14.4 (unknown-status check), §15 (the notices moved from the cut list to must-haves), §16 D14, §20 (superseded lines marked).
- **Trade-offs:** one strongly consistent `GetItem` per status poll, which was already the case. There's no alarm for `unknown` in the MVP; it's visible in logs and metrics only.

## 3. Instruction grounding

- **Problem:** a citation showed where a sentence came from, not that every action in it was said. For example, "Add milk, stir continuously, and cook it" could pass.
- **Fix** (all deterministic and lexicon-based; checks G-A to G-N):
  - **actions match exactly** the cook's words, with no extra actions, no dropped actions, and no generalizing or specializing;
  - **manner words** match the cook's;
  - a **closed vocabulary**: unknown words fail;
  - **negation, conditions and options** force the fallback (except the Hindi "until" construction *jab tak … na*);
  - **order** matches for actions and ingredients;
  - **at most 2 actions** per sentence;
  - ingredients must appear in the **cited** words;
  - completion **states** must match;
  - cited utterances must be **at or above the transcription-confidence threshold**;
  - the existing number, duration, heat and equipment checks still apply.

  A sentence that fails or can't be checked shows the **cook's own words**. **Translations go through the same checks** and are hidden if they fail. The optional Converse verifier **can only make results stricter**, so correctness doesn't depend on it. Instruction sentences can never cite frames.
- **Tests:** G1–G27 cover added actions (stirring, mixing, washing, covering, resting, an unlisted verb), changed actions, negation, conditions, options, dropped actions, order, manner, timing, heat, completion, vague sources, low transcription confidence, translations, mixing in visual content, and the verifier being off or disagreeing.
- **Sections:** §1, §6.2, §6.3 (rewritten), §8, §9.4 field rules, §11, §13, §15, §16 D15, §17.1, §17.2 A10, §18.
- **Trade-offs and limits:**
  - **More sentences will appear in the cook's words**, which is less polished but correct.
  - Lexical checks **can't prove meaning is fully preserved**. They miss which object an action applies to, a wrong lexicon entry, and transcription errors that read as valid words.
  - Mitigations: short sentences, matching order, tested lexicon entries, the confidence threshold, and the cook's words one tap away. The remaining risk is recorded in §17.1.

## 4. Servings

- **Problem:** the parser said serving counts went into a `servings` field that the schema didn't have.
- **Fix (the simpler option):** working out servings for the whole recipe is **deferred until after the MVP**.
  - The parser returns `none` with `reason: serving_count` and produces no field.
  - The schema has no `servings` field. This is stated explicitly.
  - The serving utterance stays in the transcript, word for word.
  - The example gap "Number of servings never mentioned" was replaced, because the system doesn't look for servings and can't claim they're absent.
  - A possible post-MVP shape is described but isn't part of schema version 4.
- **Sections:** §6.4, §6.5 (N8), §9.1, §18.

## Unresolved issues

- **A13, which the integrity design depends on (verify on Day 1):**
  - S3 applies default full-object CRC64NVME checksums to presigned-POST uploads;
  - `HeadObject` with checksum mode returns them;
  - `CopyObject` stores a full-object checksum of the requested algorithm.

  If this fails, every freeze fails safely as `SOURCE_MISMATCH`, which blocks progress, and the post-MVP "verify mode" (streaming SHA-256 of both objects) would be needed.
- **The limits of grounding** (above) are reduced, not removed.
- **Earlier (verify) items are still open:** Function URLs, Bedrock access and quotas, EventBridge Scheduler, CloudWatch EMF and missing-data handling, the SNS policy, Transcribe Hinglish, and ffprobe over HTTPS.
- **Decisions awaiting approval:** §18 items 11–16.

## Ready to freeze for implementation planning?

**Not yet.** All four corrections are in, and no conflicting statements remain outside the historical §20, where superseded lines are marked. Freezing should wait for:
- the A13 checksum check;
- the account and event-rule checks in §17.3;
- your decisions in §18.
