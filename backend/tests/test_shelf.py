"""Unit tests for Shelf model."""

from __future__ import annotations

import unittest
from typing import Any

from app.constants import (
    DEFAULT_SHELF_COLOR,
    DEFAULT_SHELF_ICON,
    DEFAULT_SHELF_ROTATION,
    DEFAULT_SHELF_SHAPE,
    DEFAULT_SHELF_TYPE,
    MAX_LABEL_LENGTH,
    MAX_SHELF_HEIGHT_M,
    MAX_SHELF_NUMBER,
    MAX_SHELF_WIDTH_M,
    MIN_SHELF_HEIGHT_M,
    MIN_SHELF_NUMBER,
    MIN_SHELF_WIDTH_M,
    VALID_SHELF_COLORS,
    VALID_SHELF_ICONS,
    VALID_SHELF_ROTATIONS,
    VALID_SHELF_SHAPES,
    VALID_SHELF_TYPES,
)
from app.exceptions import DuplicateBarcodeError, ItemNotFoundError, ValidationError
from app.models import FloorRect, Shelf, ShelfSpec
from tests.helpers import make_product, make_shelf


class TestShelf(unittest.TestCase):
    def test_shelf_size_limits(self) -> None:
        min_shelf = make_shelf(rect=FloorRect(0.0, 0.0, MIN_SHELF_WIDTH_M, MIN_SHELF_HEIGHT_M))
        max_shelf = make_shelf(rect=FloorRect(0.0, 0.0, MAX_SHELF_WIDTH_M, MAX_SHELF_HEIGHT_M))
        self.assertEqual(min_shelf.width, MIN_SHELF_WIDTH_M)
        self.assertEqual(max_shelf.height, MAX_SHELF_HEIGHT_M)

        invalid_rects = [
            (0.0, 0.0, MIN_SHELF_WIDTH_M - 0.1, 1.0),
            (0.0, 0.0, MAX_SHELF_WIDTH_M + 0.1, 1.0),
            (0.0, 0.0, 1.0, MIN_SHELF_HEIGHT_M - 0.1),
            (0.0, 0.0, 1.0, MAX_SHELF_HEIGHT_M + 0.1),
            (-0.5, 0.0, 1.0, 1.0),
            (0.0, -0.5, 1.0, 1.0),
        ]
        for x, y, width, height in invalid_rects:
            with (
                self.subTest(x=x, y=y, width=width, height=height),
                self.assertRaises(ValidationError),
            ):
                Shelf(ShelfSpec(1, "A1", FloorRect(x, y, width, height)))

    def test_shelf_overlap_and_touching_edges(self) -> None:
        base_shelf = make_shelf(1, FloorRect(2.0, 2.0, 2.0, 2.0))
        touching_right = make_shelf(2, FloorRect(4.0, 2.0, 2.0, 2.0))
        touching_bottom = make_shelf(3, FloorRect(2.0, 4.0, 2.0, 2.0))
        overlapping = make_shelf(4, FloorRect(3.5, 3.5, 2.0, 2.0))

        self.assertFalse(base_shelf.overlaps_with(touching_right))
        self.assertFalse(base_shelf.overlaps_with(touching_bottom))
        self.assertTrue(base_shelf.overlaps_with(overlapping))

    def test_shelf_product_operations(self) -> None:
        shelf = make_shelf(1)
        product = make_product(product_id="p1", barcode="12345678", shelf_number=1)
        shelf.add_product(product)

        self.assertTrue(shelf.has_products())
        self.assertTrue(shelf.has_barcode("12345678"))

        with self.assertRaises(DuplicateBarcodeError):
            shelf.add_product(make_product(product_id="p2", barcode="12345678", shelf_number=1))

        with self.assertRaises(ValidationError):
            shelf.add_product(make_product(product_id="p3", barcode="87654321", shelf_number=2))

        removed = shelf.remove_product_by_id("p1")
        self.assertEqual(removed.product_id, "p1")
        self.assertFalse(shelf.has_products())

        with self.assertRaises(ItemNotFoundError):
            shelf.remove_product_by_id("missing")

    def test_invalid_shelf_inputs_and_null_guards(self) -> None:
        missing: Any = None
        valid_rect = FloorRect(0.0, 0.0, 2.0, 1.0)
        bad_specs: list[Any] = [
            missing,
            ShelfSpec(MIN_SHELF_NUMBER - 1, "A1", valid_rect),
            ShelfSpec(MAX_SHELF_NUMBER + 1, "A1", valid_rect),
            ShelfSpec(1, "", valid_rect),
            ShelfSpec(1, "a" * (MAX_LABEL_LENGTH + 1), valid_rect),
            ShelfSpec(1, missing, valid_rect),
            ShelfSpec(1, "A1", missing),
        ]
        for spec in bad_specs:
            with self.subTest(spec=spec), self.assertRaises(ValidationError):
                Shelf(spec)

        shelf = make_shelf(1)
        with self.assertRaises(ValidationError):
            shelf.add_product(missing)
        with self.assertRaises(ValidationError):
            shelf.overlaps_with(missing)
        with self.assertRaises(ValidationError):
            shelf.fits_within(missing)
        for field, value in [
            ("label", "   "),
            ("rect", missing),
            ("shape", "hexagon"),
            ("rotation", 45),
            ("rotation", True),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                setattr(shelf, field, value)

    def test_shelf_shape_and_rotation_validation(self) -> None:
        default_shelf = make_shelf(1)
        self.assertEqual(default_shelf.shape, DEFAULT_SHELF_SHAPE)
        self.assertEqual(default_shelf.rotation, DEFAULT_SHELF_ROTATION)

        for shape in VALID_SHELF_SHAPES:
            for rotation in VALID_SHELF_ROTATIONS:
                with self.subTest(shape=shape, rotation=rotation):
                    shelf = make_shelf(1, shape=shape, rotation=rotation)
                    self.assertEqual(shelf.shape, shape)
                    self.assertEqual(shelf.rotation, rotation)

        default_shelf.shape = "capsule"
        default_shelf.rotation = 180
        self.assertEqual(default_shelf.shape, "capsule")
        self.assertEqual(default_shelf.rotation, 180)

        missing: Any = None
        bad_shapes: list[Any] = ["", "diamond", missing, 123]
        for bad_shape in bad_shapes:
            with self.subTest(bad_shape=bad_shape), self.assertRaises(ValidationError):
                make_shelf(1, shape=bad_shape)

        bad_rotations: list[Any] = [-90, 45, 360, True, False, missing, "90"]
        for bad_rot in bad_rotations:
            with self.subTest(bad_rot=bad_rot), self.assertRaises(ValidationError):
                make_shelf(1, rotation=bad_rot)

    def test_shelf_type_color_icon_validation(self) -> None:
        shelf = make_shelf(1)
        self.assertEqual(shelf.shelf_type, DEFAULT_SHELF_TYPE)
        self.assertEqual(shelf.color, DEFAULT_SHELF_COLOR)
        self.assertEqual(shelf.icon, DEFAULT_SHELF_ICON)

        for shelf_type in VALID_SHELF_TYPES:
            for color in VALID_SHELF_COLORS:
                for icon in VALID_SHELF_ICONS:
                    with self.subTest(shelf_type=shelf_type, color=color, icon=icon):
                        styled = make_shelf(1, shelf_type=shelf_type, color=color, icon=icon)
                        self.assertEqual(styled.shelf_type, shelf_type)
                        self.assertEqual(styled.color, color)
                        self.assertEqual(styled.icon, icon)

        missing: Any = None
        for bad_color in ("yellow", "red", "amber", "crimson", "orange", "", missing):
            with self.subTest(bad_color=bad_color), self.assertRaises(ValidationError):
                make_shelf(1, color=bad_color)
            with self.subTest(setter_color=bad_color), self.assertRaises(ValidationError):
                shelf.color = bad_color

        for bad_type in ("freezer_unknown", "", missing):
            with self.subTest(bad_type=bad_type), self.assertRaises(ValidationError):
                make_shelf(1, shelf_type=bad_type)

        for bad_icon in ("flame", "", missing):
            with self.subTest(bad_icon=bad_icon), self.assertRaises(ValidationError):
                make_shelf(1, icon=bad_icon)
