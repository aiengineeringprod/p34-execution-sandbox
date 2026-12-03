"""Execution state machine. Every status change goes through `advance`, which refuses illegal moves.

submitted -> rejected                      (policy refused before any process existed)
submitted -> sandboxed -> running -> output_captured -> completed | killed
submitted -> sandboxed -> failed           (runner could not start the process; safe to retry)
sandboxed | running -> unknown_outcome     (process started, result lost; never retried)
"""

from datetime import UTC, datetime

from .contracts import ExecutionRecord, ExecutionStatus, Stage

TRANSITIONS: dict[str, frozenset[str]] = {
    "submitted": frozenset({"sandboxed", "rejected"}),
    "sandboxed": frozenset({"running", "failed", "unknown_outcome"}),
    "running": frozenset({"output_captured", "unknown_outcome"}),
    "output_captured": frozenset({"completed", "killed"}),
    "completed": frozenset(),
    "killed": frozenset(),
    "rejected": frozenset(),
    "failed": frozenset(),
    "unknown_outcome": frozenset(),
}
TERMINAL = frozenset(status for status, targets in TRANSITIONS.items() if not targets)
IN_FLIGHT = frozenset({"submitted", "sandboxed", "running", "output_captured"})


class IllegalTransition(Exception):
    pass


def is_legal(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, frozenset())


def advance(record: ExecutionRecord, target: ExecutionStatus, stage: Stage | None = None) -> ExecutionRecord:
    if not is_legal(record.status, target):
        raise IllegalTransition(f"{record.status} -> {target} is not allowed")
    record.status = target
    if stage is not None:
        record.stages.append(stage)
    record.updated_at = datetime.now(UTC)
    return record
