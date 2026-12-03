"""Durable state in PostgreSQL: idempotent execution records and an append-only audit log.

Code and arguments are never stored; only SHA-256 digests and counts are. Application code only
inserts into audit_events. Production should also revoke UPDATE and DELETE on that table (see
deploy/init.sql and docs/security-and-runbook notes in README).
"""
from __future__ import annotations  # defers annotations: a class in this module defines a method named list

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, UniqueConstraint, func, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .contracts import DomainError, ExecutionRecord
from .store_common import reconcile_stale


class Base(DeclarativeBase):
    pass


class ExecutionRow(Base):
    __tablename__ = "executions"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key", name="uq_execution_idempotency"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    record: Mapped[dict[str, Any]] = mapped_column(JSONB)


class AuditRow(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    caller_id: Mapped[str] = mapped_column(String(80), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    event: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Store:
    def __init__(self, url: str, stale_after_seconds: float = 120.0):
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.stale_after = stale_after_seconds

    async def initialize(self) -> None:
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def ready(self) -> None:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        await self.engine.dispose()

    async def begin(self, record: ExecutionRecord, fingerprint: str) -> tuple[ExecutionRecord, bool]:
        row = ExecutionRow(
            id=str(record.id),
            tenant_id=record.tenant_id,
            idempotency_key=record.idempotency_key,
            fingerprint=fingerprint,
            status=record.status,
            created_at=record.created_at,
            record=record.model_dump(mode="json"),
        )
        try:
            async with self.sessions() as session, session.begin():
                session.add(row)
            return record, True
        except IntegrityError:
            async with self.sessions() as session:
                existing = (
                    await session.execute(
                        select(ExecutionRow).where(
                            ExecutionRow.tenant_id == record.tenant_id,
                            ExecutionRow.idempotency_key == record.idempotency_key,
                        )
                    )
                ).scalar_one()
            if existing.fingerprint != fingerprint:
                raise DomainError(
                    409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was used with a different payload"
                ) from None
            stored = ExecutionRecord.model_validate(existing.record)
            return reconcile_stale(stored, self.stale_after), False

    async def finish(self, record: ExecutionRecord) -> None:
        async with self.sessions() as session, session.begin():
            row = await session.get(ExecutionRow, str(record.id))
            if row is None:
                raise DomainError(500, "INTERNAL_FAILURE", "Execution record disappeared")
            row.status = record.status
            row.record = record.model_dump(mode="json")

    async def get(self, execution_id: str, tenant_id: str) -> ExecutionRecord:
        async with self.sessions() as session:
            row = await session.get(ExecutionRow, execution_id)
        if row is None or row.tenant_id != tenant_id:
            raise DomainError(404, "NOT_FOUND", "Execution not found in this tenant")
        return reconcile_stale(ExecutionRecord.model_validate(row.record), self.stale_after)

    async def list(self, tenant_id: str) -> list[ExecutionRecord]:
        async with self.sessions() as session:
            rows = (
                (
                    await session.execute(
                        select(ExecutionRow)
                        .where(ExecutionRow.tenant_id == tenant_id)
                        .order_by(ExecutionRow.created_at.desc())
                        .limit(50)
                    )
                )
                .scalars()
                .all()
            )
        return [reconcile_stale(ExecutionRecord.model_validate(row.record), self.stale_after) for row in rows]

    async def add_audit(self, event: dict[str, Any]) -> None:
        async with self.sessions() as session, session.begin():
            session.add(
                AuditRow(id=event["id"], tenant_id=event["tenant_id"], caller_id=event["caller_id"], event=event)
            )

    async def list_audit(self, tenant_id: str, caller_id: str | None) -> list[dict[str, Any]]:
        statement = select(AuditRow).where(AuditRow.tenant_id == tenant_id)
        if caller_id is not None:
            statement = statement.where(AuditRow.caller_id == caller_id)
        async with self.sessions() as session:
            rows = (await session.execute(statement.order_by(AuditRow.created_at.desc()).limit(100))).scalars().all()
        return [row.event for row in rows]
