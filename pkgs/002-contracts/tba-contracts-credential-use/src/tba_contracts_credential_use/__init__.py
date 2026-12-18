"""Metadata-only credential use contracts."""

import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit


def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-zA-Z0-9_.:@-]{1,256}", value
    ):
        raise ValueError("invalid identifier")
    return value


@dataclass(frozen=True, slots=True)
class CredentialRef:
    namespace: str
    id: str
    revision: int

    def __post_init__(self):
        identifier(self.namespace)
        identifier(self.id)
        if type(self.revision) is not int or self.revision < 1:
            raise ValueError("invalid revision")


@dataclass(frozen=True, slots=True)
class CredentialTarget:
    tenant: str
    origin: str

    def __post_init__(self):
        identifier(self.tenant)
        u = urlsplit(self.origin)
        if (
            not self.origin.isascii()
            or not self.origin.isprintable()
            or u.scheme not in {"https", "ssh", "db"}
            or not u.hostname
            or not re.fullmatch(r"[A-Za-z0-9.-]+", u.hostname)
            or self.origin
            != f"{u.scheme}://{u.hostname}" + (f":{u.port}" if u.port else "")
        ):
            raise ValueError("expected exact canonical authority")


@dataclass(frozen=True, slots=True)
class CredentialConstraints:
    purpose: str
    expires_at: int | None = None
    scopes: tuple[str, ...] = ()

    def __post_init__(self):
        identifier(self.purpose)
        if self.expires_at is not None and (
            type(self.expires_at) is not int or self.expires_at <= 0
        ):
            raise ValueError("invalid expiry")
        if not isinstance(self.scopes, tuple):
            raise TypeError("immutable scopes required")
        for scope in self.scopes:
            identifier(scope)


@dataclass(frozen=True, slots=True)
class CredentialBinding:
    reference: CredentialRef
    target: CredentialTarget
    constraints: CredentialConstraints

    def __post_init__(self):
        if (
            not isinstance(self.reference, CredentialRef)
            or not isinstance(self.target, CredentialTarget)
            or not isinstance(self.constraints, CredentialConstraints)
            or self.reference.namespace != self.target.tenant
        ):
            raise ValueError("invalid binding")


@dataclass(frozen=True, slots=True)
class CredentialUseRequest:
    caller: str
    binding: CredentialBinding
    action: str

    def __post_init__(self):
        identifier(self.caller)
        if self.action != self.binding.constraints.purpose:
            raise PermissionError("purpose mismatch")


class Outcome(StrEnum):
    DENIED = "denied"
    COMPLETED = "completed"
    EXPIRED = "expired"
    UNSUPPORTED = "unsupported"
    APPROVAL_REQUIRED = "approval_required"
    SELECTION_REQUIRED = "selection_required"


@dataclass(frozen=True, slots=True)
class CredentialUseResult:
    outcome: Outcome

    def __post_init__(self):
        if not isinstance(self.outcome, Outcome):
            raise TypeError("invalid outcome")
