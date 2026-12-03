import uuid

import pytest

from app.contracts import DomainError
from app.db import Store
from app.lifecycle import advance
from tests.unit.test_lifecycle import _record

pytestmark = pytest.mark.db


async def test_round_trip_idempotency_audit_and_tenant_scope(test_database_url):
    store = Store(test_database_url)
    await store.initialize()
    try:
        record = _record()
        record.idempotency_key = f"pg-{uuid.uuid4().hex[:8]}"
        record.tenant_id = "learning-lab"
        stored, created = await store.begin(record, "fp-1")
        assert created
        advance(record, "rejected")
        await store.finish(record)
        again, created_again = await store.begin(record, "fp-1")
        assert not created_again and again.status == "rejected"
        with pytest.raises(DomainError) as conflict:
            await store.begin(record, "fp-2")
        assert conflict.value.code == "IDEMPOTENCY_CONFLICT"
        assert (await store.get(str(record.id), "learning-lab")).status == "rejected"
        with pytest.raises(DomainError):
            await store.get(str(record.id), "partner-tenant")
        await store.add_audit(
            {
                "id": str(uuid.uuid4()),
                "tenant_id": "learning-lab",
                "caller_id": "c",
                "event_type": "execution.rejected",
                "execution_id": str(record.id),
            }
        )
        assert any(e["execution_id"] == str(record.id) for e in await store.list_audit("learning-lab", None))
    finally:
        await store.close()
