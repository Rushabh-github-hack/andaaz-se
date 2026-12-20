---
name: session-handoff
description: Creates or updates HANDOFF.md at the project root so the next Andaaz Se session can continue - status against DESIGN_HACKATHON.md §18, files changed, tests executed, decisions, open items and the next task. Use at the end of a substantial session or when asked for a handoff.
---

# Session handoff

`HANDOFF.md` is a **snapshot of now**, under about 80 lines, not a diary or a copy of the design.

First gather facts: files actually changed; which tests were implemented and which executed, with command and result; position against §18 and the gates; decisions the user made; *(verify)* items touched and contradictions found.

Replace each section (don't append duplicates) and add one session-log line:

```markdown
# Andaaz Se handoff
Last updated: <date time, IST> · Plan day: <day, gate>

## Status
## Done this session
## Files created or modified
## Tests
- Implemented:
- Executed: <command> → <result> | none executed
## Open issues
## Decisions
## To verify
- <item> (design §) · <checklist ID>
## Next task
<one, with its section and test IDs>
## Commands and environment (no secrets)
## Session log
```

Use the status words exactly: specified, proposed, approved, implemented, executed, verified. List research proposals (A1, B1, B2, B3, C1–C3, E1, E2, Q1) and open decisions as **proposed/open**, never as done or approved. Don't mark AI-06 or AI-07 as run without a recorded run.

Rules: no secrets, tokens, demo code, account IDs, ARNs, emails or transcript text (the file may be public). Don't call cleanup done without SP-08 evidence. "Executed" only with the result you saw. One next task.
