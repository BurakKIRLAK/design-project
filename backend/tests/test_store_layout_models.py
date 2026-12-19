"""Unit tests for Phase 7 fixtures, templates, batch layout, and cloning."""

from __future__ import annotations

import unittest
from typing import Any

from app.constants import (
    FIXTURE_TYPE_CHECKOUT,
    FIXTURE_TYPE_FIRE_EXIT,
    FIXTURE_TYPE_SLIDING_DOOR,
    FIXTURE_TYPE_STORAGE_ZONE,
    FIXTURE_TYPE_SWING_DOOR,
    OPEN_SIDE_NONE,
    OPEN_SIDE_RIGHT,
)
from app.exceptions import (
    BoundaryError,
    DuplicateBarcodeError,
    DuplicateFixtureError,
    ItemNotFoundError,
    OverlapError,
    ValidationError,
)
from app.models import (
    Dimensions,
    FixtureUpdateSpec,
    FloorRect,
    ShelfLayoutItemSpec,
    ShelfTemplate,
    ShelfTemplateSpec,
    StoreFixture,
    StoreFixtureSpec,
)
from tests.helpers import make_fixture, make_product, make_shelf, make_supermarket, make_template


class TestPhase7Models(unittest.TestCase):
    def test_fixture_validation_and_solid_vs_storage_rules(self) -> None:
        store = make_supermarket(width=20.0, height=14.0)
        checkout = make_fixture(
            "f-chk",
            fixture_type=FIXTURE_TYPE_CHECKOUT,
            rect=FloorRect(8.0, 10.0, 4.0, 2.0),
        )
        storage = make_fixture(
            "f-stg",
            fixture_type=FIXTURE_TYPE_STORAGE_ZONE,
            rect=FloorRect(1.0, 1.0, 6.0, 4.0),
        )
        sliding = make_fixture(
            "f-sld",
            fixture_type=FIXTURE_TYPE_SLIDING_DOOR,
            rect=FloorRect(2.0, 13.5, 2.0, 0.5),
            rotation=180,
            open_side=OPEN_SIDE_RIGHT,
        )
        store.add_fixture(checkout)
        store.add_fixture(storage)
        store.add_fixture(sliding)

        # Shelves are allowed inside storage_zone and blocked by solid checkout/door bodies.
        inside_storage = make_shelf(1, FloorRect(2.0, 2.0, 2.0, 1.5))
        store.add_shelf(inside_storage)
        self.assertEqual(len(store.get_all_products()), 0)

        with self.assertRaises(OverlapError):
            store.add_shelf(make_shelf(2, FloorRect(9.0, 9.5, 2.0, 1.5)))
        with self.assertRaises(OverlapError):
            store.add_shelf(make_shelf(3, FloorRect(2.5, 13.0, 2.0, 1.0)))

        # Store shrinking blocked if it excludes a fixture.
        with self.assertRaises(BoundaryError):
            store.size = Dimensions(10.0, 14.0)

        # Updating fixture onto existing shelf is blocked atomically.
        with self.assertRaises(OverlapError):
            store.update_fixture("f-chk", FixtureUpdateSpec(rect=FloorRect(2.0, 2.0, 2.0, 1.0)))
        self.assertEqual(store.get_fixture("f-chk").x, 8.0)

        with self.assertRaises(DuplicateFixtureError):
            store.add_fixture(make_fixture("f-chk", rect=FloorRect(14.0, 1.0, 2.0, 1.0)))

    def test_fire_exit_blocks_clearance_while_swing_door_warns(self) -> None:
        store = make_supermarket(width=20.0, height=14.0)
        # Fire exit at top wall (x=4..6, y=0..0.5), rotation=0 => clearance x=4..6, y=0.5..2.5.
        fire_exit = make_fixture(
            "f-fire",
            fixture_type=FIXTURE_TYPE_FIRE_EXIT,
            rect=FloorRect(4.0, 0.0, 2.0, 0.5),
            label="Emergency",
            rotation=0,
        )
        # Normal swing door at bottom wall (x=10..12, y=13.5..14), rotation=180 => clearance y=11.5..13.5.
        swing_door = make_fixture(
            "f-door",
            fixture_type=FIXTURE_TYPE_SWING_DOOR,
            rect=FloorRect(10.0, 13.5, 2.0, 0.5),
            label="Main Entry",
            rotation=180,
        )
        store.add_fixture(fire_exit)
        store.add_fixture(swing_door)

        with self.assertRaises(OverlapError):
            store.add_shelf(make_shelf(1, FloorRect(4.0, 1.0, 2.0, 1.0)))

        # Swing door clearance allows placement and emits soft warning.
        store.add_shelf(make_shelf(2, FloorRect(10.0, 12.0, 2.0, 1.0)))
        warnings = store.get_shelf_warnings(2)
        self.assertEqual(len(warnings), 1)
        self.assertIn("Main Entry", warnings[0])

        # Verify fire exit clearance across 90 and 270 degree rotations.
        store.add_fixture(
            make_fixture(
                "f-fire-right",
                fixture_type=FIXTURE_TYPE_FIRE_EXIT,
                rect=FloorRect(19.5, 5.0, 0.5, 2.0),
                rotation=90,
            )
        )
        with self.assertRaises(OverlapError):
            store.add_shelf(make_shelf(3, FloorRect(18.0, 5.5, 1.0, 1.0)))

        store.add_fixture(
            make_fixture(
                "f-fire-left",
                fixture_type=FIXTURE_TYPE_FIRE_EXIT,
                rect=FloorRect(0.0, 5.0, 0.5, 2.0),
                rotation=270,
            )
        )
        with self.assertRaises(OverlapError):
            store.add_shelf(make_shelf(4, FloorRect(1.0, 5.5, 1.0, 1.0)))

    def test_batch_shelf_layout_atomic_swap_and_rollback(self) -> None:
        store = make_supermarket(width=15.0, height=10.0)
        store.add_shelf(make_shelf(1, FloorRect(1.0, 1.0, 2.0, 1.5)))
        store.add_shelf(make_shelf(2, FloorRect(4.0, 1.0, 2.0, 1.5)))
        store.add_fixture(
            make_fixture(
                "f-chk",
                fixture_type=FIXTURE_TYPE_CHECKOUT,
                rect=FloorRect(10.0, 7.0, 3.0, 2.0),
                open_side=OPEN_SIDE_NONE,
            )
        )

        # Swap Shelf 1 and Shelf 2 atomically.
        updated = store.apply_batch_shelf_layout(
            [
                ShelfLayoutItemSpec(1, FloorRect(4.0, 1.0, 2.0, 1.5), rotation=90),
                ShelfLayoutItemSpec(2, FloorRect(1.0, 1.0, 2.0, 1.5), rotation=180),
            ]
        )
        self.assertEqual(len(updated), 2)
        self.assertEqual(store.get_shelf(1).x, 4.0)
        self.assertEqual(store.get_shelf(1).rotation, 90)
        self.assertEqual(store.get_shelf(2).x, 1.0)
        self.assertEqual(store.get_shelf(2).rotation, 180)

        # Roll back all changes if second item hits solid fixture or bounds.
        with self.assertRaises(OverlapError):
            store.apply_batch_shelf_layout(
                [
                    ShelfLayoutItemSpec(1, FloorRect(6.0, 3.0, 2.0, 1.5)),
                    ShelfLayoutItemSpec(2, FloorRect(10.5, 7.5, 2.0, 1.5)),
                ]
            )
        self.assertEqual(store.get_shelf(1).x, 4.0)
        self.assertEqual(store.get_shelf(2).x, 1.0)

        with self.assertRaises(BoundaryError):
            store.apply_batch_shelf_layout(
                [
                    ShelfLayoutItemSpec(1, FloorRect(6.0, 3.0, 2.0, 1.5)),
                    ShelfLayoutItemSpec(2, FloorRect(14.0, 1.0, 2.0, 1.5)),
                ]
            )
        self.assertEqual(store.get_shelf(1).x, 4.0)

        store.add_shelf(make_shelf(3, FloorRect(7.0, 1.0, 2.0, 1.5)))
        with self.assertRaises(OverlapError):
            store.apply_batch_shelf_layout(
                [
                    ShelfLayoutItemSpec(1, FloorRect(4.0, 3.0, 2.0, 1.5), rotation=270),
                    ShelfLayoutItemSpec(2, FloorRect(6.5, 1.0, 2.0, 1.5)),
                ]
            )
        self.assertEqual(store.get_shelf(1).y, 1.0)
        self.assertEqual(store.get_shelf(1).rotation, 90)

        with self.assertRaises(ValidationError):
            store.apply_batch_shelf_layout(
                [
                    ShelfLayoutItemSpec(1, FloorRect(1.0, 4.0, 2.0, 1.5)),
                    ShelfLayoutItemSpec(1, FloorRect(4.0, 4.0, 2.0, 1.5)),
                ]
            )
        with self.assertRaises(ItemNotFoundError):
            store.apply_batch_shelf_layout([ShelfLayoutItemSpec(99, FloorRect(1.0, 4.0, 2.0, 1.5))])

    def test_clone_for_store_with_and_without_products(self) -> None:
        store = make_supermarket(supermarket_id="orig", width=16.0, height=12.0)
        store.add_shelf(
            make_shelf(
                1,
                FloorRect(1.0, 1.0, 3.0, 1.5),
                shelf_type="island_fridge",
                color="sky",
                icon="bottle",
            )
        )
        store.add_fixture(
            make_fixture(
                "f1", fixture_type=FIXTURE_TYPE_CHECKOUT, rect=FloorRect(8.0, 8.0, 3.0, 1.5)
            )
        )
        store.add_product(make_product("p1", barcode="8690123456789", shelf_number=1))

        seq = 0

        def _gen_id() -> str:
            nonlocal seq
            seq += 1
            return f"id-{seq}"

        full_clone = store.clone_for_store("copy-full", "Full Copy", "Izmir", True, _gen_id)
        self.assertEqual(len(full_clone.shelves), 1)
        self.assertEqual(full_clone.get_shelf(1).color, "sky")
        self.assertEqual(len(full_clone.fixtures), 1)
        self.assertNotEqual(full_clone.fixtures[0].fixture_id, "f1")
        self.assertEqual(len(full_clone.get_all_products()), 1)
        self.assertNotEqual(full_clone.get_all_products()[0].product_id, "p1")
        self.assertEqual(full_clone.get_all_products()[0].barcode, "8690123456789")

        with self.assertRaises(DuplicateBarcodeError):
            full_clone.add_product(make_product("p-dup", barcode="8690123456789", shelf_number=1))
        cloned_prod = full_clone.get_all_products()[0]
        full_clone.remove_product(cloned_prod.product_id)
        self.assertTrue(store.has_barcode("8690123456789"))

        layout_clone = store.clone_for_store("copy-layout", "Layout Only", "Bursa", False, _gen_id)
        self.assertEqual(len(layout_clone.shelves), 1)
        self.assertEqual(len(layout_clone.fixtures), 1)
        self.assertEqual(len(layout_clone.get_all_products()), 0)

    def test_fixture_and_template_invalid_inputs(self) -> None:
        missing: Any = None
        for bad_fix in [
            missing,
            StoreFixtureSpec("", FIXTURE_TYPE_CHECKOUT, FloorRect(0, 0, 1, 1)),
            StoreFixtureSpec("f1", "escalator", FloorRect(0, 0, 1, 1)),
            StoreFixtureSpec("f1", FIXTURE_TYPE_CHECKOUT, FloorRect(0, 0, 0.2, 1)),
            StoreFixtureSpec("f1", FIXTURE_TYPE_CHECKOUT, FloorRect(0, 0, 1, 1), open_side="up"),
        ]:
            with self.subTest(bad_fix=bad_fix), self.assertRaises(ValidationError):
                StoreFixture(bad_fix)

        tpl = make_template()
        tpl.name = "Updated Preset"
        self.assertEqual(tpl.name, "Updated Preset")

        for bad_tpl in [
            missing,
            ShelfTemplateSpec("t1", "", 2.0, 1.0),
            ShelfTemplateSpec("t1", "Bad", 0.2, 1.0),
            ShelfTemplateSpec("t1", "Bad", 2.0, 1.0, color="yellow"),
        ]:
            with self.subTest(bad_tpl=bad_tpl), self.assertRaises(ValidationError):
                ShelfTemplate(bad_tpl)
