"""Concrete identity records."""

from dataclasses import dataclass

from tba_contracts_principal_directory import DirectoryStatus, MembershipStatus


@dataclass(frozen=True, slots=True)
class DirectoryIdentity:
    id: str
    workspace_id: str
    name: str
    status: DirectoryStatus
    allowed_principal_kinds: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DirectoryMembership:
    id: str
    directory_id: str
    principal_id: str
    enrolled_by: str
    status: MembershipStatus
