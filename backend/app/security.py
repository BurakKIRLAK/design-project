"""Password hashing and JWT helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.constants import (
    BCRYPT_ROUNDS,
    ERR_INVALID_PASSWORD,
    ERR_INVALID_TOKEN,
    ERR_TOKEN_EXPIRED,
    JWT_ALGORITHM,
    MAX_PASSWORD_BYTES,
    MIN_PASSWORD_LENGTH,
)
from app.exceptions import AuthenticationError, ValidationError
from app.settings import Settings


@dataclass(frozen=True)
class TokenClaims:
    """Decoded JWT identity claims."""

    user_id: str
    username: str
    role: str


def validate_raw_password(password: object) -> str:
    """Validate password length and encoding."""
    if not isinstance(password, str):
        raise ValidationError(ERR_INVALID_PASSWORD)
    encoded_len = len(password.encode("utf-8"))
    if not (MIN_PASSWORD_LENGTH <= len(password) and encoded_len <= MAX_PASSWORD_BYTES):
        raise ValidationError(ERR_INVALID_PASSWORD)
    return password


def hash_password(password: str) -> str:
    """Hash password with bcrypt salt."""
    validated = validate_raw_password(password)
    salt = bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    return bcrypt.hashpw(validated.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify plaintext password against hash."""
    if not plain_password or not hashed_password:
        return False
    if len(plain_password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(claims: TokenClaims, settings: Settings) -> str:
    """Sign JWT access token."""
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {
        "sub": claims.user_id,
        "username": claims.username,
        "role": claims.role,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> TokenClaims:
    """Verify and decode JWT token."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as err:
        raise AuthenticationError(ERR_TOKEN_EXPIRED) from err
    except jwt.InvalidTokenError as err:
        raise AuthenticationError(ERR_INVALID_TOKEN) from err

    user_id = payload.get("sub")
    username = payload.get("username")
    role = payload.get("role")
    if not all(isinstance(val, str) and val for val in (user_id, username, role)):
        raise AuthenticationError(ERR_INVALID_TOKEN)

    return TokenClaims(user_id=str(user_id), username=str(username), role=str(role))
