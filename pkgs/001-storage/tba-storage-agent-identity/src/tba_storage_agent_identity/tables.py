"""Owned database tables for agent-identity."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import UniqueConstraint
from tba_primitives_identity.orm import (
    ForeignKeySpec, GUIDPk, Mapped, PgUUID, RestOltpTable, S, String, Timestamped, acol,
)


class AgentIdentityRecord(RestOltpTable, GUIDPk, Timestamped):
    __tablename__ = "agent_identities"
    __table_args__ = (
        UniqueConstraint("principal_id", name="uq_agent_identities_binding"),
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
    principal_id: Mapped[UUID] = acol(
        storage=S(
            PgUUID(as_uuid=True),
            fk=ForeignKeySpec(target="authn.principals.id"),
            nullable=False,
            index=True,
        )
    )
    name: Mapped[str] = acol(storage=S(String(255), nullable=False, index=True))
    status: Mapped[str] = acol(storage=S(String(32), nullable=False, default="active"))


class AgentWorkloadBindingRecord(RestOltpTable, GUIDPk, Timestamped):
    __tablename__ = "agent_workload_bindings"
    __table_args__ = (
        UniqueConstraint("agent_id", "workload_id", name="uq_agent_workload_bindings_binding"),
        {"schema": "authn"},
    )

    agent_id: Mapped[UUID] = acol(
        storage=S(
            PgUUID(as_uuid=True),
            fk=ForeignKeySpec(target="authn.agent_identities.id"),
            nullable=False,
            index=True,
        )
    )
    workload_id: Mapped[UUID] = acol(
        storage=S(
            PgUUID(as_uuid=True),
            fk=ForeignKeySpec(target="authn.workload_identities.id"),
            nullable=False,
            index=True,
        )
    )


TABLE_MODELS = (AgentIdentityRecord, AgentWorkloadBindingRecord,)
