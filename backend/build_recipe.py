"""Andaaz Se build_recipe Lambda handler.

Implements DESIGN_HACKATHON.md §8.2, §8.3, §8.5, §8.6, §9.6, §12.1, §14.7.
Python 3.14 standard library + boto3 runtime only.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from typing import Any, Callable

from check import ValidationError, check_and_build_recipe, check_and_build_recipe_with_stats, validate_v1_v2
from gemini import PROMPT_SHA256, V1_FAILURE_CODES, GeminiError, fetch_gemini_key, request_recipe_structure
from transcript import MAX_SENTENCES_LIMIT, build_fallback_recipe, build_sentences

_ORIG_CHECK_AND_BUILD_RECIPE = check_and_build_recipe
CODE_VERSION = "h1-fx02"
CLAIM_DEADLINE_SECONDS = 75  # (§8.3, §8.6)
BUILD_TIMEOUT_SECONDS = 90.0  # (§8.3)
TRANSCRIPT_RETRY_COUNT = 3  # (§8.5)
TRANSCRIPT_RETRY_DELAY_SECONDS = 2.0  # (§8.5)
MAX_RECIPE_BYTES = 380 * 1024  # Safe margin below DynamoDB 400 KiB item limit (§8.2)
DDB_MAX_ITEM_BYTES = 400 * 1024  # DynamoDB hard 400 KiB item limit (§8.2)


def _estimate_ddb_item_bytes(item: dict[str, Any], extra_attrs: dict[str, Any] | None = None) -> int:
    """Estimate serialized DynamoDB item size (attribute names + values in UTF-8 bytes)."""
    merged = dict(item)
    if extra_attrs:
        merged.update(extra_attrs)
    total = 0
    for key, val in merged.items():
        total += len(str(key).encode("utf-8"))
        if isinstance(val, str):
            total += len(val.encode("utf-8"))
        elif isinstance(val, bool) or val is None:
            total += 1
        elif isinstance(val, (int, float)):
            # DynamoDB encodes numbers in up to 21 bytes
            total += 21
        else:
            total += len(str(val).encode("utf-8"))
    return total


def _log_event(**fields: Any) -> None:
    """Emit metadata-only structured log line (§14.7). Never logs content or secrets."""
    allowed = {
        "job_id",
        "route",
        "status",
        "code",
        "run",
        "reason",
        "duration_ms",
        "count",
        "v1_code",
        "drop_v3",
        "drop_v4",
        "drop_v6",
        "drop_v11",
        "model",
        "prompt_sha",
        "code_ver",
    }
    safe = {k: v for k, v in fields.items() if k in allowed and v is not None}
    print(json.dumps(safe, separators=(",", ":")))


def _ddb_str(val: str) -> dict[str, str]:
    return {"S": val}


def _ddb_num(val: int | float) -> dict[str, str]:
    return {"N": str(val)}


def _parse_ddb_item(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    if not raw:
        return None
    out: dict[str, Any] = {}
    for k, v in raw.items():
        if "S" in v:
            out[k] = v["S"]
        elif "N" in v:
            n_str = v["N"]
            out[k] = int(n_str) if "." not in n_str else float(n_str)
        elif "BOOL" in v:
            out[k] = v["BOOL"]
    return out


def _client_error_code(err: Exception) -> str:
    resp = getattr(err, "response", None)
    if isinstance(resp, dict):
        return str((resp.get("Error") or {}).get("Code", ""))
    return err.__class__.__name__


def _client_error_status(err: Exception) -> int | None:
    resp = getattr(err, "response", None)
    if isinstance(resp, dict):
        meta = resp.get("ResponseMetadata") or {}
        if isinstance(meta.get("HTTPStatusCode"), int):
            return meta["HTTPStatusCode"]
        code = (resp.get("Error") or {}).get("Code", "")
        if code in ("403", "AccessDenied", "Forbidden"):
            return 403
        if code in ("404", "NoSuchKey", "NotFound"):
            return 404
    return None


def _default_clients() -> dict[str, Any]:
    import boto3  # Imported lazily so offline tests run without boto3 installed

    return {
        "dynamodb": boto3.client("dynamodb"),
        "s3": boto3.client("s3"),
        "ssm": boto3.client("ssm"),
    }


def _claim_run(
    ddb: Any,
    table_name: str,
    job_id: str,
    run_num: int,
    run_at: int,
    run_owner: str,
    now: int,
) -> dict[str, Any] | None:
    """Execute W2 conditional claim (§8.6) with consistent-read recovery on lost answer."""
    if (now - run_at) > CLAIM_DEADLINE_SECONDS:
        _log_event(job_id=job_id, run=run_num, code="claim_refused", reason="too_late")
        return None

    min_run_at = now - CLAIM_DEADLINE_SECONDS
    try:
        ddb.update_item(
            TableName=table_name,
            Key={"pk": _ddb_str(f"job#{job_id}")},
            UpdateExpression="SET run_owner = :owner",
            ConditionExpression="#s = :building AND #r = :run AND attribute_not_exists(run_owner) AND run_at >= :min_at",
            ExpressionAttributeNames={"#s": "status", "#r": "run"},
            ExpressionAttributeValues={
                ":owner": _ddb_str(run_owner),
                ":building": _ddb_str("BUILDING"),
                ":run": _ddb_num(run_num),
                ":min_at": _ddb_num(min_run_at),
            },
        )
    except Exception as err:
        if _client_error_code(err) == "ConditionalCheckFailedException":
            try:
                resp = ddb.get_item(
                    TableName=table_name,
                    Key={"pk": _ddb_str(f"job#{job_id}")},
                    ConsistentRead=True,
                )
                item = _parse_ddb_item(resp.get("Item"))
                if item and item.get("status") == "BUILDING" and int(item.get("run", 0)) == run_num and item.get("run_owner") == run_owner:
                    return item
            except Exception:
                pass
            _log_event(job_id=job_id, run=run_num, reason="lost_ownership")
            return None
        return None

    try:
        resp = ddb.get_item(
            TableName=table_name,
            Key={"pk": _ddb_str(f"job#{job_id}")},
            ConsistentRead=True,
        )
        return _parse_ddb_item(resp.get("Item"))
    except Exception:
        return None


def _finish_done(
    ddb: Any,
    table_name: str,
    job_id: str,
    run_num: int,
    run_owner: str,
    recipe: dict[str, Any],
    recipe_json: str,
) -> bool:
    """Execute W4 conditional write for DONE (§8.6)."""
    try:
        ddb.update_item(
            TableName=table_name,
            Key={"pk": _ddb_str(f"job#{job_id}")},
            UpdateExpression="SET #s = :done, organized_by = :org, recipe = :rec",
            ConditionExpression="#s = :building AND #r = :run AND run_owner = :owner",
            ExpressionAttributeNames={"#s": "status", "#r": "run"},
            ExpressionAttributeValues={
                ":done": _ddb_str("DONE"),
                ":org": _ddb_str(recipe["organized_by"]),
                ":rec": _ddb_str(recipe_json),
                ":building": _ddb_str("BUILDING"),
                ":run": _ddb_num(run_num),
                ":owner": _ddb_str(run_owner),
            },
        )
        _log_event(job_id=job_id, status="DONE", run=run_num, reason=recipe["organized_by"])
        return True
    except Exception as err:
        if _client_error_code(err) == "ConditionalCheckFailedException":
            _log_event(job_id=job_id, run=run_num, reason="lost_ownership")
        return False


def _finish_failed(
    ddb: Any,
    table_name: str,
    job_id: str,
    run_num: int,
    run_owner: str,
    error_code: str,
) -> bool:
    """Execute W4 conditional write for FAILED (§8.6)."""
    try:
        ddb.update_item(
            TableName=table_name,
            Key={"pk": _ddb_str(f"job#{job_id}")},
            UpdateExpression="SET #s = :failed, error_code = :ec",
            ConditionExpression="#s = :building AND #r = :run AND run_owner = :owner",
            ExpressionAttributeNames={"#s": "status", "#r": "run"},
            ExpressionAttributeValues={
                ":failed": _ddb_str("FAILED"),
                ":ec": _ddb_str(error_code),
                ":building": _ddb_str("BUILDING"),
                ":run": _ddb_num(run_num),
                ":owner": _ddb_str(run_owner),
            },
        )
        _log_event(job_id=job_id, status="FAILED", code=error_code, run=run_num)
        return True
    except Exception as err:
        if _client_error_code(err) == "ConditionalCheckFailedException":
            _log_event(job_id=job_id, run=run_num, reason="lost_ownership")
        return False


def _read_and_validate_transcript(
    s3: Any,
    bucket: str,
    job_id: str,
    sleep_fn: Callable[[float], None],
) -> tuple[dict[str, Any] | None, str | None]:
    """Read transcripts/{id}.json with 3x2s retry on 403/404 (§8.5).

    Returns (transcript_dict, terminal_error_code_or_none).
    If both are None, a transient S3 error/timeout occurred and the run must exit silently.
    """
    key = f"transcripts/{job_id}.json"
    raw_bytes: bytes | None = None

    for attempt in range(TRANSCRIPT_RETRY_COUNT):
        try:
            obj = s3.get_object(Bucket=bucket, Key=key)
            raw_bytes = obj["Body"].read()
            break
        except Exception as err:
            st = _client_error_status(err)
            if st in (403, 404):
                if attempt + 1 < TRANSCRIPT_RETRY_COUNT:
                    sleep_fn(TRANSCRIPT_RETRY_DELAY_SECONDS)
                    continue
                return None, "TRANSCRIPT_UNAVAILABLE"
            # S3 timeout / 5xx: end without writing so Run 2 retries (§8.5)
            return None, None

    if raw_bytes is None:
        return None, "TRANSCRIPT_UNAVAILABLE"

    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, "TRANSCRIPT_UNAVAILABLE"

    if not isinstance(data, dict) or data.get("jobName") != f"andaaz-{job_id}":
        return None, "TRANSCRIPT_UNAVAILABLE"
    results = data.get("results")
    if not isinstance(results, dict) or not isinstance(results.get("items"), list):
        return None, "TRANSCRIPT_UNAVAILABLE"

    return data, None


def lambda_handler(
    event: dict[str, Any],
    context: Any = None,
    clients: dict[str, Any] | None = None,
    now_fn: Callable[[], int] | None = None,
    monotonic_fn: Callable[[], float] | None = None,
    sleep_fn: Callable[[float], None] | None = None,
    http_post_fn: Callable[[dict[str, Any], str, int], tuple[int, dict[str, Any]]] | None = None,
    run_owner: str | None = None,
) -> dict[str, Any]:
    """Entry point for async build_recipe Lambda invocations."""
    if not isinstance(event, dict) or not event.get("job_id"):
        return {"statusCode": 400, "body": json.dumps({"status": "INVALID_EVENT"})}

    job_id = str(event["job_id"])
    run_num = int(event.get("run", 1))
    run_at = int(event.get("run_at", 0))

    cfg = {
        "data_bucket": os.environ.get("DATA_BUCKET", ""),
        "jobs_table": os.environ.get("JOBS_TABLE", "andaaz-jobs"),
        "gemini_key_param": os.environ.get("GEMINI_KEY_PARAM", "/andaaz/gemini-key"),
        "ai_enabled": os.environ.get("AI_ENABLED", "true").lower() == "true",
        "model_id": os.environ.get("MODEL_ID", "gemini-3.5-flash-lite"),
    }
    active = clients if clients is not None else _default_clients()
    ddb = active["dynamodb"]
    s3 = active["s3"]
    ssm = active["ssm"]

    now = int(now_fn() if now_fn is not None else time.time())
    mono = monotonic_fn or time.monotonic
    start_mono = mono()
    sleeper = sleep_fn or time.sleep
    owner = run_owner or secrets.token_hex(16)

    # 1. Claim ownership (W2)
    item = _claim_run(ddb, cfg["jobs_table"], job_id, run_num, run_at, owner, now)
    if not item:
        return {"statusCode": 200, "body": json.dumps({"status": "NOT_CLAIMED"})}

    language = str(item.get("language", "hi_mixed"))

    # 2. Read & validate transcript (§8.5)
    transcript_data, tx_err = _read_and_validate_transcript(s3, cfg["data_bucket"], job_id, sleeper)
    if tx_err is not None:
        _finish_failed(ddb, cfg["jobs_table"], job_id, run_num, owner, tx_err)
        return {"statusCode": 200, "body": json.dumps({"status": "FAILED", "code": tx_err})}
    if transcript_data is None:
        return {"statusCode": 200, "body": json.dumps({"status": "TRANSIENT_S3_ERROR"})}

    # 3. Build sentences (§8.2, §9.2)
    sentences = build_sentences(transcript_data)
    if not sentences:
        _finish_failed(ddb, cfg["jobs_table"], job_id, run_num, owner, "NO_SPEECH")
        return {"statusCode": 200, "body": json.dumps({"status": "FAILED", "code": "NO_SPEECH"})}
    if len(sentences) > MAX_SENTENCES_LIMIT:
        _finish_failed(ddb, cfg["jobs_table"], job_id, run_num, owner, "TOO_LONG")
        return {"statusCode": 200, "body": json.dumps({"status": "FAILED", "code": "TOO_LONG"})}

    # 4. Build fallback recipe in memory (§8.2, §9.6)
    recipe = build_fallback_recipe(sentences, language=language)

    # 5. Run 1 AI path (§8.2); Run 2 skips AI (§8.1)
    if run_num == 1 and cfg["ai_enabled"]:
        def _remaining_budget() -> float:
            if context is not None and hasattr(context, "get_remaining_time_in_millis"):
                return float(context.get_remaining_time_in_millis()) / 1000.0
            return max(0.0, BUILD_TIMEOUT_SECONDS - (mono() - start_mono))

        ai_stage = "ai_key_fetch"
        diag_fields: dict[str, Any] = {
            "job_id": job_id,
            "run": run_num,
            "code": "ai_diag",
            "model": cfg["model_id"],
            "prompt_sha": PROMPT_SHA256,
            "code_ver": CODE_VERSION,
        }
        try:
            api_key = fetch_gemini_key(cfg["gemini_key_param"], ssm_client=ssm)
            ai_stage = "ai_request"
            raw_ai = request_recipe_structure(
                sentences=sentences,
                api_key=api_key,
                model_id=cfg["model_id"],
                remaining_budget_fn=_remaining_budget,
                http_post_fn=http_post_fn,
                validate_fn=lambda d: validate_v1_v2(d, sentences),
            )
            ai_stage = "ai_validation"
            if check_and_build_recipe is _ORIG_CHECK_AND_BUILD_RECIPE:
                recipe, drop_stats = check_and_build_recipe_with_stats(sentences, raw_ai, language=language)
            else:
                recipe = check_and_build_recipe(sentences, raw_ai, language=language)
                drop_stats = {}
            diag_fields.update(drop_stats)
        except TimeoutError:
            _log_event(job_id=job_id, run=run_num, code=ai_stage, reason="ai_fallback_timeout")
        except GeminiError as err:
            if ai_stage == "ai_key_fetch":
                reason = "ai_fallback_key"
            elif getattr(err, "category", "") == "validation":
                reason = "ai_fallback_validation"
            else:
                reason = "ai_fallback_gemini"
            _log_event(job_id=job_id, run=run_num, code=ai_stage, reason=reason)
            raw_v1_code = getattr(err, "v1_code", None)
            if raw_v1_code is not None:
                diag_fields["v1_code"] = raw_v1_code if raw_v1_code in V1_FAILURE_CODES else "unexpected"
        except ValidationError as err:
            _log_event(job_id=job_id, run=run_num, code=ai_stage, reason="ai_fallback_validation")
            raw_v1_code = getattr(err, "v1_code", None)
            diag_fields["v1_code"] = raw_v1_code if raw_v1_code in V1_FAILURE_CODES else "unexpected"
        except Exception:
            reason = "ai_fallback_key" if ai_stage == "ai_key_fetch" else "ai_fallback_unexpected"
            _log_event(job_id=job_id, run=run_num, code=ai_stage, reason=reason)
            if ai_stage in ("ai_request", "ai_validation"):
                diag_fields["v1_code"] = "unexpected"
        _log_event(**diag_fields)

    # 6. Check DynamoDB 400 KiB item size limit (§8.2)
    recipe_json = json.dumps(recipe, ensure_ascii=False)
    total_item_bytes = _estimate_ddb_item_bytes(
        item,
        {"status": "DONE", "organized_by": recipe["organized_by"], "recipe": recipe_json},
    )
    if len(recipe_json.encode("utf-8")) > MAX_RECIPE_BYTES or total_item_bytes > DDB_MAX_ITEM_BYTES:
        _finish_failed(ddb, cfg["jobs_table"], job_id, run_num, owner, "TOO_LONG")
        return {"statusCode": 200, "body": json.dumps({"status": "FAILED", "code": "TOO_LONG"})}

    # 7. Save DONE via W4 conditional write (§8.6)
    saved = _finish_done(ddb, cfg["jobs_table"], job_id, run_num, owner, recipe, recipe_json)
    return {
        "statusCode": 200,
        "body": json.dumps({"status": "DONE" if saved else "LOST_OWNERSHIP", "organized_by": recipe["organized_by"]}),
    }
