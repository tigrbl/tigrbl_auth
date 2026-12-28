from dataclasses import replace

from tba_contracts_identity.mfa_plan import FactorPlanState


class FactorPlan:
    """Apply challenge transitions with a durable compare-and-swap."""

    __slots__ = ("_snapshot",)

    def __init__(
        self, challenge, factors, expires, attempts, evidence=(), state="pending"
    ):
        self._snapshot = FactorPlanState(
            challenge, factors, expires, attempts, evidence, state
        )

    def __getattr__(self, name):
        if name in FactorPlanState.__dataclass_fields__:
            return getattr(self._snapshot, name)
        raise AttributeError(name)

    def __eq__(self, other):
        if not isinstance(other, FactorPlan):
            return NotImplemented
        return self._snapshot == other._snapshot

    def __hash__(self):
        return hash(self._snapshot)

    def _next(self, **changes):
        return FactorPlan(**vars(replace(self._snapshot, **changes)))

    def advance(self, *, now, commit, verify=None, cancel=False):
        """Commit is a durable compare-and-swap over the entire previous plan."""
        if self.state != "pending":
            raise PermissionError()
        if cancel or now >= self.expires or not self.attempts:
            nxt = self._next(state="cancelled" if cancel else "expired")
        else:
            factor = self.factors[len(self.evidence)]
            key = verify(self.challenge, factor)
            if not isinstance(key, str) or not key or key in self.evidence:
                nxt = self._next(
                    attempts=self.attempts - 1,
                    state="denied" if self.attempts == 1 else "pending",
                )
            else:
                evidence = self.evidence + (key,)
                nxt = self._next(
                    evidence=evidence,
                    state="completed"
                    if len(evidence) == len(self.factors)
                    else "pending",
                )
        if commit(self, nxt) is not True:
            raise PermissionError("stale plan")
        return nxt
