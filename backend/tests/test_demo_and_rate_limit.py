"""Unit and concurrency tests for demo RAM store and rate limiter."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.constants import API_V1_PREFIX, DEMO_MAX_EDITS, RATE_LIMIT_DEMO_CREATE_MAX
from app.main import create_app
from tests.test_security_and_settings import make_test_settings
from app.exceptions import (
    DemoCapacityError,
    DemoLimitReachedError,
    DemoSessionGoneError,
    RateLimitError,
)
from app.rate_limiter import InMemoryRateLimiter, RateLimitRule
from app.schemas import ProductCreate
from app.services.store_service import ActorContext, StoreLockRegistry, StoreService, StoreTarget
from app.storage.database import DatabaseManager
from app.storage.demo_store import DemoSessionManager
from app.storage.store_repository import StoreRepository


class _FakeClock:
    def __init__(self, initial: float = 100.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class TestDemoAndRateLimit(unittest.IsolatedAsyncioTestCase):
    async def test_demo_ttl_cleanup_and_capacity_limit(self) -> None:
        clock = _FakeClock()
        manager = DemoSessionManager(max_sessions=2, max_edits=5, ttl_seconds=120, clock=clock)

        first = await manager.create_session()
        second = await manager.create_session()
        self.assertEqual(await manager.active_count(), 2)

        with self.assertRaises(DemoCapacityError):
            await manager.create_session()

        clock.advance(121.0)
        removed = await manager.cleanup_expired()
        self.assertEqual(removed, 2)
        self.assertEqual(await manager.active_count(), 0)

        with self.assertRaises(DemoSessionGoneError):
            await manager.get_session(first.session_id)
        with self.assertRaises(DemoSessionGoneError):
            await manager.delete_session(second.session_id)

        third = await manager.create_session()
        self.assertEqual(len(third.stores), 2)

    async def test_concurrent_demo_edits_enforce_exact_25_limit(self) -> None:
        manager = DemoSessionManager(max_edits=DEMO_MAX_EDITS)
        session = await manager.create_session()

        db = DatabaseManager(":memory:")
        await db.initialize()
        try:
            service = StoreService(
                store_repo=StoreRepository(db),
                demo_manager=manager,
                store_locks=StoreLockRegistry(),
            )
            actor = ActorContext(is_demo=True, demo_session_id=session.session_id)
            target = StoreTarget(actor=actor, supermarket_id="demo-central")

            async def _add_unique_product(index: int) -> bool:
                payload = ProductCreate(
                    name=f"Concurrent Item {index}",
                    barcode=f"86909990{index:04d}",
                    expiration_date=date(2027, 6, 1),
                    shelf_number=1,
                )
                try:
                    await service.add_product(target, payload)
                except DemoLimitReachedError:
                    return False
                return True

            results = await asyncio.gather(*(_add_unique_product(i) for i in range(30)))
            self.assertEqual(sum(1 for ok in results if ok), DEMO_MAX_EDITS)
            self.assertEqual(sum(1 for ok in results if not ok), 5)

            final_status = manager.build_status(session)
            self.assertEqual(final_status.remaining_edits, 0)
        finally:
            await db.close()

    async def test_rate_limiter_sliding_window_and_bounded_keys(self) -> None:
        clock = _FakeClock()
        limiter = InMemoryRateLimiter(max_tracked_keys=2, clock=clock)
        rule = RateLimitRule(bucket="demo_create", max_requests=2, window_seconds=60)

        await limiter.check("10.0.0.1", rule)
        await limiter.check("10.0.0.1", rule)
        with self.assertRaises(RateLimitError) as ctx:
            await limiter.check("10.0.0.1", rule)
        self.assertGreaterEqual(ctx.exception.retry_after_seconds, 1)

        # Verify window expiry before eviction happens.
        clock.advance(61.0)
        await limiter.check("10.0.0.1", rule)
        await limiter.check("10.0.0.1", rule)

        # Verify bounded key eviction preserves capacity.
        await limiter.check("10.0.0.2", rule)
        await limiter.check("10.0.0.3", rule)
        self.assertLessEqual(len(limiter._buckets), 2)

    def test_proxy_client_ip_resolution_and_options_bypass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_settings = make_test_settings(db_path=str(Path(tmp_dir) / "proxy.db"))
            trusted_settings = replace(base_settings, trust_proxy_headers=True)
            app = create_app(trusted_settings)
            with TestClient(app) as client:
                for _ in range(RATE_LIMIT_DEMO_CREATE_MAX):
                    resp = client.post(
                        f"{API_V1_PREFIX}/demo/session",
                        headers={
                            "CF-Connecting-IP": "198.51.100.10",
                            "X-Forwarded-For": "203.0.113.99, 10.0.0.1",
                        },
                    )
                    self.assertEqual(resp.status_code, 201)

                blocked_a = client.post(
                    f"{API_V1_PREFIX}/demo/session",
                    headers={"CF-Connecting-IP": "198.51.100.10"},
                )
                self.assertEqual(blocked_a.status_code, 429)

                # Different CF-Connecting-IP gets its own independent bucket.
                allowed_b = client.post(
                    f"{API_V1_PREFIX}/demo/session",
                    headers={"CF-Connecting-IP": "198.51.100.20"},
                )
                self.assertEqual(allowed_b.status_code, 201)

                # Malformed header falls back safely and X-Forwarded-For uses leftmost IP.
                allowed_xff = client.post(
                    f"{API_V1_PREFIX}/demo/session",
                    headers={
                        "CF-Connecting-IP": "not-an-ip",
                        "X-Forwarded-For": "203.0.113.55, 10.0.0.2",
                    },
                )
                self.assertEqual(allowed_xff.status_code, 201)

                # OPTIONS preflight is never throttled even when IP quota is exhausted.
                preflight = client.options(
                    f"{API_V1_PREFIX}/stores",
                    headers={
                        "Origin": "http://localhost:3000",
                        "Access-Control-Request-Method": "GET",
                        "CF-Connecting-IP": "198.51.100.10",
                    },
                )
                self.assertEqual(preflight.status_code, 200)
