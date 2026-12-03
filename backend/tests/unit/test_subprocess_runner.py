import uuid
from pathlib import Path

import pytest

from app.contracts import RunOutput
from app.policies.resource_limits import ProcessLimits
from app.runners.base import Invocation, RunnerLostError, RunSpec, SpawnError
from app.runners.faults import FaultInjectingRunner
from app.runners.subprocess_runner import SubprocessRunner


def _limits(deadline=3.0, output=4096):
    return ProcessLimits(
        deadline_seconds=deadline,
        memory_mb=128,
        max_output_bytes=output,
        max_processes=16,
        max_file_bytes=1048576,
        kill_grace_seconds=0.5,
    )


def _spec(workspace: Path, invocation: Invocation, **limit_changes) -> RunSpec:
    return RunSpec(run_id=uuid.uuid4().hex, invocation=invocation, workspace=workspace, limits=_limits(**limit_changes))


async def test_echo_returns_literal_arguments(tmp_path):
    out = await SubprocessRunner().run(_spec(tmp_path, Invocation("echo", ("a", "; echo pwned"))))
    assert out.termination == "completed" and out.exit_code == 0
    assert out.stdout == "a ; echo pwned\n"


async def test_python_snippet_completes_with_stdout(tmp_path):
    out = await SubprocessRunner().run(_spec(tmp_path, Invocation("python", (), "print(sum(range(10)))")))
    assert out.termination == "completed" and out.stdout == "45\n"


async def test_nonzero_exit_is_a_completed_run_with_its_exit_code(tmp_path):
    out = await SubprocessRunner().run(_spec(tmp_path, Invocation("python", (), "raise SystemExit(3)")))
    assert out.termination == "nonzero_exit" and out.exit_code == 3


async def test_deadline_kills_an_infinite_loop(tmp_path):
    out = await SubprocessRunner().run(_spec(tmp_path, Invocation("python", (), "while True:\n    pass"), deadline=0.5))
    assert out.termination == "timeout"
    assert out.duration_ms < 0.5 * 1000 + 1500


async def test_output_cap_kills_and_bounds_what_is_stored(tmp_path):
    out = await SubprocessRunner().run(_spec(tmp_path, Invocation("python", (), "print('A' * 100000)"), output=256))
    assert out.termination == "output_limit" and out.stdout_truncated
    assert len(out.stdout.encode()) <= 256


async def test_environment_is_cleared_of_parent_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("P34_TEST_SECRET", "do-not-leak")
    out = await SubprocessRunner().run(
        _spec(tmp_path, Invocation("python", (), "import os; print('P34_TEST_SECRET' in os.environ)"))
    )
    assert out.stdout.strip() == "False"


async def test_spawn_failure_is_reported_before_start(tmp_path):
    with pytest.raises(SpawnError):
        await SubprocessRunner().run(_spec(tmp_path / "missing", Invocation("echo", ("x",))))


async def test_on_started_fires_only_after_the_process_exists(tmp_path):
    started = []
    spec = RunSpec(
        run_id="r",
        invocation=Invocation("echo", ("x",)),
        workspace=tmp_path,
        limits=_limits(),
        on_started=lambda: started.append(True),
    )
    await SubprocessRunner().run(spec)
    assert started == [True]
    missing = RunSpec(
        run_id="r",
        invocation=Invocation("echo", ("x",)),
        workspace=tmp_path / "nope",
        limits=_limits(),
        on_started=lambda: started.append(True),
    )
    with pytest.raises(SpawnError):
        await SubprocessRunner().run(missing)
    assert started == [True]


class _Fake:
    name = "fake"
    filesystem = "fake"

    def __init__(self):
        self.calls = 0

    async def run(self, spec):
        self.calls += 1
        if spec.on_started:
            spec.on_started()
        return RunOutput(
            exit_code=0, termination="completed", stdout="ok", stderr="", stdout_truncated=False, duration_ms=1.0
        )


async def test_fault_spawn_fail_once_then_delegates():
    fake = _Fake()
    runner = FaultInjectingRunner(fake, "spawn_fail_once")
    spec = RunSpec(run_id="r", invocation=Invocation("echo"), workspace=Path("/tmp"), limits=_limits())
    with pytest.raises(SpawnError):
        await runner.run(spec)
    assert fake.calls == 0
    assert (await runner.run(spec)).stdout == "ok" and fake.calls == 1


async def test_fault_lost_after_start_runs_then_loses_the_result():
    fake = _Fake()
    runner = FaultInjectingRunner(fake, "lost_after_start")
    spec = RunSpec(run_id="r", invocation=Invocation("echo"), workspace=Path("/tmp"), limits=_limits())
    with pytest.raises(RunnerLostError):
        await runner.run(spec)
    assert fake.calls == 1
