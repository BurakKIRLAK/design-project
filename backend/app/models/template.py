"""Shelf template domain model."""

from __future__ import annotations

from dataclasses import dataclass

from app.constants import (
    DEFAULT_SHELF_COLOR,
    DEFAULT_SHELF_ICON,
    DEFAULT_SHELF_SHAPE,
    DEFAULT_SHELF_TYPE,
    ERR_INVALID_TYPE,
    MAX_ID_LENGTH,
    MAX_LABEL_LENGTH,
    MAX_SHELF_HEIGHT_M,
    MAX_SHELF_WIDTH_M,
    MIN_SHELF_HEIGHT_M,
    MIN_SHELF_WIDTH_M,
    MIN_TEXT_LENGTH,
)
from app.exceptions import ValidationError
from app.utils import (
    NumericBounds,
    TextLimits,
    validate_number_in_range,
    validate_shelf_color,
    validate_shelf_icon,
    validate_shelf_shape,
    validate_shelf_type,
    validate_text,
)


@dataclass(frozen=True)
class ShelfTemplateSpec:
    """Parameter object for ShelfTemplate creation."""

    template_id: str
    name: str
    width: float
    height: float
    shape: str = DEFAULT_SHELF_SHAPE
    shelf_type: str = DEFAULT_SHELF_TYPE
    color: str = DEFAULT_SHELF_COLOR
    icon: str = DEFAULT_SHELF_ICON


class ShelfTemplate:
    """Represent a reusable shelf preset."""

    def __init__(self, spec: ShelfTemplateSpec) -> None:
        """Initialize validated shelf template."""
        if not isinstance(spec, ShelfTemplateSpec):
            raise ValidationError(
                ERR_INVALID_TYPE.format(field="spec", expected="ShelfTemplateSpec")
            )

        self._template_id = validate_text(
            spec.template_id,
            "template_id",
            TextLimits(MIN_TEXT_LENGTH, MAX_ID_LENGTH),
        )
        self._name = validate_text(
            spec.name,
            "name",
            TextLimits(MIN_TEXT_LENGTH, MAX_LABEL_LENGTH),
        )
        self._width = validate_number_in_range(
            spec.width,
            "template.width",
            NumericBounds(MIN_SHELF_WIDTH_M, MAX_SHELF_WIDTH_M),
        )
        self._height = validate_number_in_range(
            spec.height,
            "template.height",
            NumericBounds(MIN_SHELF_HEIGHT_M, MAX_SHELF_HEIGHT_M),
        )
        self._shape = validate_shelf_shape(spec.shape)
        self._shelf_type = validate_shelf_type(spec.shelf_type)
        self._color = validate_shelf_color(spec.color)
        self._icon = validate_shelf_icon(spec.icon)

    @property
    def template_id(self) -> str:
        """Return immutable template ID."""
        return self._template_id

    @property
    def name(self) -> str:
        """Return template name."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Update validated template name."""
        self._name = validate_text(value, "name", TextLimits(MIN_TEXT_LENGTH, MAX_LABEL_LENGTH))

    @property
    def width(self) -> float:
        """Return preset width in meters."""
        return self._width

    @property
    def height(self) -> float:
        """Return preset height in meters."""
        return self._height

    @property
    def shape(self) -> str:
        """Return preset geometry shape."""
        return self._shape

    @property
    def shelf_type(self) -> str:
        """Return preset shelf type."""
        return self._shelf_type

    @property
    def color(self) -> str:
        """Return preset expiry-safe color."""
        return self._color

    @property
    def icon(self) -> str:
        """Return preset icon identifier."""
        return self._icon
