"""FastAPI dependency injection providers."""

from __future__ import annotations

import ipaddress
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.constants import (
    ERR_FORBIDDEN,
    ERR_INVALID_TOKEN,
    ERR_UNAUTHORIZED,
    HEADER_AUTHORIZATION,
    HEADER_CF_CONNECTING_IP,
    HEADER_DEMO_SESSION,
    HEADER_FORWARDED_FOR,
    HTTP_METHOD_OPTIONS,
    RATE_LIMIT_AUTH_LOGIN_MAX,
    RATE_LIMIT_AUTH_LOGIN_WINDOW_S,
    RATE_LIMIT_BUCKET_AUTH_LOGIN,
    RATE_LIMIT_BUCKET_DEMO_CREATE,
    RATE_LIMIT_BUCKET_GENERAL,
    RATE_LIMIT_DEMO_CREATE_MAX,
    RATE_LIMIT_DEMO_CREATE_WINDOW_S,
    RATE_LIMIT_GENERAL_MAX,
    RATE_LIMIT_GENERAL_WINDOW_S,
    UNKNOWN_CLIENT_IP,
    VALID_USER_ROLES,
)
from app.exceptions import AuthenticationError, AuthorizationError
from app.models.user import User
from app.rate_limiter import InMemoryRateLimiter, RateLimitRule
from app.security import decode_access_token
from app.services.auth_service import AuthService
from app.services.store_service import ActorContext, StoreLockRegistry, StoreService
from app.services.template_service import TemplateService
from app.settings import Settings
from app.storage.database import DatabaseManager
from app.storage.demo_store import DemoSessionManager
from app.storage.store_repository import StoreRepository
from app.storage.template_repository import TemplateRepository
from app.storage.user_repository import UserRepository

_bearer_scheme = HTTPBearer(auto_error=False)

_GENERAL_LIMIT_RULE = RateLimitRule(
    bucket=RATE_LIMIT_BUCKET_GENERAL,
    max_requests=RATE_LIMIT_GENERAL_MAX,
    window_seconds=RATE_LIMIT_GENERAL_WINDOW_S,
)
_DEMO_CREATE_LIMIT_RULE = RateLimitRule(
    bucket=RATE_LIMIT_BUCKET_DEMO_CREATE,
    max_requests=RATE_LIMIT_DEMO_CREATE_MAX,
    window_seconds=RATE_LIMIT_DEMO_CREATE_WINDOW_S,
)
_AUTH_LOGIN_LIMIT_RULE = RateLimitRule(
    bucket=RATE_LIMIT_BUCKET_AUTH_LOGIN,
    max_requests=RATE_LIMIT_AUTH_LOGIN_MAX,
    window_seconds=RATE_LIMIT_AUTH_LOGIN_WINDOW_S,
)


def get_app_settings(request: Request) -> Settings:
    """Provide runtime settings from app state."""
    return request.app.state.settings  # type: ignore[no-any-return]


def get_db_manager(request: Request) -> DatabaseManager:
    """Provide async database manager."""
    return request.app.state.db  # type: ignore[no-any-return]


def get_user_repository(
    db: Annotated[DatabaseManager, Depends(get_db_manager)],
) -> UserRepository:
    """Provide user repository dependency."""
    return UserRepository(db)


def get_store_repository(
    db: Annotated[DatabaseManager, Depends(get_db_manager)],
) -> StoreRepository:
    """Provide store repository dependency."""
    return StoreRepository(db)


def get_template_repository(
    db: Annotated[DatabaseManager, Depends(get_db_manager)],
) -> TemplateRepository:
    """Provide template repository dependency."""
    return TemplateRepository(db)


def get_demo_manager(request: Request) -> DemoSessionManager:
    """Provide RAM demo session manager."""
    return request.app.state.demo_manager  # type: ignore[no-any-return]


def get_rate_limiter(request: Request) -> InMemoryRateLimiter:
    """Provide IP rate limiter."""
    return request.app.state.rate_limiter  # type: ignore[no-any-return]


def get_store_locks(request: Request) -> StoreLockRegistry:
    """Provide per-owner write lock registry."""
    return request.app.state.store_locks  # type: ignore[no-any-return]


def get_auth_service(
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AuthService:
    """Provide authentication service dependency."""
    return AuthService(user_repo=user_repo, settings=settings)


def get_store_service(
    store_repo: Annotated[StoreRepository, Depends(get_store_repository)],
    demo_manager: Annotated[DemoSessionManager, Depends(get_demo_manager)],
    store_locks: Annotated[StoreLockRegistry, Depends(get_store_locks)],
) -> StoreService:
    """Provide store service dependency."""
    return StoreService(
        store_repo=store_repo,
        demo_manager=demo_manager,
        store_locks=store_locks,
    )


def get_template_service(
    template_repo: Annotated[TemplateRepository, Depends(get_template_repository)],
    demo_manager: Annotated[DemoSessionManager, Depends(get_demo_manager)],
    store_locks: Annotated[StoreLockRegistry, Depends(get_store_locks)],
) -> TemplateService:
    """Provide template service dependency."""
    return TemplateService(
        template_repo=template_repo,
        demo_manager=demo_manager,
        store_locks=store_locks,
    )


def _parse_valid_ip(raw_value: str) -> str | None:
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    try:
        return str(ipaddress.ip_address(cleaned))
    except ValueError:
        return None


def _extract_client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_proxy_headers:
        cf_ip = _parse_valid_ip(request.headers.get(HEADER_CF_CONNECTING_IP, ""))
        if cf_ip is not None:
            return cf_ip
        forwarded = request.headers.get(HEADER_FORWARDED_FOR, "").strip()
        if forwarded:
            first_ip = _parse_valid_ip(forwarded.split(",")[0])
            if first_ip is not None:
                return first_ip
    return UNKNOWN_CLIENT_IP if request.client is None else request.client.host


async def _enforce_rate_limit(
    request: Request,
    limiter: InMemoryRateLimiter,
    settings: Settings,
    rule: RateLimitRule,
) -> None:
    if request.method.upper() == HTTP_METHOD_OPTIONS:
        return
    await limiter.check(_extract_client_ip(request, settings), rule)


async def check_general_rate_limit(
    request: Request,
    limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    """Enforce general per-IP rate limit."""
    await _enforce_rate_limit(request, limiter, settings, _GENERAL_LIMIT_RULE)


async def check_demo_create_rate_limit(
    request: Request,
    limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    """Enforce strict demo creation rate limit."""
    await _enforce_rate_limit(request, limiter, settings, _DEMO_CREATE_LIMIT_RULE)


async def check_login_rate_limit(
    request: Request,
    limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    """Enforce login brute-force rate limit."""
    await _enforce_rate_limit(request, limiter, settings, _AUTH_LOGIN_LIMIT_RULE)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    """Validate Bearer JWT and load user."""
    if credentials is None or not credentials.credentials:
        raise AuthenticationError(ERR_UNAUTHORIZED)

    claims = decode_access_token(credentials.credentials, settings)
    spec = await user_repo.get_spec_by_id(claims.user_id)
    if spec is None:
        raise AuthenticationError(ERR_UNAUTHORIZED)
    if spec.role not in VALID_USER_ROLES:
        raise AuthorizationError(ERR_FORBIDDEN)
    return User(spec)


async def get_current_actor(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    demo_manager: Annotated[DemoSessionManager, Depends(get_demo_manager)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    x_demo_session: Annotated[str | None, Header(alias=HEADER_DEMO_SESSION)] = None,
) -> ActorContext:
    """Resolve authenticated manager or demo session."""
    has_auth_header = request.headers.get(HEADER_AUTHORIZATION) is not None
    if has_auth_header:
        if credentials is None or not credentials.credentials:
            raise AuthenticationError(ERR_INVALID_TOKEN)
        user = await get_current_user(credentials, user_repo, settings)
        return ActorContext(is_demo=False, user=user)

    if x_demo_session is not None and x_demo_session.strip():
        token = x_demo_session.strip()
        await demo_manager.get_session(token)
        return ActorContext(is_demo=True, demo_session_id=token)

    raise AuthenticationError(ERR_UNAUTHORIZED)


def require_demo_session_id(
    x_demo_session: Annotated[str | None, Header(alias=HEADER_DEMO_SESSION)] = None,
) -> str:
    """Validate non-empty demo session header."""
    if x_demo_session is None or not x_demo_session.strip():
        raise AuthenticationError(ERR_UNAUTHORIZED)
    return x_demo_session.strip()
