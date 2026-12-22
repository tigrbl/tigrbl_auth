# WebAuthn Level 3 PRF

Enable the [PRF extension](https://www.w3.org/TR/webauthn-3/#prf-extension) explicitly. The default ceremony remains unchanged.

```python
from tba_protocol_webauthn import WebAuthnConfiguration, build_request_options

config = WebAuthnConfiguration(version="level-3", enabled_features=frozenset({"prf"}))
options = build_request_options(
    rp_id="accounts.example.org",
    configuration=config,
    user_verification="required",
    prf={"eval": {"first": b"example input"}},
)
```

Use `prf={}` with build_creation_options to ask whether a credential supports PRF. Credential-specific evaluations are restricted to IDs in the assertion allow list. IDs must be canonical unpadded base64url. The builders preserve byte values. Encode them as base64url for the JSON browser APIs. The browser performs domain separation itself. Only direct authenticator adapters should use prf_salts.

Keep PRF results on the client. Strip results before transmitting a response or logging metadata. The prf_capability helper validates first and optional second outputs and projects only registration capability. Extension output is never proof of authentication. Verify the underlying WebAuthn response as usual.

Run the unit tests under tba-tests-webauthn and the optional tests/prf_chromium.py with Playwright and Chromium installed. That test uses a disposable virtual authenticator, checks two distinct outputs and credential-specific precedence, and returns only a boolean to the test runner.
