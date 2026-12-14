"""Async SQLite repository for store hierarchy."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import NoReturn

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
    StoreFixture,
    StoreFixtureSpec,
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


def _raise_product_integrity_error(err: sqlite3.IntegrityError, product: Product) -> NoReturn:
    if "barcode" in str(err).lower():
        raise DuplicateBarcodeError(ERR_DUPLICATE_BARCODE.format(barcode=product.barcode)) from err
    raise ItemNotFoundError(
        ERR_ITEM_NOT_FOUND.format(item="Shelf", identifier=product.shelf_number)
    ) from err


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
            fixture_rows = await self._fetch_all(
                conn,
                get_query("fixtures/list_by_stores.sql").format(placeholders=placeholders),
                tuple(store_ids),
            )
            product_rows = await self._fetch_all(
                conn,
                get_query("products/list_by_stores.sql").format(placeholders=placeholders),
                tuple(store_ids),
            )

        return self._assemble_stores(store_rows, shelf_rows, fixture_rows, product_rows)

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
            fixture_rows = await self._fetch_all(
                conn,
                get_query("fixtures/list_by_store.sql"),
                (supermarket_id,),
            )
            product_rows = await self._fetch_all(
                conn,
                get_query("products/list_by_store.sql"),
                (supermarket_id,),
            )

        return self._assemble_stores(store_rows, shelf_rows, fixture_rows, product_rows)[0]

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
                await conn.execute(query, self._shelf_insert_params(supermarket_id, shelf))
        except sqlite3.IntegrityError as err:
            raise DuplicateShelfError(
                ERR_DUPLICATE_SHELF.format(shelf_number=shelf.shelf_number)
            ) from err
        return shelf

    async def update_shelf(self, supermarket_id: str, shelf: Shelf) -> Shelf:
        """Update shelf styling and geometry."""
        query = get_query("shelves/update.sql")
        async with self._db.transaction() as conn:
            cursor = await conn.execute(query, self._shelf_update_params(supermarket_id, shelf))
        if cursor.rowcount == 0:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Shelf", identifier=shelf.shelf_number)
            )
        return shelf

    async def batch_update_shelves(self, supermarket_id: str, shelves: list[Shelf]) -> list[Shelf]:
        """Update multiple shelves in single transaction."""
        query = get_query("shelves/update.sql")
        async with self._db.transaction() as conn:
            for shelf in shelves:
                cursor = await conn.execute(query, self._shelf_update_params(supermarket_id, shelf))
                if cursor.rowcount == 0:
                    raise ItemNotFoundError(
                        ERR_ITEM_NOT_FOUND.format(item="Shelf", identifier=shelf.shelf_number)
                    )
        return shelves

    async def clone_supermarket(self, store: Supermarket, owner_user_id: str) -> Supermarket:
        """Insert cloned store and children transactionally."""
        now_iso = datetime.now(UTC).isoformat()
        store_sql = get_query("stores/insert.sql")
        shelf_sql = get_query("shelves/insert.sql")
        fixture_sql = get_query("fixtures/insert.sql")
        product_sql = get_query("products/insert.sql")

        async with self._db.transaction() as conn:
            await conn.execute(
                store_sql,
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
            for shelf in store.shelves:
                await conn.execute(
                    shelf_sql, self._shelf_insert_params(store.supermarket_id, shelf)
                )
            for fixture in store.fixtures:
                await conn.execute(
                    fixture_sql,
                    (
                        fixture.fixture_id,
                        store.supermarket_id,
                        fixture.fixture_type,
                        fixture.label,
                        fixture.x,
                        fixture.y,
                        fixture.width,
                        fixture.height,
                        fixture.rotation,
                        fixture.open_side,
                    ),
                )
            for product in store.get_all_products():
                await conn.execute(
                    product_sql,
                    (
                        product.product_id,
                        store.supermarket_id,
                        product.shelf_number,
                        product.name,
                        product.barcode,
                        format_iso_date(product.expiration_date),
                        product.pos_x,
                        product.pos_y,
                    ),
                )
        return store

    async def add_fixture(self, supermarket_id: str, fixture: StoreFixture) -> StoreFixture:
        """Insert architectural fixture into supermarket."""
        query = get_query("fixtures/insert.sql")
        async with self._db.transaction() as conn:
            await conn.execute(
                query,
                (
                    fixture.fixture_id,
                    supermarket_id,
                    fixture.fixture_type,
                    fixture.label,
                    fixture.x,
                    fixture.y,
                    fixture.width,
                    fixture.height,
                    fixture.rotation,
                    fixture.open_side,
                ),
            )
        return fixture

    async def update_fixture(self, supermarket_id: str, fixture: StoreFixture) -> StoreFixture:
        """Update architectural fixture fields."""
        query = get_query("fixtures/update.sql")
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                query,
                (
                    fixture.fixture_type,
                    fixture.label,
                    fixture.x,
                    fixture.y,
                    fixture.width,
                    fixture.height,
                    fixture.rotation,
                    fixture.open_side,
                    supermarket_id,
                    fixture.fixture_id,
                ),
            )
        if cursor.rowcount == 0:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Fixture", identifier=fixture.fixture_id)
            )
        return fixture

    async def delete_fixture(self, supermarket_id: str, fixture_id: str) -> None:
        """Delete architectural fixture from store."""
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                get_query("fixtures/delete.sql"),
                (supermarket_id, fixture_id),
            )
        if cursor.rowcount == 0:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Fixture", identifier=fixture_id)
            )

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
            _raise_product_integrity_error(err, product)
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
            _raise_product_integrity_error(err, product)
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

    def _shelf_insert_params(self, supermarket_id: str, shelf: Shelf) -> tuple[object, ...]:
        return (
            supermarket_id,
            shelf.shelf_number,
            shelf.label,
            shelf.x,
            shelf.y,
            shelf.width,
            shelf.height,
            shelf.shape,
            shelf.rotation,
            shelf.shelf_type,
            shelf.color,
            shelf.icon,
        )

    def _shelf_update_params(self, supermarket_id: str, shelf: Shelf) -> tuple[object, ...]:
        return (
            shelf.label,
            shelf.x,
            shelf.y,
            shelf.width,
            shelf.height,
            shelf.shape,
            shelf.rotation,
            shelf.shelf_type,
            shelf.color,
            shelf.icon,
            supermarket_id,
            shelf.shelf_number,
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
                shelf_type=str(row["shelf_type"]),
                color=str(row["color"]),
                icon=str(row["icon"]),
            )
        )

    def _row_to_fixture(self, row: aiosqlite.Row) -> StoreFixture:
        return StoreFixture(
            StoreFixtureSpec(
                fixture_id=str(row["fixture_id"]),
                fixture_type=str(row["fixture_type"]),
                label=str(row["label"]),
                rect=FloorRect(
                    x=float(row["x"]),
                    y=float(row["y"]),
                    width=float(row["width"]),
                    height=float(row["height"]),
                ),
                rotation=int(row["rotation"]),
                open_side=str(row["open_side"]),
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
        fixture_rows: list[aiosqlite.Row],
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

        for row in fixture_rows:
            target_store = stores_by_id.get(str(row["supermarket_id"]))
            if target_store is not None:
                target_store.add_fixture(self._row_to_fixture(row))

        for row in product_rows:
            target_store = stores_by_id.get(str(row["supermarket_id"]))
            if target_store is not None:
                target_store.add_product(self._row_to_product(row))

        return ordered_stores
