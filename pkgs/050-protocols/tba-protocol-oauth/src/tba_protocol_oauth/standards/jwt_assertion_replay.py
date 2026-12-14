"""Single-use policy for verified RFC 7523 client assertions."""

from datetime import datetime, timezone
from typing import Mapping

from tba_contracts_identity.replay import (
    ReplayKey,
    ReplayReservationPort,
    ReplayReservationRequest,
)

from ..bindings import CLIENT_ASSERTION_NAMESPACE
from .jwt_client_auth import CLIENT_ASSERTION_LEEWAY_SECONDS


class ReplayUnavailable(RuntimeError):
    """The server could not establish single use."""


async def reserve_client_assertion(
    claims: Mapping[str, object],
    *,
    tenant_id: str | None,
    replay: ReplayReservationPort,
) -> None:
    """Consume once across token and PAR after registered-client validation."""
    issuer, jti, exp = claims.get("iss"), claims.get("jti"), claims.get("exp")
    if not isinstance(issuer, str) or not issuer:
        raise ValueError("invalid assertion issuer")
    if not isinstance(jti, str) or not jti.strip():
        raise ValueError("invalid assertion jti")
    if not isinstance(exp, int):
        raise ValueError("invalid assertion expiry")
    try:
        expiry = datetime.fromtimestamp(exp + CLIENT_ASSERTION_LEEWAY_SECONDS, timezone.utc)
    except (OverflowError, OSError, ValueError) as exc:
        raise ValueError("invalid assertion expiry") from exc
    if expiry <= datetime.now(timezone.utc):
        raise ValueError("expired client assertion")
    request = ReplayReservationRequest(
        ReplayKey(CLIENT_ASSERTION_NAMESPACE, jti, tenant_id=tenant_id, issuer=issuer),
        expiry,
    )
    try:
        result = await replay.check_and_reserve(request)
    except Exception as exc:
        raise ReplayUnavailable from exc
    if result.duplicate:
        raise ValueError("client assertion already used")
    if not result.accepted:
        raise ReplayUnavailable
