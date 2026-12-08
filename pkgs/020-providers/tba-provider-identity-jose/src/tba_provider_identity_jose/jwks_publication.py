"""Combined public JWKS publication for TBA-owned keys."""

from .configuration import settings
from .key_management import _ensure_key as ensure_ed25519_key
from .key_management import _provider as ed25519_provider
from .key_management import load_pqc_public_jwk
from .oidc_key_runtime import ensure_rsa_jwt_key, rotation_jwks_cache, rsa_key_provider
from .pqc_jwt import pqc_jose_enabled


async def build_combined_jwks_document() -> dict[str, object]:
    await ensure_rsa_jwt_key()
    await ensure_ed25519_key()
    rsa = await rsa_key_provider().jwks()
    ed = await ed25519_provider().jwks()
    combined = {
        key.get("kid"): key
        for key in [*rotation_jwks_cache(), *rsa.get("keys", []), *ed.get("keys", [])]
        if key.get("kid")
    }
    if pqc_jose_enabled(settings):
        source = load_pqc_public_jwk()
        combined[source["kid"]] = {
            "kty": "AKP",
            "alg": source["alg"],
            "use": "sig",
            "kid": source["kid"],
            "pub": source["x"],
        }
    return {"keys": list(combined.values())}


__all__ = ["build_combined_jwks_document"]
