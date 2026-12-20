"""Offline unit tests for scripts/run_job.py."""

import os
import sys
import pytest

SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import run_job


@pytest.fixture
def dummy_mp4(tmp_path):
    p = tmp_path / "clip.mp4"
    p.write_bytes(b"\x00\x00\x00\x14ftypisom" + b"\x00" * 32)
    return str(p)


def test_run_job_success_and_sanitized_output(dummy_mp4):
    polls = iter([
        (200, {"job_id": "j1", "status": "TRANSCRIBING", "label": "Listening"}),
        (200, {"job_id": "j1", "status": "BUILDING", "label": "Writing"}),
        (
            200,
            {
                "job_id": "j1",
                "status": "DONE",
                "label": "Ready",
                "error": None,
                "recipe": {"version": "h1"},
                "video": {"url": "https://signed.example/video.mp4?X-Amz-Signature=secret", "expires_in": 3600},
            },
        ),
    ])

    def fake_http(method, url, headers=None, body=None):
        if method == "POST" and url.endswith("/jobs"):
            return 201, {
                "job_id": "j1",
                "job_token": "secret-token-43chars",
                "upload": {"url": "https://s3.example", "fields": {"key": "uploads/j1.mp4"}},
            }
        if method == "POST" and url.endswith("/start"):
            return 202, {"status": "TRANSCRIBING"}
        if method == "GET":
            return next(polls)
        raise AssertionError(f"Unexpected {method} {url}")

    res = run_job.run_job(
        api_url="https://api.example.com",
        file_path=dummy_mp4,
        language="en",
        demo_code="secret-demo-code",
        http_json_fn=fake_http,
        upload_fn=lambda u, f, p: 204,
        sleep_fn=lambda _: None,
        monotonic_fn=lambda: 0.0,
    )
    assert res["status"] == "DONE"
    assert res["video"]["url"] == "[REDACTED]"
    assert "secret-token" not in str(res)
    assert "secret-demo-code" not in str(res)


def test_run_job_upload_failure_and_api_errors(dummy_mp4):
    # Upload failure
    with pytest.raises(RuntimeError, match="S3 upload failed"):
        run_job.run_job(
            api_url="https://api.example.com",
            file_path=dummy_mp4,
            language="en",
            demo_code="code",
            http_json_fn=lambda m, u, **kw: (201, {"job_id": "j1", "job_token": "t", "upload": {"url": "u", "fields": {}}}),
            upload_fn=lambda u, f, p: 403,
            sleep_fn=lambda _: None,
        )

    # API error on POST /jobs
    with pytest.raises(RuntimeError, match="POST /jobs failed"):
        run_job.run_job(
            api_url="https://api.example.com",
            file_path=dummy_mp4,
            language="en",
            demo_code="code",
            http_json_fn=lambda m, u, **kw: (401, {"error": {"code": "BAD_DEMO_CODE"}}),
            upload_fn=lambda u, f, p: 204,
            sleep_fn=lambda _: None,
        )

    # Invalid POST /jobs response
    with pytest.raises(RuntimeError, match="Invalid POST /jobs response"):
        run_job.run_job(
            api_url="https://api.example.com",
            file_path=dummy_mp4,
            language="en",
            demo_code="code",
            http_json_fn=lambda m, u, **kw: (201, {"job_id": "j1"}),
            upload_fn=lambda u, f, p: 204,
            sleep_fn=lambda _: None,
        )


def test_run_job_timeout_and_terminal_failed(dummy_mp4):
    t = [0.0]

    def mono():
        t[0] += 10.0
        return t[0]

    with pytest.raises(TimeoutError):
        run_job.run_job(
            api_url="https://api.example.com",
            file_path=dummy_mp4,
            language="en",
            demo_code="code",
            max_wait=5.0,
            http_json_fn=lambda m, u, **kw: (
                (201, {"job_id": "j1", "job_token": "t", "upload": {"url": "u", "fields": {}}})
                if u.endswith("/jobs")
                else ((202, {"status": "TRANSCRIBING"}) if u.endswith("/start") else (200, {"job_id": "j1", "status": "TRANSCRIBING"}))
            ),
            upload_fn=lambda u, f, p: 204,
            sleep_fn=lambda _: None,
            monotonic_fn=mono,
        )

    # Terminal FAILED status returns cleanly
    res = run_job.run_job(
        api_url="https://api.example.com",
        file_path=dummy_mp4,
        language="en",
        demo_code="code",
        http_json_fn=lambda m, u, **kw: (
            (201, {"job_id": "j1", "job_token": "t", "upload": {"url": "u", "fields": {}}})
            if u.endswith("/jobs")
            else ((202, {"status": "TRANSCRIBING"}) if u.endswith("/start") else (200, {"job_id": "j1", "status": "FAILED", "error": {"code": "NO_SPEECH"}}))
        ),
        upload_fn=lambda u, f, p: 204,
        sleep_fn=lambda _: None,
        monotonic_fn=lambda: 0.0,
    )
    assert res["status"] == "FAILED"
    assert res["error"]["code"] == "NO_SPEECH"


def test_run_job_transient_429_503_recovery_and_timeout(dummy_mp4):
    polls = iter([
        (429, {"message": "Too Many Requests"}),
        (503, {"error": {"code": "TRY_AGAIN"}}),
        (200, {"job_id": "j1", "status": "DONE", "label": "Ready", "error": None, "recipe": {"version": "h1"}}),
    ])
    sleeps = []

    res = run_job.run_job(
        api_url="https://api.example.com",
        file_path=dummy_mp4,
        language="en",
        demo_code="code",
        http_json_fn=lambda m, u, **kw: (
            (201, {"job_id": "j1", "job_token": "t", "upload": {"url": "u", "fields": {}}})
            if u.endswith("/jobs")
            else ((202, {"status": "TRANSCRIBING"}) if u.endswith("/start") else next(polls))
        ),
        upload_fn=lambda u, f, p: 204,
        sleep_fn=sleeps.append,
        monotonic_fn=lambda: 0.0,
    )
    assert res["status"] == "DONE"
    assert sleeps == [15.0, 15.0]

    # Repeated 503 exceeding max_wait -> TimeoutError
    t = [0.0]

    def mono():
        t[0] += 10.0
        return t[0]

    with pytest.raises(TimeoutError):
        run_job.run_job(
            api_url="https://api.example.com",
            file_path=dummy_mp4,
            language="en",
            demo_code="code",
            max_wait=5.0,
            http_json_fn=lambda m, u, **kw: (
                (201, {"job_id": "j1", "job_token": "t", "upload": {"url": "u", "fields": {}}})
                if u.endswith("/jobs")
                else ((202, {"status": "TRANSCRIBING"}) if u.endswith("/start") else (503, {"error": {"code": "TRY_AGAIN"}}))
            ),
            upload_fn=lambda u, f, p: 204,
            sleep_fn=lambda _: None,
            monotonic_fn=mono,
        )

    # Non-retryable 404 on GET -> raises RuntimeError immediately
    with pytest.raises(RuntimeError, match="GET /jobs/j1 failed"):
        run_job.run_job(
            api_url="https://api.example.com",
            file_path=dummy_mp4,
            language="en",
            demo_code="code",
            http_json_fn=lambda m, u, **kw: (
                (201, {"job_id": "j1", "job_token": "t", "upload": {"url": "u", "fields": {}}})
                if u.endswith("/jobs")
                else ((202, {"status": "TRANSCRIBING"}) if u.endswith("/start") else (404, {"error": {"code": "NOT_FOUND"}}))
            ),
            upload_fn=lambda u, f, p: 204,
            sleep_fn=lambda _: None,
            monotonic_fn=lambda: 0.0,
        )
