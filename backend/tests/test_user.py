"""Unit tests for User model."""

from __future__ import annotations

import unittest

from app.constants import ROLE_ADMIN
from app.exceptions import ValidationError
from app.models import User, UserSpec
from tests.helpers import make_user


class TestUser(unittest.TestCase):
	def test_create_valid_user_and_update_properties(self) -> None:
		user = make_user()
		self.assertEqual(user.user_id, "user-1")

		user.username = "admin.burak"
		user.role = ROLE_ADMIN
		user.hashed_password = "$2b$12$updatedhashvalue"
		self.assertEqual(user.username, "admin.burak")
		self.assertEqual(user.role, ROLE_ADMIN)

	def test_invalid_user_fields_raise_validation_error(self) -> None:
		bad_specs = [
			UserSpec("", "manager_eray", "$2b$12$hash", "manager"),
			UserSpec("u1", "ab", "$2b$12$hash", "manager"),
			UserSpec("u1", "bad user!", "$2b$12$hash", "manager"),
			UserSpec("u1", "manager_eray", "   ", "manager"),
			UserSpec("u1", "manager_eray", "$2b$12$hash", "guest"),
		]
		for spec in bad_specs:
			with self.subTest(spec=spec):
				with self.assertRaises(ValidationError):
					User(spec)