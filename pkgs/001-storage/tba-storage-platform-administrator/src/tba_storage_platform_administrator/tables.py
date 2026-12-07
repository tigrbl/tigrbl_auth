"""Owned database tables for platform-administrator."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import UniqueConstraint
from tba_primitives_identity.orm import (
    ForeignKeySpec, GUIDPk, Mapped, PgUUID, RestOltpTable, S, String, Timestamped, acol,
)


class PlatformAdministratorEnrollment(RestOltpTable, GUIDPk, Timestamped):
    __tablename__ = "platform_administrator_identities"
    __table_args__ = (
        UniqueConstraint("platform_instance_id", "principal_id", name="uq_platform_administrator_identities_binding"),
        {"schema": "authn"},
    )

    platform_instance_id: Mapped[str] = acol(storage=S(String(255), nullable=False, index=True))
    principal_id: Mapped[UUID] = acol(
        storage=S(
            PgUUID(as_uuid=True),
            fk=ForeignKeySpec(target="authn.principals.id"),
            nullable=False,
            index=True,
        )
    )
    status: Mapped[str] = acol(storage=S(String(32), nullable=False, default="active"))


TABLE_MODELS = (PlatformAdministratorEnrollment,)
