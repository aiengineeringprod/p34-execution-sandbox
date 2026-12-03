from app.config import DEFAULT_TENANT_COMMANDS, DEFAULT_TENANT_MAX_DEADLINE, Settings
from app.contracts import ExecutionRequest, Principal

OPERATOR_KEY = "test-operator-key-0123456789abcdefghij"
VIEWER_KEY = "test-viewer-key-0123456789abcdefghijk"
PARTNER_KEY = "test-partner-key-0123456789abcdefghijk"
OPERATOR = Principal(tenant_id="learning-lab", caller_id="local-engineer", role="operator")
VIEWER = Principal(tenant_id="learning-lab", caller_id="support-viewer", role="viewer")
PARTNER = Principal(tenant_id="partner-tenant", caller_id="partner-agent", role="viewer")
AUTH_KEYS = {OPERATOR_KEY: OPERATOR, VIEWER_KEY: VIEWER, PARTNER_KEY: PARTNER}
PRINCIPALS = {"operator": OPERATOR, "viewer": VIEWER, "partner": PARTNER}


def make_settings(sandbox_root, **changes) -> Settings:
    values = {
        "database_url": "postgresql+asyncpg://unused",
        "auth_keys": AUTH_KEYS,
        "tenant_commands": {k: frozenset(v) for k, v in DEFAULT_TENANT_COMMANDS.items()},
        "tenant_max_deadline": dict(DEFAULT_TENANT_MAX_DEADLINE),
        "sandbox_root": sandbox_root,
        "retry_backoff_seconds": 0.01,
        "kill_grace_seconds": 0.5,
    }
    values.update(changes)
    return Settings(**values)


def make_request(principal: Principal = OPERATOR, **changes) -> ExecutionRequest:
    values = {
        "tenant_id": principal.tenant_id,
        "caller_id": principal.caller_id,
        "purpose": "Analyst checks a parser on a sample input",
        "command": "python",
        "code": "print(sum(range(10)))",
        "deadline_seconds": 2.0,
    }
    values.update(changes)
    return ExecutionRequest(**values)
