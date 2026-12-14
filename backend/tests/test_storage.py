"""Unit tests for async SQLite storage layer."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.exceptions import (
    DuplicateBarcodeError,
    DuplicateUsernameError,
    ItemNotFoundError,
    ShelfNotEmptyError,
)
from app.models import FloorRect
from app.storage.database import DatabaseManager
from app.storage.store_repository import StoreProductRef, StoreRepository
from app.storage.user_repository import UserRepository
from tests.helpers import make_product, make_shelf, make_supermarket, make_user


class TestAsyncSQLiteStorage(unittest.IsolatedAsyncioTestCase):
    async def test_wal_and_foreign_keys_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db = DatabaseManager(str(Path(tmp_dir) / "store.db"))
            await db.initialize()
            try:
                async with db.connection() as conn:
                    async with conn.execute("PRAGMA journal_mode;") as cursor:
                        mode_row = await cursor.fetchone()
                    async with conn.execute("PRAGMA foreign_keys;") as cursor:
                        fk_row = await cursor.fetchone()
                self.assertIsNotNone(mode_row)
                self.assertEqual(str(mode_row[0]).lower(), "wal")  # type: ignore[index]
                self.assertIsNotNone(fk_row)
                self.assertEqual(int(fk_row[0]), 1)  # type: ignore[index]
            finally:
                await db.close()

    async def test_user_repository_crud_and_seed_upsert(self) -> None:
        db = DatabaseManager(":memory:")
        await db.initialize()
        try:
            repo = UserRepository(db)
            user = make_user(user_id="u1", username="manager_eray")
            await repo.create_user(user)
            loaded = await repo.get_by_username("manager_eray")
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.user_id, "u1")

            with self.assertRaises(DuplicateUsernameError):
                await repo.create_user(make_user(user_id="u2", username="manager_eray"))

            updated = make_user(user_id="ignored-id", username="manager_eray", role="admin")
            upserted = await repo.upsert_seed_user(updated)
            self.assertEqual(upserted.user_id, "u1")
            self.assertEqual(upserted.role, "admin")
        finally:
            await db.close()

    async def test_store_batched_loading_barcode_uniqueness_and_shelf_delete(self) -> None:
        db = DatabaseManager(":memory:")
        await db.initialize()
        try:
            user_repo = UserRepository(db)
            store_repo = StoreRepository(db)
            owner = await user_repo.create_user(make_user(user_id="u1", username="manager_eray"))

            store_a = make_supermarket(supermarket_id="s-a")
            store_b = make_supermarket(supermarket_id="s-b")
            await store_repo.create_supermarket(store_a, owner.user_id)
            await store_repo.create_supermarket(store_b, owner.user_id)

            await store_repo.add_shelf("s-a", make_shelf(1, FloorRect(0.0, 0.0, 2.0, 1.0)))
            await store_repo.add_shelf("s-a", make_shelf(2, FloorRect(3.0, 0.0, 2.0, 1.0)))
            await store_repo.add_shelf("s-b", make_shelf(1, FloorRect(0.0, 0.0, 2.0, 1.0)))

            p1 = make_product("p1", barcode="869000000001", shelf_number=1)
            p2 = make_product("p2", barcode="869000000001", shelf_number=1)
            p3 = make_product("p3", barcode="869000000001", shelf_number=2)
            await store_repo.add_product(StoreProductRef("s-a", p1))
            await store_repo.add_product(StoreProductRef("s-b", p2))

            with self.assertRaises(DuplicateBarcodeError):
                await store_repo.add_product(StoreProductRef("s-a", p3))

            stores = await store_repo.list_by_owner(owner.user_id)
            self.assertEqual(len(stores), 2)
            self.assertEqual(len(stores[0].get_all_products()), 1)

            with self.assertRaises(ShelfNotEmptyError):
                await store_repo.remove_shelf("s-a", 1, force=False)

            await store_repo.remove_shelf("s-a", 1, force=True)
            reloaded = await store_repo.get_by_id("s-a", owner.user_id)
            self.assertIsNotNone(reloaded)
            assert reloaded is not None
            self.assertEqual(len(reloaded.shelves), 1)

            with self.assertRaises(ItemNotFoundError):
                await store_repo.remove_shelf("s-a", 99, force=False)

            store_b.name = "Updated Branch"
            await store_repo.update_supermarket(store_b, owner.user_id)
            updated_b = await store_repo.get_by_id("s-b", owner.user_id)
            assert updated_b is not None
            self.assertEqual(updated_b.name, "Updated Branch")

            shelf_b = updated_b.get_shelf(1)
            shelf_b.label = "Updated Dairy"
            await store_repo.update_shelf("s-b", shelf_b)

            p2.name = "100% Fresh_Milk\\Bio"
            p2.barcode = "869000000099"
            await store_repo.update_product(StoreProductRef("s-b", p2))
            self.assertEqual(len(await store_repo.search_products("s-b", "fresh_milk\\")), 1)
            self.assertEqual(len(await store_repo.search_products("s-b", "")), 1)

            await store_repo.delete_product("s-b", "p2")
            with self.assertRaises(ItemNotFoundError):
                await store_repo.delete_product("s-b", "p2")

            with self.assertRaises(ItemNotFoundError):
                await store_repo.delete_supermarket("s-b", "wrong-owner")
            await store_repo.delete_supermarket("s-b", owner.user_id)
            self.assertIsNone(await store_repo.get_by_id("s-b", owner.user_id))
        finally:
            await db.close()
