"""Async SQLite connection and schema manager."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

from app.constants import SQLITE_BUSY_TIMEOUT_MS, SQLITE_MEMORY_PATH
from app.migrate import apply_migrations
from app.storage.sql_loader import preload_queries


class DatabaseManager:
    """Manage async SQLite connections and schema."""

    def __init__(self, db_path: str) -> None:
        """Initialize SQLite database manager."""
        self._db_path = db_path
        self._is_memory = db_path == SQLITE_MEMORY_PATH
        self._memory_conn: aiosqlite.Connection | None = None
        self._memory_lock = asyncio.Lock()

    @property
    def db_path(self) -> str:
        """Return configured SQLite database path."""
        return self._db_path

    async def initialize(self) -> None:
        """Enable WAL mode and run migrations."""
        if not self._is_memory:
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        async with self.connection() as conn:
            if not self._is_memory:
                await conn.execute("PRAGMA journal_mode=WAL;")
                await conn.commit()
        preload_queries()
        await apply_migrations(self)

    async def close(self) -> None:
        """Close persistent memory connection."""
        if self._memory_conn is not None:
            await self._memory_conn.close()
            self._memory_conn = None

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[aiosqlite.Connection]:
        """Yield configured async SQLite connection."""
        if self._is_memory:
            async with self._memory_lock:
                if self._memory_conn is None:
                    self._memory_conn = await self._open_connection()
                yield self._memory_conn
            return

        conn = await self._open_connection()
        try:
            yield conn
        finally:
            await conn.close()

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """Yield connection wrapped in transaction."""
        async with self.connection() as conn:
            await conn.execute("BEGIN")
            try:
                yield conn
            except Exception:
                await conn.rollback()
                raise
            else:
                await conn.commit()

    async def _open_connection(self) -> aiosqlite.Connection:
        conn = await aiosqlite.connect(self._db_path)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys=ON;")
        await conn.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS};")
        return conn
