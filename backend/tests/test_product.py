"""Unit tests for Product model."""

from __future__ import annotations

import unittest
from datetime import date

from app.constants import EXPIRY_WARNING_DAYS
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
		product.shelf_number = 3
		self.assertEqual(product.name, "Skim Milk")
		self.assertEqual(product.barcode, "12345678")
		self.assertEqual(product.shelf_number, 3)

	def test_expiry_calculations_with_reference_date(self) -> None:
		product = make_product(expiration_date="2026-12-14")
		cases = [
			(date(2026, 12, 15), -1, True, False),
			(date(2026, 12, 14), 0, False, True),
			(date(2026, 12, 14 - EXPIRY_WARNING_DAYS), EXPIRY_WARNING_DAYS, False, True),
			(date(2026, 12, 14 - EXPIRY_WARNING_DAYS - 1), EXPIRY_WARNING_DAYS + 1, False, False),
		]
		for ref_date, expected_days, expired, expiring_soon in cases:
			with self.subTest(ref_date=ref_date):
				self.assertEqual(product.days_until_expiry(ref_date), expected_days)
				self.assertEqual(product.is_expired(ref_date), expired)
				self.assertEqual(product.is_expiring_soon(ref_date), expiring_soon)

	def test_invalid_product_inputs_raise_validation_error(self) -> None:
		bad_specs = [
			ProductSpec("", "Milk", "12345678", "2026-12-14", 1),
			ProductSpec("p1", "   ", "12345678", "2026-12-14", 1),
			ProductSpec("p1", "Milk", "bad", "2026-12-14", 1),
			ProductSpec("p1", "Milk", "12345678", "2026-99-99", 1),
			ProductSpec("p1", "Milk", "12345678", "2026-12-14", 0),
		]
		for spec in bad_specs:
			with self.subTest(spec=spec):
				with self.assertRaises(ValidationError):
					Product(spec)