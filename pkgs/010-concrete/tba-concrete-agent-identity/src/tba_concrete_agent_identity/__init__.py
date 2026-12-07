"""Concrete identity records."""

from dataclasses import dataclass

from tba_contracts_agent_identity import AgentStatus


@dataclass(frozen=True, slots=True)
class AgentIdentity:
    id: str
    workspace_id: str
    principal_id: str
    name: str
    status: AgentStatus


@dataclass(frozen=True, slots=True)
class AgentWorkloadBinding:
    agent_id: str
    workload_id: str
