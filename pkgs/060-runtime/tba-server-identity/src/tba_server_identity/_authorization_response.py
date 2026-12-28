"""Authorization response transport and form-post headers."""

from __future__ import annotations

from html import escape
from secrets import token_urlsafe
from urllib.parse import urlencode

from tigrbl import HTMLResponse, RedirectResponse


def authorization_response(mode, redirect_uri, params_out):
    if mode == "fragment":
        response = RedirectResponse(
            f"{redirect_uri}#{urlencode(params_out)}" if params_out else redirect_uri
        )
    elif mode == "form_post":
        inputs = "".join(
            f'<input type="hidden" name="{escape(k, quote=True)}" '
            f'value="{escape(v, quote=True)}" />'
            for k, v in params_out
        )
        script_nonce = token_urlsafe(32)
        body = (
            "<!DOCTYPE html><html><body>"
            + f'<form method="post" action="{escape(str(redirect_uri), quote=True)}">'
            + f"{inputs}</form>"
            + f'<script nonce="{script_nonce}">'
            + "document.forms[0].submit()</script></body></html>"
        )
        response = HTMLResponse(
            content=body,
            headers={
                "Content-Security-Policy": (
                    "default-src 'none'; base-uri 'none'; "
                    f"script-src 'nonce-{script_nonce}'"
                )
            },
        )
    else:
        response = RedirectResponse(
            f"{redirect_uri}?{urlencode(params_out)}" if params_out else redirect_uri
        )
    return response
