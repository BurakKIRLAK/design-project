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
from app.storage.sql_loader import get_query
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
        query = get_query("stores/insert.sql")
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
                get_query("stores/list_by_owner.sql"),
                (owner_user_id,),
            )
            if not store_rows:
                return []

            store_ids = [str(row["supermarket_id"]) for row in store_rows]
            placeholders = ",".join("?" for _ in store_ids)
            shelf_rows = await self._fetch_all(
                conn,
                get_query("shelves/list_by_stores.sql").format(placeholders=placeholders),
                tuple(store_ids),
            )
            product_rows = await self._fetch_all(
                conn,
                get_query("products/list_by_stores.sql").format(placeholders=placeholders),
                tuple(store_ids),
            )

        return self._assemble_stores(store_rows, shelf_rows, product_rows)

    async def get_by_id(self, supermarket_id: str, owner_user_id: str) -> Supermarket | None:
        """Batch-load single supermarket with children."""
        async with self._db.connection() as conn:
            store_rows = await self._fetch_all(
                conn,
                get_query("stores/get_by_id.sql"),
                (supermarket_id, owner_user_id),
            )
            if not store_rows:
                return None

            shelf_rows = await self._fetch_all(
                conn,
                get_query("shelves/list_by_store.sql"),
                (supermarket_id,),
            )
            product_rows = await self._fetch_all(
                conn,
                get_query("products/list_by_store.sql"),
                (supermarket_id,),
            )

        return self._assemble_stores(store_rows, shelf_rows, product_rows)[0]

    async def update_supermarket(self, store: Supermarket, owner_user_id: str) -> Supermarket:
        """Update owned supermarket metadata and size."""
        query = get_query("stores/update.sql")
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
                get_query("stores/exists_for_owner.sql"),
                (supermarket_id, owner_user_id),
            ) as cursor:
                if await cursor.fetchone() is None:
                    raise ItemNotFoundError(
                        ERR_ITEM_NOT_FOUND.format(item="Supermarket", identifier=supermarket_id)
                    )
            # Clear products first due to ON DELETE RESTRICT from shelves.
            await conn.execute(
                get_query("products/delete_by_store.sql"),
                (supermarket_id,),
            )
            await conn.execute(
                get_query("stores/delete.sql"),
                (supermarket_id, owner_user_id),
            )

    async def add_shelf(self, supermarket_id: str, shelf: Shelf) -> Shelf:
        """Insert shelf into supermarket."""
        query = get_query("shelves/insert.sql")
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
                        shelf.shape,
                        shelf.rotation,
                    ),
                )
        except sqlite3.IntegrityError as err:
            raise DuplicateShelfError(
                ERR_DUPLICATE_SHELF.format(shelf_number=shelf.shelf_number)
            ) from err
        return shelf

    async def update_shelf(self, supermarket_id: str, shelf: Shelf) -> Shelf:
        """Update shelf label, shape, rotation, and geometry."""
        query = get_query("shelves/update.sql")
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                query,
                (
                    shelf.label,
                    shelf.x,
                    shelf.y,
                    shelf.width,
                    shelf.height,
                    shelf.shape,
                    shelf.rotation,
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
                    get_query("products/delete_by_shelf.sql"),
                    (supermarket_id, shelf_number),
                )
            try:
                cursor = await conn.execute(
                    get_query("shelves/delete.sql"),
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
        query = get_query("products/insert.sql")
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
                        product.pos_x,
                        product.pos_y,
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
        query = get_query("products/update.sql")
        try:
            async with self._db.transaction() as conn:
                cursor = await conn.execute(
                    query,
                    (
                        product.shelf_number,
                        product.name,
                        product.barcode,
                        format_iso_date(product.expiration_date),
                        product.pos_x,
                        product.pos_y,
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
                get_query("products/delete_by_id.sql"),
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
                    get_query("products/search_all.sql"),
                    (supermarket_id,),
                )
            else:
                pattern = f"%{_escape_like(cleaned.lower())}%"
                rows = await self._fetch_all(
                    conn,
                    get_query("products/search_by_term.sql"),
                    (supermarket_id, pattern, pattern),
                )

        return [self._row_to_product(row) for row in rows]

    async def _fetch_all(
        self,
        conn: aiosqlite.Connection,
        query: str,
        params: tuple[object, ...],
    ) -> list[aiosqlite.Row]:
        async with conn.execute(query, params) as cursor:
            return list(await cursor.fetchall())

    def _row_to_store(self, row: aiosqlite.Row) -> Supermarket:
        return Supermarket(
            SupermarketSpec(
                supermarket_id=str(row["supermarket_id"]),
                name=str(row["name"]),
                location=str(row["location"]),
                size=Dimensions(width=float(row["width"]), height=float(row["height"])),
            )
        )

    def _row_to_shelf(self, row: aiosqlite.Row) -> Shelf:
        return Shelf(
            ShelfSpec(
                shelf_number=int(row["shelf_number"]),
                label=str(row["label"]),
                rect=FloorRect(
                    x=float(row["x"]),
                    y=float(row["y"]),
                    width=float(row["width"]),
                    height=float(row["height"]),
                ),
                shape=str(row["shape"]),
                rotation=int(row["rotation"]),
            )
        )

    def _row_to_product(self, row: aiosqlite.Row) -> Product:
        return Product(
            ProductSpec(
                product_id=str(row["product_id"]),
                name=str(row["name"]),
                barcode=str(row["barcode"]),
                expiration_date=str(row["expiration_date"]),
                shelf_number=int(row["shelf_number"]),
                pos_x=float(row["pos_x"]),
                pos_y=float(row["pos_y"]),
            )
        )

    def _assemble_stores(
        self,
        store_rows: list[aiosqlite.Row],
        shelf_rows: list[aiosqlite.Row],
        product_rows: list[aiosqlite.Row],
    ) -> list[Supermarket]:
        stores_by_id: dict[str, Supermarket] = {}
        ordered_stores: list[Supermarket] = []

        for row in store_rows:
            store = self._row_to_store(row)
            stores_by_id[store.supermarket_id] = store
            ordered_stores.append(store)

        for row in shelf_rows:
            target_store = stores_by_id.get(str(row["supermarket_id"]))
            if target_store is not None:
                target_store.add_shelf(self._row_to_shelf(row))

        for row in product_rows:
            target_store = stores_by_id.get(str(row["supermarket_id"]))
            if target_store is not None:
                target_store.add_product(self._row_to_product(row))

        return ordered_stores
