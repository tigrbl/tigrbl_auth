"""Tenant operations backed by the existing TBA tenant table."""

from uuid import UUID

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from tba_contracts_identity.admin_tenants import (
    AdminTenant,
    AdminTenantCreate,
    AdminTenantUpdate,
)
from tba_contracts_identity.scoped_identities import IdentityConflict
from tba_storage_tenancy.tables import Tenant
from tigrbl import deriveTableSpec

from tba_durability_identity import scoped_records as records
from tba_durability_identity.bindings import bind_operations, durable_op

TABLE = Tenant.__table__


def _tenant(row):
    if row is None:
        return None
    return AdminTenant(
        tenant_id=str(row["id"]),
        realm_id=str(row["realm_id"]) if row["realm_id"] else None,
        slug=row["slug"],
        name=row["name"],
        email=row["email"],
        is_active=row["is_active"],
    )


async def list_tenants(session):
    return [_tenant(row) for row in await records.list_rows(session, TABLE)]


async def read_tenant(session, tenant_id: UUID):
    return _tenant(await records.get(session, TABLE, id=tenant_id))


async def create_tenant(session, spec: AdminTenantCreate):
    try:
        row = await records.insert_record(
            session,
            TABLE,
            realm_id=UUID(spec.realm_id) if spec.realm_id else None,
            slug=spec.slug.strip().lower(),
            name=spec.name.strip(),
            email=spec.email.strip().lower(),
        )
        return _tenant(row)
    except IntegrityError as exc:
        raise IdentityConflict(
            "tenant conflicts with an existing tenant or invalid realm"
        ) from exc


async def update_tenant(session, tenant_id: UUID, spec: AdminTenantUpdate):
    values = {}
    if spec.slug is not None:
        values["slug"] = spec.slug.strip().lower()
    if spec.name is not None:
        values["name"] = spec.name.strip()
    if spec.email is not None:
        values["email"] = spec.email.strip().lower()
    if spec.realm_id is not None:
        values["realm_id"] = UUID(spec.realm_id)
    if spec.is_active is not None:
        values["is_active"] = spec.is_active
    if not values:
        return await read_tenant(session, tenant_id)
    try:
        current = await records.lock_record(session, TABLE, id=tenant_id)
        if current is None:
            return None
        if current["slug"] == "public" and (
            values.get("is_active") is False or values.get("slug", "public") != "public"
        ):
            raise IdentityConflict("the public tenant cannot be retired or renamed")
        statement = update(TABLE).where(TABLE.c.id == tenant_id).values(**values)
        result = await session.execute(statement.returning(*TABLE.c))
        return _tenant(result.mappings().one())
    except IntegrityError as exc:
        raise IdentityConflict(
            "tenant conflicts with an existing tenant or invalid realm"
        ) from exc


async def import_tenant(session, tenant_id: UUID, spec: AdminTenantCreate):
    """Import a known tenant on the caller's transaction. Reject ambiguous mappings."""
    from sqlalchemy import select

    criteria = TABLE.c.id == tenant_id
    row = (
        (await session.execute(select(TABLE).where(criteria).with_for_update()))
        .mappings()
        .one_or_none()
    )
    if row is None:
        row = (
            (
                await session.execute(
                    TABLE.insert()
                    .values(
                        id=tenant_id,
                        name=spec.name.strip(),
                        slug=spec.slug.strip().lower(),
                        email=spec.email.strip().lower(),
                        realm_id=UUID(spec.realm_id) if spec.realm_id else None,
                        is_active=True,
                    )
                    .returning(*TABLE.c)
                )
            )
            .mappings()
            .one()
        )
    if (
        row["name"] != spec.name.strip()
        or row["slug"] != spec.slug.strip().lower()
        or row["email"] != spec.email.strip().lower()
        or not row["is_active"]
        or row["realm_id"] != (UUID(spec.realm_id) if spec.realm_id else None)
    ):
        raise IdentityConflict("conflicting tenant import")
    return _tenant(row)


async def retire_tenant(session, tenant_id: UUID):
    return await update_tenant(session, tenant_id, AdminTenantUpdate(is_active=False))


TenantRuntimeSpec = deriveTableSpec(
    Tenant,
    ops=(
        durable_op(list_tenants, read=True),
        durable_op(read_tenant, read=True),
        durable_op(create_tenant),
        durable_op(import_tenant),
        durable_op(retire_tenant),
        durable_op(update_tenant),
    ),
)

RUNTIME_SPECS = (TenantRuntimeSpec,)


def bind_tenants(session):
    return bind_operations(
        session,
        RUNTIME_SPECS,
        (
            list_tenants,
            read_tenant,
            create_tenant,
            update_tenant,
            retire_tenant,
            import_tenant,
        ),
    )
