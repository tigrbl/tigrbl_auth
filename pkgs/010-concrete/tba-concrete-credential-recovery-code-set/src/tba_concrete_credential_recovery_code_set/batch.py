"""One-time recovery credentials. Callers own transactional storage and throttling."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
import re
import secrets


@dataclass(frozen=True, slots=True)
class RecoveryBatch:
    codes: tuple[str, ...] = field(repr=False)
    digests: tuple[str, ...] = field(repr=False)


def _digest(scope: str, code: str) -> str:
    if not isinstance(scope, str) or not scope:
        raise ValueError("missing credential scope")
    return sha256(b"tba-recovery-v1\x00" + scope.encode() + b"\x00" + code.encode("ascii")).hexdigest()


def issue_batch(scope: str, count: int = 10) -> RecoveryBatch:
    """Return 128-bit codes once. Persist only digests under the same immutable scope."""
    if type(count) is not int or not 1 <= count <= 100:
        raise ValueError("invalid batch size")
    codes = []
    while len(codes) < count:
        value = secrets.token_hex(16)
        code = "-".join(value[i:i + 4] for i in range(0, 32, 4))
        if code not in codes:
            codes.append(code)
    return RecoveryBatch(tuple(codes), tuple(_digest(scope, code) for code in codes))


def redeem_code(
    scope: str,
    code: str,
    digests: Iterable[str],
    *,
    reserve_attempt: Callable[[], bool],
    consume: Callable[[str], bool],
) -> bool:
    """Only succeed after a durable compare-and-consume of an active scoped record."""
    if reserve_attempt() is not True:
        return False
    if not isinstance(code, str) or not re.fullmatch(r"[a-fA-F0-9]{4}(?:-[a-fA-F0-9]{4}){7}", code):
        return False
    candidate = _digest(scope, code.lower())
    match = None
    for digest in digests:
        if compare_digest(digest, candidate):
            match = digest
    return match is not None and consume(match) is True
