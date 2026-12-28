"""Atomic editing of persisted CIBA challenges and device state."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict

from ._ciba_messages import CibaError, Challenge, Client, _Request


@contextmanager
def edit(provider):
    with provider._lock:
        if provider.store is None:
            yield
            return
        error = None
        with provider.store.edit("ciba:v1:" + provider.issuer) as state:
            provider._requests = {}
            for item in state.get("requests", []):
                ch = Challenge(**item.pop("challenge"))
                client = item.pop("client")
                client["scopes"] = frozenset(client["scopes"])
                provider._requests[ch.auth_req_id] = _Request(
                    ch, Client(**client), **item
                )
            provider._replays = {(c, j): exp for c, j, exp in state.get("replays", [])}
            provider._devices = state.get("devices", {})
            try:
                yield
            except CibaError as exc:
                # Pending, slow_down and denial are committed protocol transitions.
                error = exc
            rows = []
            for r in provider._requests.values():
                row = asdict(r)
                row["client"]["scopes"] = sorted(r.client.scopes)
                rows.append(row)
            state.update(
                requests=rows,
                devices=provider._devices,
                replays=[[c, j, exp] for (c, j), exp in provider._replays.items()],
            )
        if error is not None:
            raise error
