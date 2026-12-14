"""Unit and concurrency tests for demo RAM store and rate limiter."""

from __future__ import annotations

import asyncio
import unittest
from datetime import date

from app.constants import DEMO_MAX_EDITS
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
