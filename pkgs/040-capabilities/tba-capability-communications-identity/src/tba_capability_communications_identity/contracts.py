"""Compatibility exports for the shared domain assessment contracts."""

from tba_contracts_identity.communications import (
    AuditWriter,
    DomainCheck,
    DomainChecker,
    DomainOutcome,
)

__all__ = ["AuditWriter", "DomainCheck", "DomainChecker", "DomainOutcome"]
