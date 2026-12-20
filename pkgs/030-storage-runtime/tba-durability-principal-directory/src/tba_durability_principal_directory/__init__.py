"""Persistence for directories, enrollment and OAuth client eligibility."""

from uuid import UUID

from sqlalchemy import select
from tba_concrete_principal_directory import DirectoryIdentity, DirectoryMembership
from tba_contracts_identity.scoped_identities import IdentityConflict
from tba_durability_identity import scoped_records as records
from tba_durability_identity.bindings import bind_operations, durable_op
from tba_storage_oauth.tables import Client
from tba_storage_principal_directory import (
    DirectoryClientBinding,
    DirectoryMembershipRecord,
    PrincipalDirectoryRecord,
)
from tba_storage_principals.tables import Principal
from tba_storage_tenancy.tables import Tenant
from tigrbl import deriveTableSpec

DIRECTORIES = PrincipalDirectoryRecord.__table__
MEMBERS = DirectoryMembershipRecord.__table__
CLIENTS = DirectoryClientBinding.__table__


def _directory(row):
    if row is None:
        return None
    return DirectoryIdentity(
        str(row["id"]),
        str(row["workspace_id"]),
        row["name"],
        row["status"],
        tuple(row["allowed_principal_kinds"]),
    )


def _member(row):
    if row is None:
        return None
    return DirectoryMembership(
        str(row["id"]),
        str(row["directory_id"]),
        str(row["principal_id"]),
        row["enrolled_by"],
        row["status"],
    )


async def create_directory(
    session, workspace_id: UUID, name: str, allowed_principal_kinds: tuple[str, ...]
):
    async def validate(session, values):
        workspace = await records.lock_record(
            session, Tenant.__table__, id=workspace_id
        )
        if workspace is None or not workspace["is_active"]:
            raise IdentityConflict("an active workspace is required")

    return _directory(
        await records.create(
            session,
            DIRECTORIES,
            validate,
            workspace_id=workspace_id,
            name=name,
            allowed_principal_kinds=list(allowed_principal_kinds),
            status="active",
        )
    )


async def list_directories(session, workspace_id: UUID):
    return [
        _directory(row)
        for row in await records.list_rows(
            session, DIRECTORIES, workspace_id=workspace_id
        )
    ]


async def read_directory(session, workspace_id: UUID, directory_id: UUID):
    return _directory(
        await records.get(
            session, DIRECTORIES, workspace_id=workspace_id, id=directory_id
        )
    )


async def rename_directory(session, workspace_id: UUID, directory_id: UUID, name: str):
    return _directory(
        await records.patch(
            session,
            DIRECTORIES,
            {"workspace_id": workspace_id, "id": directory_id, "status": "active"},
            name=name,
        )
    )


async def archive_directory(session, workspace_id: UUID, directory_id: UUID):
    return _directory(
        await records.transition(
            session,
            DIRECTORIES,
            {"workspace_id": workspace_id},
            directory_id,
            "archived",
        )
    )


async def enroll(
    session,
    workspace_id: UUID,
    directory_id: UUID,
    principal_id: UUID,
    enrolled_by: str,
):
    async def validate(session, values):
        directory = await records.lock_record(
            session, DIRECTORIES, id=directory_id, workspace_id=workspace_id
        )
        principal = await records.lock_record(
            session, Principal.__table__, id=principal_id
        )
        if (
            directory is None
            or directory["status"] != "active"
            or principal is None
            or principal["status"] != "active"
            or principal["principal_kind"] not in directory["allowed_principal_kinds"]
            or principal["tenant_id"] != str(workspace_id)
        ):
            raise IdentityConflict("principal is ineligible for this directory")

    return _member(
        await records.create(
            session,
            MEMBERS,
            validate,
            directory_id=directory_id,
            principal_id=principal_id,
            enrolled_by=enrolled_by,
            status="active",
        )
    )


async def list_memberships(session, workspace_id: UUID, directory_id: UUID):
    if await read_directory(session, workspace_id, directory_id) is None:
        return None
    return [
        _member(row)
        for row in await records.list_rows(session, MEMBERS, directory_id=directory_id)
    ]


async def read_membership(
    session, workspace_id: UUID, directory_id: UUID, membership_id: UUID
):
    if await read_directory(session, workspace_id, directory_id) is None:
        return None
    return _member(
        await records.get(session, MEMBERS, directory_id=directory_id, id=membership_id)
    )


async def set_membership_status(
    session, workspace_id: UUID, directory_id: UUID, membership_id: UUID, status: str
):
    if await read_directory(session, workspace_id, directory_id) is None:
        return None
    return _member(
        await records.transition(
            session, MEMBERS, {"directory_id": directory_id}, membership_id, status
        )
    )


async def bind_client(session, workspace_id: UUID, directory_id: UUID, client_id: UUID):
    async def validate(session, values):
        directory = await records.lock_record(
            session, DIRECTORIES, id=directory_id, workspace_id=workspace_id
        )
        client = await records.lock_record(session, Client.__table__, id=client_id)
        if (
            directory is None
            or directory["status"] != "active"
            or client is None
            or client["tenant_id"] != workspace_id
            or not client["is_active"]
        ):
            raise IdentityConflict(
                "active client and directory in the same workspace are required"
            )

    await records.create(
        session, CLIENTS, validate, directory_id=directory_id, client_id=client_id
    )
    return True


async def unbind_client(
    session, workspace_id: UUID, directory_id: UUID, client_id: UUID
):
    if await read_directory(session, workspace_id, directory_id) is None:
        return False
    return await records.unbind(
        session, CLIENTS, directory_id=directory_id, client_id=client_id
    )


async def is_client_eligible(
    session, workspace_id: UUID, client_id: UUID, principal_id: UUID
) -> bool:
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
            CLIENTS.c.client_id == client_id,
            MEMBERS.c.principal_id == principal_id,
            DIRECTORIES.c.workspace_id == workspace_id,
            client.c.tenant_id == workspace_id,
            principal.c.tenant_id == str(workspace_id),
            workspace.c.is_active.is_(True),
            client.c.is_active.is_(True),
            principal.c.status == "active",
            DIRECTORIES.c.status == "active",
            MEMBERS.c.status == "active",
        )
        .limit(1)
    )
    return (await session.scalar(statement)) is not None


PrincipalDirectoryRecordRuntimeSpec = deriveTableSpec(
    PrincipalDirectoryRecord,
    ops=(
        durable_op(create_directory),
        durable_op(list_directories, read=True),
        durable_op(read_directory, read=True),
        durable_op(rename_directory),
        durable_op(archive_directory),
    ),
)

DirectoryMembershipRecordRuntimeSpec = deriveTableSpec(
    DirectoryMembershipRecord,
    ops=(
        durable_op(enroll),
        durable_op(list_memberships, read=True),
        durable_op(read_membership, read=True),
        durable_op(set_membership_status),
    ),
)

DirectoryClientBindingRuntimeSpec = deriveTableSpec(
    DirectoryClientBinding,
    ops=(
        durable_op(bind_client),
        durable_op(unbind_client),
        durable_op(is_client_eligible, read=True),
    ),
)

RUNTIME_SPECS = (
    PrincipalDirectoryRecordRuntimeSpec,
    DirectoryMembershipRecordRuntimeSpec,
    DirectoryClientBindingRuntimeSpec,
)


def bind_operations_for_session(session):
    return bind_operations(
        session,
        RUNTIME_SPECS,
        (
            create_directory,
            list_directories,
            read_directory,
            rename_directory,
            archive_directory,
            enroll,
            list_memberships,
            read_membership,
            set_membership_status,
            bind_client,
            unbind_client,
            is_client_eligible,
        ),
    )
