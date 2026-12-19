"""Centralized environment settings loader."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values

from app.constants import (
    DEFAULT_APP_NAME,
    DEFAULT_CORS_ORIGINS,
    DEFAULT_JWT_EXPIRE_MINUTES,
    DEFAULT_LOG_LEVEL,
    DEFAULT_SQLITE_DB_PATH,
    DEMO_MAX_ACTIVE_SESSIONS,
    DEMO_MAX_EDITS,
    DEMO_TTL_SECONDS,
    DEV_FALLBACK_JWT_SECRET,
    ENV_DEVELOPMENT,
    ENV_PRODUCTION,
    ERR_INVALID_CORS_ORIGIN,
    ERR_MISSING_JWT_SECRET,
    MIN_JWT_SECRET_LENGTH,
    ROLE_MANAGER,
)
from app.exceptions import ValidationError

_PLACEHOLDER_SECRET = "GENERATE_SECRET"
_ORIGIN_ENV_KEYS = ("CORS_ALLOWED_ORIGINS", "ALLOWED_ORIGINS")
_DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


@dataclass(frozen=True)
class Settings:
    """Application runtime configuration."""

    app_name: str
    app_env: str
    app_debug: bool
    sqlite_db_path: str
    jwt_secret: str
    jwt_expire_minutes: int
    cors_allowed_origins: tuple[str, ...]
    log_level: str
    log_file_path: str | None
    seed_manager_username: str
    seed_manager_password: str
    seed_manager_role: str
    trust_proxy_headers: bool = False
    demo_max_edits: int = DEMO_MAX_EDITS
    demo_ttl_seconds: int = DEMO_TTL_SECONDS
    demo_max_active_sessions: int = DEMO_MAX_ACTIVE_SESSIONS


def _parse_bool(raw_value: str | None, default: bool) -> bool:
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(raw_value: str | None, default: int, field_name: str) -> int:
    if raw_value is None or not raw_value.strip():
        return default
    try:
        parsed = int(raw_value.strip())
    except ValueError as err:
        raise ValidationError(f"{field_name} must be an integer.") from err
    if parsed <= 0:
        raise ValidationError(f"{field_name} must be positive.")
    return parsed


def _parse_origins(raw_origins: str | None, app_env: str) -> tuple[str, ...]:
    if raw_origins is None or not raw_origins.strip():
        return DEFAULT_CORS_ORIGINS
    cleaned_items: list[str] = []
    for item in raw_origins.split(","):
        origin = item.strip().rstrip("/")
        if not origin:
            continue
        if app_env == ENV_PRODUCTION and (
            origin == "*" or not origin.startswith(("http://", "https://"))
        ):
            raise ValidationError(ERR_INVALID_CORS_ORIGIN)
        cleaned_items.append(origin)
    if app_env == ENV_PRODUCTION and not cleaned_items:
        raise ValidationError(ERR_INVALID_CORS_ORIGIN)
    return tuple(cleaned_items) or DEFAULT_CORS_ORIGINS


def _resolve_jwt_secret(raw_secret: str | None, app_env: str) -> str:
    cleaned = "" if raw_secret is None else raw_secret.strip()
    if cleaned and cleaned != _PLACEHOLDER_SECRET:
        if app_env == ENV_PRODUCTION and (
            cleaned == DEV_FALLBACK_JWT_SECRET or len(cleaned) < MIN_JWT_SECRET_LENGTH
        ):
            raise ValidationError(ERR_MISSING_JWT_SECRET)
        return cleaned
    if app_env == ENV_PRODUCTION:
        raise ValidationError(ERR_MISSING_JWT_SECRET)
    return DEV_FALLBACK_JWT_SECRET


def _load_env_file_values(env_file: Path | None) -> dict[str, str | None]:
    target_env = env_file or _DEFAULT_ENV_FILE
    if not target_env.is_file():
        return {}
    return dotenv_values(dotenv_path=target_env)


def _read_env(key: str, file_values: Mapping[str, str | None]) -> str | None:
    if key in os.environ:
        return os.environ[key]
    return file_values.get(key)


def _read_first_env(keys: tuple[str, ...], file_values: Mapping[str, str | None]) -> str | None:
    # Process environment aliases must override .env file defaults.
    for key in keys:
        if key in os.environ:
            value = os.environ[key]
            if value.strip():
                return value
    if any(key in os.environ for key in keys):
        return ""
    for key in keys:
        value = file_values.get(key)
        if value and value.strip():
            return value
    return None


def load_settings(env_file: Path | None = None) -> Settings:
    """Load settings from environment variables."""
    file_values = _load_env_file_values(env_file)

    app_env = (_read_env("APP_ENV", file_values) or ENV_DEVELOPMENT).strip().lower()
    raw_log_file = (_read_env("LOG_FILE_PATH", file_values) or "").strip()
    raw_origins = _read_first_env(_ORIGIN_ENV_KEYS, file_values)

    return Settings(
        app_name=(_read_env("APP_NAME", file_values) or DEFAULT_APP_NAME).strip(),
        app_env=app_env,
        app_debug=_parse_bool(
            _read_env("APP_DEBUG", file_values),
            default=app_env != ENV_PRODUCTION,
        ),
        sqlite_db_path=(
            _read_env("SQLITE_DB_PATH", file_values) or DEFAULT_SQLITE_DB_PATH
        ).strip(),
        jwt_secret=_resolve_jwt_secret(_read_env("JWT_SECRET", file_values), app_env),
        jwt_expire_minutes=_parse_int(
            _read_env("JWT_EXPIRE_MINUTES", file_values),
            DEFAULT_JWT_EXPIRE_MINUTES,
            "JWT_EXPIRE_MINUTES",
        ),
        cors_allowed_origins=_parse_origins(raw_origins, app_env),
        log_level=(
            _read_env("LOG_LEVEL", file_values) or DEFAULT_LOG_LEVEL
        ).strip().upper(),
        log_file_path=raw_log_file or None,
        seed_manager_username=(
            _read_env("SEED_MANAGER_USERNAME", file_values) or ""
        ).strip(),
        seed_manager_password=_read_env("SEED_MANAGER_PASSWORD", file_values) or "",
        seed_manager_role=(
            _read_env("SEED_MANAGER_ROLE", file_values) or ROLE_MANAGER
        ).strip(),
        trust_proxy_headers=_parse_bool(
            _read_env("TRUST_PROXY_HEADERS", file_values),
            default=False,
        ),
        demo_max_edits=_parse_int(
            _read_env("DEMO_MAX_EDITS", file_values),
            DEMO_MAX_EDITS,
            "DEMO_MAX_EDITS",
        ),
        demo_ttl_seconds=_parse_int(
            _read_env("DEMO_TTL_SECONDS", file_values),
            DEMO_TTL_SECONDS,
            "DEMO_TTL_SECONDS",
        ),
        demo_max_active_sessions=_parse_int(
            _read_env("DEMO_MAX_ACTIVE_SESSIONS", file_values),
            DEMO_MAX_ACTIVE_SESSIONS,
            "DEMO_MAX_ACTIVE_SESSIONS",
        ),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return load_settings()


def reset_settings_cache() -> None:
    """Clear cached settings instance."""
    get_settings.cache_clear()
