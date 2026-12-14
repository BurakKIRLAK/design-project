"""API tests for Phase 2 endpoints and handlers."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.constants import (
    API_V1_PREFIX,
    DEMO_MAX_EDITS,
    ERR_CODE_INTERNAL,
    ERR_CODE_UNAUTHORIZED,
    ERR_CODE_VALIDATION,
    EXPIRY_WARNING_DAYS,
    GRID_SNAP_STEP_M,
    VALID_SHELF_ROTATIONS,
    VALID_SHELF_SHAPES,
)
from app.main import create_app
from app.seed import run_seed
from tests.test_security_and_settings import make_test_settings


class TestApiPhase2(unittest.TestCase):
    def test_health_config_and_cors_headers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            settings = make_test_settings(db_path=str(Path(tmp_dir) / "api.db"))
            app = create_app(settings)
            with TestClient(app) as client:
                health = client.get("/health")
                self.assertEqual(health.status_code, 200)
                self.assertEqual(health.json()["status"], "ok")

                config_resp = client.get(
                    f"{API_V1_PREFIX}/config",
                    headers={"Origin": "http://localhost:3000"},
                )
                self.assertEqual(config_resp.status_code, 200)
                self.assertEqual(
                    config_resp.headers.get("access-control-allow-origin"),
                    "http://localhost:3000",
                )
                body = config_resp.json()
                self.assertEqual(body["grid_snap_step_m"], GRID_SNAP_STEP_M)
                self.assertEqual(body["expiry_warning_days"], EXPIRY_WARNING_DAYS)
                self.assertEqual(body["demo_limits"]["max_edits"], DEMO_MAX_EDITS)
                self.assertEqual(body["shelf_limits"]["shapes"], list(VALID_SHELF_SHAPES))
                self.assertEqual(body["shelf_limits"]["rotations"], list(VALID_SHELF_ROTATIONS))

                disallowed = client.options(
                    f"{API_V1_PREFIX}/config",
                    headers={
                        "Origin": "https://evil.example.com",
                        "Access-Control-Request-Method": "GET",
                        "Access-Control-Request-Headers": "Authorization, X-Demo-Session",
                    },
                )
                self.assertNotIn("access-control-allow-origin", disallowed.headers)

    def test_seed_login_me_and_auth_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = str(Path(tmp_dir) / "auth.db")
            settings = make_test_settings(db_path=db_path)
            asyncio.run(run_seed(settings))

            app = create_app(settings)
            with TestClient(app) as client:
                unauth = client.get(f"{API_V1_PREFIX}/auth/me")
                self.assertEqual(unauth.status_code, 401)
                self.assertEqual(unauth.json()["code"], ERR_CODE_UNAUTHORIZED)

                bad_payload = client.post(
                    f"{API_V1_PREFIX}/auth/login",
                    json={"username": "a", "password": "123"},
                )
                self.assertEqual(bad_payload.status_code, 422)
                self.assertEqual(bad_payload.json()["code"], ERR_CODE_VALIDATION)
                self.assertTrue(bad_payload.json()["details"])

                wrong_login = client.post(
                    f"{API_V1_PREFIX}/auth/login",
                    json={
                        "username": settings.seed_manager_username,
                        "password": "WrongPassword123!",
                    },
                )
                self.assertEqual(wrong_login.status_code, 401)
                self.assertEqual(wrong_login.json()["code"], ERR_CODE_UNAUTHORIZED)

                ok_login = client.post(
                    f"{API_V1_PREFIX}/auth/login",
                    json={
                        "username": settings.seed_manager_username,
                        "password": settings.seed_manager_password,
                    },
                )
                self.assertEqual(ok_login.status_code, 200)
                token = ok_login.json()["access_token"]

                me_resp = client.get(
                    f"{API_V1_PREFIX}/auth/me",
                    headers={"Authorization": f"Bearer {token}"},
                )
                self.assertEqual(me_resp.status_code, 200)
                self.assertEqual(me_resp.json()["username"], settings.seed_manager_username)
                self.assertNotIn("hashed_password", me_resp.json())

                bad_token = client.get(
                    f"{API_V1_PREFIX}/auth/me",
                    headers={"Authorization": "Bearer tampered.jwt.token"},
                )
                self.assertEqual(bad_token.status_code, 401)
                self.assertEqual(bad_token.json()["code"], ERR_CODE_UNAUTHORIZED)

    def test_global_handler_masks_internal_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            app = create_app(make_test_settings(db_path=str(Path(tmp_dir) / "err.db")))

            @app.get("/boom")
            async def trigger_boom() -> None:
                raise RuntimeError("sensitive internal detail")

            with TestClient(app, raise_server_exceptions=False) as client:
                resp = client.get("/boom")
                self.assertEqual(resp.status_code, 500)
                payload = resp.json()
                self.assertEqual(payload["code"], ERR_CODE_INTERNAL)
                self.assertNotIn("sensitive internal detail", payload["message"])
