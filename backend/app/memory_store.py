"""In-process store with the same interface as db.Store. Used by unit and API tests and by the
scenario replays. It loses state on restart, so the deployed service uses PostgreSQL."""
from __future__ import annotations  # defers annotations: a class in this module defines a method named list

import asyncio
from typing import Any

from .contracts import DomainError, ExecutionRecord
from .store_common import reconcile_stale


class MemoryStore:
    def __init__(self, stale_after_seconds: float = 120.0):
        self.stale_after = stale_after_seconds
        self.records: dict[str, tuple[str, str, str, ExecutionRecord]] = {}  # id -> (tenant, key, fingerprint, rec)
        self.audit: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        return None

    async def ready(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def begin(self, record: ExecutionRecord, fingerprint: str) -> tuple[ExecutionRecord, bool]:
        async with self._lock:
            for tenant, key, existing_fp, existing in self.records.values():
                if tenant == record.tenant_id and key == record.idempotency_key:
                    if existing_fp != fingerprint:
                        raise DomainError(
                            409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was used with a different payload"
                        )
                    reconciled = reconcile_stale(existing, self.stale_after)
                    return reconciled.model_copy(deep=True), False
            self.records[str(record.id)] = (
                record.tenant_id,
                record.idempotency_key,
                fingerprint,
                record.model_copy(deep=True),
            )
            return record, True

    async def finish(self, record: ExecutionRecord) -> None:
        async with self._lock:
            entry = self.records.get(str(record.id))
            if entry is None:
                raise DomainError(500, "INTERNAL_FAILURE", "Execution record disappeared")
            self.records[str(record.id)] = (entry[0], entry[1], entry[2], record.model_copy(deep=True))

    async def get(self, execution_id: str, tenant_id: str) -> ExecutionRecord:
        entry = self.records.get(execution_id)
        if entry is None or entry[0] != tenant_id:
            raise DomainError(404, "NOT_FOUND", "Execution not found in this tenant")
        return reconcile_stale(entry[3], self.stale_after).model_copy(deep=True)

    async def list(self, tenant_id: str) -> list[ExecutionRecord]:
        rows = [entry[3] for entry in self.records.values() if entry[0] == tenant_id]
        rows.sort(key=lambda item: item.created_at, reverse=True)
        return [reconcile_stale(item, self.stale_after) for item in rows[:50]]

    async def add_audit(self, event: dict[str, Any]) -> None:
        async with self._lock:
            self.audit.append(event)

    async def list_audit(self, tenant_id: str, caller_id: str | None) -> list[dict[str, Any]]:
        rows = [
            e for e in self.audit if e["tenant_id"] == tenant_id and (caller_id is None or e["caller_id"] == caller_id)
        ]
        return list(reversed(rows[-100:]))
