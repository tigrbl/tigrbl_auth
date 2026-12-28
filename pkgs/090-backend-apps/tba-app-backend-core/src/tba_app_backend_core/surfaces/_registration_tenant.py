"""Tenant lookup and materialization for client registration."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from tigrbl.runtime.status import HTTPException, status
from tba_storage_core.tables import Tenant
from tigrbl import (
    create_record,
    first_record,
)
from tba_runtime_identity_storage.tenant_state import enabled_tenant_record


def _tenant_from_operator_record(
    record: dict[str, object], *, tenant_slug: str
) -> Tenant | None:
    data = record.get("data") if isinstance(record.get("data"), dict) else {}
    sql_tenant_id = record.get("sql_tenant_id") or data.get("sql_tenant_id")
    if not sql_tenant_id:
        return None
    try:
        tenant_id = UUID(str(sql_tenant_id))
    except ValueError:
        return None
    base_name = (
        str(record.get("name") or data.get("name") or "Tenant").strip() or "Tenant"
    )
    return Tenant(
        id=tenant_id,
        slug=tenant_slug,
        name=f"{base_name}-{tenant_slug}"[:120],
        email=f"{tenant_slug}@tenant.local"[:120],
    )


async def _resolve_registration_tenant(*, db, tenant_slug: str) -> Tenant:
    tenant = await first_record(Tenant, db, {"slug": tenant_slug})
    if tenant is not None:
        return tenant
    record = enabled_tenant_record(Path.cwd(), tenant_slug)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tenant not found")
    tenant = _tenant_from_operator_record(record, tenant_slug=tenant_slug)
    if tenant is not None:
        payload = {
            "id": tenant.id,
            "slug": tenant.slug,
            "name": tenant.name,
            "email": tenant.email,
        }
    else:
        base_name = str(record.get("name") or "Tenant").strip() or "Tenant"
        payload = {
            "slug": tenant_slug,
            "name": f"{base_name}-{tenant_slug}"[:120],
            "email": f"{tenant_slug}@tenant.local"[:120],
        }
    try:
        return await create_record(Tenant, db, payload)
    except Exception as exc:
        tenant = await first_record(Tenant, db, {"slug": tenant_slug})
        if tenant is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "tenant materialization conflict",
            ) from exc
        return tenant
