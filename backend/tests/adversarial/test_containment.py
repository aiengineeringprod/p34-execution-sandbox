"""Adversarial containment on the real subprocess backend. Every hostile program must be contained:
it is stopped by the guard, the rlimits, the deadline or the output cap, and the runner survives."""

import sys
import time
import uuid
from pathlib import Path

import pytest

from app.policies.resource_limits import ProcessLimits
from app.runners.base import Invocation, RunSpec
from app.runners.subprocess_runner import SubprocessRunner


def _run(workspace: Path, code: str, deadline: float = 2.0, output: int = 4096, memory_mb: int = 128):
    limits = ProcessLimits(
        deadline_seconds=deadline,
        memory_mb=memory_mb,
        max_output_bytes=output,
        max_processes=16,
        max_file_bytes=1048576,
        kill_grace_seconds=0.5,
    )
    spec = RunSpec(
        run_id=uuid.uuid4().hex, invocation=Invocation("python", (), code), workspace=workspace, limits=limits
    )
    return SubprocessRunner().run(spec)


async def test_fork_bomb_is_blocked_and_killed_quickly(tmp_path):
    started = time.perf_counter()
    out = await _run(tmp_path, "import os\nwhile True:\n    os.fork()")
    assert out.termination == "policy_violation" and "os.fork" in (out.violation or "")
    assert time.perf_counter() - started < 5


async def test_catching_the_violation_cannot_make_forks_succeed(tmp_path):
    code = (
        "import os\ncount = 0\nfor _ in range(2000):\n    try:\n        os.fork()\n        count += 1\n"
        "    except BaseException:\n        pass\nprint(count)"
    )
    out = await _run(tmp_path, code, deadline=3.0)
    assert out.termination in ("completed", "timeout", "policy_violation")
    assert out.stdout.strip() in ("0", "")


async def test_infinite_loop_is_killed_at_the_deadline(tmp_path):
    out = await _run(tmp_path, "while True:\n    pass", deadline=0.5)
    assert out.termination == "timeout" and out.exit_code is not None and out.exit_code < 0


async def test_subprocess_spawning_is_blocked(tmp_path):
    out = await _run(tmp_path, "import subprocess\nsubprocess.Popen(['/bin/sh', '-c', 'echo pwned'])")
    assert out.termination == "policy_violation" and "subprocess.Popen" in (out.violation or "")


@pytest.mark.parametrize(
    "code",
    [
        "import socket\nsocket.socket()",
        "import socket\nsocket.create_connection(('192.0.2.1', 80), timeout=1)",
        "import socket\nsocket.getaddrinfo('example.invalid', 80)",
    ],
)
async def test_network_access_attempts_are_blocked(tmp_path, code):
    out = await _run(tmp_path, code)
    assert out.termination == "policy_violation" and out.violation
    assert out.stdout == ""


async def test_reading_outside_the_sandbox_is_blocked(tmp_path):
    out = await _run(tmp_path, "print(open('/etc/passwd').read())")
    assert out.termination == "policy_violation" and "read outside" in (out.violation or "")
    assert "root:" not in out.stdout


async def test_chdir_then_absolute_read_is_still_blocked(tmp_path):
    out = await _run(tmp_path, "import os\nos.chdir('/')\nprint(open('etc/hosts').read())")
    assert out.termination == "policy_violation"


async def test_writing_outside_the_workspace_is_blocked(tmp_path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    outside = tmp_path / f"escape-{uuid.uuid4().hex}.txt"
    out = await _run(workspace, f"open({str(outside)!r}, 'w').write('x')")
    assert out.termination == "policy_violation" and not outside.exists()


async def test_symlink_and_rename_out_of_the_workspace_are_blocked(tmp_path):
    out = await _run(tmp_path, "import os\nos.symlink('/etc/passwd', 'link')")
    assert out.termination == "policy_violation" and not (tmp_path / "link").exists()


async def test_oversized_output_is_killed_and_capped(tmp_path):
    out = await _run(tmp_path, "while True:\n    print('A' * 1000)", output=512)
    assert out.termination == "output_limit" and out.stdout_truncated
    assert len(out.stdout.encode()) <= 512


async def test_shell_metacharacters_never_reach_a_shell(tmp_path):
    spec = RunSpec(
        run_id=uuid.uuid4().hex,
        invocation=Invocation("echo", ("$(id)", "`id`", "; rm -rf /"), None),
        workspace=tmp_path,
        limits=ProcessLimits(2.0, 128, 4096, 16, 1048576, 0.5),
    )
    out = await SubprocessRunner().run(spec)
    assert out.stdout == "$(id) `id` ; rm -rf /\n"


@pytest.mark.skipif(sys.platform == "darwin", reason="macOS does not enforce RLIMIT_AS; Linux and Docker do")
async def test_memory_bomb_does_not_succeed_on_linux(tmp_path):
    out = await _run(tmp_path, "x = 'a' * (300 * 10**6)\nprint(len(x))", memory_mb=64)
    assert "300000000" not in out.stdout


async def test_secrets_in_the_parent_environment_do_not_reach_the_sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTH_KEYS", '{"secret": 1}')
    out = await _run(tmp_path, "import os\nprint('AUTH_KEYS' in os.environ)")
    assert out.stdout.strip() == "False"
