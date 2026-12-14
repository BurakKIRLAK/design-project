"""Async SQLite connection and schema manager."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

from app.constants import SQLITE_BUSY_TIMEOUT_MS, SQLITE_MEMORY_PATH

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    hashed_password TEXT NOT NULL,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS supermarkets (
    supermarket_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    width REAL NOT NULL,
    height REAL NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (owner_user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_supermarkets_owner
    ON supermarkets (owner_user_id);

CREATE TABLE IF NOT EXISTS shelves (
    supermarket_id TEXT NOT NULL,
    shelf_number INTEGER NOT NULL,
    label TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    width REAL NOT NULL,
    height REAL NOT NULL,
    PRIMARY KEY (supermarket_id, shelf_number),
    FOREIGN KEY (supermarket_id) REFERENCES supermarkets (supermarket_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY,
    supermarket_id TEXT NOT NULL,
    shelf_number INTEGER NOT NULL,
    name TEXT NOT NULL,
    barcode TEXT NOT NULL,
    expiration_date TEXT NOT NULL,
    FOREIGN KEY (supermarket_id, shelf_number)
        REFERENCES shelves (supermarket_id, shelf_number)
        ON DELETE RESTRICT,
    UNIQUE (supermarket_id, barcode)
);

CREATE INDEX IF NOT EXISTS idx_products_store_shelf
    ON products (supermarket_id, shelf_number);

CREATE INDEX IF NOT EXISTS idx_products_store_name
    ON products (supermarket_id, name);
"""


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
        """Enable WAL mode and create schema."""
        if not self._is_memory:
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        async with self.connection() as conn:
            if not self._is_memory:
                await conn.execute("PRAGMA journal_mode=WAL;")
            await conn.executescript(_SCHEMA_SQL)
            await conn.commit()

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
