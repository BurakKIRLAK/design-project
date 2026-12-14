"""Product domain model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.constants import (
    DEFAULT_PRODUCT_POS_X,
    DEFAULT_PRODUCT_POS_Y,
    ERR_INVALID_TYPE,
    EXPIRY_WARNING_DAYS,
    MAX_ID_LENGTH,
    MAX_NAME_LENGTH,
    MAX_PRODUCT_POS,
    MAX_SHELF_NUMBER,
    MIN_PRODUCT_POS,
    MIN_SHELF_NUMBER,
    MIN_TEXT_LENGTH,
    PRODUCT_FRONT_ROW_THRESHOLD,
)
from app.exceptions import ValidationError
from app.utils import (
    NumericBounds,
    TextLimits,
    normalize_barcode,
    parse_iso_date,
    validate_int_in_range,
    validate_number_in_range,
    validate_text,
)


@dataclass(frozen=True)
class ProductSpec:
    """Parameter object for Product creation."""

    product_id: str
    name: str
    barcode: str
    expiration_date: str | date
    shelf_number: int
    pos_x: float = DEFAULT_PRODUCT_POS_X
    pos_y: float = DEFAULT_PRODUCT_POS_Y


class Product:
    """Represent a store product."""

    def __init__(self, spec: ProductSpec) -> None:
        """Initialize validated product instance."""
        if not isinstance(spec, ProductSpec):
            raise ValidationError(ERR_INVALID_TYPE.format(field="spec", expected="ProductSpec"))

        self._product_id = validate_text(
            spec.product_id,
            "product_id",
            TextLimits(MIN_TEXT_LENGTH, MAX_ID_LENGTH),
        )
        self._name = self._validate_name(spec.name)
        self._barcode = normalize_barcode(spec.barcode)
        self._expiration_date = parse_iso_date(spec.expiration_date)
        self._shelf_number = self._validate_shelf_number(spec.shelf_number)
        self._pos_x = self._validate_pos(spec.pos_x, "pos_x")
        self._pos_y = self._validate_pos(spec.pos_y, "pos_y")

    @property
    def product_id(self) -> str:
        """Return immutable product ID."""
        return self._product_id

    @property
    def name(self) -> str:
        """Return product display name."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Update validated product name."""
        self._name = self._validate_name(value)

    @property
    def barcode(self) -> str:
        """Return normalized barcode string."""
        return self._barcode

    @barcode.setter
    def barcode(self, value: str) -> None:
        """Update normalized barcode string."""
        self._barcode = normalize_barcode(value)

    @property
    def expiration_date(self) -> date:
        """Return expiration date."""
        return self._expiration_date

    @expiration_date.setter
    def expiration_date(self, value: str | date) -> None:
        """Update validated expiration date."""
        self._expiration_date = parse_iso_date(value)

    @property
    def shelf_number(self) -> int:
        """Return assigned shelf number."""
        return self._shelf_number

    @shelf_number.setter
    def shelf_number(self, value: int) -> None:
        """Update assigned shelf number."""
        self._shelf_number = self._validate_shelf_number(value)

    @property
    def pos_x(self) -> float:
        """Return relative horizontal shelf coordinate."""
        return self._pos_x

    @pos_x.setter
    def pos_x(self, value: float) -> None:
        """Update relative horizontal coordinate."""
        self._pos_x = self._validate_pos(value, "pos_x")

    @property
    def pos_y(self) -> float:
        """Return relative depth shelf coordinate."""
        return self._pos_y

    @pos_y.setter
    def pos_y(self, value: float) -> None:
        """Update relative depth coordinate."""
        self._pos_y = self._validate_pos(value, "pos_y")

    def is_front_row(self) -> bool:
        """Return True when placed at front."""
        return self._pos_y >= PRODUCT_FRONT_ROW_THRESHOLD

    def days_until_expiry(self, reference_date: date | None = None) -> int:
        """Calculate days until expiry."""
        ref_date = date.today() if reference_date is None else parse_iso_date(reference_date)
        return (self._expiration_date - ref_date).days

    def is_expired(self, reference_date: date | None = None) -> bool:
        """Return True when past expiry."""
        return self.days_until_expiry(reference_date) < 0

    def is_expiring_soon(self, reference_date: date | None = None) -> bool:
        """Return True within warning window."""
        remaining = self.days_until_expiry(reference_date)
        return 0 <= remaining <= EXPIRY_WARNING_DAYS

    def _validate_name(self, value: str) -> str:
        return validate_text(value, "name", TextLimits(MIN_TEXT_LENGTH, MAX_NAME_LENGTH))

    def _validate_shelf_number(self, value: int) -> int:
        return validate_int_in_range(
            value,
            "shelf_number",
            NumericBounds(MIN_SHELF_NUMBER, MAX_SHELF_NUMBER),
        )

    def _validate_pos(self, value: object, field_name: str) -> float:
        return validate_number_in_range(
            value,
            field_name,
            NumericBounds(MIN_PRODUCT_POS, MAX_PRODUCT_POS),
        )
