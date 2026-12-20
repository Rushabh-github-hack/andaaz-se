"""Andaaz Se API Lambda handler (POST /jobs, POST /jobs/{id}/start, GET /jobs/{id}).

Implements DESIGN_HACKATHON.md §8.1, §8.3-§8.7, §11, §12.1, §13, §14.1, §14.7.
Python 3.14 standard library + boto3 runtime only.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Callable
from urllib.parse import urlparse
import uuid

MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB (§8.4)
UPLOAD_EXPIRES_SECONDS = 600  # 10 minutes (§8.3)
VIDEO_LINK_EXPIRES_SECONDS = 3600  # 1 hour (§8.3)
TTL_SECONDS = 3 * 86400  # 3 days (§8.3, §14.6)
TRANSCRIBE_TIMEOUT_SECONDS = 15 * 60  # 15 minutes (§8.3, §8.7)
START_NOT_FOUND_GRACE_SECONDS = 60  # 1 minute (§8.7)
CLAIM_DEADLINE_SECONDS = 75  # (§8.3)
BUILD_TIMEOUT_SECONDS = 90  # (§8.3)
CLOCK_SKEW_SECONDS = 15  # (§8.3)
RUN_LIMIT_SECONDS = CLAIM_DEADLINE_SECONDS + BUILD_TIMEOUT_SECONDS + CLOCK_SKEW_SECONDS  # 180 s

_ALLOWED_LANGUAGES = frozenset({"en", "hi_mixed"})
_STATUS_LABELS = {
    "CREATED": "Uploading",
    "TRANSCRIBING": "Listening to the cook",
    "BUILDING": "Writing the recipe",
    "DONE": "Ready",
    "FAILED": "Failed",
}
_ERROR_MESSAGES = {
    "INVALID_REQUEST": "Invalid request.",
    "BAD_DEMO_CODE": "Invalid demo code.",
    "NOT_FOUND": "Job not found.",
    "UPLOAD_MISSING": "Upload not found. Please upload the video first.",
    "FILE_TOO_LARGE": "File exceeds the 100 MB limit.",
    "FILE_REFUSED": "File does not look like a valid MP4 under 100 MB. Start again.",
    "DAILY_LIMIT": "Daily job limit reached. Try again tomorrow.",
    "JOBS_DISABLED": "New jobs are currently disabled.",
    "TRY_AGAIN": "Temporary service issue. Please try again.",
    "TRANSCRIBE_FAILED": "We couldn't process this video's sound.",
    "TRANSCRIPT_UNAVAILABLE": "We couldn't get the transcript. Please start again.",
    "NO_SPEECH": "We couldn't hear any speech.",
    "TOO_LONG": "This video is too long for the demo.",
    "TIMED_OUT": "This took too long, so we stopped waiting. Please start again.",
    "BUILD_FAILED": "We couldn't finish the recipe. Please start again.",
}


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _log_event(**fields: Any) -> None:
    """Emit metadata-only structured log line (§14.7). Never logs content or secrets."""
    allowed = {"job_id", "route", "status", "code", "run", "reason", "duration_ms", "count"}
    safe = {k: v for k, v in fields.items() if k in allowed and v is not None}
    print(json.dumps(safe, separators=(",", ":")))


def _response(status_code: int, body: dict[str, Any], allowed_origin: str) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Cache-Control": "no-store",
            "Access-Control-Allow-Origin": allowed_origin,
            "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Demo-Code",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        },
        "body": json.dumps(body),
    }


def _error_response(status_code: int, code: str, allowed_origin: str, message: str | None = None) -> dict[str, Any]:
    return _response(
        status_code,
        {"error": {"code": code, "message": message or _ERROR_MESSAGES.get(code, "Request failed.")}},
        allowed_origin,
    )


def _get_header(headers: dict[str, Any] | None, name: str) -> str:
    if not headers:
        return ""
    target = name.lower()
    for k, v in headers.items():
        if str(k).lower() == target and v is not None:
            return str(v)
    return ""


def _is_valid_uuid(value: str) -> bool:
    try:
        parsed = uuid.UUID(value)
        return str(parsed) == value.lower()
    except (ValueError, AttributeError):
        return False


def video_key(job_id: str) -> str:
    return f"videos/{job_id}.mp4"


def upload_key(job_id: str) -> str:
    return f"uploads/{job_id}.mp4"


def transcript_key(job_id: str) -> str:
    return f"transcripts/{job_id}.json"


def check_mp4_header(header_bytes: bytes, total_size: int) -> bool:
    """Validate MP4 ftyp header and size limits per DESIGN_HACKATHON.md §8.4."""
    if total_size <= 0 or total_size > MAX_UPLOAD_BYTES:
        return False
    if len(header_bytes) < 16:
        return False
    box_size = int.from_bytes(header_bytes[0:4], "big")
    if box_size < 16 or box_size % 4 != 0:
        return False
    if header_bytes[4:8] != b"ftyp":
        return False
    if total_size < box_size + 8:
        return False
    if header_bytes[8:12] == b"qt  ":
        return False
    return True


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
        if code in ("409", "Conflict"):
            return 409
        if code in ("412", "PreconditionFailed"):
            return 412
    return None


def _client_error_code(err: Exception) -> str:
    resp = getattr(err, "response", None)
    if isinstance(resp, dict):
        return str((resp.get("Error") or {}).get("Code", ""))
    return err.__class__.__name__


def _default_clients() -> dict[str, Any]:
    import boto3  # Imported lazily so offline tests run without boto3 installed

    return {
        "s3": boto3.client("s3"),
        "dynamodb": boto3.client("dynamodb"),
        "transcribe": boto3.client("transcribe"),
        "lambda": boto3.client("lambda"),
    }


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


def _verify_job_token(ddb: Any, table_name: str, job_id: str, auth_header: str, now: int) -> dict[str, Any] | None:
    if not _is_valid_uuid(job_id):
        return None
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:].strip()
    if not token:
        return None
    resp = ddb.get_item(TableName=table_name, Key={"pk": _ddb_str(f"job#{job_id}")}, ConsistentRead=True)
    item = _parse_ddb_item(resp.get("Item"))
    if not item:
        return None
    if int(item.get("expires_at", 0)) <= now:
        return None
    expected_hash = str(item.get("token_hash", ""))
    if not expected_hash or not hmac.compare_digest(_sha256_hex(token), expected_hash):
        return None
    return item


def _verify_transcript_uri(uri: str, expected_bucket: str, expected_key: str) -> bool:
    if not uri:
        return False
    parsed = urlparse(uri)
    if parsed.scheme == "s3":
        return parsed.netloc == expected_bucket and parsed.path.lstrip("/") == expected_key
    if parsed.scheme == "https":
        path = parsed.path.lstrip("/")
        if parsed.netloc.startswith(f"{expected_bucket}.s3"):
            return path == expected_key
        if parsed.netloc.startswith("s3.") or parsed.netloc == "s3.amazonaws.com":
            return path == f"{expected_bucket}/{expected_key}"
    return False


def _handle_create_job(event: dict[str, Any], clients: dict[str, Any], cfg: dict[str, Any], now: int) -> dict[str, Any]:
    origin = cfg["allowed_origin"]
    if not cfg["jobs_enabled"]:
        return _error_response(503, "JOBS_DISABLED", origin)

    demo_code = _get_header(event.get("headers"), "X-Demo-Code")
    expected_hash = cfg["demo_code_sha256"]
    if not demo_code or not expected_hash or not hmac.compare_digest(_sha256_hex(demo_code), expected_hash):
        return _error_response(401, "BAD_DEMO_CODE", origin)

    try:
        body = json.loads(event.get("body") or "")
    except (json.JSONDecodeError, TypeError):
        return _error_response(400, "INVALID_REQUEST", origin)

    if not isinstance(body, dict) or set(body.keys()) != {"language", "file_size", "permission_confirmed"}:
        return _error_response(400, "INVALID_REQUEST", origin)

    language = body["language"]
    file_size = body["file_size"]
    perm = body["permission_confirmed"]
    if language not in _ALLOWED_LANGUAGES or perm is not True:
        return _error_response(400, "INVALID_REQUEST", origin)
    if isinstance(file_size, bool) or not isinstance(file_size, int) or file_size <= 0:
        return _error_response(400, "INVALID_REQUEST", origin)
    if file_size > MAX_UPLOAD_BYTES:
        return _error_response(413, "FILE_TOO_LARGE", origin)

    ddb = clients["dynamodb"]
    s3 = clients["s3"]
    table_name = cfg["jobs_table"]
    utc_date = datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-%m-%d")
    expires_at = now + TTL_SECONDS

    try:
        ddb.update_item(
            TableName=table_name,
            Key={"pk": _ddb_str(f"quota#{utc_date}")},
            UpdateExpression="SET #c = if_not_exists(#c, :zero) + :one, expires_at = :exp",
            ConditionExpression="attribute_not_exists(#c) OR #c < :cap",
            ExpressionAttributeNames={"#c": "count"},
            ExpressionAttributeValues={
                ":zero": _ddb_num(0),
                ":one": _ddb_num(1),
                ":cap": _ddb_num(cfg["daily_job_cap"]),
                ":exp": _ddb_num(expires_at),
            },
        )
    except Exception as err:
        if _client_error_code(err) == "ConditionalCheckFailedException":
            return _error_response(429, "DAILY_LIMIT", origin)
        return _error_response(503, "TRY_AGAIN", origin)

    job_id = str(uuid.uuid4())
    job_token = secrets.token_urlsafe(32)
    try:
        ddb.put_item(
            TableName=table_name,
            Item={
                "pk": _ddb_str(f"job#{job_id}"),
                "status": _ddb_str("CREATED"),
                "token_hash": _ddb_str(_sha256_hex(job_token)),
                "language": _ddb_str(language),
                "created_at": _ddb_num(now),
                "expires_at": _ddb_num(expires_at),
            },
            ConditionExpression="attribute_not_exists(pk)",
        )
        presigned = s3.generate_presigned_post(
            Bucket=cfg["data_bucket"],
            Key=upload_key(job_id),
            Fields={"Content-Type": "video/mp4"},
            Conditions=[
                {"bucket": cfg["data_bucket"]},
                {"key": upload_key(job_id)},
                ["eq", "$Content-Type", "video/mp4"],
                ["content-length-range", 1, MAX_UPLOAD_BYTES],
            ],
            ExpiresIn=UPLOAD_EXPIRES_SECONDS,
        )
    except Exception:
        return _error_response(503, "TRY_AGAIN", origin)

    _log_event(job_id=job_id, route="POST /jobs", status="CREATED")
    return _response(
        201,
        {
            "job_id": job_id,
            "job_token": job_token,
            "upload": {
                "url": presigned["url"],
                "fields": presigned["fields"],
                "expires_in": UPLOAD_EXPIRES_SECONDS,
            },
        },
        origin,
    )


def _handle_start_job(job_id: str, event: dict[str, Any], clients: dict[str, Any], cfg: dict[str, Any], now: int) -> dict[str, Any]:
    origin = cfg["allowed_origin"]
    ddb = clients["dynamodb"]
    s3 = clients["s3"]
    transcribe = clients["transcribe"]
    table_name = cfg["jobs_table"]
    bucket = cfg["data_bucket"]

    auth = _get_header(event.get("headers"), "Authorization")
    try:
        item = _verify_job_token(ddb, table_name, job_id, auth, now)
    except Exception:
        return _error_response(503, "TRY_AGAIN", origin)
    if not item:
        return _error_response(404, "NOT_FOUND", origin)

    if item.get("status") != "CREATED":
        return _response(202, {"status": item["status"]}, origin)

    u_key = upload_key(job_id)
    v_key = video_key(job_id)

    try:
        s3.head_object(Bucket=bucket, Key=u_key)
    except Exception as err:
        st = _client_error_status(err)
        if st in (403, 404):
            return _error_response(409, "UPLOAD_MISSING", origin)
        return _error_response(503, "TRY_AGAIN", origin)

    try:
        ddb.update_item(
            TableName=table_name,
            Key={"pk": _ddb_str(f"job#{job_id}")},
            UpdateExpression="SET #s = :trans, started_at = :now",
            ConditionExpression="#s = :created",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":trans": _ddb_str("TRANSCRIBING"),
                ":created": _ddb_str("CREATED"),
                ":now": _ddb_num(now),
            },
        )
    except Exception as err:
        if _client_error_code(err) == "ConditionalCheckFailedException":
            re_item = _parse_ddb_item(ddb.get_item(TableName=table_name, Key={"pk": _ddb_str(f"job#{job_id}")}, ConsistentRead=True).get("Item"))
            return _response(202, {"status": (re_item or {}).get("status", "TRANSCRIBING")}, origin)
        return _error_response(503, "TRY_AGAIN", origin)

    # Copy upload to protected videos/{id}.mp4 with If-None-Match: *
    for attempt in range(2):
        try:
            s3.copy_object(
                Bucket=bucket,
                CopySource={"Bucket": bucket, "Key": u_key},
                Key=v_key,
                IfNoneMatch="*",
            )
            break
        except Exception as err:
            st = _client_error_status(err)
            if st == 412:
                break
            if st == 409 and attempt == 0:
                continue
            return _error_response(503, "TRY_AGAIN", origin)

    # Read first 32 bytes of the copy and check MP4 header (§8.4)
    try:
        head_copy = s3.head_object(Bucket=bucket, Key=v_key)
        total_size = int(head_copy.get("ContentLength", 0))
        obj = s3.get_object(Bucket=bucket, Key=v_key, Range="bytes=0-31")
        header_bytes = obj["Body"].read(32)
    except Exception:
        return _error_response(503, "TRY_AGAIN", origin)

    if not check_mp4_header(header_bytes, total_size):
        try:
            ddb.update_item(
                TableName=table_name,
                Key={"pk": _ddb_str(f"job#{job_id}")},
                UpdateExpression="SET #s = :failed, error_code = :ec",
                ConditionExpression="#s = :trans",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={
                    ":failed": _ddb_str("FAILED"),
                    ":ec": _ddb_str("FILE_REFUSED"),
                    ":trans": _ddb_str("TRANSCRIBING"),
                },
            )
        except Exception:
            pass
        _log_event(job_id=job_id, route="POST /jobs/{id}/start", status="FAILED", code="FILE_REFUSED")
        return _error_response(422, "FILE_REFUSED", origin)

    # Start Amazon Transcribe on the copy (§8.1, §14.4)
    tx_kwargs: dict[str, Any] = {
        "TranscriptionJobName": f"andaaz-{job_id}",
        "Media": {"MediaFileUri": f"s3://{bucket}/{v_key}"},
        "MediaFormat": "mp4",
        "OutputBucketName": bucket,
        "OutputKey": transcript_key(job_id),
    }
    if item.get("language") == "en":
        tx_kwargs["LanguageCode"] = "en-IN"
    else:
        tx_kwargs["IdentifyLanguage"] = True
        tx_kwargs["LanguageOptions"] = ["hi-IN", "en-IN"]

    try:
        transcribe.start_transcription_job(**tx_kwargs)
    except Exception as err:
        code = _client_error_code(err)
        if code == "ConflictException":
            pass
        elif code in ("BadRequestException", "AccessDeniedException"):
            try:
                ddb.update_item(
                    TableName=table_name,
                    Key={"pk": _ddb_str(f"job#{job_id}")},
                    UpdateExpression="SET #s = :failed, error_code = :ec",
                    ConditionExpression="#s = :trans",
                    ExpressionAttributeNames={"#s": "status"},
                    ExpressionAttributeValues={
                        ":failed": _ddb_str("FAILED"),
                        ":ec": _ddb_str("TRANSCRIBE_FAILED"),
                        ":trans": _ddb_str("TRANSCRIBING"),
                    },
                )
            except Exception:
                pass
            _log_event(job_id=job_id, route="POST /jobs/{id}/start", status="FAILED", code="TRANSCRIBE_FAILED")
            return _response(202, {"status": "FAILED"}, origin)
        # Transient error: leave TRANSCRIBING; GET polling / 1-min rule resolves

    _log_event(job_id=job_id, route="POST /jobs/{id}/start", status="TRANSCRIBING")
    return _response(202, {"status": "TRANSCRIBING"}, origin)


def _mark_failed(ddb: Any, table_name: str, job_id: str, from_status: str, error_code: str) -> bool:
    try:
        ddb.update_item(
            TableName=table_name,
            Key={"pk": _ddb_str(f"job#{job_id}")},
            UpdateExpression="SET #s = :failed, error_code = :ec",
            ConditionExpression="#s = :expected",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":failed": _ddb_str("FAILED"),
                ":ec": _ddb_str(error_code),
                ":expected": _ddb_str(from_status),
            },
        )
        return True
    except Exception:
        return False


def _handle_get_job(job_id: str, event: dict[str, Any], clients: dict[str, Any], cfg: dict[str, Any], now: int) -> dict[str, Any]:
    origin = cfg["allowed_origin"]
    ddb = clients["dynamodb"]
    s3 = clients["s3"]
    transcribe = clients["transcribe"]
    lam = clients["lambda"]
    table_name = cfg["jobs_table"]
    bucket = cfg["data_bucket"]

    auth = _get_header(event.get("headers"), "Authorization")
    try:
        item = _verify_job_token(ddb, table_name, job_id, auth, now)
    except Exception:
        return _error_response(503, "TRY_AGAIN", origin)
    if not item:
        return _error_response(404, "NOT_FOUND", origin)

    status = str(item.get("status", "CREATED"))

    if status == "TRANSCRIBING":
        started_at = int(item.get("started_at", now))
        tx_job = None
        tx_not_found = False
        for attempt in range(2):
            try:
                resp = transcribe.get_transcription_job(TranscriptionJobName=f"andaaz-{job_id}")
                tx_job = resp.get("TranscriptionJob") or {}
                break
            except Exception as err:
                code = _client_error_code(err)
                msg = str(err).lower()
                if code in ("BadRequestException", "NotFoundException") and "couldn't be found" in msg or code == "NotFoundException":
                    tx_not_found = True
                    break
                if attempt == 1:
                    _log_event(job_id=job_id, route="GET /jobs/{id}", status="TRANSCRIBING", reason="status_check_failed")

        if tx_not_found and (now - started_at > START_NOT_FOUND_GRACE_SECONDS):
            if _mark_failed(ddb, table_name, job_id, "TRANSCRIBING", "TRANSCRIBE_FAILED"):
                item["status"] = "FAILED"
                item["error_code"] = "TRANSCRIBE_FAILED"
        elif tx_job is not None:
            tx_status = tx_job.get("TranscriptionJobStatus")
            if tx_status == "FAILED":
                if _mark_failed(ddb, table_name, job_id, "TRANSCRIBING", "TRANSCRIBE_FAILED"):
                    item["status"] = "FAILED"
                    item["error_code"] = "TRANSCRIBE_FAILED"
            elif tx_status == "COMPLETED":
                uri = ((tx_job.get("Transcript") or {}).get("TranscriptFileUri")) or ""
                if not _verify_transcript_uri(uri, bucket, transcript_key(job_id)):
                    if _mark_failed(ddb, table_name, job_id, "TRANSCRIBING", "TRANSCRIPT_UNAVAILABLE"):
                        item["status"] = "FAILED"
                        item["error_code"] = "TRANSCRIPT_UNAVAILABLE"
                else:
                    # W1: TRANSCRIBING -> BUILDING, run=1, run_at=now
                    w1_won = False
                    try:
                        ddb.update_item(
                            TableName=table_name,
                            Key={"pk": _ddb_str(f"job#{job_id}")},
                            UpdateExpression="SET #s = :building, #r = :one, run_at = :now",
                            ConditionExpression="#s = :trans",
                            ExpressionAttributeNames={"#s": "status", "#r": "run"},
                            ExpressionAttributeValues={
                                ":building": _ddb_str("BUILDING"),
                                ":one": _ddb_num(1),
                                ":now": _ddb_num(now),
                                ":trans": _ddb_str("TRANSCRIBING"),
                            },
                        )
                        w1_won = True
                        item["status"] = "BUILDING"
                        item["run"] = 1
                        item["run_at"] = now
                    except Exception as err:
                        if _client_error_code(err) == "ConditionalCheckFailedException":
                            fresh = _parse_ddb_item(ddb.get_item(TableName=table_name, Key={"pk": _ddb_str(f"job#{job_id}")}, ConsistentRead=True).get("Item"))
                            if fresh:
                                item = fresh
                    if w1_won:
                        try:
                            lam.invoke(
                                FunctionName=cfg["build_function_name"],
                                InvocationType="Event",
                                Payload=json.dumps({"job_id": job_id, "run": 1, "run_at": now}).encode("utf-8"),
                            )
                            _log_event(job_id=job_id, route="GET /jobs/{id}", status="BUILDING", run=1)
                        except Exception:
                            _log_event(job_id=job_id, route="GET /jobs/{id}", status="BUILDING", run=1, reason="invoke_failed")
            elif (now - started_at) >= TRANSCRIBE_TIMEOUT_SECONDS:
                if _mark_failed(ddb, table_name, job_id, "TRANSCRIBING", "TIMED_OUT"):
                    item["status"] = "FAILED"
                    item["error_code"] = "TIMED_OUT"

    elif status == "BUILDING":
        run_num = int(item.get("run", 1))
        run_at = int(item.get("run_at", now))
        if (now - run_at) > RUN_LIMIT_SECONDS:
            if run_num == 1:
                # W3: take over as run 2 (skips AI)
                w3_won = False
                try:
                    ddb.update_item(
                        TableName=table_name,
                        Key={"pk": _ddb_str(f"job#{job_id}")},
                        UpdateExpression="SET #r = :two, run_at = :now REMOVE run_owner",
                        ConditionExpression="#s = :building AND #r = :one AND run_at = :old_at",
                        ExpressionAttributeNames={"#s": "status", "#r": "run"},
                        ExpressionAttributeValues={
                            ":two": _ddb_num(2),
                            ":now": _ddb_num(now),
                            ":building": _ddb_str("BUILDING"),
                            ":one": _ddb_num(1),
                            ":old_at": _ddb_num(run_at),
                        },
                    )
                    w3_won = True
                    item["run"] = 2
                    item["run_at"] = now
                except Exception as err:
                    if _client_error_code(err) == "ConditionalCheckFailedException":
                        fresh = _parse_ddb_item(ddb.get_item(TableName=table_name, Key={"pk": _ddb_str(f"job#{job_id}")}, ConsistentRead=True).get("Item"))
                        if fresh:
                            item = fresh
                if w3_won:
                    try:
                        lam.invoke(
                            FunctionName=cfg["build_function_name"],
                            InvocationType="Event",
                            Payload=json.dumps({"job_id": job_id, "run": 2, "run_at": now}).encode("utf-8"),
                        )
                        _log_event(job_id=job_id, route="GET /jobs/{id}", status="BUILDING", run=2, reason="takeover")
                    except Exception:
                        _log_event(job_id=job_id, route="GET /jobs/{id}", status="BUILDING", run=2, reason="invoke_failed")
            elif run_num == 2:
                # W5: give up -> FAILED / BUILD_FAILED
                try:
                    ddb.update_item(
                        TableName=table_name,
                        Key={"pk": _ddb_str(f"job#{job_id}")},
                        UpdateExpression="SET #s = :failed, error_code = :ec",
                        ConditionExpression="#s = :building AND #r = :two AND run_at = :old_at",
                        ExpressionAttributeNames={"#s": "status", "#r": "run"},
                        ExpressionAttributeValues={
                            ":failed": _ddb_str("FAILED"),
                            ":ec": _ddb_str("BUILD_FAILED"),
                            ":building": _ddb_str("BUILDING"),
                            ":two": _ddb_num(2),
                            ":old_at": _ddb_num(run_at),
                        },
                    )
                    item["status"] = "FAILED"
                    item["error_code"] = "BUILD_FAILED"
                except Exception as err:
                    if _client_error_code(err) == "ConditionalCheckFailedException":
                        fresh = _parse_ddb_item(ddb.get_item(TableName=table_name, Key={"pk": _ddb_str(f"job#{job_id}")}, ConsistentRead=True).get("Item"))
                        if fresh:
                            item = fresh

    final_status = str(item.get("status", "CREATED"))
    error_code = item.get("error_code")
    error_obj = (
        {"code": error_code, "message": _ERROR_MESSAGES.get(error_code, "Processing failed.")}
        if final_status == "FAILED" and error_code
        else None
    )
    payload: dict[str, Any] = {
        "job_id": job_id,
        "status": final_status,
        "label": _STATUS_LABELS.get(final_status, final_status),
        "error": error_obj,
    }
    if final_status == "DONE":
        payload["recipe"] = json.loads(item["recipe"])
        video_url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": video_key(job_id)},
            ExpiresIn=VIDEO_LINK_EXPIRES_SECONDS,
        )
        payload["video"] = {"url": video_url, "expires_in": VIDEO_LINK_EXPIRES_SECONDS}

    return _response(200, payload, origin)


def lambda_handler(
    event: dict[str, Any],
    context: Any = None,
    clients: dict[str, Any] | None = None,
    now_fn: Callable[[], int] | None = None,
) -> dict[str, Any]:
    """Entry point for API Gateway HTTP API v2 events."""
    cfg = {
        "data_bucket": os.environ.get("DATA_BUCKET", ""),
        "jobs_table": os.environ.get("JOBS_TABLE", "andaaz-jobs"),
        "build_function_name": os.environ.get("BUILD_FUNCTION_NAME", "andaaz-build-recipe"),
        "demo_code_sha256": os.environ.get("DEMO_CODE_SHA256", ""),
        "jobs_enabled": os.environ.get("JOBS_ENABLED", "true").lower() == "true",
        "daily_job_cap": int(os.environ.get("DAILY_JOB_CAP", "20")),
        "allowed_origin": os.environ.get("ALLOWED_ORIGIN", "http://localhost:5173"),
    }
    origin = cfg["allowed_origin"]
    active_clients = clients if clients is not None else _default_clients()
    now = int(now_fn() if now_fn is not None else time.time())

    route_key = (event or {}).get("routeKey", "")
    path_params = (event or {}).get("pathParameters") or {}

    if route_key == "POST /jobs":
        return _handle_create_job(event, active_clients, cfg, now)
    if route_key == "POST /jobs/{id}/start":
        return _handle_start_job(str(path_params.get("id", "")), event, active_clients, cfg, now)
    if route_key == "GET /jobs/{id}":
        return _handle_get_job(str(path_params.get("id", "")), event, active_clients, cfg, now)

    return _error_response(404, "NOT_FOUND", origin)
