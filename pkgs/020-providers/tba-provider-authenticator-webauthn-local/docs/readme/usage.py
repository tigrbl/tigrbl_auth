from tba_contracts_public_key_authentication.authenticator import CeremonyRequest
from tba_provider_authenticator_webauthn_local import client_data

q = CeremonyRequest("example.test", "https://example.test", b"x" * 32, b"me", 100)


assert b"webauthn.create" in client_data(q, "create")

assert b"webauthn.get" in client_data(q, "get")
