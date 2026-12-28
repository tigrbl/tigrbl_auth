"""Dependency-light settings support and environment decoding."""

from __future__ import annotations

import os

try:
    from dotenv import load_dotenv
except (
    Exception
):  # pragma: no cover - optional dependency for clean-room/checkpoint tooling

    def load_dotenv(*_args, **_kwargs):
        return False


try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
except Exception:  # pragma: no cover - fallback for dependency-light checkpoint tooling
    from pydantic import BaseModel as _BaseModel

    class BaseSettings(_BaseModel):
        model_config = {}

        def model_dump(
            self, *args, **kwargs
        ):  # pragma: no cover - v1/v2 compatibility shim
            if hasattr(super(), "model_dump"):
                return super().model_dump(*args, **kwargs)
            return self.dict(*args, **kwargs)

    def SettingsConfigDict(**kwargs):
        return kwargs


try:
    from tigrbl.types import Field as Field
except Exception:  # pragma: no cover - dependency-light fallback
    from pydantic import Field as Field


def _env_bool(name: str, default: str = "false") -> bool:
    return os.environ.get(name, default).lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    text = str(raw).strip()
    if not text:
        return default
    try:
        return int(text)
    except (TypeError, ValueError):
        return default
