"""Async SQLite repository for shelf templates."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

import aiosqlite

from app.constants import (
    ERR_DUPLICATE_TEMPLATE,
    ERR_ITEM_NOT_FOUND,
    ERR_TEMPLATE_LIMIT_REACHED,
    MAX_TEMPLATES_PER_USER,
)
from app.exceptions import BoundaryError, DuplicateTemplateError, ItemNotFoundError
from app.models import ShelfTemplate, ShelfTemplateSpec
from app.storage.database import DatabaseManager
from app.storage.sql_loader import get_query


class TemplateRepository:
    """Persist and query account-level shelf templates."""

    def __init__(self, db: DatabaseManager) -> None:
        """Initialize template repository."""
        self._db = db

    async def list_by_owner(self, owner_user_id: str) -> list[ShelfTemplate]:
        """List templates owned by user."""
        query = get_query("templates/list_by_owner.sql")
        async with self._db.connection() as conn, conn.execute(query, (owner_user_id,)) as cursor:
            rows = list(await cursor.fetchall())
        return [self._row_to_template(row) for row in rows]

    async def create_template(
        self,
        template: ShelfTemplate,
        owner_user_id: str,
    ) -> ShelfTemplate:
        """Insert shelf template for owner."""
        existing = await self.list_by_owner(owner_user_id)
        if len(existing) >= MAX_TEMPLATES_PER_USER:
            raise BoundaryError(ERR_TEMPLATE_LIMIT_REACHED.format(limit=MAX_TEMPLATES_PER_USER))

        now_iso = datetime.now(UTC).isoformat()
        query = get_query("templates/insert.sql")
        try:
            async with self._db.transaction() as conn:
                await conn.execute(
                    query,
                    (
                        template.template_id,
                        owner_user_id,
                        template.name,
                        template.width,
                        template.height,
                        template.shape,
                        template.shelf_type,
                        template.color,
                        template.icon,
                        now_iso,
                    ),
                )
        except sqlite3.IntegrityError as err:
            raise DuplicateTemplateError(ERR_DUPLICATE_TEMPLATE.format(name=template.name)) from err
        return template

    async def delete_template(self, template_id: str, owner_user_id: str) -> None:
        """Delete template owned by user."""
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                get_query("templates/delete.sql"),
                (template_id, owner_user_id),
            )
        if cursor.rowcount == 0:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Template", identifier=template_id)
            )

    def _row_to_template(self, row: aiosqlite.Row) -> ShelfTemplate:
        return ShelfTemplate(
            ShelfTemplateSpec(
                template_id=str(row["template_id"]),
                name=str(row["name"]),
                width=float(row["width"]),
                height=float(row["height"]),
                shape=str(row["shape"]),
                shelf_type=str(row["shelf_type"]),
                color=str(row["color"]),
                icon=str(row["icon"]),
            )
        )
