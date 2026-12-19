"""Unit tests for security, settings, and logging."""

from __future__ import annotations

import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from app.constants import ROLE_MANAGER
from app.exceptions import AuthenticationError, ValidationError
from app.logger import configure_logging, get_logger
from app.security import (
    TokenClaims,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.settings import Settings, load_settings


def make_test_settings(
    db_path: str = ":memory:",
    log_file_path: str | None = None,
    jwt_expire_minutes: int = 60,
) -> Settings:
    """Build isolated Settings for tests."""
    return Settings(
        app_name="test-api",
        app_env="test",
        app_debug=True,
        sqlite_db_path=db_path,
        jwt_secret="test-jwt-secret-key-minimum-32-chars",
        jwt_expire_minutes=jwt_expire_minutes,
        cors_allowed_origins=("http://localhost:3000",),
        log_level="INFO",
        log_file_path=log_file_path,
        seed_manager_username="manager_test",
        seed_manager_password="StrongPassword123!",
        seed_manager_role=ROLE_MANAGER,
    )


class TestSecurityAndSettings(unittest.TestCase):
    def test_password_hashing_and_length_bounds(self) -> None:
        hashed = hash_password("StrongPass123!")
        self.assertTrue(verify_password("StrongPass123!", hashed))
        self.assertFalse(verify_password("WrongPass123!", hashed))
        self.assertFalse(verify_password("", hashed))
        self.assertFalse(verify_password("StrongPass123!", "malformed-hash"))

        for bad_password in ("short", "a" * 73):
            with self.subTest(bad_password=bad_password), self.assertRaises(ValidationError):
                hash_password(bad_password)

    def test_jwt_create_decode_and_expiry(self) -> None:
        settings = make_test_settings()
        claims = TokenClaims(user_id="u-1", username="manager_eray", role=ROLE_MANAGER)
        token = create_access_token(claims, settings)
        decoded = decode_access_token(token, settings)
        self.assertEqual(decoded, claims)

        with self.assertRaises(AuthenticationError):
            decode_access_token("invalid.token.value", settings)

        expired_settings = replace(settings, jwt_expire_minutes=-1)
        expired_token = create_access_token(claims, expired_settings)
        with self.assertRaises(AuthenticationError):
            decode_access_token(expired_token, settings)

    def test_settings_production_secret_and_cors_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            missing_env = Path(tmp_dir) / ".env"
            with patch("app.settings._DEFAULT_ENV_FILE", missing_env):
                for bad_env in (
                    {
                        "APP_ENV": "production",
                        "JWT_SECRET": "GENERATE_SECRET",
                        "CORS_ALLOWED_ORIGINS": "https://app.example.com",
                    },
                    {
                        "APP_ENV": "production",
                        "JWT_SECRET": "dev-only-insecure-secret-change-in-production-32bytes",
                        "CORS_ALLOWED_ORIGINS": "https://app.example.com",
                    },
                    {
                        "APP_ENV": "production",
                        "JWT_SECRET": "x" * 32,
                        "CORS_ALLOWED_ORIGINS": "*",
                    },
                ):
                    with (
                        self.subTest(bad_env=bad_env),
                        patch.dict(os.environ, bad_env, clear=True),
                    ):
                        with self.assertRaises(ValidationError):
                            load_settings()

                with patch.dict(
                    os.environ,
                    {
                        "APP_ENV": "production",
                        "JWT_SECRET": "x" * 32,
                        "ALLOWED_ORIGINS": (
                            "https://app.example.com/, https://admin.example.com/"
                        ),
                        "DEMO_MAX_EDITS": "15",
                        "DEMO_TTL_SECONDS": "3600",
                        "DEMO_MAX_ACTIVE_SESSIONS": "100",
                        "TRUST_PROXY_HEADERS": "true",
                    },
                    clear=True,
                ):
                    loaded = load_settings()
                    self.assertEqual(
                        loaded.cors_allowed_origins,
                        ("https://app.example.com", "https://admin.example.com"),
                    )
                    self.assertEqual(loaded.demo_max_edits, 15)
                    self.assertEqual(loaded.demo_ttl_seconds, 3600)
                    self.assertEqual(loaded.demo_max_active_sessions, 100)
                    self.assertTrue(loaded.trust_proxy_headers)

    def test_settings_env_origins_override_dotenv_alias(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            env_path = Path(tmp_dir) / ".env"
            env_path.write_text(
                "CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000\n",
                encoding="utf-8",
            )
            with patch.dict(
                os.environ,
                {
                    "APP_ENV": "production",
                    "JWT_SECRET": "x" * 32,
                    "ALLOWED_ORIGINS": "https://app.example.com/",
                },
                clear=True,
            ):
                loaded = load_settings(env_file=env_path)
                self.assertEqual(loaded.cors_allowed_origins, ("https://app.example.com",))
                self.assertNotIn("CORS_ALLOWED_ORIGINS", os.environ)

    def test_logger_writes_rotating_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            log_path = Path(tmp_dir) / "logs" / "app.log"
            settings = make_test_settings(log_file_path=str(log_path))
            configure_logging(settings)
            get_logger("test.logger").info("Test log line")
            configure_logging(make_test_settings(log_file_path=None))
            self.assertTrue(log_path.exists())
            self.assertIn("Test log line", log_path.read_text(encoding="utf-8"))
