"""Durable principal-to-tenant memberships."""

from __future__ import annotations

from sqlalchemy import UniqueConstraint

from tba_primitives_identity.orm import (
    RestOltpTable,
    GUIDPk,
    JSON,
    Mapped,
    S,
    String,
    Timestamped,
    acol,
)


class TenantMembership(RestOltpTable, GUIDPk, Timestamped):
    __tablename__ = "tenant_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "principal_id", name="uq_tenant_principal"),
        {"schema": "authn"},
    )

    tenant_id: Mapped[str] = acol(storage=S(String(255), nullable=False, index=True))
    principal_id: Mapped[str] = acol(storage=S(String(255), nullable=False, index=True))
    roles: Mapped[list | None] = acol(storage=S(JSON, nullable=True))
    status: Mapped[str] = acol(
        storage=S(String(32), nullable=False, default="active", index=True)
    )


__all__ = ["TenantMembership"]
