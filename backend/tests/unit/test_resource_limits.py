import math

from app.policies import resource_limits as limits
from app.policies.resource_limits import ProcessLimits

MAXES = {"learning-lab": 10.0, "partner-tenant": 3.0}


def test_deadline_is_checked_against_the_tenant_maximum():
    assert limits.check_deadline(3.0, "partner-tenant", MAXES).allowed
    denied = limits.check_deadline(3.5, "partner-tenant", MAXES)
    assert not denied.allowed and denied.code == "LIMIT_EXCEEDED"
    assert limits.check_deadline(10.0, "learning-lab", MAXES).allowed


def test_unknown_tenant_gets_no_deadline_budget():
    assert not limits.check_deadline(0.5, "stranger", MAXES).allowed


def test_derived_process_limits():
    process = ProcessLimits(
        deadline_seconds=2.4,
        memory_mb=64,
        max_output_bytes=4096,
        max_processes=16,
        max_file_bytes=1024,
        kill_grace_seconds=0.5,
    )
    assert process.cpu_seconds == math.ceil(2.4) + 1
    assert process.memory_bytes == 64 * 1024 * 1024


def test_reported_limits_always_state_no_network():
    process = ProcessLimits(2.0, 128, 4096, 16, 1024, 0.5)
    described = limits.describe(process, "subprocess", "read-only root")
    assert described.network == "none" and described.max_output_bytes == 4096
