---
name: frontend-quality
description: Workflow for building and reviewing Andaaz Se's React and Vite page as approved in DESIGN_HACKATHON.md §7 and §11 - upload, progress and recipe views, evidence marks, amounts, errors, phone width and accessibility. Use for any frontend code or UI wording about evidence.
---

# Frontend quality

A screen that hides an uncertainty is a bug. Spec: `DESIGN_HACKATHON.md` §7 (page), §11 (API), §12.2 (recipe), §13 (messages). React, Vite, plain CSS, no state library; one page, three views. Nothing beyond §7: no accounts, editing, export, retry route, vision or AI-written instructions, and no English translation of the cook's sentences. Don't word the page to say Hinglish is supported or understood; it's experimental until AI-06 and EE-02 pass.

**Upload:** demo code typed each time, never stored; file, language (`en` / `hi_mixed`), a line of limits; required tick "This is a synthetic video, or I have permission to use it here." and "Speech is processed by AWS. The text of it is sent to Google." Open the file in a `<video>` first: refuse unreadable length, `videoWidth` 0, over 5 minutes or 100 MB. It's a help, not a control. Call `start` right after the upload succeeds.

**Job token:** `sessionStorage`, sent only as `Authorization: Bearer`; never in URLs, history or logs (§14.1). A reload continues; closing the tab ends the job.

**Progress:** poll 5 s after each answer; 15 s after a failure, `429` or `503`; say so after 1 minute without an answer; stop at **22 minutes** with *Check again* (up to 5 more minutes, never a new job). *Uploading → Listening to the cook → Writing the recipe → Ready*, "Keep this page open."

**Recipe:** §7.3 exactly, with both notes ("Organized by AI … English names are the AI's and aren't checked" or the fallback banner; "Automatic checks can miss a *don't* or an *if*. Follow the cook's words."). Legend 🗣 ✎ ⚙ ? ⚠, each with a word. Amounts: always with the cook's phrase; ranges from `value`–`value_max`; `vague` and `ambiguous` show the phrase, no number; show `size` as said. Step cards always show **Time · Heat · Done when** (`stated`, `maybe_missed` as "may have said this — check the words", `not_stated`). Play buttons seek one player to the sentence.

**Display rules (§7.4):** no number without the cook's phrase; *not stated* always visible; no sentence dropped; all text rendered as text, never HTML; readable on a phone and in Devanagari.

**States:** loading, plain error messages from §13 with "Start again", empty panels that say they're empty.

**Accessibility:** Devanagari-capable font with room for matras, about 375 px wide without sideways scrolling, large play targets, visible focus, text beside every symbol.

Checks: CF-03, CF-04, AW-04, AI-10, EE-01, FH-05, FH-07. Report their status honestly.
