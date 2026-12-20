"""Offline unit tests for backend/build_recipe.py (AW-05, AW-06, FH-01, FH-03, FH-06)."""

import io
import json
import pytest

import build_recipe


class _FakeClientError(Exception):
    def __init__(self, code: str, http_status: int = 400):
        super().__init__(code)
        self.response = {
            "Error": {"Code": code},
            "ResponseMetadata": {"HTTPStatusCode": http_status},
        }


class _FakeDynamoDB:
    def __init__(self, initial_item=None):
        self.items = {}
        if initial_item:
            self.items[initial_item["pk"]["S"]] = dict(initial_item)
        self.update_calls = []

    def get_item(self, TableName, Key, ConsistentRead=False):
        pk = Key["pk"]["S"]
        item = self.items.get(pk)
        return {"Item": dict(item)} if item else {}

    def update_item(
        self,
        TableName,
        Key,
        UpdateExpression,
        ConditionExpression=None,
        ExpressionAttributeNames=None,
        ExpressionAttributeValues=None,
    ):
        self.update_calls.append((ConditionExpression, UpdateExpression))
        pk = Key["pk"]["S"]
        cur = self.items.get(pk)
        vals = ExpressionAttributeValues or {}
        if not cur:
            raise _FakeClientError("ConditionalCheckFailedException")

        cur_status = cur["status"]["S"]
        cur_run = cur.get("run", {}).get("N")
        cur_owner = cur.get("run_owner", {}).get("S")
        cur_run_at = int(cur.get("run_at", {}).get("N", "0"))

        # W2 claim
        if "attribute_not_exists(run_owner)" in (ConditionExpression or ""):
            min_at = int(vals[":min_at"]["N"])
            if cur_status != "BUILDING" or cur_run != vals[":run"]["N"] or cur_owner is not None or cur_run_at < min_at:
                raise _FakeClientError("ConditionalCheckFailedException")
            cur["run_owner"] = vals[":owner"]
            return {}

        # W4 finish
        if "run_owner = :owner" in (ConditionExpression or ""):
            if cur_status != "BUILDING" or cur_run != vals[":run"]["N"] or cur_owner != vals[":owner"]["S"]:
                raise _FakeClientError("ConditionalCheckFailedException")
            if ":done" in vals:
                cur["status"] = vals[":done"]
                cur["organized_by"] = vals[":org"]
                cur["recipe"] = vals[":rec"]
            else:
                cur["status"] = vals[":failed"]
                cur["error_code"] = vals[":ec"]
            return {}

        raise AssertionError(f"Unexpected ConditionExpression: {ConditionExpression}")


class _FakeS3:
    def __init__(self, objects=None, errors=None):
        self.objects = dict(objects or {})
        self.errors = list(errors or [])
        self.get_calls = 0

    def get_object(self, Bucket, Key):
        self.get_calls += 1
        if self.errors:
            err = self.errors.pop(0)
            if err is not None:
                raise err
        if Key not in self.objects:
            raise _FakeClientError("404", http_status=404)
        return {"Body": io.BytesIO(self.objects[Key])}


class _FakeSSM:
    def __init__(self, value="fake-gemini-key"):
        self.value = value

    def get_parameter(self, Name, WithDecryption):
        return {"Parameter": {"Value": self.value}}


def _sample_transcript_bytes(job_id="job-1", words=None):
    words = words or [("Add", "0.1", "0.4"), ("ghee", "0.5", "0.9")]
    items = [
        {
            "type": "pronunciation",
            "start_time": st,
            "end_time": en,
            "alternatives": [{"content": w, "confidence": "0.95"}],
        }
        for w, st, en in words
    ]
    items.append({"type": "punctuation", "alternatives": [{"content": "."}]})
    return json.dumps({"jobName": f"andaaz-{job_id}", "results": {"items": items}}).encode("utf-8")


def _building_item(job_id="job-1", run=1, run_at=1000, language="en"):
    return {
        "pk": {"S": f"job#{job_id}"},
        "status": {"S": "BUILDING"},
        "language": {"S": language},
        "run": {"N": str(run)},
        "run_at": {"N": str(run_at)},
    }


def _ai_ok_response(text_obj):
    return 200, {
        "status": "completed",
        "model": "gemini-3.5-flash-lite",
        "steps": [
            {"type": "model_output", "content": [{"type": "text", "text": json.dumps(text_obj)}]}
        ],
    }


def test_AW05_run1_ai_success_and_run2_skips_ai(monkeypatch):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")
    monkeypatch.setenv("AI_ENABLED", "true")

    # Run 1: AI succeeds
    ddb1 = _FakeDynamoDB(_building_item("j1", run=1, run_at=1000))
    s3_1 = _FakeS3({"transcripts/j1.json": _sample_transcript_bytes("j1")})
    ai_payload = {
        "steps": [
            {
                "sentences": ["u1"],
                "ingredients": [{"sentence": "u1", "heard": "ghee", "name_en": "ghee", "amount_heard": ""}],
                "details": [],
            }
        ],
        "tips": [],
    }
    res1 = build_recipe.lambda_handler(
        {"job_id": "j1", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb1, "s3": s3_1, "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        http_post_fn=lambda p, k, t: _ai_ok_response(ai_payload),
        run_owner="owner-1",
    )
    assert json.loads(res1["body"])["status"] == "DONE"
    assert ddb1.items["job#j1"]["status"]["S"] == "DONE"
    assert ddb1.items["job#j1"]["organized_by"]["S"] == "ai"
    rec1 = json.loads(ddb1.items["job#j1"]["recipe"]["S"])
    assert rec1["ingredients"][0]["heard"] == "ghee"

    # Run 2: skips AI even when AI_ENABLED=true
    ddb2 = _FakeDynamoDB(_building_item("j2", run=2, run_at=1000))
    s3_2 = _FakeS3({"transcripts/j2.json": _sample_transcript_bytes("j2")})
    ai_called = [0]

    def fail_if_called(*args):
        ai_called[0] += 1
        raise AssertionError("Run 2 must not call Gemini")

    res2 = build_recipe.lambda_handler(
        {"job_id": "j2", "run": 2, "run_at": 1000},
        clients={"dynamodb": ddb2, "s3": s3_2, "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        http_post_fn=fail_if_called,
        run_owner="owner-2",
    )
    assert ai_called[0] == 0
    assert ddb2.items["job#j2"]["status"]["S"] == "DONE"
    assert ddb2.items["job#j2"]["organized_by"]["S"] == "code"


def test_FH01_gemini_failure_falls_back_to_code_recipe(monkeypatch):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")
    monkeypatch.setenv("AI_ENABLED", "true")

    ddb = _FakeDynamoDB(_building_item("j1", run=1, run_at=1000))
    s3 = _FakeS3({"transcripts/j1.json": _sample_transcript_bytes("j1")})

    res = build_recipe.lambda_handler(
        {"job_id": "j1", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb, "s3": s3, "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        http_post_fn=lambda p, k, t: (503, {}),
        run_owner="owner-1",
    )
    assert json.loads(res["body"])["status"] == "DONE"
    assert ddb.items["job#j1"]["status"]["S"] == "DONE"
    assert ddb.items["job#j1"]["organized_by"]["S"] == "code"
    rec = json.loads(ddb.items["job#j1"]["recipe"]["S"])
    assert rec["ingredients"] == []
    assert rec["tips"] == []
    assert rec["other"] == []
    assert rec["please_check"] == []
    assert [s["text"] for s in rec["sentences"]] == ["Add ghee."]
    for step in rec["steps"]:
        assert step["time"] == {"status": "not_stated"}
        assert step["heat"] == {"status": "not_stated"}
        assert step["done_when"] == {"status": "not_stated"}


def test_AW06_transcript_retries_and_invalid_files(monkeypatch):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")
    sleeps = []

    # 1. S3 403 once, then file succeeds -> DONE
    ddb1 = _FakeDynamoDB(_building_item("j1", run=1, run_at=1000))
    s3_1 = _FakeS3(
        {"transcripts/j1.json": _sample_transcript_bytes("j1")},
        errors=[_FakeClientError("403", 403), None],
    )
    res1 = build_recipe.lambda_handler(
        {"job_id": "j1", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb1, "s3": s3_1, "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        sleep_fn=sleeps.append,
        http_post_fn=lambda p, k, t: (500, {}),
        run_owner="owner-1",
    )
    assert ddb1.items["job#j1"]["status"]["S"] == "DONE"
    assert sleeps == [2.0]

    # 2. S3 404 three times -> FAILED / TRANSCRIPT_UNAVAILABLE
    sleeps2 = []
    ddb2 = _FakeDynamoDB(_building_item("j2", run=1, run_at=1000))
    s3_2 = _FakeS3({})
    build_recipe.lambda_handler(
        {"job_id": "j2", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb2, "s3": s3_2, "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        sleep_fn=sleeps2.append,
        run_owner="owner-2",
    )
    assert s3_2.get_calls == 3
    assert sleeps2 == [2.0, 2.0]
    assert ddb2.items["job#j2"]["status"]["S"] == "FAILED"
    assert ddb2.items["job#j2"]["error_code"]["S"] == "TRANSCRIPT_UNAVAILABLE"

    # 3. Wrong jobName in transcript -> FAILED / TRANSCRIPT_UNAVAILABLE
    ddb3 = _FakeDynamoDB(_building_item("j3", run=1, run_at=1000))
    s3_3 = _FakeS3({"transcripts/j3.json": _sample_transcript_bytes("other-job")})
    build_recipe.lambda_handler(
        {"job_id": "j3", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb3, "s3": s3_3, "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-3",
    )
    assert ddb3.items["job#j3"]["error_code"]["S"] == "TRANSCRIPT_UNAVAILABLE"

    # 4. S3 500 transient -> ends without writing (stays BUILDING)
    ddb4 = _FakeDynamoDB(_building_item("j4", run=1, run_at=1000))
    s3_4 = _FakeS3({}, errors=[_FakeClientError("InternalError", 500)])
    build_recipe.lambda_handler(
        {"job_id": "j4", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb4, "s3": s3_4, "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-4",
    )
    assert ddb4.items["job#j4"]["status"]["S"] == "BUILDING"


def test_FH06_late_claim_lost_ownership_and_w2_consistent_recovery(monkeypatch):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")

    # 1. Claim > 75 s after run_at -> refused without writing
    ddb1 = _FakeDynamoDB(_building_item("j1", run=1, run_at=1000))
    res1 = build_recipe.lambda_handler(
        {"job_id": "j1", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb1, "s3": _FakeS3(), "ssm": _FakeSSM()},
        now_fn=lambda: 1076,
        run_owner="owner-1",
    )
    assert json.loads(res1["body"])["status"] == "NOT_CLAIMED"
    assert len(ddb1.update_calls) == 0

    # 2. W4 fails when run 2 has taken over -> lost_ownership, run 2 item untouched
    ddb2 = _FakeDynamoDB(_building_item("j2", run=1, run_at=1000))
    s3_2 = _FakeS3({"transcripts/j2.json": _sample_transcript_bytes("j2")})

    def takeover_during_ai(*args):
        ddb2.items["job#j2"]["run"]["N"] = "2"
        ddb2.items["job#j2"]["run_owner"] = {"S": "owner-2"}
        ddb2.items["job#j2"]["status"] = {"S": "DONE"}
        ddb2.items["job#j2"]["recipe"] = {"S": '{"version":"h1","winner":"run2"}'}
        return 500, {}

    res2 = build_recipe.lambda_handler(
        {"job_id": "j2", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb2, "s3": s3_2, "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        http_post_fn=takeover_during_ai,
        run_owner="owner-1",
    )
    assert json.loads(res2["body"])["status"] == "LOST_OWNERSHIP"
    assert ddb2.items["job#j2"]["recipe"]["S"] == '{"version":"h1","winner":"run2"}'

    # 3. Lost answer on W2 -> consistent read sees own run_owner and proceeds
    ddb3 = _FakeDynamoDB(_building_item("j3", run=1, run_at=1000))
    s3_3 = _FakeS3({"transcripts/j3.json": _sample_transcript_bytes("j3")})
    orig_update = ddb3.update_item

    def lost_w2_answer(**kwargs):
        if "attribute_not_exists(run_owner)" in (kwargs.get("ConditionExpression") or ""):
            orig_update(**kwargs)
            raise _FakeClientError("ConditionalCheckFailedException")
        return orig_update(**kwargs)

    ddb3.update_item = lost_w2_answer
    res3 = build_recipe.lambda_handler(
        {"job_id": "j3", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb3, "s3": s3_3, "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        http_post_fn=lambda p, k, t: (503, {}),
        run_owner="owner-3",
    )
    assert json.loads(res3["body"])["status"] == "DONE"
    assert ddb3.items["job#j3"]["status"]["S"] == "DONE"


def test_FH01_no_speech_and_too_long(monkeypatch):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")

    # Empty transcript items -> NO_SPEECH
    ddb1 = _FakeDynamoDB(_building_item("j1", run=1, run_at=1000))
    empty_tx = json.dumps({"jobName": "andaaz-j1", "results": {"items": []}}).encode("utf-8")
    build_recipe.lambda_handler(
        {"job_id": "j1", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb1, "s3": _FakeS3({"transcripts/j1.json": empty_tx}), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-1",
    )
    assert ddb1.items["job#j1"]["status"]["S"] == "FAILED"
    assert ddb1.items["job#j1"]["error_code"]["S"] == "NO_SPEECH"


def _make_n_sentence_transcript(job_id: str, count: int) -> bytes:
    items = []
    t = 0.0
    for i in range(count):
        for w in ("Add", "some", f"word{i}"):
            st = f"{t:.2f}"
            en = f"{t + 0.3:.2f}"
            items.append({
                "type": "pronunciation",
                "start_time": st,
                "end_time": en,
                "alternatives": [{"content": w, "confidence": "0.95"}],
            })
            t += 0.4
        items.append({"type": "punctuation", "alternatives": [{"content": "."}]})
        t += 0.5
    return json.dumps({"jobName": f"andaaz-{job_id}", "results": {"items": items}}).encode("utf-8")


def test_M4_sentence_limit_400_boundary_and_401_too_long(monkeypatch):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")
    monkeypatch.setenv("AI_ENABLED", "false")

    # Exactly 400 sentences -> DONE
    ddb_ok = _FakeDynamoDB(_building_item("j400", run=1, run_at=1000))
    res_ok = build_recipe.lambda_handler(
        {"job_id": "j400", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_ok, "s3": _FakeS3({"transcripts/j400.json": _make_n_sentence_transcript("j400", 400)}), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-400",
    )
    assert json.loads(res_ok["body"])["status"] == "DONE"
    assert ddb_ok.items["job#j400"]["status"]["S"] == "DONE"
    assert len(json.loads(ddb_ok.items["job#j400"]["recipe"]["S"])["sentences"]) == 400

    # 401 sentences -> FAILED / TOO_LONG
    ddb_bad = _FakeDynamoDB(_building_item("j401", run=1, run_at=1000))
    res_bad = build_recipe.lambda_handler(
        {"job_id": "j401", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_bad, "s3": _FakeS3({"transcripts/j401.json": _make_n_sentence_transcript("j401", 401)}), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-401",
    )
    assert json.loads(res_bad["body"])["code"] == "TOO_LONG"
    assert ddb_bad.items["job#j401"]["status"]["S"] == "FAILED"
    assert ddb_bad.items["job#j401"]["error_code"]["S"] == "TOO_LONG"


def test_M4_recipe_380kib_and_complete_ddb_400kib_item_size_guards(monkeypatch):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")
    monkeypatch.setenv("AI_ENABLED", "false")

    # 1. Recipe JSON just under/at 380 KiB -> DONE
    ddb_ok = _FakeDynamoDB(_building_item("jok", run=1, run_at=1000))
    long_word = "a" * 190000
    tx_under = _sample_transcript_bytes("jok", words=[(long_word, "0.1", "0.5"), (long_word, "0.6", "1.0")])
    res_ok = build_recipe.lambda_handler(
        {"job_id": "jok", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_ok, "s3": _FakeS3({"transcripts/jok.json": tx_under}), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-ok",
    )
    assert ddb_ok.items["job#jok"]["status"]["S"] == "DONE"
    assert len(ddb_ok.items["job#jok"]["recipe"]["S"].encode("utf-8")) <= build_recipe.MAX_RECIPE_BYTES

    # 2. Recipe JSON > 380 KiB -> FAILED / TOO_LONG
    ddb_big_rec = _FakeDynamoDB(_building_item("jbig", run=1, run_at=1000))
    huge_word = "a" * (381 * 1024)
    tx_over = _sample_transcript_bytes("jbig", words=[(huge_word, "0.1", "0.5")])
    res_big = build_recipe.lambda_handler(
        {"job_id": "jbig", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_big_rec, "s3": _FakeS3({"transcripts/jbig.json": tx_over}), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-big",
    )
    assert json.loads(res_big["body"])["code"] == "TOO_LONG"
    assert ddb_big_rec.items["job#jbig"]["status"]["S"] == "FAILED"
    assert ddb_big_rec.items["job#jbig"]["error_code"]["S"] == "TOO_LONG"

    # 3. Recipe JSON <= 380 KiB, but total DynamoDB item (with other attributes) > 400 KiB -> FAILED / TOO_LONG
    item_with_extra = _building_item("jddb", run=1, run_at=1000)
    item_with_extra["extra_attr"] = {"S": "x" * (25 * 1024)}
    ddb_total_over = _FakeDynamoDB(item_with_extra)
    # 379 KiB recipe + 25 KiB existing attribute > 400 KiB total
    word_379k = "a" * (379 * 1024)
    tx_total = _sample_transcript_bytes("jddb", words=[(word_379k, "0.1", "0.5")])
    res_total = build_recipe.lambda_handler(
        {"job_id": "jddb", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_total_over, "s3": _FakeS3({"transcripts/jddb.json": tx_total}), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-total",
    )
    assert json.loads(res_total["body"])["code"] == "TOO_LONG"
    assert ddb_total_over.items["job#jddb"]["status"]["S"] == "FAILED"
    assert ddb_total_over.items["job#jddb"]["error_code"]["S"] == "TOO_LONG"


def test_M4_competing_owner_claim_deadline_boundary_and_ai_disabled(monkeypatch):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")

    # 1. Competing run_owner on W2 ConsistentRead -> NOT_CLAIMED
    item_owned = _building_item("jcomp", run=1, run_at=1000)
    item_owned["run_owner"] = {"S": "winner-owner"}
    ddb_comp = _FakeDynamoDB(item_owned)
    res_comp = build_recipe.lambda_handler(
        {"job_id": "jcomp", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_comp, "s3": _FakeS3(), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="loser-owner",
    )
    assert json.loads(res_comp["body"])["status"] == "NOT_CLAIMED"
    assert ddb_comp.items["job#jcomp"]["run_owner"]["S"] == "winner-owner"

    # 2. Exact 75s deadline boundary: now - run_at == 75 allowed; == 76 refused
    ddb_75 = _FakeDynamoDB(_building_item("j75", run=1, run_at=1000))
    res_75 = build_recipe.lambda_handler(
        {"job_id": "j75", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_75, "s3": _FakeS3({"transcripts/j75.json": _sample_transcript_bytes("j75")}), "ssm": _FakeSSM()},
        now_fn=lambda: 1075,
        http_post_fn=lambda p, k, t: (503, {}),
        run_owner="owner-75",
    )
    assert json.loads(res_75["body"])["status"] == "DONE"

    ddb_76 = _FakeDynamoDB(_building_item("j76", run=1, run_at=1000))
    res_76 = build_recipe.lambda_handler(
        {"job_id": "j76", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_76, "s3": _FakeS3(), "ssm": _FakeSSM()},
        now_fn=lambda: 1076,
        run_owner="owner-76",
    )
    assert json.loads(res_76["body"])["status"] == "NOT_CLAIMED"
    assert len(ddb_76.update_calls) == 0

    # 3. AI_ENABLED=false on Run 1 skips Gemini
    monkeypatch.setenv("AI_ENABLED", "false")
    ddb_noai = _FakeDynamoDB(_building_item("jnoai", run=1, run_at=1000))
    called = [0]

    def should_not_call(*args):
        called[0] += 1
        raise AssertionError("Gemini must not be called when AI_ENABLED=false")

    res_noai = build_recipe.lambda_handler(
        {"job_id": "jnoai", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_noai, "s3": _FakeS3({"transcripts/jnoai.json": _sample_transcript_bytes("jnoai")}), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        http_post_fn=should_not_call,
        run_owner="owner-noai",
    )
    assert called[0] == 0
    assert json.loads(res_noai["body"])["status"] == "DONE"
    assert ddb_noai.items["job#jnoai"]["organized_by"]["S"] == "code"


def test_M4_malformed_transcript_json_s3_timeout_and_api_error_messages(monkeypatch):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")

    # 1. Malformed JSON -> FAILED / TRANSCRIPT_UNAVAILABLE
    ddb_bad_json = _FakeDynamoDB(_building_item("jbad", run=1, run_at=1000))
    build_recipe.lambda_handler(
        {"job_id": "jbad", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_bad_json, "s3": _FakeS3({"transcripts/jbad.json": b"{bad-json"}), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-bad",
    )
    assert ddb_bad_json.items["job#jbad"]["status"]["S"] == "FAILED"
    assert ddb_bad_json.items["job#jbad"]["error_code"]["S"] == "TRANSCRIPT_UNAVAILABLE"

    # 2. Missing results.items list -> FAILED / TRANSCRIPT_UNAVAILABLE
    ddb_no_items = _FakeDynamoDB(_building_item("jnoitems", run=1, run_at=1000))
    bad_struct = json.dumps({"jobName": "andaaz-jnoitems", "results": {}}).encode("utf-8")
    build_recipe.lambda_handler(
        {"job_id": "jnoitems", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_no_items, "s3": _FakeS3({"transcripts/jnoitems.json": bad_struct}), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-noitems",
    )
    assert ddb_no_items.items["job#jnoitems"]["status"]["S"] == "FAILED"
    assert ddb_no_items.items["job#jnoitems"]["error_code"]["S"] == "TRANSCRIPT_UNAVAILABLE"

    # 3. Transient S3 TimeoutError -> stays BUILDING (no DDB write)
    ddb_to = _FakeDynamoDB(_building_item("jto", run=1, run_at=1000))
    res_to = build_recipe.lambda_handler(
        {"job_id": "jto", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb_to, "s3": _FakeS3({}, errors=[TimeoutError("S3 read timeout")]), "ssm": _FakeSSM()},
        now_fn=lambda: 1010,
        run_owner="owner-to",
    )
    assert json.loads(res_to["body"])["status"] == "TRANSIENT_S3_ERROR"
    assert ddb_to.items["job#jto"]["status"]["S"] == "BUILDING"

    # 4. api.py user-facing error messages for NO_SPEECH and TOO_LONG (M4-02)
    import api
    assert api._ERROR_MESSAGES["NO_SPEECH"] == "We couldn't hear any speech."
    assert api._ERROR_MESSAGES["TOO_LONG"] == "This video is too long for the demo."


def test_M4_ai_fallback_diagnostic_codes_and_no_secret_leak(monkeypatch, capsys):
    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")
    monkeypatch.setenv("AI_ENABLED", "true")

    def _run_case(ssm_client, http_fn=None, monkeypatch_check=None):
        ddb = _FakeDynamoDB(_building_item("jdiag", run=1, run_at=1000))
        s3 = _FakeS3({"transcripts/jdiag.json": _sample_transcript_bytes("jdiag")})
        capsys.readouterr()
        res = build_recipe.lambda_handler(
            {"job_id": "jdiag", "run": 1, "run_at": 1000},
            clients={"dynamodb": ddb, "s3": s3, "ssm": ssm_client},
            now_fn=lambda: 1010,
            http_post_fn=http_fn,
            run_owner="owner-diag",
        )
        out = capsys.readouterr().out
        lines = [json.loads(line) for line in out.strip().splitlines() if line.strip()]
        assert json.loads(res["body"])["status"] == "DONE"
        assert ddb.items["job#jdiag"]["status"]["S"] == "DONE"
        assert ddb.items["job#jdiag"]["organized_by"]["S"] == "code"
        rec = json.loads(ddb.items["job#jdiag"]["recipe"]["S"])
        assert rec["ingredients"] == []
        return lines, out

    # 1. Key retrieval failure -> code=ai_key_fetch, reason=ai_fallback_key
    class _FailingSSM:
        def get_parameter(self, Name, WithDecryption):
            raise RuntimeError("SECRET_EXCEPTION_TOKEN_DO_NOT_LOG")

    lines1, raw1 = _run_case(_FailingSSM())
    assert {"job_id": "jdiag", "run": 1, "code": "ai_key_fetch", "reason": "ai_fallback_key"} in lines1
    assert "SECRET_EXCEPTION_TOKEN_DO_NOT_LOG" not in raw1

    # 2. Gemini HTTP/API failure -> code=ai_request, reason=ai_fallback_gemini
    lines2, raw2 = _run_case(_FakeSSM("SECRET_KEY_VALUE_123"), http_fn=lambda p, k, t: (400, {}))
    assert {"job_id": "jdiag", "run": 1, "code": "ai_request", "reason": "ai_fallback_gemini"} in lines2
    assert "SECRET_KEY_VALUE_123" not in raw2

    # 3. Gemini timeout -> code=ai_request, reason=ai_fallback_timeout
    def _timeout_http(p, k, t):
        raise TimeoutError("SENSITIVE_TIMEOUT_URL")

    lines3, raw3 = _run_case(_FakeSSM("SECRET_KEY_VALUE_123"), http_fn=_timeout_http)
    assert {"job_id": "jdiag", "run": 1, "code": "ai_request", "reason": "ai_fallback_timeout"} in lines3
    assert "SENSITIVE_TIMEOUT_URL" not in raw3
    assert "SECRET_KEY_VALUE_123" not in raw3

    # 4. Recipe/schema validation failure -> code=ai_validation, reason=ai_fallback_validation
    valid_ai = {
        "steps": [{"sentences": ["u1"], "ingredients": [], "details": []}],
        "tips": [],
    }

    def _raise_val_err(*args, **kwargs):
        raise build_recipe.ValidationError("SENSITIVE_MODEL_PAYLOAD")

    monkeypatch.setattr(build_recipe, "check_and_build_recipe", _raise_val_err)
    lines4, raw4 = _run_case(_FakeSSM("SECRET_KEY_VALUE_123"), http_fn=lambda p, k, t: _ai_ok_response(valid_ai))
    assert {"job_id": "jdiag", "run": 1, "code": "ai_validation", "reason": "ai_fallback_validation"} in lines4
    assert "SENSITIVE_MODEL_PAYLOAD" not in raw4

    # 5. Unexpected exception -> code=ai_validation, reason=ai_fallback_unexpected
    def _raise_unexpected(*args, **kwargs):
        raise RuntimeError("SENSITIVE_UNEXPECTED_MSG")

    monkeypatch.setattr(build_recipe, "check_and_build_recipe", _raise_unexpected)
    lines5, raw5 = _run_case(_FakeSSM("SECRET_KEY_VALUE_123"), http_fn=lambda p, k, t: _ai_ok_response(valid_ai))
    assert {"job_id": "jdiag", "run": 1, "code": "ai_validation", "reason": "ai_fallback_unexpected"} in lines5
    assert "SENSITIVE_UNEXPECTED_MSG" not in raw5

    # 6. Wrapped V1/V2 validation failure inside request_recipe_structure -> code=ai_request, reason=ai_fallback_validation
    bad_v1_v2_ai = {
        "steps": [{"sentences": ["u999"], "ingredients": [], "details": []}],
        "tips": [],
    }
    v_calls = [0]

    def _bad_v1_v2_http(p, k, t):
        v_calls[0] += 1
        return _ai_ok_response(bad_v1_v2_ai)

    lines6, raw6 = _run_case(_FakeSSM("SECRET_KEY_VALUE_123"), http_fn=_bad_v1_v2_http)
    assert v_calls[0] == 2
    assert {"job_id": "jdiag", "run": 1, "code": "ai_request", "reason": "ai_fallback_validation"} in lines6
    assert "u999" not in raw6
    assert "SECRET_KEY_VALUE_123" not in raw6


def test_FX02_T09a_diagnostic_counts_and_versions(monkeypatch, capsys):
    import hashlib
    import re
    import gemini

    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")
    monkeypatch.setenv("AI_ENABLED", "true")
    monkeypatch.setenv("MODEL_ID", "gemini-3.5-flash-lite")

    transcript_payload = {
        "jobName": "andaaz-jt09a",
        "status": "COMPLETED",
        "results": {
            "items": [
                {"type": "pronunciation", "start_time": "0.1", "end_time": "0.3", "alternatives": [{"content": "Add", "confidence": "0.95"}]},
                {"type": "pronunciation", "start_time": "0.4", "end_time": "0.6", "alternatives": [{"content": "fresh", "confidence": "0.95"}]},
                {"type": "pronunciation", "start_time": "0.7", "end_time": "0.9", "alternatives": [{"content": "salt", "confidence": "0.95"}]},
                {"type": "punctuation", "alternatives": [{"content": "."}]},
                {"type": "pronunciation", "start_time": "1.0", "end_time": "1.2", "alternatives": [{"content": "Do", "confidence": "0.95"}]},
                {"type": "pronunciation", "start_time": "1.3", "end_time": "1.5", "alternatives": [{"content": "not", "confidence": "0.95"}]},
                {"type": "pronunciation", "start_time": "1.6", "end_time": "1.8", "alternatives": [{"content": "add", "confidence": "0.95"}]},
                {"type": "pronunciation", "start_time": "1.9", "end_time": "2.1", "alternatives": [{"content": "water", "confidence": "0.95"}]},
                {"type": "punctuation", "alternatives": [{"content": "."}]},
                {"type": "pronunciation", "start_time": "2.2", "end_time": "2.4", "alternatives": [{"content": "Stir", "confidence": "0.95"}]},
                {"type": "pronunciation", "start_time": "2.5", "end_time": "2.7", "alternatives": [{"content": "the", "confidence": "0.95"}]},
                {"type": "pronunciation", "start_time": "2.8", "end_time": "3.0", "alternatives": [{"content": "curry", "confidence": "0.95"}]},
                {"type": "punctuation", "alternatives": [{"content": "."}]},
            ]
        },
    }
    ai_answer = {
        "steps": [
            {
                "sentences": ["u1", "u2"],
                "ingredients": [
                    # V3 drop (u3 not in step 1 sentences)
                    {"sentence": "u3", "heard": "Stir", "name_en": "stir", "amount_heard": ""},
                    # V4 drop ("sugar" not in u1)
                    {"sentence": "u1", "heard": "sugar", "name_en": "sugar", "amount_heard": ""},
                    # V6 drop (u2 has negation "not")
                    {"sentence": "u2", "heard": "water", "name_en": "water", "amount_heard": ""},
                    # V11 drop (non-empty "2 cups salt" rejected by V11; ingredient kept with name_en=None)
                    {"sentence": "u1", "heard": "salt", "name_en": "2 cups salt", "amount_heard": "1/2 cup"},
                ],
                "details": [],
            }
        ],
        "tips": ["u3"],
    }

    ddb = _FakeDynamoDB(_building_item("jt09a", run=1, run_at=1000))
    s3 = _FakeS3({"transcripts/jt09a.json": json.dumps(transcript_payload).encode("utf-8")})
    capsys.readouterr()

    res = build_recipe.lambda_handler(
        {"job_id": "jt09a", "run": 1, "run_at": 1000},
        clients={"dynamodb": ddb, "s3": s3, "ssm": _FakeSSM("SECRET_KEY_VALUE_123")},
        now_fn=lambda: 1010,
        http_post_fn=lambda p, k, t: _ai_ok_response(ai_answer),
        run_owner="owner-t09a",
    )
    assert json.loads(res["body"])["organized_by"] == "ai"

    out = capsys.readouterr().out
    lines = [json.loads(line) for line in out.strip().splitlines() if line.strip()]
    diag_lines = [line for line in lines if line.get("code") == "ai_diag"]
    assert len(diag_lines) == 1
    diag = diag_lines[0]

    expected_sha = hashlib.sha256(gemini.SYSTEM_INSTRUCTION.encode("utf-8")).hexdigest()[:12]
    assert diag["job_id"] == "jt09a"
    assert diag["run"] == 1
    assert diag["model"] == "gemini-3.5-flash-lite"
    assert diag["prompt_sha"] == expected_sha
    assert re.fullmatch(r"[0-9a-f]{12}", diag["prompt_sha"])
    assert diag["code_ver"] == build_recipe.CODE_VERSION and bool(diag["code_ver"])
    assert diag["drop_v3"] == 1
    assert diag["drop_v4"] == 1
    assert diag["drop_v6"] == 1
    assert diag["drop_v11"] == 1
    assert "v1_code" not in diag
    assert "SECRET_KEY_VALUE_123" not in out


def test_FX02_T09b_no_text_leakage_and_closed_v1_code(monkeypatch, capsys):
    import gemini

    monkeypatch.setenv("DATA_BUCKET", "bkt")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")
    monkeypatch.setenv("AI_ENABLED", "true")

    secret_phrase = "chopped_potatoes_secret_phrase"
    transcript_payload = {
        "jobName": "andaaz-jt09b",
        "status": "COMPLETED",
        "results": {
            "items": [
                {"type": "pronunciation", "start_time": "0.1", "end_time": "0.4", "alternatives": [{"content": "Add", "confidence": "0.95"}]},
                {"type": "pronunciation", "start_time": "0.5", "end_time": "0.8", "alternatives": [{"content": secret_phrase, "confidence": "0.95"}]},
                {"type": "punctuation", "alternatives": [{"content": "."}]},
            ]
        },
    }

    def _run_bad_resp(resp_obj):
        ddb = _FakeDynamoDB(_building_item("jt09b", run=1, run_at=1000))
        s3 = _FakeS3({"transcripts/jt09b.json": json.dumps(transcript_payload).encode("utf-8")})
        capsys.readouterr()
        res = build_recipe.lambda_handler(
            {"job_id": "jt09b", "run": 1, "run_at": 1000},
            clients={"dynamodb": ddb, "s3": s3, "ssm": _FakeSSM("SECRET_KEY_VALUE_123")},
            now_fn=lambda: 1010,
            http_post_fn=lambda p, k, t: (200, resp_obj),
            run_owner="owner-t09b",
        )
        assert json.loads(res["body"])["organized_by"] == "code"
        out = capsys.readouterr().out
        assert secret_phrase not in out
        assert "SECRET_KEY_VALUE_123" not in out
        lines = [json.loads(line) for line in out.strip().splitlines() if line.strip()]
        diag_lines = [line for line in lines if line.get("code") == "ai_diag"]
        assert len(diag_lines) == 1
        return diag_lines[0]

    # 1. Invalid JSON containing a sentence phrase -> v1_code="json", zero phrase leak
    d1 = _run_bad_resp({
        "status": "completed",
        "steps": [{"type": "model_output", "content": [{"type": "text", "text": f"{{not_json {secret_phrase}"}]}],
    })
    assert d1["v1_code"] == "json"
    assert d1["v1_code"] in gemini.V1_FAILURE_CODES

    # 2. Invalid interaction status containing user-controlled text -> v1_code="status"
    d2 = _run_bad_resp({"status": f"failed_{secret_phrase}", "steps": []})
    assert d2["v1_code"] == "status"
    assert d2["v1_code"] in gemini.V1_FAILURE_CODES

    # 3. Unknown sentence ID containing user-controlled text -> v1_code="unknown_id"
    d3 = _run_bad_resp(_ai_ok_response({
        "steps": [{"sentences": [f"bad_{secret_phrase}"], "ingredients": [], "details": []}],
        "tips": [],
    })[1])
    assert d3["v1_code"] == "unknown_id"
    assert d3["v1_code"] in gemini.V1_FAILURE_CODES

    # 4. Unexpected schema key containing user-controlled text -> v1_code="schema"
    d4 = _run_bad_resp(_ai_ok_response({
        f"extra_{secret_phrase}": 1,
        "steps": [{"sentences": ["u1"], "ingredients": [], "details": []}],
        "tips": [],
    })[1])
    assert d4["v1_code"] == "schema"
    assert d4["v1_code"] in gemini.V1_FAILURE_CODES
