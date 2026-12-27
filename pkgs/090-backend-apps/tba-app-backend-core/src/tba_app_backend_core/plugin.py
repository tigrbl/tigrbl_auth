"""Layer-90 host-application plugin with HTTP surface ownership."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from tba_plugin_tigrbl import TbaPlugin as RuntimePlugin

from .surfaces import attach_runtime_surfaces, gate_runtime_surfaces

if TYPE_CHECKING:
    from tigrbl import TigrblApp


def _protect_host(app: "TigrblApp", settings_obj: object, **options: Any) -> "TigrblApp":
    # Installation mutates the host's routes. Protect that same ASGI entry point
    # even when the caller keeps serving the host and ignores the return value.
    runtime = app.runtime
    runtime.dispatch_asgi = gate_runtime_surfaces(
        runtime.dispatch_asgi, settings_obj, **options
    )
    return app


class TbaBackendAppPlugin(RuntimePlugin):
    def __init__(
        self,
        *,
        diagnostics_prefix: str = "/system",
        settings: object | None = None,
    ) -> None:
        super().__init__(
            surface_attacher=attach_runtime_surfaces,
            control_plane_wrapper=_protect_host,
            diagnostics_prefix=diagnostics_prefix,
            settings=settings,
        )


def install(app: "TigrblApp", settings: object | None = None) -> "TigrblApp":
    return TbaBackendAppPlugin(settings=settings).install(
        app,
        settings=settings,
    )


__all__ = ["TbaBackendAppPlugin", "install"]
