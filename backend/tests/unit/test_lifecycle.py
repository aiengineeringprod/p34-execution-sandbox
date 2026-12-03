import pytest

from app.lifecycle import IN_FLIGHT, TERMINAL, TRANSITIONS, IllegalTransition, advance, is_legal


def _record():
    from datetime import UTC, datetime
    from uuid import uuid4

    from app.contracts import ExecutionRecord, ResourceLimits

    now = datetime.now(UTC)
    limits = ResourceLimits(
        runner="subprocess",
        deadline_seconds=1,
        memory_mb=32,
        max_output_bytes=256,
        max_processes=4,
        max_file_bytes=1,
        network="none",
        filesystem="x",
    )
    return ExecutionRecord(
        id=uuid4(),
        request_id="r",
        tenant_id="t",
        caller_id="c",
        purpose="purpose text",
        command="echo",
        runner="subprocess",
        status="submitted",
        stages=[],
        limits=limits,
        attempts=0,
        idempotency_key="k",
        policy_version="v",
        trace_id="0" * 32,
        args_sha256="a",
        arg_count=0,
        created_at=now,
        updated_at=now,
    )


def test_happy_path_is_legal_end_to_end():
    record = _record()
    for target in ("sandboxed", "running", "output_captured", "completed"):
        advance(record, target)
    assert record.status == "completed"


def test_kill_path_and_failure_paths_are_legal():
    for path in (
        ["sandboxed", "running", "output_captured", "killed"],
        ["sandboxed", "failed"],
        ["sandboxed", "running", "unknown_outcome"],
        ["rejected"],
    ):
        record = _record()
        for target in path:
            advance(record, target)
        assert record.status == path[-1]


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("completed", "running"),
        ("submitted", "running"),
        ("killed", "completed"),
        ("rejected", "sandboxed"),
        ("failed", "running"),
        ("unknown_outcome", "completed"),
    ],
)
def test_illegal_moves_are_refused(current, target):
    assert not is_legal(current, target)
    record = _record()
    record.status = current
    with pytest.raises(IllegalTransition):
        advance(record, target)


def test_terminal_states_have_no_exits_and_in_flight_is_disjoint_from_terminal():
    assert all(not TRANSITIONS[state] for state in TERMINAL)
    assert not (IN_FLIGHT & TERMINAL)
