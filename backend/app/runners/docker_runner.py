"""Backend 2: a short-lived container per run, through the Docker CLI.

Flags: no network, read-only root filesystem, noexec tmpfs for /tmp, memory and pids caps, all
capabilities dropped, no-new-privileges, an unprivileged user, a CPU quota, and a bind mount of
only the run workspace. The process guard still runs inside the container as a second layer.

The argv is built without a shell. This backend is opt-in (SANDBOX_DOCKER_ENABLED=true) because it
needs access to a Docker engine, which the API container does not have in the default Compose file.
"""

import asyncio
import os
import signal
import time

from ..contracts import RunOutput
from ..policies.filesystem_scope import DOCKER_FILESYSTEM_ARGS
from ..policies.network_egress import DOCKER_NETWORK_ARGS
from ..policies.process_guard import GUARD_SOURCE, VIOLATION_MARKER
from .base import Capture, RunnerLostError, RunSpec, SpawnError, classify

CONTAINER_WORKDIR = "/work"


def build_docker_argv(spec: RunSpec, docker_binary: str, image: str, name: str) -> list[str]:
    limits = spec.limits
    common = [
        docker_binary,
        "run",
        "--rm",
        "--name",
        name,
        *DOCKER_NETWORK_ARGS,
        *DOCKER_FILESYSTEM_ARGS,
        "--memory",
        f"{limits.memory_mb}m",
        "--memory-swap",
        f"{limits.memory_mb}m",
        "--pids-limit",
        str(limits.max_processes),
        "--cpus",
        "0.5",
        "--ulimit",
        f"fsize={limits.max_file_bytes}",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        "65534:65534",
        "--env",
        "PYTHONDONTWRITEBYTECODE=1",
        "--mount",
        f"type=bind,source={spec.workspace},target={CONTAINER_WORKDIR}",
        "--workdir",
        CONTAINER_WORKDIR,
        "--entrypoint",
        "",
    ]
    invocation = spec.invocation
    if invocation.command == "echo":
        return [*common, image, "/bin/echo", *invocation.args]
    return [*common, image, "python", "-I", "-S", "-c", GUARD_SOURCE, CONTAINER_WORKDIR, invocation.code or ""]


class DockerRunner:
    name = "docker"
    filesystem = "read-only root; noexec /tmp; workspace bind mount only"

    def __init__(self, binary: str, image: str):
        self.binary = binary
        self.image = image

    async def run(self, spec: RunSpec) -> RunOutput:
        name = f"p34-{spec.run_id[:12]}"
        argv = build_docker_argv(spec, self.binary, self.image, name)
        started = time.perf_counter()
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )
        except OSError as exc:
            raise SpawnError(type(exc).__name__) from exc
        if spec.on_started is not None:
            spec.on_started()

        capture = Capture()
        cap = spec.limits.max_output_bytes

        async def kill_container() -> None:
            killer = await asyncio.create_subprocess_exec(
                self.binary, "kill", name, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
            )
            await killer.wait()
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
                    await kill_container()

        try:
            readers = [
                asyncio.ensure_future(pump(process.stdout, 0)),  # type: ignore[arg-type]
                asyncio.ensure_future(pump(process.stderr, 1)),
            ]  # type: ignore[arg-type]
            timed_out = False
            try:
                await asyncio.wait_for(process.wait(), timeout=spec.limits.deadline_seconds + 2)
            except TimeoutError:
                timed_out = True
                await kill_container()
                await process.wait()
            await asyncio.wait(readers, timeout=spec.limits.kill_grace_seconds)
            for reader in readers:
                reader.cancel()
        except Exception as exc:  # noqa: BLE001
            raise RunnerLostError(type(exc).__name__) from exc

        stderr_text = capture.chunks[1].decode("utf-8", "replace")
        if process.returncode == 125 and not capture.chunks[0] and "Cannot connect" in stderr_text:
            raise SpawnError("docker engine unreachable")
        termination, detail = classify(process.returncode, timed_out, capture.exceeded, stderr_text, VIOLATION_MARKER)
        return RunOutput(
            exit_code=process.returncode,
            termination=termination,  # type: ignore[arg-type]
            stdout=capture.chunks[0].decode("utf-8", "replace"),
            stderr=stderr_text[:2000],
            stdout_truncated=capture.exceeded,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            violation=detail,
        )
