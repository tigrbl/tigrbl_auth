"""Principal directory contracts."""

from typing import Literal, Protocol


DirectoryStatus = Literal["active", "archived"]
MembershipStatus = Literal["active", "suspended", "revoked"]


class DirectoryIdentityContract(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def workspace_id(self) -> str: ...

    @property
    def name(self) -> str: ...

    @property
    def status(self) -> DirectoryStatus: ...

    @property
    def allowed_principal_kinds(self) -> tuple[str, ...]: ...


class DirectoryMembershipContract(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def directory_id(self) -> str: ...

    @property
    def principal_id(self) -> str: ...

    @property
    def enrolled_by(self) -> str: ...

    @property
    def status(self) -> MembershipStatus: ...
