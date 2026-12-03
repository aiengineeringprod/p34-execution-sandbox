import asyncio

from app.contracts import RunOutput
from app.memory_store import MemoryStore
from app.runners.base import RunnerLostError, SpawnError
from app.runners.subprocess_runner import SubprocessRunner
from app.service import ExecutionService
from tests.helpers import OPERATOR, make_request, make_settings


class Scripted:
    """A runner whose behaviour is scripted per call. Used to test the service's decisions."""

    name = "subprocess"
    filesystem = "scripted"

    def __init__(self, *steps):
        self.steps = list(steps)
        self.calls = 0

    async def run(self, spec):
        self.calls += 1
        step = self.steps.pop(0) if self.steps else "ok"
        if step == "spawn":
            raise SpawnError("scripted")
        if step == "lost":
            if spec.on_started:
                spec.on_started()
            raise RunnerLostError("scripted")
        if spec.on_started:
            spec.on_started()
        termination, code = {"ok": ("completed", 0), "timeout": ("timeout", -9), "nonzero": ("nonzero_exit", 2)}[step]
        return RunOutput(
            exit_code=code, termination=termination, stdout="", stderr="", stdout_truncated=False, duration_ms=1.0
        )


def _service(tmp_path, runner, **changes):
    settings = make_settings(tmp_path / "sb", retry_backoff_seconds=0.001, **changes)
    store = MemoryStore()
    return ExecutionService(settings, store, {"subprocess": runner, "docker": runner}), store


async def test_unknown_command_is_rejected_before_any_runner_call(tmp_path):
    runner = Scripted()
    service, store = _service(tmp_path, runner)
    record, created = await service.execute(
        make_request(command="sh", code=None, args=["-c", "id"]), OPERATOR, "k-1", "req-1"
    )
    assert created and record.status == "rejected" and record.attempts == 0
    assert record.error.code == "COMMAND_NOT_ALLOWED" and runner.calls == 0
    assert any(e["event_type"] == "execution.rejected" for e in store.audit)
    assert not (tmp_path / "sb").exists() or not any((tmp_path / "sb").iterdir())


async def test_replay_returns_stored_record_and_conflicting_payload_is_refused(tmp_path):
    service, _ = _service(tmp_path, Scripted())
    first, _ = await service.execute(make_request(), OPERATOR, "k-2", "req-a")
    again, created = await service.execute(make_request(), OPERATOR, "k-2", "req-b")
    assert not created and again.id == first.id
    from app.contracts import DomainError

    try:
        await service.execute(make_request(code="print(2)"), OPERATOR, "k-2", "req-c")
    except DomainError as exc:
        assert exc.status == 409 and exc.code == "IDEMPOTENCY_CONFLICT"
    else:
        raise AssertionError("conflicting payload was accepted")


async def test_spawn_failure_is_retried_within_budget(tmp_path):
    service, _ = _service(tmp_path, Scripted("spawn", "ok"))
    record, _ = await service.execute(make_request(command="echo", code=None, args=["x"]), OPERATOR, "k-3", "r")
    assert record.status == "completed" and record.attempts == 2
    assert any(stage.name == "runner.retry" for stage in record.stages)


async def test_spawn_failure_on_every_attempt_ends_failed_and_retryable(tmp_path):
    service, _ = _service(tmp_path, Scripted("spawn", "spawn", "spawn"))
    record, _ = await service.execute(make_request(command="echo", code=None, args=["x"]), OPERATOR, "k-4", "r")
    assert record.status == "failed" and record.attempts == 3
    assert record.error.code == "RUNNER_FAILED" and record.error.retryable is True


async def test_lost_result_is_unknown_outcome_and_never_retried(tmp_path):
    runner = Scripted("lost", "ok", "ok")
    service, _ = _service(tmp_path, runner)
    record, _ = await service.execute(make_request(), OPERATOR, "k-5", "r")
    assert record.status == "unknown_outcome" and record.attempts == 1 and runner.calls == 1
    assert record.error.code == "SANDBOX_OUTCOME_UNKNOWN" and record.error.retryable is False


async def test_timeout_and_nonzero_map_to_killed_and_completed(tmp_path):
    service, _ = _service(tmp_path, Scripted("timeout", "nonzero"))
    killed, _ = await service.execute(make_request(), OPERATOR, "k-6", "r")
    assert killed.status == "killed" and killed.error.code == "SANDBOX_TIMEOUT"
    completed, _ = await service.execute(make_request(code="x=1"), OPERATOR, "k-7", "r")
    assert completed.status == "completed" and completed.error is None


async def test_concurrency_cap_refuses_without_starting(tmp_path):
    service, _ = _service(tmp_path, Scripted(), max_concurrent_runs=1)
    service._active = 1
    record, _ = await service.execute(make_request(), OPERATOR, "k-8", "r")
    assert record.status == "rejected" and record.error.code == "RUNNER_BUSY"
    assert record.error.category == "rate_limit" and record.error.retryable is True


async def test_docker_refused_while_not_enabled(tmp_path):
    service, _ = _service(tmp_path, Scripted())
    record, _ = await service.execute(make_request(runner="docker"), OPERATOR, "k-9", "r")
    assert record.status == "rejected" and record.error.code == "RUNNER_NOT_ENABLED"


async def test_stale_in_flight_record_is_reported_as_unknown_outcome(tmp_path):
    from datetime import UTC, datetime, timedelta

    from app.contracts import ExecutionRecord

    store = MemoryStore(stale_after_seconds=1.0)
    service = ExecutionService(make_settings(tmp_path / "sb"), store, {"subprocess": SubprocessRunner()})
    record, _ = await service.execute(make_request(), OPERATOR, "k-10", "r")
    stored = store.records[str(record.id)]
    old = stored[3].model_copy(update={"status": "running", "updated_at": datetime.now(UTC) - timedelta(seconds=60)})
    store.records[str(record.id)] = (stored[0], stored[1], stored[2], old)
    replay, created = await service.execute(make_request(), OPERATOR, "k-10", "r2")
    assert not created and replay.status == "unknown_outcome"
    assert isinstance(old, ExecutionRecord)


async def test_six_concurrent_runs_with_a_cap_of_four_refuse_the_extra_two(tmp_path):
    service, _ = _service(tmp_path, SubprocessRunner(), max_concurrent_runs=4)
    request = make_request(command="python", code="import time\ntime.sleep(0.4)\nprint('done')", deadline_seconds=3.0)
    results = await asyncio.gather(*[service.execute(request, OPERATOR, f"c-{i}", f"r{i}") for i in range(6)])
    statuses = sorted(record.status for record, _ in results)
    assert statuses.count("completed") == 4 and statuses.count("rejected") == 2
    assert service.active_runs == 0
    assert not any((tmp_path / "sb").iterdir())
