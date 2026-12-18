"""Trusted host ports. The host derives origin from the caller's trusted context."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CeremonyRequest:
    rp_id: str
    origin: str
    challenge: bytes
    user: bytes
    expires: float
    credential_ids: tuple[bytes, ...] = ()
    require_verification: bool = True


@dataclass(frozen=True)
class LocalCredential:
    rp_id: str
    user: bytes
    credential_id: bytes
    handle: str
    counter: int = 0


class AuthenticatorStore(Protocol):
    def insert(self, record: LocalCredential) -> bool: ...
    def list_for(self, rp_id: str, user: bytes) -> tuple[LocalCredential, ...]: ...
    def advance(self, record: LocalCredential) -> bool: ...


class ProtectedSigner(Protocol):
    def create_es256(self) -> tuple[str, bytes, bytes]: ...
    def sign_es256(self, handle: str, data: bytes) -> bytes: ...
    def destroy(self, handle: str) -> None: ...


class Interaction(Protocol):
    def confirm(
        self, request: CeremonyRequest, operation: str
    ) -> tuple[bool, bool]: ...
    def cancelled(self) -> bool: ...
    def select(self, ids: tuple[bytes, ...]) -> bytes: ...
