"""Workspace operations backed by the existing TBA tenant table."""

from uuid import UUID

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from tba_contracts_identity.admin_tenants import (
    AdminTenant,
    AdminTenantCreate,
    AdminTenantUpdate,
)
from tba_contracts_identity.scoped_identities import IdentityConflict
from tba_durability_identity.scoped_records import ScopedRecords
from tba_storage_tenancy.tables import Tenant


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


class WorkspaceRepository(ScopedRecords):
    async def list_workspaces(self):
        return [_tenant(row) for row in await self.list(TABLE)]

    async def read_workspace(self, workspace_id: UUID):
        return _tenant(await self.get(TABLE, id=workspace_id))

    async def create_workspace(self, spec: AdminTenantCreate):
        try:
            async with self.sessions.begin() as session:
                row = await self.insert_record(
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
                "workspace conflicts with an existing workspace or invalid realm"
            ) from exc

    async def update_workspace(self, workspace_id: UUID, spec: AdminTenantUpdate):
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
            return await self.read_workspace(workspace_id)
        try:
            async with self.sessions.begin() as session:
                current = await self.lock_record(session, TABLE, id=workspace_id)
                if current is None:
                    return None
                if current["slug"] == "public" and (
                    values.get("is_active") is False
                    or values.get("slug", "public") != "public"
                ):
                    raise IdentityConflict(
                        "the public workspace cannot be retired or renamed"
                    )
                statement = (
                    update(TABLE).where(TABLE.c.id == workspace_id).values(**values)
                )
                result = await session.execute(statement.returning(*TABLE.c))
                return _tenant(result.mappings().one())
        except IntegrityError as exc:
            raise IdentityConflict(
                "workspace conflicts with an existing workspace or invalid realm"
            ) from exc


async def import_workspace(connection, workspace_id: UUID, spec: AdminTenantCreate):
    """Import a known tenant on the caller's transaction. Reject ambiguous mappings."""
    from sqlalchemy import select

    criteria = TABLE.c.id == workspace_id
    row = (
        (await connection.execute(select(TABLE).where(criteria).with_for_update()))
        .mappings()
        .one_or_none()
    )
    if row is None:
        row = (
            (
                await connection.execute(
                    TABLE.insert()
                    .values(
                        id=workspace_id,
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
        raise IdentityConflict("conflicting workspace import")
    return _tenant(row)
