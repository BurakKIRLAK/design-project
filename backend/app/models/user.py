"""User domain model."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.constants import (
    ERR_INVALID_ROLE,
    ERR_INVALID_TYPE,
    ERR_INVALID_USERNAME,
    MAX_HASH_LENGTH,
    MAX_ID_LENGTH,
    MAX_USERNAME_LENGTH,
    MIN_TEXT_LENGTH,
    MIN_USERNAME_LENGTH,
    USERNAME_PATTERN,
    VALID_USER_ROLES,
)
from app.exceptions import ValidationError
from app.utils import TextLimits, validate_text

_USERNAME_REGEX = re.compile(USERNAME_PATTERN)


@dataclass(frozen=True)
class UserSpec:
    """Parameter object for User creation."""

    user_id: str
    username: str
    hashed_password: str
    role: str


class User:
    """Represent a manager account."""

    def __init__(self, spec: UserSpec) -> None:
        """Initialize validated user instance."""
        if not isinstance(spec, UserSpec):
            raise ValidationError(ERR_INVALID_TYPE.format(field="spec", expected="UserSpec"))

        self._user_id = validate_text(
            spec.user_id,
            "user_id",
            TextLimits(MIN_TEXT_LENGTH, MAX_ID_LENGTH),
        )
        self._username = self._validate_username(spec.username)
        self._hashed_password = self._validate_hashed_password(spec.hashed_password)
        self._role = self._validate_role(spec.role)

    @property
    def user_id(self) -> str:
        """Return immutable user ID."""
        return self._user_id

    @property
    def username(self) -> str:
        """Return account username."""
        return self._username

    @username.setter
    def username(self, value: str) -> None:
        """Update validated username."""
        self._username = self._validate_username(value)

    @property
    def hashed_password(self) -> str:
        """Return password hash."""
        return self._hashed_password

    @hashed_password.setter
    def hashed_password(self, value: str) -> None:
        """Update validated password hash."""
        self._hashed_password = self._validate_hashed_password(value)

    @property
    def role(self) -> str:
        """Return account role."""
        return self._role

    @role.setter
    def role(self, value: str) -> None:
        """Update validated account role."""
        self._role = self._validate_role(value)

    def _validate_username(self, value: str) -> str:
        cleaned = validate_text(
            value,
            "username",
            TextLimits(MIN_USERNAME_LENGTH, MAX_USERNAME_LENGTH),
        )
        if not _USERNAME_REGEX.match(cleaned):
            raise ValidationError(ERR_INVALID_USERNAME.format(value=cleaned))
        return cleaned

    def _validate_hashed_password(self, value: str) -> str:
        return validate_text(
            value,
            "hashed_password",
            TextLimits(MIN_TEXT_LENGTH, MAX_HASH_LENGTH),
        )

    def _validate_role(self, value: str) -> str:
        cleaned = validate_text(value, "role", TextLimits(MIN_TEXT_LENGTH, MAX_ID_LENGTH))
        if cleaned not in VALID_USER_ROLES:
            raise ValidationError(ERR_INVALID_ROLE.format(value=cleaned))
        return cleaned
