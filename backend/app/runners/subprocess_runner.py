"""Backend 1: a child process on the host, with rlimits, a new session, a cleared environment,
a per-run workspace as cwd, the process guard, a wall-clock deadline and a combined output cap.

This backend does not use a shell. It executes a fixed argv built from the allowlisted command.
It is the default for local runs. Its network and filesystem isolation come from the process guard
and rlimits, not from kernel namespaces, so it is weaker than the container backend (see docs/ADR).
"""

import asyncio
import os
import resource
import signal
import sys
import time

from ..contracts import RunOutput
from ..policies.process_guard import GUARD_SOURCE, VIOLATION_MARKER
from .base import Capture, RunnerLostError, RunSpec, SpawnError, classify

SANDBOX_ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0"}


def build_argv(spec: RunSpec) -> list[str]:
    invocation = spec.invocation
    if invocation.command == "echo":
        return ["/bin/echo", *invocation.args]
    return [sys.executable, "-I", "-S", "-c", GUARD_SOURCE, str(spec.workspace), invocation.code or ""]


def make_preexec(spec: RunSpec):
    limits = spec.limits

    def apply() -> None:
        for limit, value in (
            (resource.RLIMIT_CPU, (limits.cpu_seconds, limits.cpu_seconds + 1)),
            (resource.RLIMIT_FSIZE, (limits.max_file_bytes, limits.max_file_bytes)),
            (resource.RLIMIT_NOFILE, (64, 64)),
            (resource.RLIMIT_CORE, (0, 0)),
            (resource.RLIMIT_AS, (limits.memory_bytes, limits.memory_bytes)),
            (resource.RLIMIT_NPROC, (limits.max_processes, limits.max_processes)),
        ):
            try:
                resource.setrlimit(limit, value)
            except (ValueError, OSError):
                # macOS does not enforce RLIMIT_AS or lower RLIMIT_NPROC reliably. The guard and the
                # deadline still apply; the Docker backend enforces memory and pids with cgroups.
                continue

    return apply


class SubprocessRunner:
    name = "subprocess"
    filesystem = "workspace-only writes; read-only interpreter roots"

    async def run(self, spec: RunSpec) -> RunOutput:
        argv = build_argv(spec)
        started = time.perf_counter()
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(spec.workspace),
                env=dict(SANDBOX_ENV),
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
                preexec_fn=make_preexec(spec),
            )
        except OSError as exc:
            raise SpawnError(type(exc).__name__) from exc
        if spec.on_started is not None:
            spec.on_started()

        capture = Capture()
        cap = spec.limits.max_output_bytes

        def kill_group() -> None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        async def pump(stream: asyncio.StreamReader, index: int) -> None:
            while True:
                chunk = await stream.read(4096)
                if not chunk:
                    return
                if capture.take(chunk, index, cap):
                    kill_group()

        try:
            readers = [
                asyncio.ensure_future(pump(process.stdout, 0)),  # type: ignore[arg-type]
                asyncio.ensure_future(pump(process.stderr, 1)),  # type: ignore[arg-type]
            ]
            timed_out = False
            try:
                await asyncio.wait_for(process.wait(), timeout=spec.limits.deadline_seconds)
            except TimeoutError:
                timed_out = True
                kill_group()
                await process.wait()
            await asyncio.wait(readers, timeout=spec.limits.kill_grace_seconds)
            for reader in readers:
                reader.cancel()
        except Exception as exc:  # noqa: BLE001 - anything after spawn means the outcome is unknown
            kill_group()
            raise RunnerLostError(type(exc).__name__) from exc

        stderr_text = capture.chunks[1].decode("utf-8", "replace")
        termination, detail = classify(process.returncode, timed_out, capture.exceeded, stderr_text, VIOLATION_MARKER)
        stdout_text = capture.chunks[0].decode("utf-8", "replace")
        if termination == "policy_violation":
            stderr_text = "\n".join(line for line in stderr_text.splitlines() if VIOLATION_MARKER not in line)
        return RunOutput(
            exit_code=process.returncode,
            termination=termination,  # type: ignore[arg-type]
            stdout=stdout_text,
            stderr=stderr_text[:2000],
            stdout_truncated=capture.exceeded,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            violation=detail,
        )
