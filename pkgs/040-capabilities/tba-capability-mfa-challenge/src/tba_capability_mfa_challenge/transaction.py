from dataclasses import dataclass, replace


@dataclass(frozen=True)
class FactorPlan:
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

    def advance(self, *, now, commit, verify=None, cancel=False):
        """Commit is a durable compare-and-swap over the entire previous plan."""
        if self.state != "pending":
            raise PermissionError()
        if cancel or now >= self.expires or not self.attempts:
            nxt = replace(self, state="cancelled" if cancel else "expired")
        else:
            factor = self.factors[len(self.evidence)]
            key = verify(self.challenge, factor)
            if not isinstance(key, str) or not key or key in self.evidence:
                nxt = replace(
                    self,
                    attempts=self.attempts - 1,
                    state="denied" if self.attempts == 1 else "pending",
                )
            else:
                evidence = self.evidence + (key,)
                nxt = replace(
                    self,
                    evidence=evidence,
                    state="completed"
                    if len(evidence) == len(self.factors)
                    else "pending",
                )
        if commit(self, nxt) is not True:
            raise PermissionError("stale plan")
        return nxt
