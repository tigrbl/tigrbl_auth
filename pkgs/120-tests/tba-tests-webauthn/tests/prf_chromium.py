"""Optional Chromium interop test. No physical authenticator or remote origin."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from types import SimpleNamespace
from playwright.sync_api import sync_playwright
from tba_protocol_webauthn import (
    WebAuthnConfiguration,
    build_creation_options,
    build_request_options,
    prf_capability,
)


def encode(value):
    if isinstance(value, dict):
        return {k: encode(v) for k, v in value.items()}
    return urlsafe_b64encode(value).decode().rstrip("=")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        page = browser.new_page()
        page.route(
            "**/*",
            lambda route: route.fulfill(
                status=200, content_type="text/html", body="<title>PRF test</title>"
            ),
        )
        page.goto("https://prf.example.test/")
        cdp = page.context.new_cdp_session(page)
        cdp.send("WebAuthn.enable")
        cdp.send(
            "WebAuthn.addVirtualAuthenticator",
            {
                "options": {
                    "protocol": "ctap2",
                    "ctap2Version": "ctap2_1",
                    "transport": "internal",
                    "hasResidentKey": True,
                    "hasUserVerification": True,
                    "isUserVerified": True,
                    "hasPrf": True,
                }
            },
        )
        config = WebAuthnConfiguration(
            version="level-3", enabled_features=frozenset({"prf"})
        )
        opts = build_creation_options(
            configuration=config,
            prf={},
            rp_id="prf.example.test",
            rp_name="Test",
            user_handle=b"alex",
            user_name="alex",
            user_display_name="Alex",
            user_verification="required",
        )
        response = page.evaluate(
            """async options=>{
          const cred=await navigator.credentials.create({publicKey:PublicKeyCredential.parseCreationOptionsFromJSON(options)});
          return {id:cred.id,enabled:cred.getClientExtensionResults().prf.enabled};
        }""",
            {
                "challenge": encode(opts.challenge),
                "rp": vars_for_rp(opts.rp),
                "user": {
                    "id": encode(opts.user.id),
                    "name": opts.user.name,
                    "displayName": opts.user.display_name,
                },
                "pubKeyCredParams": [{"alg": -7, "type": "public-key"}],
                "extensions": encode(opts.extensions),
            },
        )
        assert prf_capability({"enabled": response["enabled"]}, creation=True) == {
            "enabled": True
        }
        ident = response["id"]
        source = SimpleNamespace(
            external_id=urlsafe_b64decode(ident + "=" * (-len(ident) % 4)),
            transports=(),
        )

        def request(data):
            opts = build_request_options(
                configuration=config,
                rp_id="prf.example.test",
                allowed_credentials=(source,),
                user_verification="required",
                prf=data,
            )
            return {
                "rpId": opts.rp_id,
                "challenge": encode(opts.challenge),
                "allowCredentials": [{"type": "public-key", "id": ident}],
                "userVerification": "required",
                "extensions": encode(opts.extensions),
            }

        inputs = {"first": b"test-1", "second": b"test-2"}
        # Compare outputs inside the browser. Never return key material to the relying party.
        assert page.evaluate(
            """async options=>{
          const values=[];
          for(const option of options){
            const assertion=await navigator.credentials.get({publicKey:PublicKeyCredential.parseRequestOptionsFromJSON(option)});
            const {first,second}=assertion.getClientExtensionResults().prf.results;
            if(first.byteLength!==32||second.byteLength!==32)return false;
            values.push([new Uint8Array(first).join(),new Uint8Array(second).join()]);
          }
          return values[0][0]!==values[0][1]&&values[0][0]===values[1][0]&&values[0][1]===values[1][1];
        }""",
            [
                request({"eval": inputs}),
                request(
                    {"eval": {"first": b"other"}, "evalByCredential": {ident: inputs}}
                ),
            ],
        )
        print(
            "Chromium verified PRF support, two distinct 32-byte outputs and per-credential override"
        )
        browser.close()


def vars_for_rp(rp):
    return {"id": rp.id, "name": rp.name}


if __name__ == "__main__":
    main()
