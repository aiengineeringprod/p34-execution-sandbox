"""Replays the versioned scenario set in fixtures/scenarios.json through the real API and runner."""

import json
from pathlib import Path

import pytest

from app.memory_store import MemoryStore
from tests.conftest import running_app
from tests.helpers import PRINCIPALS, make_settings

SCENARIOS = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "scenarios.json").read_text())
KEYS = {
    "operator": "test-operator-key-0123456789abcdefghij",
    "viewer": "test-viewer-key-0123456789abcdefghijk",
    "partner": "test-partner-key-0123456789abcdefghijk",
}


def test_scenario_set_has_positive_negative_and_boundary_cases():
    assert len(SCENARIOS) >= 10
    kinds = {scenario["kind"] for scenario in SCENARIOS}
    assert {"positive", "negative", "boundary", "adversarial"} <= kinds


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
async def test_scenario(scenario, tmp_path):
    principal = PRINCIPALS[scenario["principal"]]
    store = MemoryStore()
    async with running_app(make_settings(tmp_path / "sb"), store) as client:
        body = {**scenario["request"], "tenant_id": principal.tenant_id, "caller_id": principal.caller_id}
        if scenario["request"].get("code") == "@REPEAT_4000":
            body["code"] = "#" * 4000
        if scenario["request"].get("code") == "@REPEAT_4001":
            body["code"] = "#" * 4001
        response = await client.post(
            "/api/v1/executions",
            json=body,
            headers={"X-API-Key": KEYS[scenario["principal"]], "Idempotency-Key": f"scn-{scenario['id']}"},
        )
    expect = scenario["expect"]
    assert response.status_code == expect["http"], response.text
    payload = response.json()
    if expect["http"] != 201:
        assert payload["error"]["code"] == expect["error_code"]
        return
    assert payload["status"] == expect["status"]
    if "error_code" in expect:
        assert payload["error"]["code"] == expect["error_code"]
    if "termination" in expect:
        assert payload["result"]["termination"] == expect["termination"]
    if "attempts" in expect:
        assert payload["attempts"] == expect["attempts"]
    if "stdout" in expect:
        assert payload["result"]["stdout"] == expect["stdout"]
    if "stdout_contains" in expect:
        assert expect["stdout_contains"] in payload["result"]["stdout"]
