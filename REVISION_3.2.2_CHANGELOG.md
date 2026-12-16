# Andaaz Se: Revision 3.2.2 changelog

**From:** `DESIGN(3.2.1).md` · **To:** `DESIGN(3.2.2).md` · **Type:** one targeted correctness patch (transliteration of kept technique words). No change to the architecture, the recovery system, the servings decision, visual analysis or any other section. No application code.

## Problem

§6.3.1 rule 2 accepted a kept cook's word only if it was written in Latin script in the cited utterance. For a Devanagari transcript such as "गाजर को घी में धीमी आंच पर भूनते रहिए", a faithful *bhunte rahiye* was rejected. The only options left were falling back, or a more specific English technique, which was already forbidden.

## Changes

| Section | Change | Reason |
|---|---|---|
| Header, §0.6 (new) | Revision 3.2.2, and a one-row change table | Record of this revision |
| §6.3, check G-D | The allowed vocabulary for kept words is now "the exact token found in the cited utterance, or that token's fixed Latin rendering from the §6.3.1 table" | The vocabulary check has to accept exactly what rule 2 allows |
| §6.3.1, rule 2 | Two ways to keep the cook's word: **(a) verbatim** (the exact listed form in its own script, Latin or Devanagari) and **(b) table transliteration** (the single fixed Latin rendering of the exact Devanagari token found). Anything else falls back. | Closes the gap without allowing free transliteration |
| §6.3.1, new **retained-term transliteration table** and rules | Covers only the Devanagari forms of `bhun`, `sek`, `tadka`, `dum`, `chadha`. Code compares exactly (ignoring case only), not the model and not fuzzy matching. The exact inflection is required (भूनते रहिए → *bhunte rahiye* only). Spelling variants are listed explicitly, and normalization is the parser's. **No entry means no transliteration and a fallback.** Bare दम isn't mapped. No English technique may appear next to a kept word. | A minimal, deterministic and auditable mapping |
| §6.3.1, `retained_terms` | Each entry is now an object `{as_written, source_token, utterance, via: "verbatim" \| "table"}`. G30's expected value is updated to match. | Traceability to the exact original token |
| §6.3.1, `dum` lexicon row and table | Adds *dum pe rakh do* / दम पे रख दो | Consistency fix: test G44 (from 3.2.1) used this form, but the lexicon didn't list it |
| §6.3.1, tests | **G52–G58** added to the technique regression table | Required regression tests |
| §6.3.1, lexicon checks | **L6** (each Devanagari `retain` form has exactly one rendering, and the table covers only `retain` IDs); **L7** (no rendering is shared between IDs or equals an English technique or allowed form). L5 and the acceptance criteria now cover G28–G58 and L1–L7. | Keeps the table auditable |
| §9.4, field rules | Documents the new `retained_terms` object | The schema has to match §6.3.1 |
| §23 (new) | A short summary | Follows the document's convention |

## New regression tests (specified, not executed)

| ID | Validates | Transliteration permitted? | Falls back? |
|---|---|---|---|
| G52 | Devanagari-only utterance (गाजर भूनो → "*Bhuno* the carrots"), using the fixed table | Yes (table) | No |
| G53 | Exact token and inflection: भूनते रहिए allows only *bhunte rahiye*; *bhuno* is rejected; the continuous meaning is kept | Only the exact rendering | Yes for *bhuno*; no for *bhunte rahiye* |
| G54 | Latin Hinglish source: no re-spelling ("*Bhoono*" fails; G30 is the pass case) | Not applicable (verbatim only) | Yes |
| G55 | Mixed-script utterance (प्याज़ को bhuno, फिर tal lo): handled token by token; "Sauté…" rejected | Verbatim Latin token | No for the faithful version; yes for "Sauté" |
| G56 | Devanagari form with no table entry (भुनवा लीजिए): conservative fallback, no guessing a nearby form | No | Yes |
| G57 | A kept word with an English technique next to it ("*Seko* (toast)") is rejected; plain "*Seko* the roti" passes | Yes (table), but no gloss | Yes for the glossed versions |
| G58 | Keeping the Devanagari token verbatim ("भूनो the carrots") is allowed | Not needed (verbatim) | No |
| L6, L7 | The table's integrity: one-to-one, covers only `retain` IDs, no clash with English technique words | — | — |

## Consistency checks (done by reading and searching the document; no tests were executed)

- §6.3.1's table forms match the `retain` rows of the action lexicon. One gap was found and fixed (*dum pe rakh do*, used by G44).
- G28–G51 still hold. No existing test relied on a Latin-only rule for Devanagari input. G49 (a "Sauté" translation of गाजर भूनो is hidden) is consistent with G52.
- Evidence traceability is strengthened, not changed: every kept word links to `source_token` and `utterance`.
- A `diff` against `DESIGN(3.2.1).md` shows changes only in the sections listed above.

## Unresolved assumptions

- **The table covers the common inflections only.** Other forms fall back to the cook's words. That's safe but less readable, and new forms found in the demo clips need adding, each with a test.
- **The Latin renderings are a design choice**, a common informal Hinglish spelling, not a formal transliteration standard. A reader may expect a different spelling. That affects readability, not safety.
- **Transcription is assumed to produce standard Devanagari spellings** for these verbs. Unusual spellings won't match and will fall back.
