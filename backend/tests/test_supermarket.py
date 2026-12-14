"""Unit tests for Supermarket model."""

from __future__ import annotations

import unittest
from typing import Any

from app.constants import (
    MAX_STORE_HEIGHT_M,
    MAX_STORE_WIDTH_M,
    MIN_STORE_HEIGHT_M,
    MIN_STORE_WIDTH_M,
)
from app.exceptions import (
    BoundaryError,
    DuplicateBarcodeError,
    DuplicateShelfError,
    ItemNotFoundError,
    OverlapError,
    ShelfNotEmptyError,
    ValidationError,
)
from app.models import (
    Dimensions,
    FloorRect,
    Position,
    ProductUpdateSpec,
    Supermarket,
    SupermarketSpec,
)
from tests.helpers import make_product, make_shelf, make_supermarket


class TestSupermarket(unittest.TestCase):
    def test_store_size_limits(self) -> None:
        min_store = make_supermarket(width=MIN_STORE_WIDTH_M, height=MIN_STORE_HEIGHT_M)
        max_store = make_supermarket(width=MAX_STORE_WIDTH_M, height=MAX_STORE_HEIGHT_M)
        self.assertEqual(min_store.width, MIN_STORE_WIDTH_M)
        self.assertEqual(max_store.height, MAX_STORE_HEIGHT_M)

        invalid_sizes = [
            (MIN_STORE_WIDTH_M - 0.5, 10.0),
            (MAX_STORE_WIDTH_M + 1.0, 10.0),
            (10.0, MIN_STORE_HEIGHT_M - 0.5),
            (10.0, MAX_STORE_HEIGHT_M + 1.0),
        ]
        for width, height in invalid_sizes:
            with self.subTest(width=width, height=height), self.assertRaises(ValidationError):
                Supermarket(SupermarketSpec("s1", "Store", "City", Dimensions(width, height)))

    def test_shelf_boundary_and_overlap_rules(self) -> None:
        store = make_supermarket(width=10.0, height=10.0)
        store.add_shelf(make_shelf(1, FloorRect(0.0, 0.0, 5.0, 2.0)))
        store.add_shelf(make_shelf(2, FloorRect(5.0, 0.0, 5.0, 2.0)))

        overflow_cases = [
            FloorRect(8.5, 0.0, 2.0, 2.0),
            FloorRect(0.0, 9.0, 2.0, 2.0),
        ]
        for index, bad_rect in enumerate(overflow_cases, start=10):
            with self.subTest(bad_rect=bad_rect), self.assertRaises(BoundaryError):
                store.add_shelf(make_shelf(index, bad_rect))

        with self.assertRaises(OverlapError):
            store.add_shelf(make_shelf(3, FloorRect(4.0, 1.0, 2.0, 2.0)))

        with self.assertRaises(DuplicateShelfError):
            store.add_shelf(make_shelf(1, FloorRect(0.0, 5.0, 2.0, 2.0)))

    def test_update_shelf_rect_and_store_shrink_guard(self) -> None:
        store = make_supermarket(width=10.0, height=10.0)
        store.add_shelf(make_shelf(1, FloorRect(0.0, 0.0, 2.0, 2.0)))
        store.add_shelf(make_shelf(2, FloorRect(6.0, 6.0, 2.0, 2.0)))

        with self.assertRaises(OverlapError):
            store.update_shelf_rect(1, FloorRect(5.0, 5.0, 2.0, 2.0))
        self.assertEqual(store.get_shelf(1).rect, FloorRect(0.0, 0.0, 2.0, 2.0))

        with self.assertRaises(BoundaryError):
            store.size = Dimensions(7.0, 10.0)

        store.update_shelf_rect(2, FloorRect(2.0, 0.0, 2.0, 2.0))
        self.assertEqual(store.get_shelf(2).x, 2.0)

    def test_barcode_uniqueness_per_supermarket_and_get_all_products(self) -> None:
        store_a = make_supermarket(supermarket_id="store-a")
        store_b = make_supermarket(supermarket_id="store-b")

        store_a.add_shelf(make_shelf(1, FloorRect(0.0, 0.0, 2.0, 1.0)))
        store_a.add_shelf(make_shelf(2, FloorRect(3.0, 0.0, 2.0, 1.0)))
        store_b.add_shelf(make_shelf(1, FloorRect(0.0, 0.0, 2.0, 1.0)))

        store_a.add_product(make_product("p1", barcode="869000000001", shelf_number=1))
        store_a.add_product(make_product("p2", barcode="869000000002", shelf_number=2))
        store_b.add_product(make_product("p3", barcode="869000000001", shelf_number=1))

        with self.assertRaises(DuplicateBarcodeError):
            store_a.add_product(make_product("p4", barcode="869000000001", shelf_number=2))

        self.assertEqual(len(store_a.get_all_products()), 2)
        self.assertIsNotNone(store_a.find_product_by_barcode("869000000002"))
        self.assertIsNone(store_a.find_product_by_barcode("99999999"))

    def test_remove_non_empty_shelf_requires_force(self) -> None:
        store = make_supermarket()
        store.add_shelf(make_shelf(1))
        store.add_product(make_product(shelf_number=1))

        with self.assertRaises(ShelfNotEmptyError):
            store.remove_shelf(1)

        removed = store.remove_shelf(1, force=True)
        self.assertEqual(removed.shelf_number, 1)
        with self.assertRaises(ItemNotFoundError):
            store.get_shelf(1)

    def test_add_prepopulated_shelf_rejects_duplicate_store_barcode(self) -> None:
        store = make_supermarket()
        shelf_one = make_shelf(1, FloorRect(0.0, 0.0, 2.0, 1.0))
        shelf_one.add_product(make_product("p1", barcode="869000000001", shelf_number=1))
        store.add_shelf(shelf_one)

        shelf_two = make_shelf(2, FloorRect(3.0, 0.0, 2.0, 1.0))
        shelf_two.add_product(make_product("p2", barcode="869000000001", shelf_number=2))

        with self.assertRaises(DuplicateBarcodeError):
            store.add_shelf(shelf_two)
        with self.assertRaises(ItemNotFoundError):
            store.get_shelf(2)

    def test_supermarket_null_guards_setters_and_missing_shelf(self) -> None:
        missing: Any = None
        bad_specs: list[Any] = [
            missing,
            SupermarketSpec("", "Store", "City", Dimensions(10.0, 10.0)),
            SupermarketSpec("s1", missing, "City", Dimensions(10.0, 10.0)),
            SupermarketSpec("s1", "Store", "   ", Dimensions(10.0, 10.0)),
            SupermarketSpec("s1", "Store", "City", missing),
        ]
        for spec in bad_specs:
            with self.subTest(spec=spec), self.assertRaises(ValidationError):
                Supermarket(spec)

        store = make_supermarket()
        store.name = "  Updated Market  "
        store.location = "  Ankara  "
        self.assertEqual(store.name, "Updated Market")
        self.assertEqual(store.location, "Ankara")

        store.add_shelf(make_shelf(1))
        with self.assertRaises(ValidationError):
            store.add_shelf(missing)
        with self.assertRaises(ValidationError):
            store.add_product(missing)
        with self.assertRaises(ValidationError):
            store.update_shelf_rect(1, missing)
        for field, value in [("name", ""), ("location", missing), ("size", missing)]:
            with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                setattr(store, field, value)

        with self.assertRaises(ItemNotFoundError):
            store.add_product(make_product(shelf_number=99))
        with self.assertRaises(ItemNotFoundError):
            store.remove_shelf(99)

    def test_update_product_atomic_move_and_barcode_rollback(self) -> None:
        store = make_supermarket()
        store.add_shelf(make_shelf(1, FloorRect(0.0, 0.0, 2.0, 1.0)))
        store.add_shelf(make_shelf(2, FloorRect(3.0, 0.0, 2.0, 1.0)))
        store.add_product(make_product("p1", barcode="869000000001", shelf_number=1))
        store.add_product(make_product("p2", barcode="869000000002", shelf_number=2))

        with self.assertRaises(DuplicateBarcodeError):
            store.update_product("p1", ProductUpdateSpec(barcode="869000000002"))
        self.assertEqual(store.find_product_by_id("p1").barcode, "869000000001")

        with self.assertRaises(ItemNotFoundError):
            store.update_product("p1", ProductUpdateSpec(shelf_number=99))
        self.assertTrue(store.get_shelf(1).has_products())

        moved = store.update_product(
            "p1",
            ProductUpdateSpec(
                name="Moved Milk",
                barcode="869000000009",
                shelf_number=2,
                pos_x=0.2,
                pos_y=0.85,
            ),
        )
        self.assertEqual(moved.shelf_number, 2)
        self.assertEqual(moved.pos_x, 0.2)
        self.assertEqual(moved.pos_y, 0.85)
        self.assertFalse(store.get_shelf(1).has_products())
        self.assertTrue(store.has_barcode("869000000009"))
        self.assertFalse(store.has_barcode("869000000001"))

        updated_same_shelf = store.update_product("p1", ProductUpdateSpec(pos_y=0.15))
        self.assertEqual(updated_same_shelf.pos_x, 0.2)
        self.assertEqual(updated_same_shelf.pos_y, 0.15)
        self.assertFalse(updated_same_shelf.is_front_row())

    def test_geometry_value_object_limits_and_invalid_types(self) -> None:
        bad_num: Any = True
        for bad_val in (bad_num, float("nan"), float("inf"), -0.1):
            with self.subTest(bad_val=bad_val), self.assertRaises(ValidationError):
                Position(bad_val, 0.0)
        for bad_dim in (0.0, bad_num, float("nan"), -1.0):
            with self.subTest(bad_dim=bad_dim), self.assertRaises(ValidationError):
                Dimensions(bad_dim, 1.0)
