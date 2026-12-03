"""Policy: resource limits. Requests are bounded by schema, then by the tenant's maximum deadline.

The limits are applied by the runner (rlimits for the subprocess backend, docker flags for the
container backend) and reported back to the caller so every run states what it was allowed.
"""

import math
from dataclasses import dataclass

from ..contracts import ExecutionRequest, ResourceLimits
from .command_allowlist import CommandDecision


@dataclass(frozen=True)
class ProcessLimits:
    deadline_seconds: float
    memory_mb: int
    max_output_bytes: int
    max_processes: int
    max_file_bytes: int
    kill_grace_seconds: float

    @property
    def memory_bytes(self) -> int:
        return self.memory_mb * 1024 * 1024

    @property
    def cpu_seconds(self) -> int:
        return math.ceil(self.deadline_seconds) + 1


def check_deadline(deadline_seconds: float, tenant: str, tenant_max_deadline: dict[str, float]) -> CommandDecision:
    maximum = tenant_max_deadline.get(tenant, 0.0)
    if deadline_seconds > maximum:
        return CommandDecision(False, "LIMIT_EXCEEDED", f"Deadline exceeds this tenant's maximum of {maximum:g}s")
    return CommandDecision(True)


def process_limits(
    request: ExecutionRequest, max_processes: int, max_file_bytes: int, kill_grace: float
) -> ProcessLimits:
    return ProcessLimits(
        deadline_seconds=request.deadline_seconds,
        memory_mb=request.memory_mb,
        max_output_bytes=request.max_output_bytes,
        max_processes=max_processes,
        max_file_bytes=max_file_bytes,
        kill_grace_seconds=kill_grace,
    )


def describe(limits: ProcessLimits, runner: str, filesystem: str) -> ResourceLimits:
    return ResourceLimits(
        runner=runner,  # type: ignore[arg-type]
        deadline_seconds=limits.deadline_seconds,
        memory_mb=limits.memory_mb,
        max_output_bytes=limits.max_output_bytes,
        max_processes=limits.max_processes,
        max_file_bytes=limits.max_file_bytes,
        network="none",
        filesystem=filesystem,
    )
