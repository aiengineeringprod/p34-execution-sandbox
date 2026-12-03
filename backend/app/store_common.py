"""Shared store rules: idempotent begin, stale reconciliation and tenant-scoped reads."""

from datetime import UTC, datetime, timedelta

from .contracts import ErrorInfo, ExecutionRecord
from .lifecycle import IN_FLIGHT


def reconcile_stale(record: ExecutionRecord, stale_after_seconds: float) -> ExecutionRecord:
    """An in-flight record older than the stale window means the executor stopped before a terminal
    checkpoint. It is reported as unknown_outcome, never as success."""
    if record.status not in IN_FLIGHT:
        return record
    age = datetime.now(UTC) - record.updated_at
    if age <= timedelta(seconds=stale_after_seconds):
        return record
    record.status = "unknown_outcome"  # type: ignore[assignment]
    record.error = ErrorInfo(
        category="unknown_outcome",
        code="SANDBOX_OUTCOME_UNKNOWN",
        message="The executor stopped before recording a result. Do not rerun untrusted code blindly.",
        retryable=False,
    )
    record.updated_at = datetime.now(UTC)
    return record
