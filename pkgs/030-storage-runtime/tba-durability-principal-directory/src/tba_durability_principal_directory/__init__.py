"""Persistence for directories, enrollment and OAuth client eligibility."""

from uuid import UUID

from sqlalchemy import select

from tba_concrete_principal_directory import DirectoryIdentity, DirectoryMembership
from tba_contracts_identity.scoped_identities import IdentityConflict
from tba_durability_identity.scoped_records import ScopedRecords
from tba_storage_oauth.tables import Client
from tba_storage_principal_directory import DirectoryClientBinding, DirectoryMembershipRecord, PrincipalDirectoryRecord
from tba_storage_principals.tables import Principal
from tba_storage_tenancy.tables import Tenant


DIRECTORIES = PrincipalDirectoryRecord.__table__
MEMBERS = DirectoryMembershipRecord.__table__
CLIENTS = DirectoryClientBinding.__table__


def _directory(row):
    if row is None:
        return None
    return DirectoryIdentity(
        str(row["id"]), str(row["workspace_id"]), row["name"], row["status"],
        tuple(row["allowed_principal_kinds"]),
    )


def _member(row):
    if row is None:
        return None
    return DirectoryMembership(
        str(row["id"]), str(row["directory_id"]), str(row["principal_id"]),
        row["enrolled_by"], row["status"],
    )


class PrincipalDirectoryRepository(ScopedRecords):
    async def create_directory(self, workspace_id: UUID, name: str, allowed_principal_kinds: tuple[str, ...]):
        async def validate(session, values):
            workspace = await self.lock_record(session, Tenant.__table__, id=workspace_id)
            if workspace is None or not workspace["is_active"]:
                raise IdentityConflict("an active workspace is required")

        return _directory(await self.create(
            DIRECTORIES, validate, workspace_id=workspace_id, name=name,
            allowed_principal_kinds=list(allowed_principal_kinds), status="active",
        ))

    async def list_directories(self, workspace_id: UUID):
        return [_directory(row) for row in await self.list(DIRECTORIES, workspace_id=workspace_id)]

    async def read_directory(self, workspace_id: UUID, directory_id: UUID):
        return _directory(await self.get(DIRECTORIES, workspace_id=workspace_id, id=directory_id))

    async def rename_directory(self, workspace_id: UUID, directory_id: UUID, name: str):
        return _directory(await self.patch(
            DIRECTORIES, {"workspace_id": workspace_id, "id": directory_id, "status": "active"}, name=name
        ))

    async def archive_directory(self, workspace_id: UUID, directory_id: UUID):
        return _directory(await self.transition(DIRECTORIES, {"workspace_id": workspace_id}, directory_id, "archived"))

    async def enroll(self, workspace_id: UUID, directory_id: UUID, principal_id: UUID, enrolled_by: str):
        async def validate(session, values):
            directory = await self.lock_record(session, DIRECTORIES, id=directory_id, workspace_id=workspace_id)
            principal = await self.lock_record(session, Principal.__table__, id=principal_id)
            if (
                directory is None or directory["status"] != "active"
                or principal is None or principal["status"] != "active"
                or principal["principal_kind"] not in directory["allowed_principal_kinds"]
                or principal["tenant_id"] != str(workspace_id)
            ):
                raise IdentityConflict("principal is ineligible for this directory")

        return _member(await self.create(
            MEMBERS, validate, directory_id=directory_id, principal_id=principal_id,
            enrolled_by=enrolled_by, status="active",
        ))

    async def list_memberships(self, workspace_id: UUID, directory_id: UUID):
        if await self.read_directory(workspace_id, directory_id) is None:
            return None
        return [_member(row) for row in await self.list(MEMBERS, directory_id=directory_id)]

    async def read_membership(self, workspace_id: UUID, directory_id: UUID, membership_id: UUID):
        if await self.read_directory(workspace_id, directory_id) is None:
            return None
        return _member(await self.get(MEMBERS, directory_id=directory_id, id=membership_id))

    async def set_membership_status(
        self, workspace_id: UUID, directory_id: UUID, membership_id: UUID, status: str
    ):
        if await self.read_directory(workspace_id, directory_id) is None:
            return None
        return _member(await self.transition(MEMBERS, {"directory_id": directory_id}, membership_id, status))

    async def bind_client(self, workspace_id: UUID, directory_id: UUID, client_id: UUID):
        async def validate(session, values):
            directory = await self.lock_record(session, DIRECTORIES, id=directory_id, workspace_id=workspace_id)
            client = await self.lock_record(session, Client.__table__, id=client_id)
            if (
                directory is None or directory["status"] != "active"
                or client is None or client["tenant_id"] != workspace_id or not client["is_active"]
            ):
                raise IdentityConflict("active client and directory in the same workspace are required")

        await self.create(CLIENTS, validate, directory_id=directory_id, client_id=client_id)
        return True

    async def unbind_client(self, workspace_id: UUID, directory_id: UUID, client_id: UUID):
        if await self.read_directory(workspace_id, directory_id) is None:
            return False
        return await self.unbind(CLIENTS, directory_id=directory_id, client_id=client_id)

    async def is_client_eligible(self, workspace_id: UUID, client_id: UUID, principal_id: UUID) -> bool:
        principal = Principal.__table__
        client = Client.__table__
        workspace = Tenant.__table__
        statement = (
            select(MEMBERS.c.id)
            .select_from(
                MEMBERS.join(DIRECTORIES, DIRECTORIES.c.id == MEMBERS.c.directory_id)
                .join(CLIENTS, CLIENTS.c.directory_id == DIRECTORIES.c.id)
                .join(principal, principal.c.id == MEMBERS.c.principal_id)
                .join(client, client.c.id == CLIENTS.c.client_id)
                .join(workspace, workspace.c.id == DIRECTORIES.c.workspace_id)
            )
            .where(
                CLIENTS.c.client_id == client_id, MEMBERS.c.principal_id == principal_id,
                DIRECTORIES.c.workspace_id == workspace_id, client.c.tenant_id == workspace_id,
                principal.c.tenant_id == str(workspace_id), workspace.c.is_active.is_(True),
                client.c.is_active.is_(True), principal.c.status == "active",
                DIRECTORIES.c.status == "active", MEMBERS.c.status == "active",
            )
            .limit(1)
        )
        async with self.sessions() as session:
            return (await session.scalar(statement)) is not None
