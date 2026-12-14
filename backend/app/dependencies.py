"""FastAPI dependency injection providers."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.constants import ERR_UNAUTHORIZED
from app.exceptions import AuthenticationError
from app.models.user import User
from app.security import decode_access_token
from app.services.auth_service import AuthService
from app.settings import Settings
from app.storage.database import DatabaseManager
from app.storage.store_repository import StoreRepository
from app.storage.user_repository import UserRepository

_bearer_scheme = HTTPBearer(auto_error=False)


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


def get_auth_service(
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AuthService:
    """Provide authentication service dependency."""
    return AuthService(user_repo=user_repo, settings=settings)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    """Validate Bearer JWT and load user."""
    if credentials is None or not credentials.credentials:
        raise AuthenticationError(ERR_UNAUTHORIZED)

    claims = decode_access_token(credentials.credentials, settings)
    user = await user_repo.get_by_id(claims.user_id)
    if user is None:
        raise AuthenticationError(ERR_UNAUTHORIZED)
    return user
