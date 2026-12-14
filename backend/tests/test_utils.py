"""Unit tests for shared utils."""

from __future__ import annotations

import unittest
from datetime import date, datetime
from typing import Any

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
            with self.subTest(raw_value=raw_value), self.assertRaises(ValidationError):
                parse_iso_date(raw_value)

    def test_format_iso_date(self) -> None:
        self.assertEqual(format_iso_date(date(2026, 3, 9)), "2026-03-09")
        bad_dates: list[Any] = [None, "2026-03-09", datetime(2026, 3, 9)]
        for bad_date in bad_dates:
            with self.subTest(bad_date=bad_date), self.assertRaises(ValidationError):
                format_iso_date(bad_date)

    def test_normalize_barcode_cases(self) -> None:
        valid_cases = [
            ("12345678", "12345678"),
            (" 86901234567890 ", "86901234567890"),
        ]
        for raw_barcode, expected in valid_cases:
            with self.subTest(raw_barcode=raw_barcode):
                self.assertEqual(normalize_barcode(raw_barcode), expected)

        invalid_cases: list[object] = [
            None,
            "",
            "1234567",
            "123456789012345",
            "8690abc567",
            86901234,
        ]
        for bad_barcode in invalid_cases:
            with self.subTest(bad_barcode=bad_barcode), self.assertRaises(ValidationError):
                normalize_barcode(bad_barcode)

    def test_validate_text_boundaries_and_invalid_inputs(self) -> None:
        limits = TextLimits(1, 10)
        self.assertEqual(validate_text("a", "field", limits), "a")
        self.assertEqual(validate_text(" " + "a" * 10 + " ", "field", limits), "a" * 10)
        for bad_value in (None, "", "   ", "a" * 11, 123):
            with self.subTest(bad_value=bad_value), self.assertRaises(ValidationError):
                validate_text(bad_value, "field", limits)

    def test_numeric_validation_boundaries_and_invalid_inputs(self) -> None:
        bounds = NumericBounds(1, 10)
        self.assertEqual(validate_number_in_range(1, "num", bounds), 1.0)
        self.assertEqual(validate_number_in_range(10, "num", bounds), 10.0)
        self.assertEqual(validate_int_in_range(1, "flag", bounds), 1)
        self.assertEqual(validate_int_in_range(10, "flag", bounds), 10)

        for bad_value in (True, False, float("nan"), float("inf"), 0, 11):
            with self.subTest(bad_value=bad_value), self.assertRaises(ValidationError):
                validate_number_in_range(bad_value, "num", bounds)

        for bad_int in (True, 1.5, 0, 11):
            with self.subTest(bad_int=bad_int), self.assertRaises(ValidationError):
                validate_int_in_range(bad_int, "flag", bounds)

    def test_snap_to_grid(self) -> None:
        cases = [(0.0, 0.0), (1.24, 1.0), (1.26, 1.5), (3.75, 4.0)]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(snap_to_grid(value), expected)

        with self.assertRaises(ValidationError):
            snap_to_grid(1.0, step=0.0)
