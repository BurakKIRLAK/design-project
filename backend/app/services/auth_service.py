"""Authentication and manager seeding service."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.constants import ERR_INVALID_CREDENTIALS
from app.exceptions import AuthenticationError
from app.models.user import User, UserSpec
from app.schemas import TokenResponse, UserResponse
from app.security import TokenClaims, create_access_token, hash_password, verify_password
from app.settings import Settings
from app.storage.user_repository import UserRepository


@dataclass(frozen=True)
class SeedAccountSpec:
    """Parameters for manager account seeding."""

    username: str
    raw_password: str
    role: str


class AuthService:
    """Handle login and account seeding."""

    def __init__(self, user_repo: UserRepository, settings: Settings) -> None:
        """Initialize authentication service."""
        self._user_repo = user_repo
        self._settings = settings

    async def login(self, username: str, password: str) -> TokenResponse:
        """Authenticate manager and issue JWT."""
        user = await self._user_repo.get_by_username(username.strip())
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthenticationError(ERR_INVALID_CREDENTIALS)

        claims = TokenClaims(user_id=user.user_id, username=user.username, role=user.role)
        token = create_access_token(claims, self._settings)
        return TokenResponse(
            access_token=token,
            expires_in_seconds=self._settings.jwt_expire_minutes * 60,
            user=UserResponse(user_id=user.user_id, username=user.username, role=user.role),
        )

    async def seed_manager(self, spec: SeedAccountSpec) -> User:
        """Create or update seeded manager."""
        password_hash = hash_password(spec.raw_password)
        candidate = User(
            UserSpec(
                user_id=str(uuid.uuid4()),
                username=spec.username,
                hashed_password=password_hash,
                role=spec.role,
            )
        )
        return await self._user_repo.upsert_seed_user(candidate)
