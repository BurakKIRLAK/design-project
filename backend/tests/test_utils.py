"""Unit tests for shared utils."""

from __future__ import annotations

import unittest
from datetime import date, datetime

from app.exceptions import ValidationError
from app.utils import (
	NumericBounds,
	TextLimits,
	format_iso_date,
	normalize_barcode,
	parse_iso_date,
	snap_to_grid,
	validate_int_in_range,
	validate_number_in_range,
	validate_text,
)


class TestUtils(unittest.TestCase):
	def test_parse_iso_date_valid(self) -> None:
		cases = [
			("2026-12-14", date(2026, 12, 14)),
			(" 2026-01-05 ", date(2026, 1, 5)),
			(date(2026, 6, 1), date(2026, 6, 1)),
		]
		for raw_value, expected in cases:
			with self.subTest(raw_value=raw_value):
				self.assertEqual(parse_iso_date(raw_value), expected)

	def test_parse_iso_date_invalid(self) -> None:
		invalid_cases: list[object] = [
			None,
			"",
			"2026-1-5",
			"14-12-2026",
			"2026-02-30",
			"not-a-date",
			12345,
			datetime(2026, 12, 14),
		]
		for raw_value in invalid_cases:
			with self.subTest(raw_value=raw_value):
				with self.assertRaises(ValidationError):
					parse_iso_date(raw_value)

	def test_format_iso_date(self) -> None:
		self.assertEqual(format_iso_date(date(2026, 3, 9)), "2026-03-09")

	def test_normalize_barcode_cases(self) -> None:
		valid_cases = [
			("12345678", "12345678"),
			(" 86901234567890 ", "86901234567890"),
		]
		for raw_barcode, expected in valid_cases:
			with self.subTest(raw_barcode=raw_barcode):
				self.assertEqual(normalize_barcode(raw_barcode), expected)

		invalid_cases: list[object] = [None, "", "1234567", "123456789012345", "8690abc567", 86901234]
		for raw_barcode in invalid_cases:
			with self.subTest(raw_barcode=raw_barcode):
				with self.assertRaises(ValidationError):
					normalize_barcode(raw_barcode)

	def test_validate_text_rejects_empty_and_non_string(self) -> None:
		limits = TextLimits(1, 10)
		for bad_value in (None, "", "   ", "a" * 11, 123):
			with self.subTest(bad_value=bad_value):
				with self.assertRaises(ValidationError):
					validate_text(bad_value, "field", limits)

	def test_numeric_validation_rejects_bool_and_nan(self) -> None:
		bounds = NumericBounds(1, 10)
		for bad_value in (True, False, float("nan"), float("inf"), 0, 11):
			with self.subTest(bad_value=bad_value):
				with self.assertRaises(ValidationError):
					validate_number_in_range(bad_value, "num", bounds)

		with self.assertRaises(ValidationError):
			validate_int_in_range(True, "flag", bounds)

	def test_snap_to_grid(self) -> None:
		cases = [(0.0, 0.0), (1.24, 1.0), (1.26, 1.5), (3.75, 4.0)]
		for value, expected in cases:
			with self.subTest(value=value):
				self.assertEqual(snap_to_grid(value), expected)

		with self.assertRaises(ValidationError):
			snap_to_grid(1.0, step=0.0)