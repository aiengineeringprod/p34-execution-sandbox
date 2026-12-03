"""Fault injection for deterministic tests and demonstrations. Operator-only at the API layer.

spawn_fail_once: the first attempt fails before the process starts (SpawnError), so the service
retries and the record shows attempts = 2.
lost_after_start: the process runs, but its result is dropped (RunnerLostError), which must end as
unknown_outcome and must not be retried.
"""

from .base import Runner, RunnerLostError, RunSpec, SpawnError


class FaultInjectingRunner:
    def __init__(self, inner: Runner, mode: str):
        self.inner = inner
        self.mode = mode
        self.name = inner.name
        self.filesystem = inner.filesystem
        self._spent = False

    async def run(self, spec: RunSpec):
        if self.mode == "spawn_fail_once" and not self._spent:
            self._spent = True
            raise SpawnError("injected spawn failure")
        if self.mode == "lost_after_start":
            await self.inner.run(spec)
            raise RunnerLostError("injected loss after start")
        return await self.inner.run(spec)
