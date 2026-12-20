"""Laptop-side diagnostic runner for the Andaaz Se live API (CF-01, AW-03, AW-05).

Standard library only. Never hardcodes, prints, or saves demo codes or job tokens.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
from typing import Any, Callable
import urllib.error
import urllib.request
import uuid


def _http_json(
    method: str,
    url: str,
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    timeout: int = 15,
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = dict(headers or {})
    if body is not None:
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            return err.code, json.loads(raw)
        except json.JSONDecodeError:
            return err.code, {"error": {"code": f"HTTP_{err.code}", "message": raw[:200]}}


def _upload_presigned_post(
    upload_url: str,
    fields: dict[str, str],
    file_path: str,
    timeout: int = 120,
) -> int:
    boundary = f"----AndaazBoundary{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
            f"{v}\r\n".encode("utf-8")
        )
    filename = os.path.basename(file_path)
    with open(file_path, "rb") as f:
        file_bytes = f.read()
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: video/mp4\r\n\r\n".encode("utf-8")
    )
    parts.append(file_bytes)
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    payload = b"".join(parts)

    req = urllib.request.Request(
        upload_url,
        data=payload,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as err:
        return err.code


def sanitize_result(job_response: dict[str, Any]) -> dict[str, Any]:
    """Strip any signed video URL or sensitive fields before printing/saving evidence."""
    out = {
        "job_id": job_response.get("job_id"),
        "status": job_response.get("status"),
        "label": job_response.get("label"),
        "error": job_response.get("error"),
    }
    if "recipe" in job_response:
        out["recipe"] = job_response["recipe"]
    if "video" in job_response and isinstance(job_response["video"], dict):
        out["video"] = {"expires_in": job_response["video"].get("expires_in"), "url": "[REDACTED]"}
    return out


def run_job(
    api_url: str,
    file_path: str,
    language: str,
    demo_code: str,
    poll_interval: float = 5.0,
    transient_wait: float = 15.0,
    max_wait: float = 1320.0,
    http_json_fn: Callable[..., tuple[int, dict[str, Any]]] = _http_json,
    upload_fn: Callable[..., int] = _upload_presigned_post,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Execute POST /jobs -> S3 upload -> POST /jobs/{id}/start -> GET /jobs/{id} polling."""
    base = api_url.rstrip("/")
    file_size = os.path.getsize(file_path)

    status, create_data = http_json_fn(
        "POST",
        f"{base}/jobs",
        headers={"X-Demo-Code": demo_code},
        body={"language": language, "file_size": file_size, "permission_confirmed": True},
    )
    if status != 201:
        raise RuntimeError(f"POST /jobs failed ({status}): {create_data}")

    job_id = create_data.get("job_id")
    job_token = create_data.get("job_token")
    upload = create_data.get("upload") or {}
    if not job_id or not job_token or not upload.get("url") or not isinstance(upload.get("fields"), dict):
        raise RuntimeError("Invalid POST /jobs response structure")

    up_status = upload_fn(upload["url"], upload["fields"], file_path)
    if up_status not in (200, 201, 204):
        raise RuntimeError(f"S3 upload failed ({up_status})")

    auth_headers = {"Authorization": f"Bearer {job_token}"}
    start_status, start_data = http_json_fn("POST", f"{base}/jobs/{job_id}/start", headers=auth_headers)
    if start_status not in (200, 202):
        raise RuntimeError(f"POST /jobs/{job_id}/start failed ({start_status}): {start_data}")

    deadline = monotonic_fn() + max_wait
    last_status = None
    while True:
        get_status, poll_data = http_json_fn("GET", f"{base}/jobs/{job_id}", headers=auth_headers)
        if get_status in (429, 503):
            if monotonic_fn() >= deadline:
                raise TimeoutError(f"Polling timed out after {max_wait}s for job {job_id}")
            sleep_fn(transient_wait)
            continue
        if get_status != 200:
            raise RuntimeError(f"GET /jobs/{job_id} failed ({get_status}): {poll_data}")
        cur_status = poll_data.get("status")
        if cur_status != last_status:
            print(f"[{job_id}] status={cur_status} ({poll_data.get('label', '')})")
            last_status = cur_status
        if cur_status in ("DONE", "FAILED"):
            return sanitize_result(poll_data)
        if monotonic_fn() >= deadline:
            raise TimeoutError(f"Polling timed out after {max_wait}s for job {job_id}")
        sleep_fn(poll_interval)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one Andaaz Se job via the live API")
    parser.add_argument("--api-url", default=os.environ.get("ANDAAZ_API_URL", ""), help="Base HTTP API URL")
    parser.add_argument("--file", required=True, help="Path to local MP4 file")
    parser.add_argument("--language", choices=("en", "hi_mixed"), default="en")
    parser.add_argument("--poll-interval", type=float, default=5.0)
    parser.add_argument("--max-wait", type=float, default=1320.0)
    parser.add_argument("--out", default="", help="Optional path to save sanitized JSON result")
    args = parser.parse_args()

    if not args.api_url:
        print("Error: --api-url or ANDAAZ_API_URL is required.", file=sys.stderr)
        return 2
    demo_code = os.environ.get("ANDAAZ_DEMO_CODE", "").strip()
    if not demo_code:
        demo_code = getpass.getpass("Enter demo code (hidden): ").strip()
    if not demo_code:
        print("Error: Demo code is required.", file=sys.stderr)
        return 2

    result = run_job(
        api_url=args.api_url,
        file_path=args.file,
        language=args.language,
        demo_code=demo_code,
        poll_interval=args.poll_interval,
        max_wait=args.max_wait,
    )
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("status") == "DONE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
