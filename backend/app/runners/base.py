"""Runner contract shared by every backend. A runner gets an invocation, never a shell string."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from ..contracts import RunOutput
from ..policies.resource_limits import ProcessLimits


class SpawnError(Exception):
    """The process never started, so nothing ran. Safe to retry within the attempt budget."""


class RunnerLostError(Exception):
    """The process may have started and its result was lost. Never retried automatically."""


@dataclass(frozen=True)
class Invocation:
    command: Literal["echo", "python"]
    args: tuple[str, ...] = ()
    code: str | None = None


@dataclass(frozen=True)
class RunSpec:
    run_id: str
    invocation: Invocation
    workspace: Path
    limits: ProcessLimits
    on_started: Callable[[], None] | None = None


@dataclass
class Capture:
    """Bounded capture of stdout and stderr. The cap applies to the combined byte count."""

    chunks: list[bytes] = field(default_factory=lambda: [b"", b""])
    total: int = 0
    exceeded: bool = False

    def take(self, chunk: bytes, index: int, cap: int) -> bool:
        """Store what fits under the cap. Returns True when this chunk crossed the cap."""
        self.total += len(chunk)
        room = cap - sum(len(part) for part in self.chunks)
        if room > 0:
            self.chunks[index] += chunk[:room]
        if self.total > cap and not self.exceeded:
            self.exceeded = True
            return True
        return False


class Runner(Protocol):
    name: str
    filesystem: str

    async def run(self, spec: RunSpec) -> RunOutput: ...


def classify(
    exit_code: int | None, timed_out: bool, output_exceeded: bool, stderr: str, marker: str
) -> tuple[str, str | None]:
    """Map raw process facts onto one termination class. Order matters: the strongest evidence wins."""
    if marker in stderr and exit_code == 126:
        line = next((item for item in stderr.splitlines() if marker in item), marker)
        return "policy_violation", line.replace(marker, "").strip() or "blocked"
    if timed_out:
        return "timeout", None
    if output_exceeded:
        return "output_limit", None
    if exit_code is not None and exit_code < 0:
        return "signal", None
    if exit_code == 0:
        return "completed", None
    return "nonzero_exit", None
