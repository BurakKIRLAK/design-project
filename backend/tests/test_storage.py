"""Unit tests for async SQLite storage layer."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.exceptions import (
    DuplicateBarcodeError,
    DuplicateUsernameError,
    ItemNotFoundError,
    ShelfNotEmptyError,
    ValidationError,
)
from app.migrate import apply_migrations, create_migration_template, get_applied_migrations
from app.models import FloorRect
from app.storage.database import DatabaseManager
from app.storage.sql_loader import MIGRATIONS_DIR, compute_sql_checksum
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

            await store_repo.add_shelf(
                "s-a",
                make_shelf(1, FloorRect(0.0, 0.0, 2.0, 1.0), shape="capsule", rotation=90),
            )
            await store_repo.add_shelf("s-a", make_shelf(2, FloorRect(3.0, 0.0, 2.0, 1.0)))
            await store_repo.add_shelf("s-b", make_shelf(1, FloorRect(0.0, 0.0, 2.0, 1.0)))

            p1 = make_product("p1", barcode="869000000001", shelf_number=1, pos_x=0.25, pos_y=0.8)
            p2 = make_product("p2", barcode="869000000001", shelf_number=1, pos_x=0.7, pos_y=0.2)
            p3 = make_product("p3", barcode="869000000001", shelf_number=2)
            await store_repo.add_product(StoreProductRef("s-a", p1))
            await store_repo.add_product(StoreProductRef("s-b", p2))

            with self.assertRaises(DuplicateBarcodeError):
                await store_repo.add_product(StoreProductRef("s-a", p3))

            stores = await store_repo.list_by_owner(owner.user_id)
            self.assertEqual(len(stores), 2)
            self.assertEqual(len(stores[0].get_all_products()), 1)
            self.assertEqual(stores[0].get_shelf(1).shape, "capsule")
            self.assertEqual(stores[0].get_shelf(1).rotation, 90)
            self.assertEqual(stores[0].get_all_products()[0].pos_x, 0.25)
            self.assertEqual(stores[0].get_all_products()[0].pos_y, 0.8)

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
            shelf_b.shape = "triangle"
            shelf_b.rotation = 270
            await store_repo.update_shelf("s-b", shelf_b)
            reloaded_b = await store_repo.get_by_id("s-b", owner.user_id)
            assert reloaded_b is not None
            self.assertEqual(reloaded_b.get_shelf(1).shape, "triangle")
            self.assertEqual(reloaded_b.get_shelf(1).rotation, 270)

            p2.name = "100% Fresh_Milk\\Bio"
            p2.barcode = "869000000099"
            p2.pos_x = 0.15
            p2.pos_y = 0.9
            await store_repo.update_product(StoreProductRef("s-b", p2))
            matched = await store_repo.search_products("s-b", "fresh_milk\\")
            self.assertEqual(len(matched), 1)
            self.assertEqual(matched[0].pos_x, 0.15)
            self.assertEqual(matched[0].pos_y, 0.9)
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

    async def test_migrations_tracking_checksum_rollback_and_template(self) -> None:
        db = DatabaseManager(":memory:")
        await db.initialize()
        try:
            applied = await get_applied_migrations(db)
            self.assertEqual(sorted(applied.keys()), [1, 2])
            self.assertEqual(applied[1][0], "001_initial_schema.sql")
            self.assertEqual(applied[2][0], "002_shelf_shapes_and_product_positions.sql")

            expected_checksum = compute_sql_checksum(
                (MIGRATIONS_DIR / "001_initial_schema.sql").read_text(encoding="utf-8")
            )
            self.assertEqual(applied[1][1], expected_checksum)
            self.assertEqual(await apply_migrations(db), [])

            with tempfile.TemporaryDirectory() as tmp_dir:
                mig_dir = Path(tmp_dir)
                (mig_dir / "001_init.sql").write_text(
                    "CREATE TABLE demo_items (id INTEGER PRIMARY KEY);",
                    encoding="utf-8",
                )
                (mig_dir / "002_bad.sql").write_text(
                    "CREATE TABLE partial_tbl (id INTEGER PRIMARY KEY); INVALID SQL SYNTAX;",
                    encoding="utf-8",
                )

                custom_db = DatabaseManager(":memory:")
                try:
                    with self.assertRaises(sqlite3.OperationalError):
                        await apply_migrations(custom_db, migrations_dir=mig_dir)
                    custom_applied = await get_applied_migrations(custom_db)
                    self.assertEqual(sorted(custom_applied.keys()), [1])

                    async with (
                        custom_db.connection() as conn,
                        conn.execute(
                            "SELECT name FROM sqlite_master WHERE type='table' AND name='partial_tbl'"
                        ) as cur,
                    ):
                        self.assertIsNone(await cur.fetchone())

                    (mig_dir / "001_init.sql").write_text(
                        "CREATE TABLE demo_items (id INTEGER PRIMARY KEY, extra TEXT);",
                        encoding="utf-8",
                    )
                    with self.assertRaises(ValidationError):
                        await apply_migrations(custom_db, migrations_dir=mig_dir)
                finally:
                    await custom_db.close()

                created_template = create_migration_template("Add Shelf Notes", mig_dir)
                self.assertEqual(created_template.name, "003_add_shelf_notes.sql")
                self.assertTrue(created_template.is_file())
        finally:
            await db.close()

    async def test_upgrade_from_pre_migration_schema_preserves_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = str(Path(tmp_dir) / "legacy.db")
            legacy_sql = (MIGRATIONS_DIR / "001_initial_schema.sql").read_text(encoding="utf-8")
            with sqlite3.connect(db_path) as raw_conn:
                raw_conn.executescript(legacy_sql)
                raw_conn.execute(
                    "INSERT INTO users VALUES ('u1', 'legacy_mgr', '$2b$12$hash', 'manager', '2026-01-01')"
                )
                raw_conn.execute(
                    "INSERT INTO supermarkets VALUES ('s1', 'u1', 'Legacy', 'Izmir', 10.0, 10.0, '2026-01-01')"
                )
                raw_conn.execute(
                    "INSERT INTO shelves VALUES ('s1', 1, 'Dry', 1.0, 1.0, 2.0, 1.0)"
                )
                raw_conn.execute(
                    "INSERT INTO products VALUES ('p1', 's1', 1, 'Pasta', '8690123456789', '2027-01-01')"
                )
                raw_conn.commit()

            db = DatabaseManager(db_path)
            await db.initialize()
            try:
                repo = StoreRepository(db)
                store = await repo.get_by_id("s1", "u1")
                assert store is not None
                shelf = store.get_shelf(1)
                self.assertEqual(shelf.shape, "rectangle")
                self.assertEqual(shelf.rotation, 0)
                product = store.find_product_by_id("p1")
                self.assertEqual(product.pos_x, 0.5)
                self.assertEqual(product.pos_y, 0.5)
            finally:
                await db.close()
