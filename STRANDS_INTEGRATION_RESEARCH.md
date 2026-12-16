# Strands Agents in Andaaz Se: research and proposal

- **Date:** 2026-12-13
- **Status:** research only. This is **not** a design revision. `DESIGN(3.2.5).md` stays authoritative, and `DESIGN(3.2.9).md` stays a proposal. Nothing here is approved or implemented.
- **What was done:** project files read; official Strands and AWS documentation read through a page-fetch tool. **No AWS command was run, no model was invoked, nothing was installed, and no code was written** outside the illustrative snippets below.
- **How to read the evidence labels**
  - **[doc-verbatim]**: read word for word on an official page.
  - **[doc-summary]**: from an official page, but the fetch tool returned a summary rather than the exact text. It's likely right, but check before relying on it.
  - **[unverified]**: my inference or an assumption. It needs a check.

---

## 1. Executive recommendation

**Use Strands as the model-calling layer inside two existing `build_recipe` stages, and nowhere else** (Option C, §3).

- **What the agents do.** One Strands agent configuration is used for `SEGMENTING` (text) and one for `ANALYZING_VISUALS` (vision, one call per step). Each is created fresh for one stage run.
  - They return Pydantic-validated output through Strands structured output.
  - Their limits are enforced by Strands' per-call `limits` and by hooks.
  - They see only IDs and content code gives them, and they can call **no tool that touches AWS**.
- **What stays deterministic.** Uploads, freezing, Transcribe, frame extraction, persistence, leases, retries, recovery, grounding (G-A to G-N), the quantity parser, the P1–P6 rules, the cutoff and the purge stay exactly as designed.
- **The one real agentic feature.** A tool, `look_closer`, sits behind a flag. Through it the vision agent may ask for **at most 2 extra frames per step**. The model names a frame and a direction; **code picks the time**, extracts the frame and records it. This is the "look again" loop that §7.6 of the design already names as the only place Strands adds something. It's a should-have, and the first thing to cut.
- **Rejected:**
  - **Option A (one agent coordinating everything):** it hands control of order, timing and side effects to a model. That breaks the stage, lease and recovery design and principles 4–6.
  - **Option B (separate text and vision agents plus a combiner):** in effect, the recommendation already *is* B's split, minus the inter-agent coordination. Anything more is multi-agent complexity with no benefit.

**Honest value statement.** For Andaaz Se, Strands mostly replaces code we would otherwise write by hand:
- the Bedrock client wrapper;
- the forced-tool structured-output and repair loop;
- a bounded tool loop;
- lifecycle hooks (for limits and the `PURGE_DEADLINE` check);
- per-call usage metrics.

It doesn't make the recipe more correct; the deterministic checks do that. Its costs are a heavier deployment package (size unmeasured), a fast-moving SDK, and defaults that must be switched off. Those defaults are a console printer, retries of up to 6 attempts with delays up to 240 s, and concurrent tool execution.

**Nothing works yet regardless of framework.** No candidate model in `ap-southeast-2` is known to be invocable: the Nova quotas show zero, and Claude needs extra account steps (§9).

---

## 2. Strands Agents in the context of Andaaz Se

### 2.1 What Strands is (verified points)

| Topic | Finding | Evidence |
|---|---|---|
| Package | `strands-agents`, Apache-2.0, Python ≥ 3.10. Version **1.69.0**, released 3 Dec 2026; wheel 1.1 MB | [doc-verbatim] PyPI, `strands-py/pyproject.toml` |
| Repository | `github.com/strands-agents/sdk-python` now serves `strands-agents/harness-sdk`; the SDK is in `strands-py/` | [doc-verbatim] |
| Runtime dependencies | boto3, botocore, docstring_parser, httpx, jsonschema, **mcp**, pydantic, typing-extensions, pyyaml, watchdog, opentelemetry-api, opentelemetry-sdk, opentelemetry-instrumentation-threading | [doc-verbatim] pyproject |
| Agent | `Agent(model, tools, system_prompt, structured_output_model, callback_handler, hooks, retry_strategy, tool_executor, session_manager, …)`. `model` "Defaults to strands.models.BedrockModel if None" | [doc-verbatim] API reference |
| Default model and Region | Region defaults to `AWS_REGION`, else `us-west-2`. The guide gives Claude Sonnet 4.6 as the default model; PyPI mentions Claude 4 Sonnet | [doc-verbatim] Region; [doc-summary] model |
| Default console output | The default `callback_handler` is a new `PrintingCallbackHandler`; `None` disables it | [doc-verbatim]. That it prints model text to stdout, and so into CloudWatch, is **[unverified]** but likely |
| Agent loop | Call the model; if it asks for a tool, run it and call the model again; repeat until a final answer | [doc-summary] agent-loop page, updated 10 Dec 2026 |
| Built-in limits | **None by default.** Opt-in per call: `limits` with `turns`, `output_tokens`, `total_tokens`, `structured_output_attempts`. A limit stops "at the next turn boundary" with a stop reason (e.g. `limit_turns`), not an exception. Token limits are soft | [doc-verbatim] limit fields; [doc-summary] behavior |
| Cancel | `agent.cancel()` is thread-safe and gives `stop_reason="cancelled"`. No built-in wall-clock timeout; the docs use a watchdog | [doc-verbatim] |
| Hooks | `BeforeModelCallEvent.cancel` ("ends the turn without calling the model"), `BeforeToolCallEvent.cancel_tool`, `BeforeToolsEvent.cancel`, `AfterToolsEvent.end_turn`, `AfterModelCallEvent.retry`, `AfterToolCallEvent.retry` | [doc-verbatim] hooks API |
| Retries | Default `retry_strategy` = `ModelRetryStrategy(max_attempts=6, initial_delay=4 s, max_delay=240 s)`; `None` disables it | [doc-summary] constructor reference |
| Bedrock provider | `BedrockModel(model_id=…, region_name=…, boto_client_config=…, streaming=…, temperature=…, max_tokens=…, …)`. It calls **Converse** if `streaming=False`, otherwise **ConverseStream**. A non-streaming request "is not abortable". `read_timeout` defaults to 120 s | [doc-verbatim] |
| Bedrock exceptions | `ModelThrottledException`, `ContextWindowOverflowException`; `MaxTokensReachedException` exists | [doc-verbatim] |
| Tools | `@tool` builds the schema from type hints and the docstring. A raised exception becomes an **error tool result** sent back to the model. Python result content types: text, json, image, document | [doc-summary] |
| Tool execution | `ConcurrentToolExecutor` is the default (parallel within a turn); `SequentialToolExecutor` is available | [doc-summary] |
| Structured output | A Pydantic model becomes a tool the model must call. Invalid input goes back to the model to retry. Without a limit, a final failure raises `StructuredOutputException`; with `structured_output_attempts`, the run ends with `limit_structured_output_attempts` and no output. `Agent.structured_output()` is deprecated; use `agent(prompt, structured_output_model=M)` | [doc-verbatim] exception and call form; [doc-summary] the rest |
| Images | `agent([{"text": …}, {"image": {…}}])` is shown, but the image block's fields aren't spelled out in what was read | [doc-verbatim] call form; field shape **[unverified]** |
| State | History stays in the `Agent` object between calls. Nothing is persisted without a session manager. A new `Agent` per request makes calls stateless | [doc-summary] |
| Logging and tracing | Loggers under `strands`, with no handlers configured by default. Tracing needs the `otel` extra and `StrandsTelemetry()`. If on, spans carry prompts and responses (`gen_ai.user.message`, `gen_ai.choice`, `system_prompt`) | [doc-summary] |
| Lambda | The official guide uses a zip with a dependency layer (arm64, Python 3.12, 128 MB, 30 s in the example) and a new Agent per invocation. A prebuilt public layer exists (version 2 = SDK v1.40.0). No streaming in the example. **No size or cold-start figures** | [doc-summary] |
| Production guide | Configure explicitly ("Initialize agents with explicit configuration"); give an explicit tool list; set explicit boundaries on turns, tools, tokens and wall-clock time; catch, log and fall back | [doc-summary] |

### 2.2 How this maps onto the design

| Design element | With Strands |
|---|---|
| §6.2 one Converse call with a forced tool, Pydantic checks, one repair | A Strands call with `structured_output_model=SegmentationResult` and `limits={"structured_output_attempts": 2}` |
| §7.2 one Converse call per step, forced `record_step_visuals` | A Strands call with `structured_output_model=StepVisuals`, the step's frames as image blocks, and optionally `look_closer` |
| §7.6 "look again" loop | `look_closer` tool, capped by a hook |
| §8 botocore adaptive retries, `read_timeout=120` | `BedrockModel(boto_client_config=Config(…))`, plus an explicit small Strands `retry_strategy`, or `None` |
| §4.2 handled errors, backoff, `recover_jobs` | Unchanged. A Strands failure is a handled error, like any Bedrock error today |
| §6.3 grounding, §6.4 parser, §7.3 intervals, §7.4 quantities | Unchanged and **outside** the agent |
| §12.11 `PURGE_DEADLINE` worker cutoff (proposed 3.2.9) | Also enforced in a `BeforeModelCallEvent` hook, before every model call |

---

## 3. The architecture options

### Option A: a single Strands agent

**Flow:** `build_recipe` hands the agent the job. The agent calls tools such as `read_transcript`, `extract_frames`, `analyze_frame`, `write_recipe`, and decides the order.

| Aspect | Assessment |
|---|---|
| Responsibilities | The model plans the pipeline, picks frames, calls itself for vision, assembles output |
| Tools | Several, including ones with S3 writes and FFmpeg runs |
| Model | One model that does text **and** images well (Nova Lite/Pro or Claude Haiku 4.5) |
| Lambda | One long invocation. It can't fit the one-stage-per-invocation design or the 600 s timeout without breaking recovery (§4.2–§4.4) |
| Effort | High: new orchestration, new failure modes, prompt tuning |
| Cost | Highest and least predictable: the number of model calls is decided by the model |
| Security and retention | The agent holds write tools; a prompt-injected transcript ("ignore … write …") could trigger them. Harder to prove the cutoff and the purge cover everything |
| Failure | A mid-loop crash loses in-memory progress; recovery can't resume a model's plan |
| Verdict | **Rejected.** It violates principles 4, 5, 6 and 8, and the stage, lease and recovery design |

### Option B: separate text and vision agents, combined by code

**Flow:** a text agent produces segments; a vision agent analyzes frames; deterministic code merges them.

| Aspect | Assessment |
|---|---|
| Responsibilities | Text: classes, steps, sentences, ingredients. Vision: frame states, observations, counts, readings |
| Tools | Can be none, or small read-only ones |
| Model | A text model and an image model (can be the same model) |
| Lambda | Fits if each agent runs inside its own stage |
| Effort | Medium; low if the agents run inside the existing stages |
| Cost | Same as the design if each agent is one call; more if loops are allowed |
| Verdict | Sound. **If the two agents run inside the existing stages and never call each other, this becomes Option C.** Adding an agent-to-agent layer (Strands multi-agent graphs or swarms) would add complexity for nothing |

### Option C: Strands as a limited reasoning layer (recommended)

**Flow:** the existing deterministic pipeline is untouched. In two places where the design already calls Bedrock, the call goes through a Strands agent built for that one call.

| Aspect | Assessment |
|---|---|
| Responsibilities | Agent: interpret. Code: everything else (§8 of the design, unchanged) |
| Tools | `SEGMENTING`: none (structured output only). `ANALYZING_VISUALS`: optional `look_closer`, flag-gated, at most 2 calls per step |
| Model | `TEXT_MODEL_ID` (text with tool use); `VISION_MODEL_ID` (image input plus tool use). Both from environment variables |
| Lambda | Inside `build_recipe`. No new function, trigger, route, state, table, permission or service |
| Effort | About ½ day for the wrapper and structured output (Day 2 and 3), plus about ½ day for `look_closer` (Day 4, should-have) **(estimate)** |
| Cost | Same calls as the design, plus at most 2 extra vision calls per step when `look_closer` is on, plus any structured-output retries (capped) |
| Security and retention | The agent has no AWS clients and no write tools. Fresh agent, no session manager, no tracing, no console printer |
| Failure | A model error, limit, cancel or invalid output becomes the existing handled error, deterministic fallback, or `unavailable` step |
| Verdict | **Recommended.** Smallest change that meaningfully uses Strands |

### Other variant considered

**Strands only for `ANALYZING_VISUALS`**, with direct Converse for `SEGMENTING`. This is even smaller, but leaves two Bedrock code paths. Using one wrapper for both is simpler to test and to keep safe (one place for the logging, retry and cutoff rules). Not preferred.

---

## 4. Recommended architecture and responsibilities

```
recover_jobs / S3 trigger / self hand-off
        │
        ▼
build_recipe (one stage per invocation, lease, async retries 0)   ← unchanged
   ├─ SEGMENTING
   │    utterances.py (code)  → make_text_agent() → agent(prompt, structured_output_model=SegmentationResult, limits)
   │    → schema + semantic checks (code) → segments.json
   │    on failure: handled error; last attempt = deterministic fallback, no model (unchanged)
   ├─ EXTRACTING_FRAMES (code, FFmpeg)                                ← unchanged
   ├─ ANALYZING_VISUALS (per step)
   │    frames (code) → make_vision_agent(step_ctx) → agent(content_blocks, structured_output_model=StepVisuals, limits)
   │        optional tool: look_closer(frame_id, direction)  → code computes t, FFmpeg, manifest role "refine"
   │    → code discards unknown frame IDs, drops low confidence → visuals/step-NN.json
   │    on failure: step "unavailable"; stage degrades (unchanged)
   └─ ASSEMBLING (code only: grounding, parser, intervals, quantities)  ← unchanged
```

| Component | Owns | Never does |
|---|---|---|
| `build_recipe` stage code | Lease, inputs, outputs, S3 writes, status, retries, deadlines, cutoff check | — |
| `agents.py` (new module, replaces the optional `agent.py` in §13) | Building the two agent configurations; mapping Strands results and stop reasons to the stage's success, handled error or fallback | Any AWS call other than through `BedrockModel` |
| Text agent | Classes, steps, sentences with `utterance_ids`, ingredients with `quantity_as_spoken`, tips, unresolved, translations | Times, quotes, quantities as numbers, frames |
| Vision agent | Frame states, observations, per-frame counts, view breaks, readings with reference type | Times, intervals, recipe quantities, evidence kinds |
| `look_closer` tool | Validates the frame ID, applies the budget, computes the time (midpoint to the neighbor), extracts with FFmpeg, writes the JPEG under `work/{id}/frames/`, adds the manifest entry, returns the image | Accepting a time from the model; reading outside this job; anything after the cutoff |
| Deterministic code after the agent | All of G-A to G-N, L1–L7, Q/N/A, P1–P6, X1–X9, intervals | — |

---

## 5. End-to-end flow with the example

**Input.** Language `en` (the example is English). Transcript:
"Add some oil to the pan. Now add the chopped onions and cook until they become golden brown."
Frames 1–4: empty pan; oil being poured; chopped onions added; onions golden brown.

### 5.1 Before any model call (code)

`utterances.py` splits at sentence ends (times are invented placeholders here, for illustration only):

| ID | Text | speech_start–end |
|---|---|---|
| u1 | Add some oil to the pan. | 10.2–12.0 |
| u2 | Now add the chopped onions and cook until they become golden brown. | 13.1–17.4 |

### 5.2 SEGMENTING: text agent (one model call expected)

- **What reaches the agent:** the system prompt (the §6.3 rules, "IDs only"), and the utterances as `id: text` lines. No times, no job ID, no file names.
- **Tools:** none apart from the structured-output tool Strands creates.
- **Model calls:** 1. A second happens only if the output fails validation (capped at 2 attempts).
- **Decisions the model makes** (illustrative output):

```json
{"classes": {"u1": "instruction", "u2": "instruction"},
 "steps": [
   {"title": "Heat oil", "utterance_ids": ["u1"],
    "sentences": [{"text": "Add some oil to the pan.", "utterance_ids": ["u1"]}]},
   {"title": "Cook the onions", "utterance_ids": ["u2"],
    "sentences": [{"text": "Add the chopped onions and cook them until golden brown.", "utterance_ids": ["u2"]}]}],
 "ingredients": [
   {"name": "oil", "name_as_spoken": "oil", "utterance_ids": ["u1"], "quantity_as_spoken": "some"},
   {"name": "onion", "name_as_spoken": "onions", "utterance_ids": ["u2"], "quantity_as_spoken": null}]}
```

Note the title "Heat oil" adds an action the cook didn't say. Titles aren't covered by G-A–G-N in the design; see §11, R6.

- **Code checks afterwards:**
  - IDs exist; steps are sorted by time.
  - `"some"` appears in u1. The parser classes it `vague`, so the quantity is `not_estimable` and the phrase is kept. **[unverified]** The English word "some" must be in the parser's vague list; the §6.5 table lists only Hindi vague forms.
  - Grounding, sentence 1: actions {add} = {add}; ingredient oil in u1; equipment pan in u1; vague "some" in u1. **Pass.**
  - Grounding, sentence 2: actions {add, cook} (2, within G-G); completion "until … golden brown" against u2's "until they become golden brown"; state golden matches.
    - It falls back (`out_of_vocabulary:chopped`) unless "chopped" is in the allowed vocabulary as a preparation word. *cut* is the only allowed cutting action.
    - If it falls back, the cook's words are shown (`by: "cook"`). That is a correct, safe outcome.
  - Details, step 2: Done when = stated ("until they become golden brown", u2); Time = not stated; Heat = not stated.

### 5.3 EXTRACTING_FRAMES (code)

The frame plan per step comes from the step windows (§7.1). For the example, the four frames are taken as `s1-f1` (8.0 s, empty pan), `s1-f2` (11.0 s, oil pouring), `s2-f1` (14.0 s, onions added), `s2-f2` (40.0 s, golden onions).

### 5.4 ANALYZING_VISUALS: vision agent, one per step

**Step 2:**
- **What reaches the agent:** step 2's sentences, u2's text, the ingredient "onion", and frames `s2-f1` and `s2-f2` as JPEG image blocks, each labeled with its ID and its time relative to the step.
- **Tool:** `look_closer(frame_id, direction)` if `VISUAL_LOOK_CLOSER=true`, budget 2.
- **Model calls:** 1, plus one per allowed `look_closer`. Each tool result triggers another model turn, so the worst case is 3, plus capped structured-output retries.
- **Decisions the model makes** (illustrative):

```json
{"frame_states": [{"frame": "s2-f1", "action": "present"}, {"frame": "s2-f2", "action": "unclear",
                   "note": "onions already in pan; adding not visible"}],
 "observations": [{"text": "Onions in the pan look golden brown", "frames": ["s2-f2"], "confidence": "high", "unspoken": false}],
 "count_observations": [], "measurements": [],
 "not_estimable": [{"ingredient": "onion", "reason": "No measuring tool visible"}]}
```

- **Code checks afterwards:**
  - Unknown frame IDs are dropped; omitted frames become `unclear`; `low` confidence is dropped.
  - The interval: `start_between` has no `absent` frame before the first `present` one in this step, so the lower bound is `null`. With a `look_closer("s2-f1", "earlier")` frame labeled `absent`, code could bound it.
  - Observations become a **Seen** claim at 0:40. They never enter the instruction sentence (§6.3).
  - The onion quantity stays `not_estimable`; the oil quantity stays the vague "some". **Nothing visual becomes a quantity** (promotion is off).
  - "Done when" stays the **spoken** cue from u2. The golden color is a separate Seen claim, not a change to the instruction.

**Step 1:** frames `s1-f1` absent, `s1-f2` present. That gives the interval "started between 0:08 and 0:11". The oil pour is a Seen claim. The amount stays vague, because no calibrated reference is visible.

### 5.5 When something fails

| Failure | What happens |
|---|---|
| `ModelThrottledException` or a timeout, after the small retry budget | Exception caught in the stage → handled error: release the lease, `next_attempt_at` backoff (§4.2). `SEGMENTING`'s last attempt uses the deterministic fallback with no model call. A vision step becomes `unavailable` |
| `stop_reason` = `limit_turns`, `limit_structured_output_attempts`, `max_tokens`, `cancelled`, `guardrail_intervened` or `content_filtered` | Treated as invalid output: the same path as a failed repair |
| `StructuredOutputException` (if no limit was set) | Same |
| `look_closer` raises (frame unreadable, FFmpeg timeout) | Strands returns an error tool result to the model. The step continues with the frames it has |
| Budget exceeded | The `BeforeToolCallEvent` hook sets `cancel_tool`. The model gets an error result and must answer with what it has |
| `PURGE_DEADLINE` reached | The `BeforeModelCallEvent` hook cancels the call, the tool refuses, and the stage exits without writing. The stage also checks before and after the agent (§12.11) |
| Lambda time running out | The stage's own budget check calls `agent.cancel()` from a watchdog thread, then degrades or continues as §4.2 already describes. **[unverified]** A non-streaming Converse call can't be aborted mid-request, so the check must leave ≥ `read_timeout` of margin |
| Lambda crash | Unchanged: lease expiry, then `recover_jobs` |

---

## 6. Proposed tools and schemas

**Text agent:** no tools. Structured output only.

**Vision agent:** one tool, off by default.

```json
{
  "name": "look_closer",
  "description": "Request one extra video frame next to a frame you were given, when that frame is blurry, blocked or ambiguous. Use only if needed. You have a small fixed budget.",
  "inputSchema": {"json": {
    "type": "object",
    "properties": {
      "frame_id": {"type": "string", "description": "ID of a frame shown to you for this step"},
      "direction": {"type": "string", "enum": ["earlier", "later"]}
    },
    "required": ["frame_id", "direction"],
    "additionalProperties": false
  }}
}
```

**Result:** text (the new frame ID and its time relative to the step) plus one JPEG image block. If the request is refused, an error result with a fixed reason (`unknown_frame`, `budget_exhausted`, `no_room`, `cutoff_passed`, `extraction_failed`).

**Rules enforced by code, not by the model:**
- The time is the midpoint between the named frame and its neighbor on that side, clamped to the step window. "No room" applies if the midpoint is within 1 s of either frame **(estimate)**.
- At most 2 calls per step and 6 per job **(estimate)**; they count toward the 8-frames-per-step and 150-per-job caps (§7.1).
- New frames are written under `work/{id}/frames/` with `role: "refine"`, so the purge and lifecycle rules already cover them.
- Calls run in sequence (`SequentialToolExecutor`).

**Structured-output models:** `SegmentationResult` (§6.2 fields) and `StepVisuals` (§7.2 fields), the same Pydantic models as `schema.py`. Strands converts them into a tool.

---

## 7. Illustrative Python (not project code)

This shows the intended shape only. **Exact signatures need checking against the pinned SDK version**, especially the `limits` argument, the image block shape and the hook event attributes. Nothing here was run.

```python
# agents.py: illustrative only
import os, time, threading
from botocore.config import Config
from strands import Agent, tool
from strands.models.bedrock import BedrockModel
from strands.hooks import BeforeModelCallEvent, BeforeToolCallEvent    # import path: verify
from strands.tools.executors import SequentialToolExecutor              # import path: verify

from .schema import SegmentationResult, StepVisuals                     # existing Pydantic models
from .frames import extract_refine_frame                                # existing FFmpeg helper

PURGE_DEADLINE = os.environ["PURGE_DEADLINE"]                           # mandatory, no default (§12.11)

def cutoff_passed() -> bool:
    if PURGE_DEADLINE == "none":
        return False
    try:
        return time.time() >= int(PURGE_DEADLINE)
    except ValueError:
        return True                                                     # fail closed (PD9)

def _model(model_id_env: str, max_tokens: int) -> BedrockModel:
    return BedrockModel(
        model_id=os.environ[model_id_env],                              # never a default model
        region_name=os.environ["AWS_REGION"],                           # never the us-west-2 default
        streaming=False,                                                # Converse, not ConverseStream (permission: verify)
        temperature=0,
        max_tokens=max_tokens,
        boto_client_config=Config(read_timeout=120,
                                  retries={"mode": "adaptive", "max_attempts": 3}),
    )

def _base_agent(model, system_prompt, tools=(), hooks=()):
    agent = Agent(
        model=model,
        system_prompt=system_prompt,
        tools=list(tools),
        callback_handler=None,                                          # no console printing to logs
        retry_strategy=None,                                            # retries: botocore + the stage, not 6 × 240 s
        tool_executor=SequentialToolExecutor(),
        # no session_manager, no telemetry: nothing persisted or exported
    )
    agent.add_hook(_block_after_cutoff, BeforeModelCallEvent)
    for cb, ev in hooks:
        agent.add_hook(cb, ev)
    return agent

def _block_after_cutoff(event: BeforeModelCallEvent) -> None:
    if cutoff_passed():
        event.cancel = "cutoff"                                         # ends the turn without calling the model

def run_segmenting(utterances, system_prompt) -> SegmentationResult | None:
    agent = _base_agent(_model("TEXT_MODEL_ID", 8000), system_prompt)   # fresh agent per stage run
    prompt = "\n".join(f"{u.id}: {u.text}" for u in utterances)        # IDs and text only, no times
    result = agent(prompt, structured_output_model=SegmentationResult,
                   limits={"turns": 2, "structured_output_attempts": 2})   # shape: verify
    if result.stop_reason not in ("end_turn", "tool_use") or result.structured_output is None:
        return None                                                     # caller: repair / handled error / fallback
    return result.structured_output                                    # then code checks (§6.2, §6.3)

def run_step_visuals(step_ctx, system_prompt, look_closer_enabled: bool) -> StepVisuals | None:
    budget = {"left": 2 if look_closer_enabled else 0}

    @tool
    def look_closer(frame_id: str, direction: str) -> dict:
        """Request one extra frame next to a frame you were given, earlier or later.

        Args:
            frame_id: ID of a frame shown to you for this step.
            direction: "earlier" or "later".
        """
        if cutoff_passed():
            return {"status": "error", "content": [{"text": "cutoff_passed"}]}
        frame = step_ctx.extract_neighbor(frame_id, direction)          # code picks the time; may raise
        return {"status": "success", "content": [
            {"text": f"{frame.id} at {frame.rel_t:.1f}s"},
            {"image": {"format": "jpeg", "source": {"bytes": frame.jpeg}}},   # block shape: verify
        ]}

    def _budget(event: BeforeToolCallEvent) -> None:
        if budget["left"] <= 0:
            event.cancel_tool = "budget_exhausted"
        else:
            budget["left"] -= 1

    agent = _base_agent(_model("VISION_MODEL_ID", 4000), system_prompt,
                        tools=[look_closer] if look_closer_enabled else [],
                        hooks=[(_budget, BeforeToolCallEvent)])
    content = [{"text": step_ctx.prompt_text()}]                        # sentences, utterances, frame labels
    for f in step_ctx.ok_frames():
        content.append({"text": f"frame {f.id}, t+{f.rel_t:.1f}s"})
        content.append({"image": {"format": "jpeg", "source": {"bytes": f.jpeg}}})
    result = agent(content, structured_output_model=StepVisuals,
                   limits={"turns": 4, "structured_output_attempts": 2})
    if result.structured_output is None:
        return None                                                     # step "unavailable"
    return result.structured_output                                    # then code: discard unknown IDs, drop low confidence
```

What the stage records: `result.metrics` token totals and tool call counts as numbers only, under the C2 rules (no job ID as a metric dimension). Never the messages.

---

## 8. Error handling and execution boundaries

| Boundary | Value (estimate) | Enforced by |
|---|---|---|
| Agents per stage run | 1 (`SEGMENTING`); 1 per step (`ANALYZING_VISUALS`) | Stage code |
| Model turns per agent | 2 (text); 4 (vision with the tool) | Strands `limits.turns` |
| Structured-output attempts | 2 | `limits.structured_output_attempts` |
| Tool calls | 2 per step, 6 per job | Hook plus a counter |
| Retries per model call | botocore adaptive, 3; Strands `retry_strategy=None`; stage retries unchanged (3 attempts, §4.2) | Config |
| Output tokens | Explicit `max_tokens` per agent | `BedrockModel` |
| Wall-clock time | Remaining Lambda time minus 120 s; continuation rule unchanged (§4.2) | Stage watchdog calling `agent.cancel()` |
| Steps analyzed, frames | 25 steps, 8 frames per step, 150 per job (§7.1) | Stage code |
| Concurrency | 3 vision agents at once, as now | Stage code |

**Rules**
- Every non-success outcome maps to an **existing** path. Nothing new happens on failure.
- The agent never sees credentials, keys, job tokens, the demo code or the job ID.
- Strands exceptions are logged as type plus fixed code only (C2). **[unverified]** whether Strands exception messages can carry prompt text, so assume they can.

---

## 9. AWS service and model compatibility (`ap-southeast-2`)

Sources: Bedrock model cards and the Region-compatibility page [doc-summary]; model access and quotas pages. Read 2026-12-13, no "last updated" dates shown.

| Model | Available from Sydney | Image input | Tool use | Bedrock structured outputs | Status for this account |
|---|---|---|---|---|---|
| Amazon Nova Micro `amazon.nova-micro-v1:0` | In-Region | **No** (text only) | Yes | No | **Quota shows 0.** Text agent only. A Sydney geo profile is unclear on the card |
| Amazon Nova Lite `amazon.nova-lite-v1:0` | In-Region; also `apac.` (6 APAC Regions) | Yes | Yes | No | **Quota shows 0.** Candidate for both agents |
| Amazon Nova Pro `amazon.nova-pro-v1:0` | In-Region; also `apac.` | Yes | Yes | No | Not checked; costlier |
| Amazon Nova 2 Lite | **Global profile only** | Yes | Yes | No | Not checked. Global routing makes the retention check much harder |
| Anthropic Claude Haiku 4.5 | **Not in-Region on-demand.** `au.` profile (Sydney and Melbourne) or `global.` | Yes | Yes | Yes | Needs the First Time Use form and AWS Marketplace subscription permissions. Not checked whether the account plan allows this |
| Other Claude, Llama, Mistral, Qwen | Not checked | — | — | — | — |

**What this means:**
1. **Strands' structured output doesn't need Bedrock's own structured-outputs feature.** It uses ordinary tool calling, which all models above support [doc-summary]. So Nova models are compatible *in principle*.
2. **Compatible in principle ≠ invocable.** Nova Lite and Micro show zero quotas. Per AWS, a catalog listing doesn't guarantee invocation, and quota increases aren't automatic. **Nothing can be called until Support resolves this.** This blocks the design with or without Strands.
3. **Avoid the `apac.` and `global.` profiles unless needed.**
   - Each destination Region is a Region where Bedrock's data-retention mode must be verified (D6 in 3.2.8 and 3.2.9).
   - Prefer the in-Region model ID. Use `au.` (two Australian Regions) only if in-Region isn't possible.
   - The profile's destinations must be confirmed with `GetInferenceProfile`. AWS says: "Don't rely on the geographic prefix in an inference profile ID alone." That is a read-only call; it wasn't run here.
4. **Keep models configurable:** `TEXT_MODEL_ID` and `VISION_MODEL_ID` stay environment variables (§14.2). `VISION_MODEL_ID` must be an image-capable model; startup code should refuse a known text-only ID. Nova Micro can't be the vision model.
5. **IAM:**
   - `build_recipe` already has `bedrock:InvokeModel` on the chosen model ARNs.
   - With `streaming=False`, Strands calls Converse. **[unverified]** that Converse needs only `bedrock:InvokeModel`; ConverseStream needs `bedrock:InvokeModelWithResponseStream`.
   - **[unverified]** the ARNs an inference profile needs (the profile, plus the foundation model in each destination Region).
   - No new permission is proposed.
6. **Unknown:** image limits per Converse request (count, size, formats) for Nova and Claude weren't found in what was read. The 8 frames per step at 768 px wide must be checked against them.

---

## 10. Security, privacy, retention and cost

| Concern | Position |
|---|---|
| Agent authority | No tool reads or writes S3 or DynamoDB, deletes, authenticates, changes IAM or calls another service. `look_closer` works only on this job's frozen source and writes only a new frame under `work/{id}/frames/`, the same as `EXTRACTING_FRAMES` does |
| Prompt injection | The transcript and frames are untrusted. With no side-effecting tools, the worst case is wrong labels, which the deterministic checks catch or the evidence labels expose |
| Logging (principle 9) | `callback_handler=None`; no `otel` extra, no `StrandsTelemetry()`; the `strands` logger at `WARNING` with no handler that prints messages; the C2 top-level catch. **Test PL1 must include a forced Strands failure.** [unverified] whether Strands logs request content at `DEBUG` |
| Persistence | New `Agent` per stage run; no session manager; never a module-level agent reused across warm invocations (history lives in the object) |
| Retention and purge | No new data store. Extra frames go to `work/`, which is covered. Bedrock-side retention is unchanged and still gated (D6), per model and per destination Region. Strands adds nothing to the §12.10 runbook |
| Cutoff | Checked in the stage before the agent, in a `BeforeModelCallEvent` hook before every model call, and in the tool. Fails closed |
| Supply chain | Pin the exact `strands-agents` version and the hashes of its dependencies. It pulls in `mcp`, `httpx`, `watchdog` and OpenTelemetry even if unused. Don't use the deprecated `strands-agents-tools` package or vended tools. Don't use the public prebuilt layer; it bundles an older SDK version (v1.40.0) |
| Cost | Strands itself is free. Calls are the design's, plus at most 2 vision calls per step with `look_closer` on, plus at most 1 structured-output retry per agent. Recompute the per-job ceiling (§12.3) with the extra 6 vision calls per job included |
| Package and cold start | `build_recipe` already carries the ffmpeg layer and 3008 MB. Strands plus its dependencies are **unmeasured**; the 250 MB unzipped limit applies (§17.1). Measure on Day 1; container image as a fallback (already noted in §17.1) |

---

## 11. Risks, limitations and unresolved questions

| # | Item | Type |
|---|---|---|
| R1 | No candidate model is invocable today (Nova quotas zero; Claude needs FTU and Marketplace) | Blocking, account |
| R2 | Package size and cold start with Strands, the ffmpeg layer and dependencies | Unmeasured |
| R3 | SDK churn: docs moved this month, the repository was renamed, `structured_output()` and the session managers are deprecated, v2.0 removals are announced | Pin a version |
| R4 | Defaults that conflict with the design: console printer, 6-attempt retries with up to 240 s delays, concurrent tools, default model and `us-west-2` | Must be overridden; test that they are |
| R5 | Exact Python signatures: the `limits` argument, image block fields, hook import paths and attributes, whether `cancel` is honored before a non-streaming call | [unverified] |
| R6 | Step titles are model text that grounding doesn't check (the example's "Heat oil"). This exists without Strands too | Design gap, to raise |
| R7 | English cues in the example ("some", "until", "chopped") need lexicon entries. Otherwise sentences fall back, which is safe but less readable | Lexicon coverage |
| R8 | `look_closer` lets the model influence **which** frames exist, though code picks the times | Accept or skip (flag) |
| R9 | Whether Bedrock retries and Strands retries stack | [unverified]; avoided by `retry_strategy=None` |
| R10 | Whether Strands or Bedrock errors can carry prompt content into exception messages | [unverified]; C2 handles it |
| R11 | Image limits per Converse request for the chosen model | [unverified] |
| R12 | Using Strands now contradicts `CLAUDE.md` §4, the project-guardrails skill, and design §0.2, §7.6, D10 and §18 item 10 ("only if the event requires it") | Needs a design revision, then instruction updates |
| R13 | Day-4 risk: the time-box in §7.6 was 2 hours; this proposal needs about 1 day across Days 2–4 | Plan change |

**Questions for you:**
1. Approve Option C (Strands as the call layer for both stages)?
2. Is `look_closer` in scope (flag-gated should-have), or do we skip it and use Strands with no tools?
3. Model preference once quotas are fixed: Nova Lite for both agents (in-Region), or Claude Haiku 4.5 through `au.` (needs FTU and Marketplace)?
4. Should step titles be checked or replaced by code (R6)?

---

## 12. Proposed changes for the design (not applied)

The project rule is that a design change goes into a new revision file. These would go into **`DESIGN(3.2.10).md`**, made from 3.2.9, or into 3.2.9's successor if you prefer to approve 3.2.9 first. 3.2.9 itself must not be edited.

| Section | Change |
|---|---|
| Header, §0.14 (new), §31 (new) | Revision bookkeeping |
| §0.2 table row "Strands" | Mark as superseded: Strands is now the model-calling layer |
| §2.1, §2.2 | Note Strands (a library, not a service) inside `build_recipe`; config unchanged |
| §6.2 Part 2 | The segmenting call goes through the text agent with structured output and limits; same checks, repair and fallback |
| §7.2 | The per-step vision call goes through the vision agent; image blocks; optional `look_closer` |
| §7.3 | `look_closer` as the model-requested counterpart of bisection; code-owned times; `role: "refine"` |
| §7.6 | Rewritten: Strands in scope; the limits, hooks, tool and disabled defaults from §8 and §10 here |
| §8 | Bedrock call rules restated for Strands: explicit model ID and Region, `streaming=False`, `retry_strategy=None`, `callback_handler=None`, no telemetry, fresh agent |
| §12.5 | Confirm no IAM change; verify the Converse permission and inference-profile ARNs |
| §12.6, §12.11 | Strands-specific logging rules; the cutoff hook; PL1 extended to Strands failures; new test PD10 (hook cancels a model call after the cutoff) |
| §13 | `agent.py` → `agents.py`, required |
| §14.2 | New `VISUAL_LOOK_CLOSER` (default `false`); `VISION_MODEL_ID` must be image-capable |
| §15 | Day 1: measure package size with Strands. Day 2: segmenting via Strands. Day 3: vision via Strands. Day 4: `look_closer` if time allows; cut list item 1 changed from "Strands" to "`look_closer`" |
| §16 D10 | Decision reversed with reasons; Options A and B recorded as rejected |
| §17.1, §17.3, §17.4 | Risks R1–R13; Strands verification items; new tests (below) |
| §18 item 10 | Decided: Strands in scope (Option C) |
| §19 | Success criterion 7 lists Strands as used; the demo script can show the agent's bounded step on the architecture diagram |

**New tests to specify:**
- **S1:** `callback_handler` is None and nothing from the model appears in logs (marker text).
- **S2:** a throttle beyond the budget becomes a handled error.
- **S3:** each `limit_*` stop reason becomes the fallback.
- **S4:** unknown frame IDs from the model are discarded.
- **S5:** the tool budget is enforced (third call cancelled).
- **S6:** the tool rejects a frame ID that isn't in the step.
- **S7:** the cutoff hook prevents a model call.
- **S8:** a new agent per call, with no history across two calls.
- **S9:** G1–G58 results are identical with and without Strands (same fixtures).

After that revision is approved: update `CLAUDE.md` §4, the project-guardrails and recipe-evidence-pipeline skills, and the `aws-architecture-researcher` agent, which all say "Strands only if the event requires it".

---

## 13. Sources consulted (read 2026-12-13 unless noted)

**Strands**
- https://strandsagents.com/docs/ (navigation; the user guide moved under `/docs/user-guide/sdk/`)
- https://strandsagents.com/docs/api/python/strands.agent.agent/index.md
- https://strandsagents.com/docs/api/python/strands.models.bedrock/index.md
- https://strandsagents.com/docs/api/python/strands.hooks.events/index.md
- https://strandsagents.com/docs/api/python/strands.types.exceptions/index.md
- https://strandsagents.com/docs/user-guide/sdk/agents/agent-loop/ (updated 10 Dec 2026)
- https://strandsagents.com/docs/user-guide/sdk/agents/hooks/ (updated 10 Dec 2026)
- https://strandsagents.com/docs/user-guide/sdk/model-providers/amazon-bedrock/ (updated 7 Dec 2026)
- https://strandsagents.com/docs/user-guide/sdk/agents/structured-output/ and `structured-output-behavior/` (updated 1 Dec 2026)
- https://strandsagents.com/docs/user-guide/sdk/tools/custom-tools/, `tool-results/`, `executors/`
- https://strandsagents.com/docs/user-guide/sdk/agents/session-management/
- https://strandsagents.com/docs/user-guide/sdk/observability-evaluation/logs/, `traces/`, `metrics/`
- https://strandsagents.com/docs/user-guide/sdk/deploy/deploy_to_aws_lambda/
- https://strandsagents.com/docs/user-guide/sdk/deploy/operating-agents-in-production/
- https://github.com/strands-agents/sdk-python (now `strands-agents/harness-sdk`) and `strands-py/pyproject.toml`
- https://pypi.org/project/strands-agents/ (1.69.0, 3 Dec 2026)
- https://github.com/strands-agents/tools (archived; deprecated)

**AWS**
- https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.md (only partly read)
- Model cards: Nova Micro, Nova Lite, Nova Pro, Nova 2 Lite, Claude Haiku 4.5 (`/bedrock/latest/userguide/model-card-*.md`)
- https://docs.aws.amazon.com/bedrock/latest/userguide/inference-profiles-support.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/quotas.html, `quotas-increase`, `quotas-runtime`
- https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html

**Limits of this research:** several long pages came back as summaries, not exact text. The Converse feature table, the image limits and the `@tool` API page weren't read. The availability of other models in Sydney wasn't checked.

## 14. Assumptions that still need verification

1. `PrintingCallbackHandler` writes model output to stdout.
2. The exact `limits` argument type and keys in the pinned version.
3. The Python image content block shape (`{"image": {"format", "source": {"bytes"}}}`), in prompts and in tool results.
4. Hook import paths, and that setting `BeforeModelCallEvent.cancel` and `BeforeToolCallEvent.cancel_tool` behaves as described.
5. That `retry_strategy=None` leaves only botocore retries, and that they don't stack.
6. That Strands logs no request or response content at `WARNING` or above, and what it logs at `DEBUG`.
7. Whether Strands exception messages can include prompt or response text.
8. That `agent.cancel()` from a watchdog thread stops a non-streaming run at the next boundary within the Lambda budget.
9. That Converse (non-streaming) needs only `bedrock:InvokeModel`; and the ARNs needed for an inference profile.
10. Package size and cold start of `build_recipe` with Strands and the ffmpeg layer, against the 250 MB limit.
11. Nova Lite in-Region on-demand invocation in `ap-southeast-2` once quotas are raised; Nova Micro's Sydney geo profile.
12. Claude Haiku 4.5: whether this account can complete FTU and the Marketplace subscription without the upgrade you said not to do.
13. Image count and size limits per Converse request for the chosen vision model.
14. The destination Regions of any inference profile used (`GetInferenceProfile`), and the Bedrock retention mode in each (D6).
15. Forced tool use and structured output via tool calling on the chosen Nova model in practice (quality of JSON, refusals).
16. Everything already open in design §17.3 for Bedrock.
