"""Agent registration and workload binding contracts."""

from typing import Literal, Protocol


AgentStatus = Literal["active", "suspended", "revoked"]


class AgentIdentityContract(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def workspace_id(self) -> str: ...

    @property
    def principal_id(self) -> str: ...

    @property
    def name(self) -> str: ...

    @property
    def status(self) -> AgentStatus: ...


class AgentWorkloadBindingContract(Protocol):
    @property
    def agent_id(self) -> str: ...

    @property
    def workload_id(self) -> str: ...
