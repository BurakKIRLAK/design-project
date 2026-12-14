"""Unit tests for Product model."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from typing import Any
from unittest.mock import patch

from app.constants import (
    DEFAULT_PRODUCT_POS_X,
    DEFAULT_PRODUCT_POS_Y,
    EXPIRY_WARNING_DAYS,
    MAX_ID_LENGTH,
    MAX_NAME_LENGTH,
    MAX_SHELF_NUMBER,
)
from app.exceptions import ValidationError
from app.models import Product, ProductSpec
from tests.helpers import make_product


class TestProduct(unittest.TestCase):
    def test_create_valid_product_and_setters(self) -> None:
        product = make_product(expiration_date="2026-12-20")
        self.assertEqual(product.product_id, "prod-1")
        self.assertEqual(product.expiration_date, date(2026, 12, 20))

        product.name = "  Skim Milk  "
        product.barcode = " 12345678 "
        product.expiration_date = date(2027, 1, 1)
        product.shelf_number = MAX_SHELF_NUMBER
        self.assertEqual(product.name, "Skim Milk")
        self.assertEqual(product.barcode, "12345678")
        self.assertEqual(product.expiration_date, date(2027, 1, 1))
        self.assertEqual(product.shelf_number, MAX_SHELF_NUMBER)

    def test_expiry_calculations_with_reference_date(self) -> None:
        expiry = date(2026, 12, 14)
        product = make_product(expiration_date=expiry)
        cases = [
            (expiry + timedelta(days=1), -1, True, False),
            (expiry, 0, False, True),
            (expiry - timedelta(days=EXPIRY_WARNING_DAYS), EXPIRY_WARNING_DAYS, False, True),
            (
                expiry - timedelta(days=EXPIRY_WARNING_DAYS + 1),
                EXPIRY_WARNING_DAYS + 1,
                False,
                False,
            ),
        ]
        for ref_date, expected_days, expired, expiring_soon in cases:
            with self.subTest(ref_date=ref_date):
                self.assertEqual(product.days_until_expiry(ref_date), expected_days)
                self.assertEqual(product.is_expired(ref_date), expired)
                self.assertEqual(product.is_expiring_soon(ref_date), expiring_soon)

    def test_expiry_calculations_use_mocked_clock_when_omitted(self) -> None:
        product = make_product(expiration_date="2026-12-14")
        with patch("app.models.product.date") as mock_date:
            mock_date.today.return_value = date(2026, 12, 14)
            self.assertEqual(product.days_until_expiry(), 0)
            self.assertFalse(product.is_expired())
            self.assertTrue(product.is_expiring_soon())

            mock_date.today.return_value = date(2026, 12, 15)
            self.assertEqual(product.days_until_expiry(), -1)
            self.assertTrue(product.is_expired())
            self.assertFalse(product.is_expiring_soon())

    def test_invalid_product_inputs_raise_validation_error(self) -> None:
        missing: Any = None
        bad_specs: list[Any] = [
            missing,
            ProductSpec("", "Milk", "12345678", "2026-12-14", 1),
            ProductSpec(missing, "Milk", "12345678", "2026-12-14", 1),
            ProductSpec("p" * (MAX_ID_LENGTH + 1), "Milk", "12345678", "2026-12-14", 1),
            ProductSpec("p1", "   ", "12345678", "2026-12-14", 1),
            ProductSpec("p1", "m" * (MAX_NAME_LENGTH + 1), "12345678", "2026-12-14", 1),
            ProductSpec("p1", "Milk", "bad", "2026-12-14", 1),
            ProductSpec("p1", "Milk", missing, "2026-12-14", 1),
            ProductSpec("p1", "Milk", "12345678", "2026-99-99", 1),
            ProductSpec("p1", "Milk", "12345678", missing, 1),
            ProductSpec("p1", "Milk", "12345678", "2026-12-14", 0),
            ProductSpec("p1", "Milk", "12345678", "2026-12-14", MAX_SHELF_NUMBER + 1),
        ]
        for spec in bad_specs:
            with self.subTest(spec=spec), self.assertRaises(ValidationError):
                Product(spec)

    def test_product_relative_positions_and_front_row_check(self) -> None:
        default_product = make_product()
        self.assertEqual(default_product.pos_x, DEFAULT_PRODUCT_POS_X)
        self.assertEqual(default_product.pos_y, DEFAULT_PRODUCT_POS_Y)
        self.assertTrue(default_product.is_front_row())

        for pos_y, expected_front in [(0.0, False), (0.49, False), (0.5, True), (1.0, True)]:
            with self.subTest(pos_y=pos_y):
                item = make_product(pos_x=0.25, pos_y=pos_y)
                self.assertEqual(item.is_front_row(), expected_front)

        default_product.pos_x = 0.0
        default_product.pos_y = 0.2
        self.assertEqual(default_product.pos_x, 0.0)
        self.assertFalse(default_product.is_front_row())

        bad_num: Any = True
        missing: Any = None
        bad_positions: list[Any] = [
            -0.01,
            1.01,
            bad_num,
            float("nan"),
            float("inf"),
            missing,
            "0.5",
        ]
        for bad_pos in bad_positions:
            with self.subTest(bad_pos=bad_pos):
                with self.assertRaises(ValidationError):
                    Product(ProductSpec("p1", "Milk", "12345678", "2027-01-01", 1, pos_x=bad_pos))
                with self.assertRaises(ValidationError):
                    Product(ProductSpec("p1", "Milk", "12345678", "2027-01-01", 1, pos_y=bad_pos))

    def test_invalid_product_setters_raise_validation_error(self) -> None:
        product = make_product()
        missing: Any = None
        for field, value in [
            ("name", ""),
            ("name", missing),
            ("barcode", "123"),
            ("expiration_date", missing),
            ("shelf_number", 0),
            ("shelf_number", missing),
            ("pos_x", -0.1),
            ("pos_y", 1.1),
            ("pos_x", True),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                setattr(product, field, value)
