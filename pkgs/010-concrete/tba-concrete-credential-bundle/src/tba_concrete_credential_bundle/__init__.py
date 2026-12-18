from dataclasses import dataclass

from tba_bases_credential_use import BoundCredentialBase
from tba_contracts_credential_use import CredentialRef


@dataclass(frozen=True, kw_only=True)
class CredentialBundle(BoundCredentialBase):
    factors: tuple[CredentialRef, ...]
    alternatives: tuple[tuple[CredentialRef, ...], ...] = ()

    def __post_init__(self):
        super().__post_init__()
        all_refs = self.factors + sum(self.alternatives, ())
        if (
            not self.factors
            or any(not group for group in self.alternatives)
            or len({x.id for x in all_refs}) != len(all_refs)
            or any(
                x.namespace != self.binding.target.tenant
                or x.id == self.binding.reference.id
                for x in all_refs
            )
        ):
            raise ValueError("invalid factors")

    def validate_graph(self, resolve, ancestors=()):
        if self.binding.reference.id in ancestors:
            raise ValueError("cycle")
        for ref in self.factors + sum(self.alternatives, ()):
            child = resolve(ref)
            if (
                child.binding.reference != ref
                or child.binding.target != self.binding.target
            ):
                raise PermissionError()
            if isinstance(child, CredentialBundle):
                child.validate_graph(resolve, ancestors + (self.binding.reference.id,))

    def satisfied(self, evidence):
        return all(r in evidence for r in self.factors) and all(
            any(r in evidence for r in group) for group in self.alternatives
        )
