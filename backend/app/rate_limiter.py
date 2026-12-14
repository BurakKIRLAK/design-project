"""Bounded in-memory sliding-window IP rate limiter."""

from __future__ import annotations

import asyncio
import math
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from app.constants import (
    ERR_RATE_LIMIT_EXCEEDED,
    RATE_LIMIT_MAX_TRACKED_KEYS,
    RATE_LIMIT_STALE_SECONDS,
)
from app.exceptions import RateLimitError


@dataclass(frozen=True)
class RateLimitRule:
    """Window and quota for rate limiting."""

    bucket: str
    max_requests: int
    window_seconds: int


class InMemoryRateLimiter:
    """Thread-safe async IP rate limiter."""

    def __init__(
        self,
        max_tracked_keys: int = RATE_LIMIT_MAX_TRACKED_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Initialize bounded sliding-window rate limiter."""
        self._max_tracked_keys = max_tracked_keys
        self._clock = clock
        self._buckets: dict[tuple[str, str], deque[float]] = {}
        self._lock = asyncio.Lock()

    async def check(self, client_ip: str, rule: RateLimitRule) -> None:
        """Enforce rate limit for IP and rule."""
        key = (rule.bucket, client_ip)
        async with self._lock:
            now = self._clock()
            cutoff = now - rule.window_seconds

            if key not in self._buckets and len(self._buckets) >= self._max_tracked_keys:
                self._evict_stale_locked(now)

            timestamps = self._buckets.get(key)
            if timestamps is None:
                timestamps = deque()
                self._buckets[key] = timestamps

            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= rule.max_requests:
                retry_after = math.ceil((timestamps[0] + rule.window_seconds) - now)
                raise RateLimitError(ERR_RATE_LIMIT_EXCEEDED, retry_after_seconds=retry_after)

            timestamps.append(now)

    def _evict_stale_locked(self, now: float) -> None:
        # Remove empty buckets first, then oldest entry if still full.
        stale_keys = [
            bucket_key
            for bucket_key, entries in self._buckets.items()
            if not entries or (now - entries[-1]) > RATE_LIMIT_STALE_SECONDS
        ]
        for bucket_key in stale_keys:
            del self._buckets[bucket_key]

        if len(self._buckets) >= self._max_tracked_keys:
            oldest_key = next(iter(self._buckets))
            del self._buckets[oldest_key]
