from app.memory_store import MemoryStore
from tests.helpers import OPERATOR_KEY, PARTNER_KEY, VIEWER_KEY, make_settings

OP = {"X-API-Key": OPERATOR_KEY}
VW = {"X-API-Key": VIEWER_KEY}
PT = {"X-API-Key": PARTNER_KEY}


def _body(**changes):
    body = {
        "tenant_id": "learning-lab",
        "caller_id": "local-engineer",
        "purpose": "Analyst checks a parser",
        "command": "python",
        "code": "print(sum(range(10)))",
        "deadline_seconds": 2.0,
    }
    body.update(changes)
    return body


def _post(client, headers, body, key="api-1"):
    return client.post("/api/v1/executions", json=body, headers={**headers, "Idempotency-Key": key})


async def test_liveness_and_readiness_report_capacity(memory_client):
    client, _ = memory_client
    assert (await client.get("/health/live")).json()["status"] == "alive"
    ready = await client.get("/health/ready")
    assert ready.status_code == 200 and ready.json()["max_concurrent_runs"] == 4


async def test_missing_or_wrong_key_is_401_with_error_envelope(memory_client):
    client, _ = memory_client
    response = await client.get("/api/v1/session")
    assert response.status_code == 401 and response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert (await client.get("/api/v1/session", headers={"X-API-Key": "x" * 40})).status_code == 401
    assert "request_id" in response.json()


async def test_identity_must_match_the_credential(memory_client):
    client, _ = memory_client
    response = await _post(client, PT, _body())
    assert response.status_code == 403 and response.json()["error"]["code"] == "IDENTITY_MISMATCH"


async def test_idempotency_key_is_required(memory_client):
    client, _ = memory_client
    response = await client.post("/api/v1/executions", json=_body(), headers=OP)
    assert response.status_code == 422


async def test_allowed_run_completes_with_evidence(memory_client):
    client, _ = memory_client
    response = await _post(client, OP, _body())
    record = response.json()
    assert response.status_code == 201 and record["status"] == "completed"
    assert record["result"]["stdout"] == "45\n" and record["attempts"] == 1
    assert [s["name"] for s in record["stages"]][:2] == ["ingress.authenticated", "sandbox.prepare"]
    assert record["limits"]["network"] == "none" and record["limits"]["deadline_seconds"] == 2.0


async def test_replay_returns_200_with_the_same_record_and_conflict_is_409(memory_client):
    client, _ = memory_client
    first = (await _post(client, OP, _body(), key="api-2")).json()
    replay = await _post(client, OP, _body(), key="api-2")
    assert replay.status_code == 200 and replay.json()["id"] == first["id"]
    conflict = await _post(client, OP, _body(code="print(1)"), key="api-2")
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


async def test_viewer_cannot_simulate_faults_but_operator_can_and_retry_is_shown(memory_client):
    client, _ = memory_client
    denied = await _post(client, VW, _body(caller_id="support-viewer", simulate="spawn_fail_once"), key="api-3")
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "SIMULATION_NOT_PERMITTED"
    run = (await _post(client, OP, _body(simulate="spawn_fail_once"), key="api-4")).json()
    assert run["status"] == "completed" and run["attempts"] == 2


async def test_lost_result_is_reported_as_unknown_outcome_not_success(memory_client):
    client, _ = memory_client
    record = (await _post(client, OP, _body(simulate="lost_after_start"), key="api-5")).json()
    assert record["status"] == "unknown_outcome" and record["error"]["retryable"] is False


async def test_tenant_isolation_hides_other_tenants_records(memory_client):
    client, _ = memory_client
    record = (await _post(client, OP, _body(), key="api-6")).json()
    own = await client.get(f"/api/v1/executions/{record['id']}", headers=OP)
    other = await client.get(f"/api/v1/executions/{record['id']}", headers=PT)
    assert own.status_code == 200 and other.status_code == 404 and other.json()["error"]["code"] == "NOT_FOUND"
    listing = await client.get("/api/v1/executions", headers=PT)
    assert listing.json() == []


async def test_oversized_body_is_413_before_parsing(memory_client):
    client, _ = memory_client
    response = await client.post(
        "/api/v1/executions",
        content=b"x" * 40000,
        headers={**OP, "Idempotency-Key": "big", "Content-Type": "application/json"},
    )
    assert response.status_code == 413 and response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


async def test_validation_errors_do_not_echo_untrusted_code(memory_client):
    client, _ = memory_client
    secret_like = "print('TOPSECRET-" + "x" * 4000 + "')"
    response = await _post(client, OP, _body(code=secret_like), key="api-7")
    assert response.status_code == 422 and response.json()["error"]["code"] == "VALIDATION_FAILED"
    assert "TOPSECRET" not in response.text


async def test_catalogue_shows_per_caller_grants(memory_client):
    client, _ = memory_client
    rows = {row["name"]: row for row in (await client.get("/api/v1/commands", headers=PT)).json()}
    assert rows["echo"]["allowed_for_caller"] is True and rows["python"]["allowed_for_caller"] is False
    assert rows["python"]["reason"]


async def test_policy_summary_has_no_secrets(memory_client):
    client, _ = memory_client
    body = (await client.get("/api/v1/policy", headers=OP)).text
    assert OPERATOR_KEY not in body and "AUTH_KEYS" not in body and "DATABASE_URL" not in body
    assert '"network":"none"' in body


async def test_audit_is_scoped_by_role(memory_client):
    client, _ = memory_client
    await _post(client, OP, _body(), key="api-8")
    await _post(client, VW, _body(caller_id="support-viewer", purpose="Viewer runs a check"), key="api-9")
    operator_view = (await client.get("/api/v1/audit", headers=OP)).json()
    viewer_view = (await client.get("/api/v1/audit", headers=VW)).json()
    assert {e["caller_id"] for e in operator_view} >= {"local-engineer", "support-viewer"}
    assert {e["caller_id"] for e in viewer_view} == {"support-viewer"}
    assert "execution.completed" in {e["event_type"] for e in operator_view}


async def test_metrics_are_operator_only(memory_client):
    client, _ = memory_client
    assert (await client.get("/metrics", headers=VW)).status_code == 403
    metrics = await client.get("/metrics", headers=OP)
    assert metrics.status_code == 200 and "p34_executions" in metrics.text


async def test_source_endpoint_is_allowlisted(memory_client):
    client, _ = memory_client
    ok = await client.get("/api/v1/code/service", headers=OP)
    assert ok.status_code == 200 and "class ExecutionService" in ok.json()["source"]
    assert (await client.get("/api/v1/code/../../config", headers=OP)).status_code == 404
    assert (await client.get("/api/v1/code/settings", headers=OP)).json()["error"]["code"] == "MODULE_NOT_FOUND"


async def test_docker_request_is_refused_while_disabled(memory_client):
    client, _ = memory_client
    record = (await _post(client, OP, _body(runner="docker"), key="api-10")).json()
    assert record["status"] == "rejected" and record["error"]["code"] == "RUNNER_NOT_ENABLED"


async def test_taxonomy_lists_retryable_flags(memory_client):
    client, _ = memory_client
    rows = {row["category"]: row for row in (await client.get("/api/v1/taxonomy", headers=OP)).json()}
    assert rows["runner_failed"]["retryable"] is True and rows["unknown_outcome"]["retryable"] is False


def test_settings_helper_is_consistent(tmp_path):
    assert make_settings(tmp_path).max_concurrent_runs == 4
    assert MemoryStore().stale_after == 120.0
