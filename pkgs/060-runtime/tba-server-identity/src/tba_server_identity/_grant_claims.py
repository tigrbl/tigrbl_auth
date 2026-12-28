"""Build the JWT claims passed to a token grant handler."""

from __future__ import annotations

from .token_runtime import ISSUER, settings


def grant_claims(deployment, policy, sender_constraint):

    def _jwt_kwargs(
        *,
        scope: str | None = None,
        audience: str | None = None,
        extra: dict | None = None,
    ) -> dict:
        payload: dict = {"issuer": str(deployment.issuer or ISSUER)}
        if scope:
            payload["scope"] = scope
        effective_audience = audience
        if effective_audience in {None, ""} and policy.fapi_mode:
            effective_audience = str(
                deployment.protected_resource_identifier
                or settings.protected_resource_identifier
            )
        if effective_audience is not None:
            payload["audience"] = effective_audience
        elif settings.enable_rfc9068:
            payload["audience"] = settings.protected_resource_identifier
        if sender_constraint.confirmation_claim:
            payload["cnf"] = sender_constraint.confirmation_claim
        if extra:
            payload.update(extra)
        return payload

    return _jwt_kwargs
