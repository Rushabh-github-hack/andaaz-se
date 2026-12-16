# Andaaz Se: Revision 3.2.1 changelog

**From:** `DESIGN(3.2).md` · **To:** `DESIGN(3.2.1).md` · **Type:** two narrow corrections. No change to the architecture, services, scope or requirements. No 3.2 safeguard or test was removed. No application or infrastructure code.

## A. Cooking-technique synonym ambiguity

| Section | Change | Reason |
|---|---|---|
| §0.5 (new) | A change table for 3.2.1 | Record of this revision |
| §6.3, check G-A | The example "*sauté / roast* → `bhun`" is replaced. Each word maps to exactly one ID. *bhuno* has no English form. Generalizing and specializing are spelled out (bhuno → sauté or roast fails; deep fry → fry fails). | The 3.2 example merged two different techniques into one ID, so a translation could be more specific than the cook was |
| §6.3, check G-D | The allowed vocabulary includes the cook's own words for `retain` actions, only when found in the cited utterance | So an ambiguous verb can be kept rather than translated |
| §6.3, examples | The acceptable rewrites for "…गाजर भूनो" and "Pehle kaju bhun lo" now keep *bhuno* / *bhun*. "sauté the carrots" and "roast the cashews" moved to the unacceptable column. | Those examples showed exactly the unsafe mapping |
| §6.3.1 (new) | The four lexicon rules; the **MVP action lexicon table** with reliable, `retain` and uncertain status and notes; detection rules; the `retained_terms` output | Keeps the techniques distinct and records uncertain mappings |
| §6.3.1 tests | **G28–G51**: sauté vs roast (G28–G32), fry vs shallow-fry vs deep-fry (G33–G38), roast vs bake (G39–G42), Hindi verbs with several meanings (G43–G46), ambiguous wording keeping the original (G47–G48), translations not introducing a method (G49–G51). **L1–L5**: checks on the lexicon data file. | The regression tests that were asked for |
| §9.2 example | `u15`'s translation "Keep sautéing…" is now `null`, with `translation_status: "hidden"` and the reason `ambiguous_action_rendered:bhun` | The 3.2 example itself broke the new rule |
| §9.4 field rules | Documents `retained_terms` and hidden translations | The schema has to match §6.3.1 |
| §11 step card | Retained words are shown in italics, labelled "cook's word", with no English technique substituted | Shows clearly that the cook's wording was kept |
| §17.1 risk row | The lexicon risk is narrowed to the entries marked reliable | Reflects the more conservative lexicon |

## B. Recovery-status naming

| Section | Change | Reason |
|---|---|---|
| §4.7, item 4 | Adds a **Naming** paragraph. The single public representation is `recovery.status` / `recovery.reason` / `recovery.last_completed_at`. `recovery_status` and `recovery_reason` are documented as flat **log keys only**. No boolean recovery field exists. The table headers use `recovery.status`. | Active text mixed `recovery_status` and `recovery.status` |
| §4.7, tests | **R10**: the API contract has the `recovery` object and no `recovery_delayed` key. **R11**: a missing, `null` or unexpected status → `unknown`. **R12**: an old-style `recovery_delayed` boolean is ignored → `unknown`. | Backend, frontend and tests agree, and `unknown` is never treated as `healthy` |
| §0.4, §2.4, §3.3, §4.6, §4.7 (items 4 and 5) | `recovery_status = …` changed to `recovery.status = "…"` | Consistent naming |
| §10 | States that `recovery` is the only public representation, and that the historical `recovery_delayed` isn't returned | API contract clarity |
| §11 | The frontend reads `recovery.status`. A missing `recovery` object or other recovery fields (including `recovery_delayed`) are ignored → `unknown`. | Frontend consumption |
| §12.6 | The log keys are named, and documented as mirroring the API fields | The internal names differ only where documented |

Left unchanged on purpose, as clearly historical: §20, where `recovery_delayed` is marked **[superseded in 3.2]**; the 3.2 descriptions in §0.4 and §21; and `REVISION_3.2_CHANGELOG.md`, which describes the 3.1 boolean as the problem that was fixed.

## C. Other

| Section | Change | Reason |
|---|---|---|
| Header | Revision 3.2.1 | — |
| §22 (new) | A short summary and two **open questions** (allowing listed generalizations; Hindi verbs inside English sentences in the UI) | These are product decisions, so they're not made here |

## Verification done for this revision (document level only)

- A `diff` of `DESIGN(3.2).md` against `DESIGN(3.2.1).md` shows changes only in the sections listed above.
- A search for `recovery_delayed` finds it only in marked-historical or "superseded" text, in R12's test input, and in the naming note. `recovery_status` appears only as a documented log key.
- A search for English technique words found no remaining place where a Hindi verb maps to *sauté*, *roast*, *bake*, *toast*, *deep-fry* or *shallow-fry*.
- **The tests G28–G51, L1–L5 and R10–R12 are specified, not run.** No code exists yet.

## Unresolved

- The two open questions in §22.
- Everything still open from 3.2 is unchanged: A13 (S3 checksums), the §17.3 checks, and the decisions in §18.
