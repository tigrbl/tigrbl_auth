from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from tba_runtime_identity.deployment import ResolvedDeployment, resolve_deployment

if TYPE_CHECKING:
    from tigrbl import TigrblApp


SurfaceAttacher = Callable[..., Any]
ControlPlaneWrapper = Callable[..., Any]


def _control_plane_enabled(deployment: ResolvedDeployment) -> bool:
    return any(
        deployment.flag_enabled(name)
        for name in (
            "surface_admin_enabled",
            "surface_diagnostics_enabled",
        )
    )


@dataclass(slots=True, kw_only=True)
class TbaPlugin:
    """Bind identity runtime lifecycle around an injected HTTP surface attacher."""

    surface_attacher: SurfaceAttacher
    control_plane_wrapper: ControlPlaneWrapper | None = None
    diagnostics_prefix: str = "/system"
    settings: object | None = None

    def resolve_plugin_deployment(
        self, settings: object | None = None
    ) -> ResolvedDeployment:
        resolved_settings = settings if settings is not None else self.settings
        return resolve_deployment(resolved_settings, runtime_style="plugin")

    def install(self, app: "TigrblApp", settings: object | None = None) -> "TigrblApp":
        resolved_settings = settings if settings is not None else self.settings
        deployment = self.resolve_plugin_deployment(resolved_settings)
        control_plane_enabled = _control_plane_enabled(deployment)
        control_plane_wrapper = self.control_plane_wrapper
        if control_plane_enabled and control_plane_wrapper is None:
            raise RuntimeError(
                "admin and diagnostic plugin surfaces require a control-plane wrapper"
            )
        installed_app = app
        if control_plane_enabled and control_plane_wrapper is not None:
            installed_app = control_plane_wrapper(
                app,
                resolved_settings,
                deployment=deployment,
                diagnostics_prefix=self.diagnostics_prefix,
            )

        from tba_server_identity.composition.lifecycle import register_lifecycle

        state = getattr(app, "state", None)
        if state is not None:
            state.tba_auth_deployment = deployment
            state.tba_auth_settings = resolved_settings

        surface_router = self.surface_attacher(
            app,
            resolved_settings,
            deployment=deployment,
            diagnostics_prefix=self.diagnostics_prefix,
        )
        initializer = getattr(surface_router, "initialize", None)
        register_lifecycle(
            app,
            surface_initializer=initializer if callable(initializer) else None,
        )
        return installed_app


def install(
    app: "TigrblApp",
    settings: object | None = None,
    *,
    surface_attacher: SurfaceAttacher,
    control_plane_wrapper: ControlPlaneWrapper | None = None,
) -> "TigrblApp":
    return TbaPlugin(
        settings=settings,
        surface_attacher=surface_attacher,
        control_plane_wrapper=control_plane_wrapper,
    ).install(app, settings=settings)


__all__ = [
    "ControlPlaneWrapper",
    "SurfaceAttacher",
    "TbaPlugin",
    "install",
]
