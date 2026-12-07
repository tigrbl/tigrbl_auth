"""Owned database tables for principal-directory."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import UniqueConstraint
from tba_primitives_identity.orm import (
    ForeignKeySpec, GUIDPk, JSON, Mapped, PgUUID, RestOltpTable, S, String, Timestamped, acol,
)


class PrincipalDirectoryRecord(RestOltpTable, GUIDPk, Timestamped):
    __tablename__ = "principal_directories"
    __table_args__ = (
        {"schema": "authn"},
    )

    workspace_id: Mapped[UUID] = acol(
        storage=S(
            PgUUID(as_uuid=True),
            fk=ForeignKeySpec(target="authn.tenants.id"),
            nullable=False,
            index=True,
        )
    )
    name: Mapped[str] = acol(storage=S(String(255), nullable=False, index=True))
    status: Mapped[str] = acol(storage=S(String(32), nullable=False, default="active"))
    allowed_principal_kinds: Mapped[list[str]] = acol(storage=S(JSON, nullable=False))


class DirectoryMembershipRecord(RestOltpTable, GUIDPk, Timestamped):
    __tablename__ = "directory_memberships"
    __table_args__ = (
        UniqueConstraint("directory_id", "principal_id", name="uq_directory_memberships_binding"),
        {"schema": "authn"},
    )

    directory_id: Mapped[UUID] = acol(
        storage=S(
            PgUUID(as_uuid=True),
            fk=ForeignKeySpec(target="authn.principal_directories.id"),
            nullable=False,
            index=True,
        )
    )
    principal_id: Mapped[UUID] = acol(
        storage=S(
            PgUUID(as_uuid=True),
            fk=ForeignKeySpec(target="authn.principals.id"),
            nullable=False,
            index=True,
        )
    )
    enrolled_by: Mapped[str] = acol(storage=S(String(255), nullable=False, index=True))
    status: Mapped[str] = acol(storage=S(String(32), nullable=False, default="active"))


class DirectoryClientBinding(RestOltpTable, GUIDPk, Timestamped):
    __tablename__ = "directory_client_bindings"
    __table_args__ = (
        UniqueConstraint("directory_id", "client_id", name="uq_directory_client_bindings_binding"),
        {"schema": "authn"},
    )

    directory_id: Mapped[UUID] = acol(
        storage=S(
            PgUUID(as_uuid=True),
            fk=ForeignKeySpec(target="authn.principal_directories.id"),
            nullable=False,
            index=True,
        )
    )
    client_id: Mapped[UUID] = acol(
        storage=S(
            PgUUID(as_uuid=True),
            fk=ForeignKeySpec(target="authn.clients.id"),
            nullable=False,
            index=True,
        )
    )


TABLE_MODELS = (PrincipalDirectoryRecord, DirectoryMembershipRecord, DirectoryClientBinding,)
