"""Offline unit tests for backend/gemini.py (Interactions API + AI-01 shape)."""

import json
import pytest

import gemini
from check import ValidationError, validate_v1_v2


def _sample_sentences():
    return [
        {"id": "u1", "start": 0.0, "end": 2.0, "text": "Add a little ghee."},
        {"id": "u2", "start": 2.0, "end": 4.0, "text": "Cook on low heat."},
    ]


def _valid_interactions_resp(payload_obj):
    return {
        "status": "completed",
        "model": "gemini-3.5-flash-lite",
        "steps": [
            {"type": "thought", "signature": "abc"},
            {"type": "model_output", "content": [{"type": "text", "text": json.dumps(payload_obj)}]},
        ],
    }


def test_gemini_request_payload_and_ssm_key():
    class FakeSSM:
        def __init__(self):
            self.calls = []

        def get_parameter(self, Name, WithDecryption):
            self.calls.append((Name, WithDecryption))
            return {"Parameter": {"Value": "secret-gemini-key-value"}}

    ssm = FakeSSM()
    key = gemini.fetch_gemini_key(ssm_client=ssm)
    assert key == "secret-gemini-key-value"
    assert ssm.calls == [("/andaaz/gemini-key", True)]

    payload = gemini.build_request_payload(_sample_sentences())
    assert gemini.GEMINI_ENDPOINT == "https://generativelanguage.googleapis.com/v1beta/interactions"
    assert payload["model"] == "gemini-3.5-flash-lite"
    assert payload["store"] is False
    assert payload["generation_config"]["thinking_level"] == "minimal"
    assert payload["response_format"]["type"] == "text"
    assert payload["response_format"]["mime_type"] == "application/json"
    assert payload["response_format"]["schema"] == gemini.SECTION_9_3_SCHEMA


def test_gemini_response_parsing_and_error_cases():
    ok_body = {"steps": [{"sentences": ["u1"], "ingredients": [], "details": []}], "tips": []}
    parsed = gemini.parse_interactions_response(_valid_interactions_resp(ok_body))
    assert parsed == ok_body

    # Missing model_output step, empty output, invalid JSON, incomplete status
    for bad in (
        {"status": "completed", "steps": [{"type": "thought"}]},
        {"status": "completed", "steps": [{"type": "model_output", "content": [{"type": "text", "text": ""}]}]},
        {"status": "completed", "steps": [{"type": "model_output", "content": [{"type": "text", "text": "{bad"}]}]},
        {"status": "incomplete", "steps": []},
    ):
        with pytest.raises(gemini.GeminiError):
            gemini.parse_interactions_response(bad)


def test_gemini_retry_and_budget_and_no_key_leak():
    sents = _sample_sentences()
    ok_body = {"steps": [{"sentences": ["u1", "u2"], "ingredients": [], "details": []}], "tips": []}
    secret_key = "SUPER_SECRET_KEY_VALUE"

    # 1. 429 then 200 with >= 35s budget -> retries once and succeeds
    calls = []

    def post_429_then_ok(payload, api_key, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            return 429, {}
        return 200, _valid_interactions_resp(ok_body)

    res = gemini.request_recipe_structure(
        sents,
        secret_key,
        remaining_budget_fn=lambda: 40.0,
        http_post_fn=post_429_then_ok,
    )
    assert res == ok_body
    assert calls == [25, 25]

    # 2. Timeout then 200 with >= 35s budget -> retries once
    t_calls = [0]

    def post_timeout_then_ok(payload, api_key, timeout):
        t_calls[0] += 1
        if t_calls[0] == 1:
            raise TimeoutError("timed out")
        return 200, _valid_interactions_resp(ok_body)

    assert gemini.request_recipe_structure(sents, secret_key, remaining_budget_fn=lambda: 35.0, http_post_fn=post_timeout_then_ok) == ok_body

    # 3. Retry budget < 35s -> does NOT retry on 503
    b_calls = [0]

    def post_503(payload, api_key, timeout):
        b_calls[0] += 1
        return 503, {}

    with pytest.raises(gemini.GeminiError) as exc_info:
        gemini.request_recipe_structure(sents, secret_key, remaining_budget_fn=lambda: 34.9, http_post_fn=post_503)
    assert b_calls[0] == 1
    assert exc_info.value.category == "gemini"
    assert secret_key not in str(exc_info.value)

    # 4. Auth failure (401/403) -> never retries even with high budget
    a_calls = [0]

    def post_401(payload, api_key, timeout):
        a_calls[0] += 1
        return 401, {}

    with pytest.raises(gemini.GeminiError):
        gemini.request_recipe_structure(sents, secret_key, remaining_budget_fn=lambda: 80.0, http_post_fn=post_401)
    assert a_calls[0] == 1

    # 5. Failed V1/V2 validation -> retries once
    v_calls = [0]

    def post_bad_id_then_ok(payload, api_key, timeout):
        v_calls[0] += 1
        if v_calls[0] == 1:
            return 200, _valid_interactions_resp({"steps": [{"sentences": ["u999"], "ingredients": [], "details": []}], "tips": []})
        return 200, _valid_interactions_resp(ok_body)

    res_v = gemini.request_recipe_structure(
        sents,
        secret_key,
        remaining_budget_fn=lambda: 50.0,
        http_post_fn=post_bad_id_then_ok,
        validate_fn=lambda d: validate_v1_v2(d, sents),
    )
    assert res_v == ok_body
    assert v_calls[0] == 2

    # 6. Exhausted V1/V2 validation failure -> GeminiError with category == "validation"
    v_fail_calls = [0]

    def post_always_bad_id(payload, api_key, timeout):
        v_fail_calls[0] += 1
        return 200, _valid_interactions_resp({"steps": [{"sentences": ["u999"], "ingredients": [], "details": []}], "tips": []})

    with pytest.raises(gemini.GeminiError) as val_exc:
        gemini.request_recipe_structure(
            sents,
            secret_key,
            remaining_budget_fn=lambda: 50.0,
            http_post_fn=post_always_bad_id,
            validate_fn=lambda d: validate_v1_v2(d, sents),
        )
    assert v_fail_calls[0] == 2
    assert val_exc.value.category == "validation"


def test_gemini_http_200_non_json_and_empty_body_sanitized(monkeypatch):
    sents = _sample_sentences()
    secret_key = "SUPER_SECRET_KEY_VALUE"

    class FakeResp:
        def __init__(self, body_bytes):
            self.status = 200
            self._body = body_bytes

        def read(self):
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    for bad_raw in (b"<html>Bad Gateway</html>", b""):
        calls = [0]

        def fake_urlopen(req, timeout=25):
            calls[0] += 1
            return FakeResp(bad_raw)

        monkeypatch.setattr(gemini.urllib.request, "urlopen", fake_urlopen)
        with pytest.raises(gemini.GeminiError) as exc_info:
            gemini.request_recipe_structure(sents, secret_key, remaining_budget_fn=lambda: 80.0)
        assert calls[0] == 1  # Does not retry malformed HTTP 200
        err_msg = str(exc_info.value)
        assert secret_key not in err_msg
        assert "Bad Gateway" not in err_msg
