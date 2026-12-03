-- Schema for P34. The API also runs an idempotent create_all at start-up, so this file and the
-- ORM models in backend/app/db.py must stay equivalent.

CREATE TABLE IF NOT EXISTS executions (
    id              VARCHAR(36) PRIMARY KEY,
    tenant_id       VARCHAR(80) NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    fingerprint     VARCHAR(64) NOT NULL,
    status          VARCHAR(24) NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT now(),
    record          JSONB NOT NULL,
    CONSTRAINT uq_execution_idempotency UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_executions_tenant_id ON executions (tenant_id);

-- Append-only audit log. Application code only inserts. Production should also revoke UPDATE and
-- DELETE from the service role; that grant is deferred to the platform team.
CREATE TABLE IF NOT EXISTS audit_events (
    id          VARCHAR(36) PRIMARY KEY,
    tenant_id   VARCHAR(80) NOT NULL,
    caller_id   VARCHAR(80) NOT NULL,
    created_at  TIMESTAMPTZ DEFAULT now(),
    event       JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_audit_events_tenant_id ON audit_events (tenant_id);
CREATE INDEX IF NOT EXISTS ix_audit_events_caller_id ON audit_events (caller_id);
