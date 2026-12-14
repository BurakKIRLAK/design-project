"""Unit tests for User model."""

from __future__ import annotations

import unittest
from typing import Any

from app.constants import MAX_HASH_LENGTH, MAX_USERNAME_LENGTH, ROLE_ADMIN
from app.exceptions import ValidationError
from app.models import User, UserSpec
from tests.helpers import make_user


class TestUser(unittest.TestCase):
    def test_create_valid_user_and_update_properties(self) -> None:
        user = make_user()
        self.assertEqual(user.user_id, "user-1")

        admin = make_user(user_id="user-2", role=ROLE_ADMIN)
        self.assertEqual(admin.role, ROLE_ADMIN)

        user.username = "admin.burak"
        user.role = ROLE_ADMIN
        user.hashed_password = "$2b$12$updatedhashvalue"
        self.assertEqual(user.username, "admin.burak")
        self.assertEqual(user.role, ROLE_ADMIN)

    def test_invalid_user_fields_raise_validation_error(self) -> None:
        missing: Any = None
        bad_specs: list[Any] = [
            missing,
            UserSpec("", "manager_eray", "$2b$12$hash", "manager"),
            UserSpec(missing, "manager_eray", "$2b$12$hash", "manager"),
            UserSpec("u1", "ab", "$2b$12$hash", "manager"),
            UserSpec("u1", "u" * (MAX_USERNAME_LENGTH + 1), "$2b$12$hash", "manager"),
            UserSpec("u1", "bad user!", "$2b$12$hash", "manager"),
            UserSpec("u1", missing, "$2b$12$hash", "manager"),
            UserSpec("u1", "manager_eray", "   ", "manager"),
            UserSpec("u1", "manager_eray", "h" * (MAX_HASH_LENGTH + 1), "manager"),
            UserSpec("u1", "manager_eray", missing, "manager"),
            UserSpec("u1", "manager_eray", "$2b$12$hash", "guest"),
            UserSpec("u1", "manager_eray", "$2b$12$hash", missing),
        ]
        for spec in bad_specs:
            with self.subTest(spec=spec), self.assertRaises(ValidationError):
                User(spec)

    def test_invalid_user_setters_raise_validation_error(self) -> None:
        user = make_user()
        missing: Any = None
        for field, value in [
            ("username", "ab"),
            ("username", missing),
            ("hashed_password", ""),
            ("role", "owner"),
            ("role", missing),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                setattr(user, field, value)
