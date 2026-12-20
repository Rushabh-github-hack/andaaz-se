"""Offline unit tests for backend/api.py using mocked AWS clients."""

import hashlib
import io
import json
import os
import pytest

import api


class _FakeClientError(Exception):
    def __init__(self, code: str, http_status: int = 400, msg: str = ""):
        super().__init__(msg or code)
        self.response = {
            "Error": {"Code": code, "Message": msg or code},
            "ResponseMetadata": {"HTTPStatusCode": http_status},
        }


class _FakeDynamoDB:
    def __init__(self):
        self.items = {}

    def _key_pk(self, key_dict):
        return key_dict["pk"]["S"]

    def get_item(self, TableName, Key, ConsistentRead=False):
        pk = self._key_pk(Key)
        item = self.items.get(pk)
        return {"Item": dict(item)} if item else {}

    def put_item(self, TableName, Item, ConditionExpression=None):
        pk = Item["pk"]["S"]
        if ConditionExpression == "attribute_not_exists(pk)" and pk in self.items:
            raise _FakeClientError("ConditionalCheckFailedException")
        self.items[pk] = dict(Item)
        return {}

    def update_item(
        self,
        TableName,
        Key,
        UpdateExpression,
        ConditionExpression=None,
        ExpressionAttributeNames=None,
        ExpressionAttributeValues=None,
    ):
        pk = self._key_pk(Key)
        cur = self.items.get(pk)
        vals = ExpressionAttributeValues or {}

        # Daily quota update
        if pk.startswith("quota#"):
            cur_count = int(cur["count"]["N"]) if cur and "count" in cur else 0
            cap = int(vals[":cap"]["N"])
            if cur is not None and cur_count >= cap:
                raise _FakeClientError("ConditionalCheckFailedException")
            self.items[pk] = {
                "pk": {"S": pk},
                "count": {"N": str(cur_count + 1)},
                "expires_at": vals[":exp"],
            }
            return {}

        if not cur:
            raise _FakeClientError("ConditionalCheckFailedException")

        cur_status = cur["status"]["S"]
        if ConditionExpression == "#s = :created" and cur_status != "CREATED":
            raise _FakeClientError("ConditionalCheckFailedException")
        if ConditionExpression == "#s = :trans" and cur_status != "TRANSCRIBING":
            raise _FakeClientError("ConditionalCheckFailedException")
        if ConditionExpression == "#s = :expected" and cur_status != vals[":expected"]["S"]:
            raise _FakeClientError("ConditionalCheckFailedException")
        if ConditionExpression and "run_at = :old_at" in ConditionExpression:
            expected_run = vals[":one"]["N"] if ":one" in vals else vals[":two"]["N"]
            if cur_status != "BUILDING" or cur.get("run", {}).get("N") != expected_run or cur.get("run_at", {}).get("N") != vals[":old_at"]["N"]:
                raise _FakeClientError("ConditionalCheckFailedException")

        if ":trans" in vals and "started_at" in UpdateExpression:
            cur["status"] = vals[":trans"]
            cur["started_at"] = vals[":now"]
        elif ":building" in vals and "#r = :one" in UpdateExpression:
            cur["status"] = vals[":building"]
            cur["run"] = vals[":one"]
            cur["run_at"] = vals[":now"]
        elif "#r = :two" in UpdateExpression and "REMOVE run_owner" in UpdateExpression:
            cur["run"] = vals[":two"]
            cur["run_at"] = vals[":now"]
            cur.pop("run_owner", None)
        elif ":failed" in vals:
            cur["status"] = vals[":failed"]
            cur["error_code"] = vals[":ec"]
        return {}


class _FakeS3:
    def __init__(self):
        self.objects = {}
        self.copy_calls = []

    def generate_presigned_post(self, Bucket, Key, Fields, Conditions, ExpiresIn):
        return {"url": f"https://{Bucket}.s3.amazonaws.com", "fields": {"key": Key}}

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        return f"https://{Params['Bucket']}.s3.amazonaws.com/{Params['Key']}?X-Amz-Signature=sig"

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise _FakeClientError("403", http_status=403)
        return {"ContentLength": len(self.objects[Key])}

    def copy_object(self, Bucket, CopySource, Key, IfNoneMatch=None):
        self.copy_calls.append((CopySource["Key"], Key, IfNoneMatch))
        if Key in self.objects and IfNoneMatch == "*":
            raise _FakeClientError("PreconditionFailed", http_status=412)
        self.objects[Key] = self.objects[CopySource["Key"]]
        return {}

    def get_object(self, Bucket, Key, Range=None):
        data = self.objects[Key]
        if Range == "bytes=0-31":
            data = data[:32]
        return {"Body": io.BytesIO(data)}


class _FakeTranscribe:
    def __init__(self):
        self.jobs = {}
        self.start_error = None
        self.get_error = None

    def start_transcription_job(self, **kwargs):
        if self.start_error:
            raise self.start_error
        self.jobs[kwargs["TranscriptionJobName"]] = {
            "TranscriptionJobName": kwargs["TranscriptionJobName"],
            "TranscriptionJobStatus": "IN_PROGRESS",
        }
        return {}

    def get_transcription_job(self, TranscriptionJobName):
        if self.get_error:
            raise self.get_error
        if TranscriptionJobName not in self.jobs:
            raise _FakeClientError("BadRequestException", 400, "The requested job couldn't be found.")
        return {"TranscriptionJob": self.jobs[TranscriptionJobName]}


class _FakeLambda:
    def __init__(self):
        self.invocations = []

    def invoke(self, FunctionName, InvocationType, Payload):
        self.invocations.append((FunctionName, InvocationType, json.loads(Payload.decode("utf-8"))))
        return {"StatusCode": 202}


@pytest.fixture
def env_and_clients(monkeypatch):
    demo_code = "my-secret-demo-code-24-chars"
    monkeypatch.setenv("DATA_BUCKET", "test-data-bucket")
    monkeypatch.setenv("JOBS_TABLE", "andaaz-jobs")
    monkeypatch.setenv("BUILD_FUNCTION_NAME", "andaaz-build-recipe")
    monkeypatch.setenv("DEMO_CODE_SHA256", hashlib.sha256(demo_code.encode()).hexdigest())
    monkeypatch.setenv("JOBS_ENABLED", "true")
    monkeypatch.setenv("DAILY_JOB_CAP", "20")
    monkeypatch.setenv("ALLOWED_ORIGIN", "http://localhost:5173")

    clients = {
        "dynamodb": _FakeDynamoDB(),
        "s3": _FakeS3(),
        "transcribe": _FakeTranscribe(),
        "lambda": _FakeLambda(),
    }
    return demo_code, clients


def _valid_mp4_bytes(size=64):
    # ftyp box size = 20, brand = isom
    return (20).to_bytes(4, "big") + b"ftypisom" + b"\x00" * (size - 12)


def test_post_jobs_success_and_auth_and_limits(monkeypatch, env_and_clients):
    demo_code, clients = env_and_clients
    now = 1700000000

    # Wrong demo code -> 401
    r_bad = api.lambda_handler(
        {"routeKey": "POST /jobs", "headers": {"x-demo-code": "wrong"}, "body": "{}"},
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_bad["statusCode"] == 401
    assert r_bad["headers"]["Cache-Control"] == "no-store"

    # Success -> 201
    r_ok = api.lambda_handler(
        {
            "routeKey": "POST /jobs",
            "headers": {"X-Demo-Code": demo_code},
            "body": json.dumps({"language": "en", "file_size": 1024, "permission_confirmed": True}),
        },
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_ok["statusCode"] == 201
    body = json.loads(r_ok["body"])
    assert body["upload"]["fields"]["key"] == f"uploads/{body['job_id']}.mp4"
    assert "token_hash" in clients["dynamodb"].items[f"job#{body['job_id']}"]

    # Daily cap reached -> 429
    monkeypatch.setenv("DAILY_JOB_CAP", "1")
    r_cap = api.lambda_handler(
        {
            "routeKey": "POST /jobs",
            "headers": {"X-Demo-Code": demo_code},
            "body": json.dumps({"language": "en", "file_size": 1024, "permission_confirmed": True}),
        },
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_cap["statusCode"] == 429
    assert json.loads(r_cap["body"])["error"]["code"] == "DAILY_LIMIT"

    # Disabled jobs -> 503
    monkeypatch.setenv("JOBS_ENABLED", "false")
    r_dis = api.lambda_handler(
        {"routeKey": "POST /jobs", "headers": {"X-Demo-Code": demo_code}, "body": "{}"},
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_dis["statusCode"] == 503
    assert json.loads(r_dis["body"])["error"]["code"] == "JOBS_DISABLED"


def test_start_job_upload_missing_bad_mp4_duplicate_and_transcribe_failure(env_and_clients):
    demo_code, clients = env_and_clients
    now = 1700000000
    r_create = api.lambda_handler(
        {
            "routeKey": "POST /jobs",
            "headers": {"X-Demo-Code": demo_code},
            "body": json.dumps({"language": "hi_mixed", "file_size": 1024, "permission_confirmed": True}),
        },
        clients=clients,
        now_fn=lambda: now,
    )
    job = json.loads(r_create["body"])
    jid, tok = job["job_id"], job["job_token"]

    # Wrong token / missing job -> same 404
    r_404 = api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": jid}, "headers": {"Authorization": "Bearer wrong"}},
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_404["statusCode"] == 404

    # Missing upload (S3 403) -> 409 UPLOAD_MISSING, job stays CREATED
    r_miss = api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_miss["statusCode"] == 409
    assert clients["dynamodb"].items[f"job#{jid}"]["status"]["S"] == "CREATED"

    # Invalid MP4 header -> 422 FILE_REFUSED
    clients["s3"].objects[f"uploads/{jid}.mp4"] = b"not an mp4 file at all!!"
    r_bad_mp4 = api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_bad_mp4["statusCode"] == 422
    assert clients["dynamodb"].items[f"job#{jid}"]["error_code"]["S"] == "FILE_REFUSED"

    # Valid MP4 + duplicate start
    r_create2 = api.lambda_handler(
        {
            "routeKey": "POST /jobs",
            "headers": {"X-Demo-Code": demo_code},
            "body": json.dumps({"language": "hi_mixed", "file_size": 1024, "permission_confirmed": True}),
        },
        clients=clients,
        now_fn=lambda: now,
    )
    j2 = json.loads(r_create2["body"])
    jid2, tok2 = j2["job_id"], j2["job_token"]
    clients["s3"].objects[f"uploads/{jid2}.mp4"] = _valid_mp4_bytes()

    r_s1 = api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": jid2}, "headers": {"Authorization": f"Bearer {tok2}"}},
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_s1["statusCode"] == 202
    assert json.loads(r_s1["body"])["status"] == "TRANSCRIBING"
    assert clients["s3"].copy_calls[-1] == (f"uploads/{jid2}.mp4", f"videos/{jid2}.mp4", "*")

    # Duplicate start returns 202 without copying again
    copy_count = len(clients["s3"].copy_calls)
    r_s2 = api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": jid2}, "headers": {"Authorization": f"Bearer {tok2}"}},
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_s2["statusCode"] == 202
    assert len(clients["s3"].copy_calls) == copy_count

    # Transcribe start clear refusal -> FAILED
    r_create3 = api.lambda_handler(
        {
            "routeKey": "POST /jobs",
            "headers": {"X-Demo-Code": demo_code},
            "body": json.dumps({"language": "en", "file_size": 1024, "permission_confirmed": True}),
        },
        clients=clients,
        now_fn=lambda: now,
    )
    j3 = json.loads(r_create3["body"])
    clients["s3"].objects[f"uploads/{j3['job_id']}.mp4"] = _valid_mp4_bytes()
    clients["transcribe"].start_error = _FakeClientError("AccessDeniedException", 403)
    r_s3 = api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": j3["job_id"]}, "headers": {"Authorization": f"Bearer {j3['job_token']}"}},
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_s3["statusCode"] == 202
    assert json.loads(r_s3["body"])["status"] == "FAILED"


def test_get_job_transcribe_w1_w3_w5_and_concurrent_polling(env_and_clients):
    demo_code, clients = env_and_clients
    t0 = 1700000000
    r_create = api.lambda_handler(
        {
            "routeKey": "POST /jobs",
            "headers": {"X-Demo-Code": demo_code},
            "body": json.dumps({"language": "en", "file_size": 1024, "permission_confirmed": True}),
        },
        clients=clients,
        now_fn=lambda: t0,
    )
    j = json.loads(r_create["body"])
    jid, tok = j["job_id"], j["job_token"]
    clients["s3"].objects[f"uploads/{jid}.mp4"] = _valid_mp4_bytes()
    api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0,
    )

    # Transcribe COMPLETED -> W1 invokes build_recipe run 1 once; second poll does NOT duplicate invoke
    clients["transcribe"].jobs[f"andaaz-{jid}"] = {
        "TranscriptionJobStatus": "COMPLETED",
        "Transcript": {"TranscriptFileUri": f"https://s3.us-east-1.amazonaws.com/test-data-bucket/transcripts/{jid}.json"},
    }
    r_g1 = api.lambda_handler(
        {"routeKey": "GET /jobs/{id}", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0 + 10,
    )
    assert json.loads(r_g1["body"])["status"] == "BUILDING"
    assert len(clients["lambda"].invocations) == 1
    assert clients["lambda"].invocations[0][2]["run"] == 1

    # Poll again at t0 + 100 (under 180s) -> still 1 invocation
    api.lambda_handler(
        {"routeKey": "GET /jobs/{id}", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0 + 100,
    )
    assert len(clients["lambda"].invocations) == 1

    # Poll at t0 + 195 (> 180s) -> W3 takes over as run 2
    api.lambda_handler(
        {"routeKey": "GET /jobs/{id}", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0 + 195,
    )
    assert len(clients["lambda"].invocations) == 2
    assert clients["lambda"].invocations[1][2]["run"] == 2

    # Poll at t0 + 380 (> 180s after run 2) -> W5 gives up -> FAILED / BUILD_FAILED
    r_g5 = api.lambda_handler(
        {"routeKey": "GET /jobs/{id}", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0 + 380,
    )
    body5 = json.loads(r_g5["body"])
    assert body5["status"] == "FAILED"
    assert body5["error"]["code"] == "BUILD_FAILED"


def test_w1_and_w3_lambda_invoke_failure_does_not_500_and_recovers(env_and_clients, capsys):
    demo_code, clients = env_and_clients
    t0 = 1700000000
    r_create = api.lambda_handler(
        {
            "routeKey": "POST /jobs",
            "headers": {"X-Demo-Code": demo_code},
            "body": json.dumps({"language": "en", "file_size": 1024, "permission_confirmed": True}),
        },
        clients=clients,
        now_fn=lambda: t0,
    )
    j = json.loads(r_create["body"])
    jid, tok = j["job_id"], j["job_token"]
    clients["s3"].objects[f"uploads/{jid}.mp4"] = _valid_mp4_bytes()
    api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0,
    )
    clients["transcribe"].jobs[f"andaaz-{jid}"] = {
        "TranscriptionJobStatus": "COMPLETED",
        "Transcript": {"TranscriptFileUri": f"https://s3.us-east-1.amazonaws.com/test-data-bucket/transcripts/{jid}.json"},
    }

    class FailingLambda:
        def __init__(self):
            self.calls = 0

        def invoke(self, FunctionName, InvocationType, Payload):
            self.calls += 1
            raise RuntimeError("ThrottlingException: Rate exceeded")

    clients["lambda"] = FailingLambda()

    # W1 update succeeds, lam.invoke fails -> returns 200 BUILDING (not 500), logs invoke_failed
    r_w1 = api.lambda_handler(
        {"routeKey": "GET /jobs/{id}", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0 + 10,
    )
    assert r_w1["statusCode"] == 200
    assert json.loads(r_w1["body"])["status"] == "BUILDING"
    assert clients["lambda"].calls == 1
    assert clients["dynamodb"].items[f"job#{jid}"]["status"]["S"] == "BUILDING"
    assert clients["dynamodb"].items[f"job#{jid}"]["run"]["N"] == "1"

    out_log = capsys.readouterr().out
    assert '"reason":"invoke_failed"' in out_log
    assert demo_code not in out_log
    assert tok not in out_log

    # Poll before 180s -> no duplicate invoke
    api.lambda_handler(
        {"routeKey": "GET /jobs/{id}", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0 + 100,
    )
    assert clients["lambda"].calls == 1

    # Poll after 180s -> W3 takeover succeeds, lam.invoke fails -> still 200 BUILDING (not 500), run=2
    r_w3 = api.lambda_handler(
        {"routeKey": "GET /jobs/{id}", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0 + 195,
    )
    assert r_w3["statusCode"] == 200
    assert json.loads(r_w3["body"])["status"] == "BUILDING"
    assert clients["lambda"].calls == 2
    assert clients["dynamodb"].items[f"job#{jid}"]["run"]["N"] == "2"

    # Poll after 180s on run 2 -> W5 gives up -> FAILED / BUILD_FAILED
    r_w5 = api.lambda_handler(
        {"routeKey": "GET /jobs/{id}", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0 + 380,
    )
    assert r_w5["statusCode"] == 200
    assert json.loads(r_w5["body"])["error"]["code"] == "BUILD_FAILED"


def test_w1_conditional_check_failure_does_not_invoke_lambda(env_and_clients):
    demo_code, clients = env_and_clients
    t0 = 1700000000
    r_create = api.lambda_handler(
        {
            "routeKey": "POST /jobs",
            "headers": {"X-Demo-Code": demo_code},
            "body": json.dumps({"language": "en", "file_size": 1024, "permission_confirmed": True}),
        },
        clients=clients,
        now_fn=lambda: t0,
    )
    j = json.loads(r_create["body"])
    jid, tok = j["job_id"], j["job_token"]
    clients["s3"].objects[f"uploads/{jid}.mp4"] = _valid_mp4_bytes()
    api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0,
    )
    clients["transcribe"].jobs[f"andaaz-{jid}"] = {
        "TranscriptionJobStatus": "COMPLETED",
        "Transcript": {"TranscriptFileUri": f"https://s3.us-east-1.amazonaws.com/test-data-bucket/transcripts/{jid}.json"},
    }

    # Simulate another concurrent poll winning W1 just before our update_item
    orig_update = clients["dynamodb"].update_item

    def race_update(**kwargs):
        clients["dynamodb"].items[f"job#{jid}"]["status"] = {"S": "BUILDING"}
        clients["dynamodb"].items[f"job#{jid}"]["run"] = {"N": "1"}
        clients["dynamodb"].items[f"job#{jid}"]["run_at"] = {"N": str(t0 + 9)}
        return orig_update(**kwargs)

    clients["dynamodb"].update_item = race_update
    r_get = api.lambda_handler(
        {"routeKey": "GET /jobs/{id}", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: t0 + 10,
    )
    assert r_get["statusCode"] == 200
    assert json.loads(r_get["body"])["status"] == "BUILDING"
    assert len(clients["lambda"].invocations) == 0


class _RecordingTranscribe(_FakeTranscribe):
    def __init__(self):
        super().__init__()
        self.start_kwargs = []

    def start_transcription_job(self, **kwargs):
        self.start_kwargs.append(kwargs)
        return super().start_transcription_job(**kwargs)


@pytest.mark.parametrize(
    "language, expected_lang_args",
    [
        ("en", {"LanguageCode": "en-IN"}),
        ("hi_mixed", {"IdentifyLanguage": True, "LanguageOptions": ["hi-IN", "en-IN"]}),
    ],
)
def test_FX01_transcribe_language_arguments(env_and_clients, language, expected_lang_args):
    """Pin the Transcribe request (§8.1): no other language setting may appear silently."""
    demo_code, clients = env_and_clients
    clients["transcribe"] = _RecordingTranscribe()
    now = 1700000000
    r_create = api.lambda_handler(
        {
            "routeKey": "POST /jobs",
            "headers": {"X-Demo-Code": demo_code},
            "body": json.dumps({"language": language, "file_size": 1024, "permission_confirmed": True}),
        },
        clients=clients,
        now_fn=lambda: now,
    )
    job = json.loads(r_create["body"])
    jid, tok = job["job_id"], job["job_token"]
    clients["s3"].objects[f"uploads/{jid}.mp4"] = _valid_mp4_bytes()

    r_start = api.lambda_handler(
        {"routeKey": "POST /jobs/{id}/start", "pathParameters": {"id": jid}, "headers": {"Authorization": f"Bearer {tok}"}},
        clients=clients,
        now_fn=lambda: now,
    )
    assert r_start["statusCode"] == 202

    assert len(clients["transcribe"].start_kwargs) == 1
    kwargs = clients["transcribe"].start_kwargs[0]
    lang_keys = {
        "LanguageCode",
        "IdentifyLanguage",
        "IdentifyMultipleLanguages",
        "LanguageOptions",
        "LanguageIdSettings",
        "Settings",
    }
    assert {k: v for k, v in kwargs.items() if k in lang_keys} == expected_lang_args
    assert kwargs["Media"] == {"MediaFileUri": f"s3://test-data-bucket/videos/{jid}.mp4"}
    assert kwargs["MediaFormat"] == "mp4"
