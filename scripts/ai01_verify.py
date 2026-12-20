"""Standalone AI-01 Gemini Developer API diagnostic script.

Tests:
  A) store: false acceptance on Interactions API
  B) Exact DESIGN_HACKATHON.md §9.3 structured-output JSON Schema compatibility

Standard library only. Never logs, prints, or saves the API key.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import getpass
import json
import os
import sys
import urllib.error
import urllib.request

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL_ID = "gemini-3.5-flash-lite"
EVIDENCE_DIR = os.path.join(".cache", "ai01-evidence")

# Exact schema derived from DESIGN_HACKATHON.md §9.3
SECTION_9_3_SCHEMA = {
    "type": "object",
    "properties": {
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sentences": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "ingredients": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "sentence": {"type": "string"},
                                "heard": {"type": "string"},
                                "name_en": {"type": "string"},
                                "amount_heard": {"type": "string"},
                            },
                            "required": ["sentence", "heard", "name_en", "amount_heard"],
                            "additionalProperties": False,
                        },
                    },
                    "details": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "kind": {
                                    "type": "string",
                                    "enum": ["time", "heat", "done_when"],
                                },
                                "sentence": {"type": "string"},
                                "heard": {"type": "string"},
                            },
                            "required": ["kind", "sentence", "heard"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["sentences", "ingredients", "details"],
                "additionalProperties": False,
            },
        },
        "tips": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["steps", "tips"],
    "additionalProperties": False,
}


def _post_interaction(payload: dict, api_key: str, timeout: int = 25) -> tuple[int, dict | str]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            return err.code, json.loads(raw)
        except json.JSONDecodeError:
            return err.code, raw


def _extract_text_output(resp_data: dict) -> str | None:
    # Interactions API returns steps[].content[].text for type="model_output"
    steps = resp_data.get("steps")
    if isinstance(steps, list):
        for step in steps:
            if isinstance(step, dict) and step.get("type") == "model_output":
                content = step.get("content")
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                            return item["text"]
    outputs = resp_data.get("outputs")
    if isinstance(outputs, list):
        for item in outputs:
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                return item["text"]
    return None


def _validate_local_schema(obj: object, valid_sids: set[str]) -> list[str]:
    errors: list[str] = []
    if not isinstance(obj, dict) or set(obj.keys()) != {"steps", "tips"}:
        return [f"Top-level keys mismatch: {type(obj).__name__} {getattr(obj, 'keys', lambda: None)()}"]
    if not isinstance(obj["tips"], list) or not all(isinstance(t, str) and t in valid_sids for t in obj["tips"]):
        errors.append("tips must be list of valid sentence IDs")
    if not isinstance(obj["steps"], list):
        errors.append("steps must be a list")
        return errors
    for idx, st in enumerate(obj["steps"]):
        if not isinstance(st, dict) or set(st.keys()) != {"sentences", "ingredients", "details"}:
            errors.append(f"step[{idx}] keys mismatch")
            continue
        if not isinstance(st["sentences"], list) or not all(isinstance(s, str) and s in valid_sids for s in st["sentences"]):
            errors.append(f"step[{idx}].sentences invalid")
        if not isinstance(st["ingredients"], list):
            errors.append(f"step[{idx}].ingredients not list")
        else:
            for j, ing in enumerate(st["ingredients"]):
                if not isinstance(ing, dict) or set(ing.keys()) != {"sentence", "heard", "name_en", "amount_heard"}:
                    errors.append(f"step[{idx}].ingredients[{j}] keys mismatch")
                elif not all(isinstance(ing[k], str) for k in ("sentence", "heard", "name_en", "amount_heard")):
                    errors.append(f"step[{idx}].ingredients[{j}] non-str field")
                elif ing["sentence"] not in valid_sids:
                    errors.append(f"step[{idx}].ingredients[{j}] invalid sentence ID {ing['sentence']!r}")
        if not isinstance(st["details"], list):
            errors.append(f"step[{idx}].details not list")
        else:
            for j, det in enumerate(st["details"]):
                if not isinstance(det, dict) or set(det.keys()) != {"kind", "sentence", "heard"}:
                    errors.append(f"step[{idx}].details[{j}] keys mismatch")
                elif not all(isinstance(det[k], str) for k in ("kind", "sentence", "heard")):
                    errors.append(f"step[{idx}].details[{j}] non-str field")
                elif det["kind"] not in {"time", "heat", "done_when"}:
                    errors.append(f"step[{idx}].details[{j}] invalid kind {det['kind']!r}")
                elif det["sentence"] not in valid_sids:
                    errors.append(f"step[{idx}].details[{j}] invalid sentence ID {det['sentence']!r}")
    return errors


def run_test_a(api_key: str) -> dict:
    payload = {
        "model": MODEL_ID,
        "input": "Reply with the single word: OK",
        "store": False,
    }
    status_code, resp = _post_interaction(payload, api_key)
    out_text = _extract_text_output(resp) if isinstance(resp, dict) else None
    returned_model = resp.get("model") if isinstance(resp, dict) else None
    interaction_status = resp.get("status") if isinstance(resp, dict) else None
    passed = (
        status_code == 200
        and isinstance(resp, dict)
        and returned_model == MODEL_ID
        and interaction_status == "completed"
        and bool(out_text)
    )
    return {
        "test": "A_store_false",
        "passed": passed,
        "http_status": status_code,
        "returned_model": returned_model,
        "interaction_status": interaction_status,
        "has_output": bool(out_text),
        "request": payload,
        "response": resp,
    }


def run_test_b(api_key: str) -> dict:
    transcript_lines = (
        "u1: Add a little ghee.\n"
        "u2: Cook on low heat.\n"
        "u3: Stir until fragrant.\n"
        "u4: Serve immediately."
    )
    valid_sids = {"u1", "u2", "u3", "u4"}
    payload = {
        "model": MODEL_ID,
        "system_instruction": (
            "Group the numbered cooking sentences into steps. "
            "Put only the sentence ID (e.g. u1, u2) in sentences, sentence, and tips fields. "
            "Copy words exactly as written in heard, amount_heard, and detail heard. "
            "Leave amount_heard or name_en empty if not stated. Never invent anything."
        ),
        "input": transcript_lines,
        "store": False,
        "generation_config": {
            "thinking_level": "minimal",
            "max_output_tokens": 2048,
        },
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": SECTION_9_3_SCHEMA,
        },
    }
    status_code, resp = _post_interaction(payload, api_key)
    out_text = _extract_text_output(resp) if isinstance(resp, dict) else None
    returned_model = resp.get("model") if isinstance(resp, dict) else None
    interaction_status = resp.get("status") if isinstance(resp, dict) else None

    parsed_output = None
    json_valid = False
    schema_errors: list[str] = ["No text output"]
    if out_text is not None:
        try:
            parsed_output = json.loads(out_text)
            json_valid = True
            schema_errors = _validate_local_schema(parsed_output, valid_sids)
        except json.JSONDecodeError as exc:
            schema_errors = [f"JSONDecodeError: {exc}"]

    passed = (
        status_code == 200
        and isinstance(resp, dict)
        and returned_model == MODEL_ID
        and interaction_status == "completed"
        and json_valid
        and len(schema_errors) == 0
    )
    return {
        "test": "B_structured_schema",
        "passed": passed,
        "http_status": status_code,
        "returned_model": returned_model,
        "interaction_status": interaction_status,
        "json_valid": json_valid,
        "schema_errors": schema_errors,
        "parsed_output": parsed_output,
        "request": payload,
        "response": resp,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="AI-01 Gemini Interactions API verification")
    parser.add_argument("--test", choices=("a", "b", "all"), default="all")
    args = parser.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        api_key = getpass.getpass("Enter Gemini API key (hidden): ").strip()
    if not api_key:
        print("Error: No API key provided.", file=sys.stderr)
        return 2

    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    report: dict = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": sys.version.split()[0],
        "endpoint": ENDPOINT,
        "model": MODEL_ID,
        "results": {},
    }

    if args.test in ("a", "all"):
        report["results"]["test_a"] = run_test_a(api_key)
    if args.test in ("b", "all"):
        report["results"]["test_b"] = run_test_b(api_key)

    out_path = os.path.join(EVIDENCE_DIR, "ai01_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    all_passed = all(r.get("passed") for r in report["results"].values())
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
