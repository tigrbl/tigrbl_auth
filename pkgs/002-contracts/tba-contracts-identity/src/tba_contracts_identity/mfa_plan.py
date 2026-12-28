"""Immutable multi-factor challenge state."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FactorPlanState:
    challenge: str
    factors: tuple[str, ...]
    expires: int
    attempts: int
    evidence: tuple[str, ...] = ()
    state: str = "pending"

    def __post_init__(self):
        if (
            not self.challenge
            or not self.factors
            or len(set(self.factors)) != len(self.factors)
            or self.attempts < 0
        ):
            raise ValueError("invalid plan")
