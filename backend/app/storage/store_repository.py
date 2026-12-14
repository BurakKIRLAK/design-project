"""Async SQLite repository for store hierarchy."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

import aiosqlite

from app.constants import (
    ERR_DUPLICATE_BARCODE,
    ERR_DUPLICATE_SHELF,
    ERR_ITEM_NOT_FOUND,
    ERR_SHELF_NOT_EMPTY,
)
from app.exceptions import (
    DuplicateBarcodeError,
    DuplicateShelfError,
    ItemNotFoundError,
    ShelfNotEmptyError,
)
from app.models import (
    Dimensions,
    FloorRect,
    Product,
    ProductSpec,
    Shelf,
    ShelfSpec,
    Supermarket,
    SupermarketSpec,
)
from app.storage.database import DatabaseManager
from app.utils import format_iso_date


@dataclass(frozen=True)
class StoreProductRef:
    """Composite reference to store product."""

    supermarket_id: str
    product: Product


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class StoreRepository:
    """Persist and batch-load supermarkets."""

    def __init__(self, db: DatabaseManager) -> None:
        """Initialize repository with database manager."""
        self._db = db

    async def create_supermarket(self, store: Supermarket, owner_user_id: str) -> Supermarket:
        """Insert supermarket for owner."""
        now_iso = datetime.now(UTC).isoformat()
        query = (
            "INSERT INTO supermarkets "
            "(supermarket_id, owner_user_id, name, location, width, height, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)"
        )
        async with self._db.transaction() as conn:
            await conn.execute(
                query,
                (
                    store.supermarket_id,
                    owner_user_id,
                    store.name,
                    store.location,
                    store.width,
                    store.height,
                    now_iso,
                ),
            )
        return store

    async def list_by_owner(self, owner_user_id: str) -> list[Supermarket]:
        """Batch-load owner supermarkets without N+1."""
        async with self._db.connection() as conn:
            store_rows = await self._fetch_all(
                conn,
                "SELECT supermarket_id, name, location, width, height "
                "FROM supermarkets WHERE owner_user_id = ? ORDER BY created_at ASC",
                (owner_user_id,),
            )
            if not store_rows:
                return []

            store_ids = [str(row["supermarket_id"]) for row in store_rows]
            placeholders = ",".join("?" for _ in store_ids)
            shelf_rows = await self._fetch_all(
                conn,
                "SELECT supermarket_id, shelf_number, label, x, y, width, height "
                f"FROM shelves WHERE supermarket_id IN ({placeholders}) "
                "ORDER BY shelf_number ASC",
                tuple(store_ids),
            )
            product_rows = await self._fetch_all(
                conn,
                "SELECT product_id, supermarket_id, shelf_number, name, barcode, expiration_date "
                f"FROM products WHERE supermarket_id IN ({placeholders}) "
                "ORDER BY name ASC",
                tuple(store_ids),
            )

        return self._assemble_stores(store_rows, shelf_rows, product_rows)

    async def get_by_id(self, supermarket_id: str, owner_user_id: str) -> Supermarket | None:
        """Batch-load single supermarket with children."""
        async with self._db.connection() as conn:
            store_rows = await self._fetch_all(
                conn,
                "SELECT supermarket_id, name, location, width, height "
                "FROM supermarkets WHERE supermarket_id = ? AND owner_user_id = ?",
                (supermarket_id, owner_user_id),
            )
            if not store_rows:
                return None

            shelf_rows = await self._fetch_all(
                conn,
                "SELECT supermarket_id, shelf_number, label, x, y, width, height "
                "FROM shelves WHERE supermarket_id = ? ORDER BY shelf_number ASC",
                (supermarket_id,),
            )
            product_rows = await self._fetch_all(
                conn,
                "SELECT product_id, supermarket_id, shelf_number, name, barcode, expiration_date "
                "FROM products WHERE supermarket_id = ? ORDER BY name ASC",
                (supermarket_id,),
            )

        return self._assemble_stores(store_rows, shelf_rows, product_rows)[0]

    async def update_supermarket(self, store: Supermarket, owner_user_id: str) -> Supermarket:
        """Update owned supermarket metadata and size."""
        query = (
            "UPDATE supermarkets SET name = ?, location = ?, width = ?, height = ? "
            "WHERE supermarket_id = ? AND owner_user_id = ?"
        )
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                query,
                (
                    store.name,
                    store.location,
                    store.width,
                    store.height,
                    store.supermarket_id,
                    owner_user_id,
                ),
            )
        if cursor.rowcount == 0:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Supermarket", identifier=store.supermarket_id)
            )
        return store

    async def delete_supermarket(self, supermarket_id: str, owner_user_id: str) -> None:
        """Delete owned supermarket and children."""
        async with self._db.transaction() as conn:
            async with conn.execute(
                "SELECT 1 FROM supermarkets WHERE supermarket_id = ? AND owner_user_id = ?",
                (supermarket_id, owner_user_id),
            ) as cursor:
                if await cursor.fetchone() is None:
                    raise ItemNotFoundError(
                        ERR_ITEM_NOT_FOUND.format(item="Supermarket", identifier=supermarket_id)
                    )
            # Clear products first due to ON DELETE RESTRICT from shelves.
            await conn.execute(
                "DELETE FROM products WHERE supermarket_id = ?",
                (supermarket_id,),
            )
            await conn.execute(
                "DELETE FROM supermarkets WHERE supermarket_id = ? AND owner_user_id = ?",
                (supermarket_id, owner_user_id),
            )

    async def add_shelf(self, supermarket_id: str, shelf: Shelf) -> Shelf:
        """Insert shelf into supermarket."""
        query = (
            "INSERT INTO shelves "
            "(supermarket_id, shelf_number, label, x, y, width, height) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)"
        )
        try:
            async with self._db.transaction() as conn:
                await conn.execute(
                    query,
                    (
                        supermarket_id,
                        shelf.shelf_number,
                        shelf.label,
                        shelf.x,
                        shelf.y,
                        shelf.width,
                        shelf.height,
                    ),
                )
        except sqlite3.IntegrityError as err:
            raise DuplicateShelfError(
                ERR_DUPLICATE_SHELF.format(shelf_number=shelf.shelf_number)
            ) from err
        return shelf

    async def update_shelf(self, supermarket_id: str, shelf: Shelf) -> Shelf:
        """Update shelf label and geometry."""
        query = (
            "UPDATE shelves SET label = ?, x = ?, y = ?, width = ?, height = ? "
            "WHERE supermarket_id = ? AND shelf_number = ?"
        )
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                query,
                (
                    shelf.label,
                    shelf.x,
                    shelf.y,
                    shelf.width,
                    shelf.height,
                    supermarket_id,
                    shelf.shelf_number,
                ),
            )
        if cursor.rowcount == 0:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Shelf", identifier=shelf.shelf_number)
            )
        return shelf

    async def remove_shelf(self, supermarket_id: str, shelf_number: int, force: bool) -> None:
        """Delete shelf enforcing emptiness rule."""
        async with self._db.transaction() as conn:
            if force:
                await conn.execute(
                    "DELETE FROM products WHERE supermarket_id = ? AND shelf_number = ?",
                    (supermarket_id, shelf_number),
                )
            try:
                cursor = await conn.execute(
                    "DELETE FROM shelves WHERE supermarket_id = ? AND shelf_number = ?",
                    (supermarket_id, shelf_number),
                )
            except sqlite3.IntegrityError as err:
                raise ShelfNotEmptyError(
                    ERR_SHELF_NOT_EMPTY.format(shelf_number=shelf_number)
                ) from err

            if cursor.rowcount == 0:
                raise ItemNotFoundError(
                    ERR_ITEM_NOT_FOUND.format(item="Shelf", identifier=shelf_number)
                )

    async def add_product(self, ref: StoreProductRef) -> Product:
        """Insert product with store barcode uniqueness."""
        product = ref.product
        query = (
            "INSERT INTO products "
            "(product_id, supermarket_id, shelf_number, name, barcode, expiration_date) "
            "VALUES (?, ?, ?, ?, ?, ?)"
        )
        try:
            async with self._db.transaction() as conn:
                await conn.execute(
                    query,
                    (
                        product.product_id,
                        ref.supermarket_id,
                        product.shelf_number,
                        product.name,
                        product.barcode,
                        format_iso_date(product.expiration_date),
                    ),
                )
        except sqlite3.IntegrityError as err:
            if "barcode" in str(err).lower():
                raise DuplicateBarcodeError(
                    ERR_DUPLICATE_BARCODE.format(barcode=product.barcode)
                ) from err
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Shelf", identifier=product.shelf_number)
            ) from err
        return product

    async def update_product(self, ref: StoreProductRef) -> Product:
        """Update product fields in store."""
        product = ref.product
        query = (
            "UPDATE products SET shelf_number = ?, name = ?, barcode = ?, expiration_date = ? "
            "WHERE supermarket_id = ? AND product_id = ?"
        )
        try:
            async with self._db.transaction() as conn:
                cursor = await conn.execute(
                    query,
                    (
                        product.shelf_number,
                        product.name,
                        product.barcode,
                        format_iso_date(product.expiration_date),
                        ref.supermarket_id,
                        product.product_id,
                    ),
                )
        except sqlite3.IntegrityError as err:
            if "barcode" in str(err).lower():
                raise DuplicateBarcodeError(
                    ERR_DUPLICATE_BARCODE.format(barcode=product.barcode)
                ) from err
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Shelf", identifier=product.shelf_number)
            ) from err
        if cursor.rowcount == 0:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Product", identifier=product.product_id)
            )
        return product

    async def delete_product(self, supermarket_id: str, product_id: str) -> None:
        """Delete product from store."""
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "DELETE FROM products WHERE supermarket_id = ? AND product_id = ?",
                (supermarket_id, product_id),
            )
        if cursor.rowcount == 0:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Product", identifier=product_id)
            )

    async def search_products(self, supermarket_id: str, query_text: str) -> list[Product]:
        """Search store products by name or barcode."""
        cleaned = query_text.strip()
        async with self._db.connection() as conn:
            if not cleaned:
                rows = await self._fetch_all(
                    conn,
                    "SELECT product_id, shelf_number, name, barcode, expiration_date "
                    "FROM products WHERE supermarket_id = ? ORDER BY name ASC",
                    (supermarket_id,),
                )
            else:
                pattern = f"%{_escape_like(cleaned.lower())}%"
                rows = await self._fetch_all(
                    conn,
                    "SELECT product_id, shelf_number, name, barcode, expiration_date "
                    "FROM products WHERE supermarket_id = ? "
                    "AND (LOWER(name) LIKE ? ESCAPE '\\' OR barcode LIKE ? ESCAPE '\\') "
                    "ORDER BY name ASC",
                    (supermarket_id, pattern, pattern),
                )

        return [
            Product(
                ProductSpec(
                    product_id=str(row["product_id"]),
                    name=str(row["name"]),
                    barcode=str(row["barcode"]),
                    expiration_date=str(row["expiration_date"]),
                    shelf_number=int(row["shelf_number"]),
                )
            )
            for row in rows
        ]

    async def _fetch_all(
        self,
        conn: aiosqlite.Connection,
        query: str,
        params: tuple[object, ...],
    ) -> list[aiosqlite.Row]:
        async with conn.execute(query, params) as cursor:
            return list(await cursor.fetchall())

    def _assemble_stores(
        self,
        store_rows: list[aiosqlite.Row],
        shelf_rows: list[aiosqlite.Row],
        product_rows: list[aiosqlite.Row],
    ) -> list[Supermarket]:
        stores_by_id: dict[str, Supermarket] = {}
        ordered_stores: list[Supermarket] = []

        for row in store_rows:
            store = Supermarket(
                SupermarketSpec(
                    supermarket_id=str(row["supermarket_id"]),
                    name=str(row["name"]),
                    location=str(row["location"]),
                    size=Dimensions(width=float(row["width"]), height=float(row["height"])),
                )
            )
            stores_by_id[store.supermarket_id] = store
            ordered_stores.append(store)

        for row in shelf_rows:
            target_store = stores_by_id.get(str(row["supermarket_id"]))
            if target_store is None:
                continue
            shelf = Shelf(
                ShelfSpec(
                    shelf_number=int(row["shelf_number"]),
                    label=str(row["label"]),
                    rect=FloorRect(
                        x=float(row["x"]),
                        y=float(row["y"]),
                        width=float(row["width"]),
                        height=float(row["height"]),
                    ),
                )
            )
            target_store.add_shelf(shelf)

        for row in product_rows:
            target_store = stores_by_id.get(str(row["supermarket_id"]))
            if target_store is None:
                continue
            product = Product(
                ProductSpec(
                    product_id=str(row["product_id"]),
                    name=str(row["name"]),
                    barcode=str(row["barcode"]),
                    expiration_date=str(row["expiration_date"]),
                    shelf_number=int(row["shelf_number"]),
                )
            )
            target_store.add_product(product)

        return ordered_stores
