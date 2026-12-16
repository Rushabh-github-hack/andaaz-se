---
name: project-guardrails
description: Scope and consistency check for Andaaz Se. Use before any substantial work (writing or changing code, infrastructure, prompts, tests, the design or the plan), and whenever a request might go beyond DESIGN_HACKATHON.md, come before the event opens, change the architecture or rely on an unverified assumption.
---

# Project guardrails

Run this before substantial work. It stops the two expensive mistakes of a solo four-day build: building the wrong thing, and claiming something works when it doesn't.

## Step 1: may code be written now?

`CLAUDE.md` §2. No application code, template, script or test code before **17 December 2026, 8 AM IST** (check the clock) or before the user says to implement. After that, implement the approved design without asking before each ordinary step.

## Step 2: find the design basis

`DESIGN_HACKATHON.md` is the design. `HACKATHON_TEST_CHECKLIST.md` defines done. Every other `DESIGN*` file is history.

| Topic | Section |
|---|---|
| Scope, what's not built | §2, §3, §19 |
| Architecture, states, services | §4–§6 |
| Page | §7 |
| `api`, `build_recipe`, numbers, upload copy, transcript, ownership, waiting | §8.1–§8.7 |
| Gemini, sentences, request, checks V1–V11, amounts, fallback, "don't", names | §9 |
| Data flow, API, data, errors | §10–§13 |
| Security, permissions, videos, retention, logs | §14 |
| Deployment and who may do what | §15 |
| Cost, testing, schedule, limitations, acceptance | §16–§18, §20, §21 |
| Open decisions | Appendix B |

If no section covers the work, it's **outside the design**. Don't fill the gap silently.

## Step 3: classify the change

| Class | What to do |
|---|---|
| Implements the design as written | Proceed |
| Fills a small detail (a helper name, layout) | Choose the simplest; mention it |
| Uses an *(estimate)* value | Use it; change only with evidence |
| Answers an open decision (Appendix B) | Ask the user |
| Changes architecture or a rule (`CLAUDE.md` §4) | **Stop.** Explain and get approval. Then edit the design (and checklist) **in place** plus a changelog entry. No new design version |
| Invents product behavior | Don't build it |

## Step 4: protect the priorities

- Order and gates: §18. **Never cut** list: §18.
- Solo workflow. No reviews by others or pull-request ceremony. Work directly; agents only if the user asks.
- Videos: synthetic or licensed only. No family or private recordings (§14.5). Cleanup 22 December (SP-08), not done until checked.

## Step 5: say what you know

- AWS or Google behavior: official page read now, or a test you ran; otherwise *(verify)* with the test ID.
- Status words: specified, implemented, executed; PASS, FAIL, BLOCKED, NOT RUN, NOT APPLICABLE.
- Open items go in your reply and in `HANDOFF.md`.
