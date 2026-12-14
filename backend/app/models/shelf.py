"""Shelf domain model."""

from __future__ import annotations

from dataclasses import dataclass

from app.constants import (
    DEFAULT_SHELF_ROTATION,
    DEFAULT_SHELF_SHAPE,
    ERR_DUPLICATE_BARCODE,
    ERR_INVALID_SHELF_ROTATION,
    ERR_INVALID_SHELF_SHAPE,
    ERR_INVALID_TYPE,
    ERR_ITEM_NOT_FOUND,
    ERR_SHELF_MISMATCH,
    MAX_ID_LENGTH,
    MAX_LABEL_LENGTH,
    MAX_SHELF_HEIGHT_M,
    MAX_SHELF_NUMBER,
    MAX_SHELF_WIDTH_M,
    MIN_SHELF_HEIGHT_M,
    MIN_SHELF_NUMBER,
    MIN_SHELF_WIDTH_M,
    MIN_TEXT_LENGTH,
    VALID_SHELF_ROTATIONS,
    VALID_SHELF_SHAPES,
)
from app.exceptions import DuplicateBarcodeError, ItemNotFoundError, ValidationError
from app.models.geometry import Dimensions, FloorRect
from app.models.product import Product
from app.utils import (
    NumericBounds,
    TextLimits,
    validate_int_in_range,
    validate_number_in_range,
    validate_text,
)


@dataclass(frozen=True)
class ShelfSpec:
    """Parameter object for Shelf creation."""

    shelf_number: int
    label: str
    rect: FloorRect
    shape: str = DEFAULT_SHELF_SHAPE
    rotation: int = DEFAULT_SHELF_ROTATION


class Shelf:
    """Represent a supermarket shelf."""

    def __init__(self, spec: ShelfSpec) -> None:
        """Initialize validated shelf instance."""
        if not isinstance(spec, ShelfSpec):
            raise ValidationError(ERR_INVALID_TYPE.format(field="spec", expected="ShelfSpec"))

        self._shelf_number = validate_int_in_range(
            spec.shelf_number,
            "shelf_number",
            NumericBounds(MIN_SHELF_NUMBER, MAX_SHELF_NUMBER),
        )
        self._label = self._validate_label(spec.label)
        self._rect = self._validate_rect(spec.rect)
        self._shape = self._validate_shape(spec.shape)
        self._rotation = self._validate_rotation(spec.rotation)
        self._products: list[Product] = []

    @property
    def shelf_number(self) -> int:
        """Return immutable shelf number."""
        return self._shelf_number

    @property
    def label(self) -> str:
        """Return shelf label."""
        return self._label

    @label.setter
    def label(self, value: str) -> None:
        """Update validated shelf label."""
        self._label = self._validate_label(value)

    @property
    def rect(self) -> FloorRect:
        """Return shelf floor rectangle."""
        return self._rect

    @rect.setter
    def rect(self, value: FloorRect) -> None:
        """Update validated shelf rectangle."""
        self._rect = self._validate_rect(value)

    @property
    def x(self) -> float:
        """Return shelf X position."""
        return self._rect.x

    @property
    def y(self) -> float:
        """Return shelf Y position."""
        return self._rect.y

    @property
    def width(self) -> float:
        """Return shelf width."""
        return self._rect.width

    @property
    def height(self) -> float:
        """Return shelf height."""
        return self._rect.height

    @property
    def shape(self) -> str:
        """Return shelf geometry shape."""
        return self._shape

    @shape.setter
    def shape(self, value: str) -> None:
        """Update validated shelf shape."""
        self._shape = self._validate_shape(value)

    @property
    def rotation(self) -> int:
        """Return shelf rotation angle."""
        return self._rotation

    @rotation.setter
    def rotation(self, value: int) -> None:
        """Update validated shelf rotation."""
        self._rotation = self._validate_rotation(value)

    @property
    def products(self) -> tuple[Product, ...]:
        """Return read-only product snapshot."""
        return tuple(self._products)

    def add_product(self, product: Product) -> None:
        """Attach product matching shelf number."""
        if not isinstance(product, Product):
            raise ValidationError(ERR_INVALID_TYPE.format(field="product", expected="Product"))

        if product.shelf_number != self._shelf_number:
            raise ValidationError(
                ERR_SHELF_MISMATCH.format(
                    product_shelf=product.shelf_number,
                    shelf_number=self._shelf_number,
                )
            )

        if self.has_barcode(product.barcode):
            raise DuplicateBarcodeError(ERR_DUPLICATE_BARCODE.format(barcode=product.barcode))

        self._products.append(product)

    def remove_product_by_id(self, product_id: str) -> Product:
        """Remove and return matching product."""
        for index, product in enumerate(self._products):
            if product.product_id == product_id:
                return self._products.pop(index)
        raise ItemNotFoundError(ERR_ITEM_NOT_FOUND.format(item="Product", identifier=product_id))

    def has_products(self) -> bool:
        """Return True when shelf holds products."""
        return bool(self._products)

    def has_barcode(self, barcode: str) -> bool:
        """Return True when barcode exists on shelf."""
        return any(product.barcode == barcode for product in self._products)

    def overlaps_with(self, other: Shelf) -> bool:
        """Return True when floor rectangles overlap."""
        if not isinstance(other, Shelf):
            raise ValidationError(ERR_INVALID_TYPE.format(field="other", expected="Shelf"))
        return self._rect.overlaps_with(other._rect)

    def fits_within(self, store_size: Dimensions) -> bool:
        """Return True when inside store dimensions."""
        if not isinstance(store_size, Dimensions):
            raise ValidationError(
                ERR_INVALID_TYPE.format(field="store_size", expected="Dimensions")
            )
        return self._rect.fits_within(store_size)

    def _validate_label(self, value: str) -> str:
        return validate_text(value, "label", TextLimits(MIN_TEXT_LENGTH, MAX_LABEL_LENGTH))

    def _validate_rect(self, value: FloorRect) -> FloorRect:
        if not isinstance(value, FloorRect):
            raise ValidationError(ERR_INVALID_TYPE.format(field="rect", expected="FloorRect"))
        validate_number_in_range(
            value.width,
            "shelf.width",
            NumericBounds(MIN_SHELF_WIDTH_M, MAX_SHELF_WIDTH_M),
        )
        validate_number_in_range(
            value.height,
            "shelf.height",
            NumericBounds(MIN_SHELF_HEIGHT_M, MAX_SHELF_HEIGHT_M),
        )
        return value

    def _validate_shape(self, value: object) -> str:
        cleaned = validate_text(value, "shape", TextLimits(MIN_TEXT_LENGTH, MAX_ID_LENGTH))
        if cleaned not in VALID_SHELF_SHAPES:
            raise ValidationError(ERR_INVALID_SHELF_SHAPE.format(value=cleaned))
        return cleaned

    def _validate_rotation(self, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(ERR_INVALID_TYPE.format(field="rotation", expected="integer"))
        if value not in VALID_SHELF_ROTATIONS:
            raise ValidationError(ERR_INVALID_SHELF_ROTATION.format(value=value))
        return value
