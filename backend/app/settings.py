"""Centralized environment settings loader."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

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


def load_settings(env_file: Path | None = None) -> Settings:
    """Load settings from environment variables."""
    target_env = env_file or (_DEFAULT_ENV_FILE if _DEFAULT_ENV_FILE.is_file() else None)
    load_dotenv(dotenv_path=target_env, override=False)

    app_env = (os.getenv("APP_ENV") or ENV_DEVELOPMENT).strip().lower()
    raw_log_file = (os.getenv("LOG_FILE_PATH") or "").strip()
    raw_origins = os.getenv("CORS_ALLOWED_ORIGINS") or os.getenv("ALLOWED_ORIGINS")

    return Settings(
        app_name=(os.getenv("APP_NAME") or DEFAULT_APP_NAME).strip(),
        app_env=app_env,
        app_debug=_parse_bool(os.getenv("APP_DEBUG"), default=app_env != ENV_PRODUCTION),
        sqlite_db_path=(os.getenv("SQLITE_DB_PATH") or DEFAULT_SQLITE_DB_PATH).strip(),
        jwt_secret=_resolve_jwt_secret(os.getenv("JWT_SECRET"), app_env),
        jwt_expire_minutes=_parse_int(
            os.getenv("JWT_EXPIRE_MINUTES"),
            DEFAULT_JWT_EXPIRE_MINUTES,
            "JWT_EXPIRE_MINUTES",
        ),
        cors_allowed_origins=_parse_origins(raw_origins, app_env),
        log_level=(os.getenv("LOG_LEVEL") or DEFAULT_LOG_LEVEL).strip().upper(),
        log_file_path=raw_log_file or None,
        seed_manager_username=(os.getenv("SEED_MANAGER_USERNAME") or "").strip(),
        seed_manager_password=os.getenv("SEED_MANAGER_PASSWORD") or "",
        seed_manager_role=(os.getenv("SEED_MANAGER_ROLE") or ROLE_MANAGER).strip(),
        trust_proxy_headers=_parse_bool(os.getenv("TRUST_PROXY_HEADERS"), default=False),
        demo_max_edits=_parse_int(
            os.getenv("DEMO_MAX_EDITS"),
            DEMO_MAX_EDITS,
            "DEMO_MAX_EDITS",
        ),
        demo_ttl_seconds=_parse_int(
            os.getenv("DEMO_TTL_SECONDS"),
            DEMO_TTL_SECONDS,
            "DEMO_TTL_SECONDS",
        ),
        demo_max_active_sessions=_parse_int(
            os.getenv("DEMO_MAX_ACTIVE_SESSIONS"),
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
