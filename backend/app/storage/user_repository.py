"""Async SQLite repository for users."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

import aiosqlite

from app.constants import ERR_DUPLICATE_USERNAME
from app.exceptions import DuplicateUsernameError
from app.models.user import User, UserSpec
from app.storage.database import DatabaseManager
from app.storage.sql_loader import get_query


def _row_to_user_spec(row: aiosqlite.Row) -> UserSpec:
    return UserSpec(
        user_id=str(row["user_id"]),
        username=str(row["username"]),
        hashed_password=str(row["hashed_password"]),
        role=str(row["role"]),
    )


def _row_to_user(row: aiosqlite.Row) -> User:
    return User(_row_to_user_spec(row))


class UserRepository:
    """Persist and query User entities."""

    def __init__(self, db: DatabaseManager) -> None:
        """Initialize repository with database manager."""
        self._db = db

    async def get_by_username(self, username: str) -> User | None:
        """Find user by exact username."""
        query = get_query("users/get_by_username.sql")
        async with (
            self._db.connection() as conn,
            conn.execute(query, (username,)) as cursor,
        ):
            row = await cursor.fetchone()
        return None if row is None else _row_to_user(row)

    async def get_spec_by_id(self, user_id: str) -> UserSpec | None:
        """Fetch raw user record by ID."""
        query = get_query("users/get_by_id.sql")
        async with self._db.connection() as conn, conn.execute(query, (user_id,)) as cursor:
            row = await cursor.fetchone()
        return None if row is None else _row_to_user_spec(row)

    async def get_by_id(self, user_id: str) -> User | None:
        """Find user by primary ID."""
        spec = await self.get_spec_by_id(user_id)
        return None if spec is None else User(spec)

    async def create_user(self, user: User) -> User:
        """Insert validated user account."""
        now_iso = datetime.now(UTC).isoformat()
        query = get_query("users/insert.sql")
        try:
            async with self._db.transaction() as conn:
                await conn.execute(
                    query,
                    (user.user_id, user.username, user.hashed_password, user.role, now_iso),
                )
        except sqlite3.IntegrityError as err:
            raise DuplicateUsernameError(
                ERR_DUPLICATE_USERNAME.format(username=user.username)
            ) from err
        return user

    async def upsert_seed_user(self, user: User) -> User:
        """Create or update seeded manager."""
        now_iso = datetime.now(UTC).isoformat()
        existing = await self.get_by_username(user.username)
        async with self._db.transaction() as conn:
            if existing is None:
                await conn.execute(
                    get_query("users/insert.sql"),
                    (user.user_id, user.username, user.hashed_password, user.role, now_iso),
                )
                return user
            await conn.execute(
                get_query("users/update_seed.sql"),
                (user.hashed_password, user.role, existing.user_id),
            )
            return User(
                UserSpec(
                    user_id=existing.user_id,
                    username=existing.username,
                    hashed_password=user.hashed_password,
                    role=user.role,
                )
            )
