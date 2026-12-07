"""Persistence for agent registrations and workload bindings."""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from tba_concrete_agent_identity import AgentIdentity, AgentWorkloadBinding
from tba_contracts_identity.scoped_identities import IdentityConflict
from tba_durability_identity.scoped_records import ScopedRecords
from tba_storage_agent_identity import AgentIdentityRecord, AgentWorkloadBindingRecord
from tba_storage_principals.tables import Principal
from tba_storage_tenancy.tables import Tenant
from tba_storage_workload_identity.tables import WorkloadIdentity


AGENTS = AgentIdentityRecord.__table__
BINDINGS = AgentWorkloadBindingRecord.__table__


def _agent(row):
    if row is None:
        return None
    return AgentIdentity(
        str(row["id"]), str(row["workspace_id"]), str(row["principal_id"]), row["name"], row["status"]
    )


class AgentIdentityRepository(ScopedRecords):
    async def register(self, workspace_id: UUID, name: str):
        try:
            async with self.sessions.begin() as session:
                workspace = await self.lock_record(session, Tenant.__table__, id=workspace_id)
                if workspace is None or not workspace["is_active"]:
                    raise IdentityConflict("an active workspace is required")
                principal = await self.insert_record(
                    session, Principal.__table__, subject=f"urn:tba:agent:{uuid4()}",
                    principal_kind="agent_identity", tenant_id=str(workspace_id),
                    display_name=name, status="active",
                )
                row = await self.insert_record(
                    session, AGENTS, workspace_id=workspace_id,
                    principal_id=principal["id"], name=name, status="active",
                )
                return _agent(row)
        except IntegrityError as exc:
            raise IdentityConflict("agent registration conflicts with existing state") from exc

    async def list_agents(self, workspace_id: UUID):
        return [_agent(row) for row in await self.list(AGENTS, workspace_id=workspace_id)]

    async def read_agent(self, workspace_id: UUID, agent_id: UUID):
        return _agent(await self.get(AGENTS, workspace_id=workspace_id, id=agent_id))

    async def set_status(self, workspace_id: UUID, agent_id: UUID, status: str):
        return _agent(await self.transition(AGENTS, {"workspace_id": workspace_id}, agent_id, status))

    async def bind_workload(self, workspace_id: UUID, agent_id: UUID, workload_id: UUID):
        async def validate(session, values):
            agent = await self.lock_record(session, AGENTS, id=agent_id, workspace_id=workspace_id)
            workload = await self.lock_record(session, WorkloadIdentity.__table__, id=workload_id)
            if (
                agent is None or agent["status"] != "active"
                or workload is None or workload["status"] != "active"
                or workload["tenant_id"] != str(workspace_id)
            ):
                raise IdentityConflict("active agent and workload in the same workspace are required")

        row = await self.create(BINDINGS, validate, agent_id=agent_id, workload_id=workload_id)
        return AgentWorkloadBinding(str(row["agent_id"]), str(row["workload_id"]))

    async def unbind_workload(self, workspace_id: UUID, agent_id: UUID, workload_id: UUID):
        if await self.read_agent(workspace_id, agent_id) is None:
            return False
        return await self.unbind(BINDINGS, agent_id=agent_id, workload_id=workload_id)


    async def resolve_workload_agent(self, workspace_id: UUID, agent_id: UUID, workload_id: UUID):
        """Resolve the active agent associated with an authenticated workload ID."""
        workload = WorkloadIdentity.__table__
        principal = Principal.__table__
        workspace = Tenant.__table__
        statement = (
            select(AGENTS)
            .select_from(
                AGENTS.join(BINDINGS, BINDINGS.c.agent_id == AGENTS.c.id)
                .join(workload, workload.c.id == BINDINGS.c.workload_id)
                .join(principal, principal.c.id == AGENTS.c.principal_id)
                .join(workspace, workspace.c.id == AGENTS.c.workspace_id)
            )
            .where(
                AGENTS.c.id == agent_id, AGENTS.c.workspace_id == workspace_id,
                BINDINGS.c.workload_id == workload_id, AGENTS.c.status == "active",
                workspace.c.is_active.is_(True), workload.c.status == "active",
                workload.c.tenant_id == str(workspace_id), principal.c.status == "active",
                principal.c.principal_kind == "agent_identity",
                principal.c.tenant_id == str(workspace_id),
            )
        )
        async with self.sessions() as session:
            return _agent((await session.execute(statement)).mappings().one_or_none())
