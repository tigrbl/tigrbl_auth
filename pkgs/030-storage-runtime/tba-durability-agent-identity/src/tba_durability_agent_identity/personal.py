"""Personal agents are account-scoped principals without a tenant assignment."""

from uuid import UUID, uuid4
from sqlalchemy import select, update
from tba_storage_principals.tables import Principal

table = Principal.__table__


class PersonalAgents:
    def __init__(self, connection, owner: str):
        if not owner:
            raise ValueError("owner required")
        self.db = connection
        self.owner = owner

    def _scope(self):
        return (
            (table.c.principal_kind == "agent_identity")
            & table.c.tenant_id.is_(None)
            & (table.c.external_provider == "personal-agent")
            & (table.c.external_ref == self.owner)
        )

    async def register(
        self, name: str, *, identifier: UUID | None = None, status: str = "active"
    ):
        if not 0 < len(name.strip()) <= 255 or status not in {
            "active",
            "suspended",
            "revoked",
        }:
            raise ValueError("invalid agent")
        key = identifier or uuid4()
        await self.db.execute(
            table.insert().values(
                id=key,
                principal_kind="agent_identity",
                subject=f"urn:tba:agent:{key}",
                display_name=name.strip(),
                status=status,
                external_provider="personal-agent",
                external_ref=self.owner,
            )
        )
        return key

    async def list_agents(self):
        return (
            await self.db.execute(
                select(table).where(self._scope()).order_by(table.c.id)
            )
        ).all()

    async def _change(self, agent_id, source, status):
        changed = await self.db.execute(
            update(table)
            .where(self._scope(), table.c.id == agent_id, table.c.status.in_(source))
            .values(status=status)
            .returning(table.c.id)
        )
        if changed.one_or_none() is None:
            raise PermissionError("invalid agent transition")

    async def suspend(self, agent_id: UUID):
        await self._change(agent_id, ("active",), "suspended")

    async def reinstate(self, agent_id: UUID):
        await self._change(agent_id, ("suspended",), "active")

    async def revoke(self, agent_id: UUID):
        await self._change(agent_id, ("active", "suspended"), "revoked")
