---
name: recipe-evidence-pipeline
description: Core product workflow for Andaaz Se - Transcribe output, sentences, the Gemini request, code checks V1-V11, spoken amounts (Hindi, Hinglish, English), "don't"/"if"/"or" marking, ingredient names, the fallback and the recipe data, as approved in DESIGN_HACKATHON.md §9 and §12. Use whenever work touches how the cook's words become recipe content, including prompts, fixtures, demo data and UI wording about evidence.
---

# Recipe evidence pipeline

**Nothing the cook didn't say.** Source: `DESIGN_HACKATHON.md` §9, §12.2. Speech only: no vision, no AI-written instructions, no translation of sentences. Keep apart: recognition (Transcribe), organization (code + Gemini pointing at IDs), translation (not done for instruction sentences). The cook's sentences stay as heard, Devanagari spellings of English words included. English step text would be a design change (Q-01), not a bug to fix.

## The path

1. **Sentences** (§9.2): split at `.` `?` `!` `।`, pauses of 1.5 s, and over 30 words; join tiny pieces. IDs `u1`, `u2`…; exact text; times copied from words; lowest confidence. No word lost, added or changed; the transcript file is untouched. **Decision D-10 (19 Dec): this Python splitting stays; Gemini sentence segmentation is not approved; don't change the segmentation constants.**
2. **Request** (§9.3): one Gemini call, `store: false`, numbered sentences only, the schema given. A second only after timeout, 408/429/5xx, or a failed V1 or V2. The model, its schema and the field names are unproven until AI-01 passes.
3. **Checks** (§9.4): V1–V2 drop the whole answer. V3–V5 drop an item. `heard` and `amount_heard` are exact copies at word boundaries. V6 "don't/if/or"; V7 confidence under 0.6; V8 shared amounts; V9 what the model missed; V10 leftover sentences; V11 names with no numbers, units, time or heat words.
4. **Amounts** (§9.5): fixed rules only. The model never decides a number. Output `status`, `reason`, `heard`, `value`, `value_max`, `unit`, `size`. `value` is a text fraction. Never NFKC. No similarity matching. Unclear means `ambiguous` with the cook's phrase and no number.
5. **Fallback** (§9.6): timed steps in the cook's words, no ingredient list, labelled.
6. **Names** (§9.10): the cook's word first; `name_en` marked "AI's name, not checked" unless it's the same word.

## Amount test data

Until D2.3: Appendix D of `RESEARCH_ISSUES_1-4.md`. Then `backend/tests/fixtures/amounts.json`, copied unchanged, is the only copy. `must` rows give exactly the listed result; others may only say `ambiguous`. A new spelling found in AI-07 is added with a row. Don't edit an expected result to make code pass.

## "Don't", "if", "or" (§9.9)

A word list, not understanding. A marked sentence gives nothing to the normal list, stays in its step word for word with ⚠ and appears under *Please check*. *Jab tak … na* and *until* are end points. Known misses ("paani rehne do") stay documented.

## Kinds of information

| Kind | Where | Mark |
|---|---|---|
| Said by the cook | sentence text, `heard` | 🗣 |
| Chosen or translated by AI | grouping, `name_en` | ✎ |
| Worked out by code | amounts, times of sentences | ⚙ |
| Missing | `not_stated` | ? |
| Needs checking | `check`, `please_check` | ⚠ |

## Hinglish: experimental, and proposals are not approvals

- Multi-language identification is a recognition setting. It doesn't translate and doesn't promise accuracy. Production keeps its current setting until AI-07 is reviewed and the user approves (proposal A1).
- **Keep the 0.6 threshold and every check as they are.** Never lower or relax one to show more amounts. Don't add a spelling, a transliteration mapping or an amount-to-ingredient rule because a model or a reading of a transcript suggests it. Only human-verified references plus the user's approval can justify one (C1–C3 are on hold).
- Gemini fixes B1 (retry) and B2 (`name_en` wording) are proposed, not approved, and are not ASR improvements. Don't use them to explain or judge recognition.
- Judge any change by the method in `EVALUATION_METHODOLOGY.md` (proposed): ASR and recipe evaluated apart; a wrong ingredient–quantity pairing is a critical error; `DONE` or a `completed` answer proves nothing; English C1 stays the regression baseline.
- Run A's fallback reason is unknown. Don't state one.

## Data and demo rules

Synthetic or licensed videos only; no family or private recordings (§14.5). Fixtures use the checklist's example sentences or your own synthetic text; never present invented speech as a real cook's. Don't send real-user data to Gemini.

## Self-check

- [ ] No invented fact in code, prompt or fixture.
- [ ] Text and times come from the transcript, by code.
- [ ] Every model item passed the checks.
- [ ] No number on a vague or unclear amount.
- [ ] No instruction text written by AI.
- [ ] Tests AI-02 to AI-04, AI-09, AI-10, CF-02 updated; status stated honestly.
