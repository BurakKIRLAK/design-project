"""Shared validation and formatting helpers."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime

from app.constants import (
    BARCODE_PATTERN,
    DATE_FORMAT,
    ERR_INVALID_BARCODE,
    ERR_INVALID_DATE,
    ERR_INVALID_FIXTURE_OPEN_SIDE,
    ERR_INVALID_FIXTURE_TYPE,
    ERR_INVALID_GRID_STEP,
    ERR_INVALID_SHELF_COLOR,
    ERR_INVALID_SHELF_ICON,
    ERR_INVALID_SHELF_ROTATION,
    ERR_INVALID_SHELF_SHAPE,
    ERR_INVALID_SHELF_TYPE,
    ERR_INVALID_TYPE,
    ERR_NUMBER_RANGE,
    ERR_REQUIRED_TEXT,
    ERR_TEXT_LENGTH,
    GRID_SNAP_STEP_M,
    ISO_DATE_PATTERN,
    MAX_BARCODE_LENGTH,
    MAX_ID_LENGTH,
    MAX_LABEL_LENGTH,
    MAX_PRODUCT_POS,
    MAX_SHELF_NUMBER,
    MIN_BARCODE_LENGTH,
    MIN_PRODUCT_POS,
    MIN_SHELF_NUMBER,
    MIN_TEXT_LENGTH,
    VALID_FIXTURE_OPEN_SIDES,
    VALID_FIXTURE_TYPES,
    VALID_SHELF_COLORS,
    VALID_SHELF_ICONS,
    VALID_SHELF_ROTATIONS,
    VALID_SHELF_SHAPES,
    VALID_SHELF_TYPES,
)
from app.exceptions import ValidationError

_ISO_DATE_REGEX = re.compile(ISO_DATE_PATTERN)
_BARCODE_REGEX = re.compile(BARCODE_PATTERN)


@dataclass(frozen=True)
class TextLimits:
    """Length bounds for text validation."""

    min_length: int
    max_length: int


@dataclass(frozen=True)
class NumericBounds:
    """Inclusive range for numeric validation."""

    min_value: float
    max_value: float


def validate_text(value: object, field_name: str, limits: TextLimits) -> str:
    """Validate stripped string within length bounds."""
    if not isinstance(value, str):
        raise ValidationError(ERR_INVALID_TYPE.format(field=field_name, expected="string"))

    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(ERR_REQUIRED_TEXT.format(field=field_name))

    if not (limits.min_length <= len(cleaned) <= limits.max_length):
        raise ValidationError(
            ERR_TEXT_LENGTH.format(
                field=field_name,
                min_len=limits.min_length,
                max_len=limits.max_length,
            )
        )
    return cleaned


def validate_number_in_range(value: object, field_name: str, bounds: NumericBounds) -> float:
    """Validate finite number inside inclusive bounds."""
    # Reject bool since bool subclasses int.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(ERR_INVALID_TYPE.format(field=field_name, expected="number"))

    number = float(value)
    if math.isnan(number) or math.isinf(number):
        raise ValidationError(ERR_INVALID_TYPE.format(field=field_name, expected="finite number"))

    if not (bounds.min_value <= number <= bounds.max_value):
        raise ValidationError(
            ERR_NUMBER_RANGE.format(
                field=field_name,
                min_val=bounds.min_value,
                max_val=bounds.max_value,
            )
        )
    return number


def validate_int_in_range(value: object, field_name: str, bounds: NumericBounds) -> int:
    """Validate integer inside inclusive bounds."""
    # Reject bool since bool subclasses int.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(ERR_INVALID_TYPE.format(field=field_name, expected="integer"))

    if not (bounds.min_value <= value <= bounds.max_value):
        raise ValidationError(
            ERR_NUMBER_RANGE.format(
                field=field_name,
                min_val=int(bounds.min_value),
                max_val=int(bounds.max_value),
            )
        )
    return value


def parse_iso_date(raw_date: object) -> date:
    """Parse strict YYYY-MM-DD string or date."""
    if isinstance(raw_date, datetime):
        raise ValidationError(ERR_INVALID_DATE.format(value=str(raw_date)))
    if isinstance(raw_date, date):
        return raw_date
    if not isinstance(raw_date, str):
        raise ValidationError(
            ERR_INVALID_TYPE.format(field="expiration_date", expected="date string")
        )

    cleaned = raw_date.strip()
    if not _ISO_DATE_REGEX.match(cleaned):
        raise ValidationError(ERR_INVALID_DATE.format(value=cleaned))

    try:
        return datetime.strptime(cleaned, DATE_FORMAT).date()
    except ValueError as err:
        raise ValidationError(ERR_INVALID_DATE.format(value=cleaned)) from err


def format_iso_date(target_date: date) -> str:
    """Format date object as YYYY-MM-DD."""
    if isinstance(target_date, datetime) or not isinstance(target_date, date):
        raise ValidationError(ERR_INVALID_TYPE.format(field="date", expected="date"))
    return target_date.strftime(DATE_FORMAT)


def normalize_barcode(raw_barcode: object) -> str:
    """Strip whitespace and validate numeric barcode."""
    if not isinstance(raw_barcode, str):
        raise ValidationError(ERR_INVALID_TYPE.format(field="barcode", expected="string"))

    cleaned = raw_barcode.strip()
    if not _BARCODE_REGEX.match(cleaned) or not (
        MIN_BARCODE_LENGTH <= len(cleaned) <= MAX_BARCODE_LENGTH
    ):
        raise ValidationError(ERR_INVALID_BARCODE.format(value=cleaned))
    return cleaned


def validate_shelf_number(value: object) -> int:
    """Validate shelf number within bounds."""
    return validate_int_in_range(
        value,
        "shelf_number",
        NumericBounds(MIN_SHELF_NUMBER, MAX_SHELF_NUMBER),
    )


def validate_shelf_shape(value: object) -> str:
    """Validate supported shelf geometry shape."""
    cleaned = validate_text(value, "shape", TextLimits(MIN_TEXT_LENGTH, MAX_ID_LENGTH))
    if cleaned not in VALID_SHELF_SHAPES:
        raise ValidationError(ERR_INVALID_SHELF_SHAPE.format(value=cleaned))
    return cleaned


def validate_shelf_rotation(value: object) -> int:
    """Validate allowed shelf rotation angle."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(ERR_INVALID_TYPE.format(field="rotation", expected="integer"))
    if value not in VALID_SHELF_ROTATIONS:
        raise ValidationError(ERR_INVALID_SHELF_ROTATION.format(value=value))
    return value


def _validate_enum_text(value: object, field: str, allowed: tuple[str, ...], err_tmpl: str) -> str:
    cleaned = validate_text(value, field, TextLimits(MIN_TEXT_LENGTH, MAX_ID_LENGTH))
    if cleaned not in allowed:
        raise ValidationError(err_tmpl.format(value=cleaned))
    return cleaned


def validate_shelf_type(value: object) -> str:
    """Validate supported shelf type."""
    return _validate_enum_text(value, "shelf_type", VALID_SHELF_TYPES, ERR_INVALID_SHELF_TYPE)


def validate_shelf_color(value: object) -> str:
    """Validate expiry-safe shelf color."""
    return _validate_enum_text(value, "color", VALID_SHELF_COLORS, ERR_INVALID_SHELF_COLOR)


def validate_shelf_icon(value: object) -> str:
    """Validate supported shelf icon."""
    return _validate_enum_text(value, "icon", VALID_SHELF_ICONS, ERR_INVALID_SHELF_ICON)


def validate_fixture_type(value: object) -> str:
    """Validate supported store fixture type."""
    return _validate_enum_text(value, "fixture_type", VALID_FIXTURE_TYPES, ERR_INVALID_FIXTURE_TYPE)


def validate_fixture_open_side(value: object) -> str:
    """Validate fixture door opening side."""
    return _validate_enum_text(
        value, "open_side", VALID_FIXTURE_OPEN_SIDES, ERR_INVALID_FIXTURE_OPEN_SIDE
    )


def validate_optional_label(value: object, field_name: str = "label") -> str:
    """Validate optional stripped label text."""
    if not isinstance(value, str):
        raise ValidationError(ERR_INVALID_TYPE.format(field=field_name, expected="string"))
    cleaned = value.strip()
    if len(cleaned) > MAX_LABEL_LENGTH:
        raise ValidationError(
            ERR_TEXT_LENGTH.format(field=field_name, min_len=0, max_len=MAX_LABEL_LENGTH)
        )
    return cleaned


def validate_unit_position(value: object, field_name: str = "position") -> float:
    """Validate normalized shelf position [0..1]."""
    return validate_number_in_range(
        value,
        field_name,
        NumericBounds(MIN_PRODUCT_POS, MAX_PRODUCT_POS),
    )


def snap_to_grid(value: float, step: float = GRID_SNAP_STEP_M) -> float:
    """Round coordinate to nearest grid step."""
    if step <= 0:
        raise ValidationError(ERR_INVALID_GRID_STEP)
    # Round to 6 decimals to avoid binary float drift.
    return round(round(value / step) * step, 6)
