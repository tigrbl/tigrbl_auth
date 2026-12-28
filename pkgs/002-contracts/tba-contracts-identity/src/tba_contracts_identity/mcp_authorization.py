"""Grant and principal records shared with MCP authorization adapters."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MCPGrantBinding:
    """Grant identity taken from validated OAuth state and the expected resource."""

    grant_id: str
    tenant_id: str
    client_id: str
    resource: str


@dataclass(frozen=True, slots=True)
class MCPGrant:
    binding: MCPGrantBinding
    owner_id: str
    bot_id: str | None
    scopes: frozenset[str]
    active: bool
    expires_at: float | None = None


@dataclass(frozen=True, slots=True)
class MCPSubject:
    """Current account or bot returned by the application's authoritative store."""

    tenant_id: str
    subject_id: str
    scopes: frozenset[str]
    active: bool
    owner_id: str | None = None


@dataclass(frozen=True, slots=True)
class MCPPrincipal:
    grant: MCPGrant
    owner: MCPSubject
    actor: MCPSubject
    scopes: frozenset[str]
