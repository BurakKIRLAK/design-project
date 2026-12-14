"""Manager authentication API routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.constants import API_V1_PREFIX
from app.dependencies import (
    check_general_rate_limit,
    check_login_rate_limit,
    get_auth_service,
    get_current_user,
)
from app.models.user import User
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix=f"{API_V1_PREFIX}/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(check_login_rate_limit)],
)
async def login_manager(
    payload: LoginRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse:
    """Authenticate manager and return JWT."""
    return await auth_service.login(payload.username, payload.password)


@router.get(
    "/me",
    response_model=UserResponse,
    dependencies=[Depends(check_general_rate_limit)],
)
async def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    """Return authenticated manager profile."""
    return UserResponse(
        user_id=current_user.user_id,
        username=current_user.username,
        role=current_user.role,
    )
