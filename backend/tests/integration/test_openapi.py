import json
from pathlib import Path

from app.main import create_app
from tests.helpers import make_settings

ROOT = Path(__file__).resolve().parents[3]


def test_every_operation_is_documented_and_tagged(tmp_path):
    schema = create_app(make_settings(tmp_path)).openapi()
    operations = [(path, method, op) for path, methods in schema["paths"].items() for method, op in methods.items()]
    assert len(operations) >= 10
    for path, method, op in operations:
        assert op.get("summary"), f"{method} {path} lacks a summary"
        assert op.get("tags"), f"{method} {path} lacks tags"


def test_execution_request_has_named_examples(tmp_path):
    schema = create_app(make_settings(tmp_path)).openapi()
    request = schema["paths"]["/api/v1/executions"]["post"]["requestBody"]["content"]["application/json"]
    assert set(request["examples"]) == {"python_snippet", "echo_literal", "fork_bomb_contained"}


def test_committed_contract_matches_live_spec(tmp_path):
    committed = json.loads((ROOT / "api" / "openapi.json").read_text())
    live = json.loads(json.dumps(create_app(make_settings(tmp_path)).openapi()))
    assert committed == live, "api/openapi.json is stale; re-export it from the running app"
