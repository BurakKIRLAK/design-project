"""Store architectural fixture domain model."""

from __future__ import annotations

from dataclasses import dataclass

from app.constants import (
    DEFAULT_FIXTURE_OPEN_SIDE,
    DEFAULT_SHELF_ROTATION,
    ERR_INVALID_TYPE,
    FIXTURE_TYPE_FIRE_EXIT,
    FIXTURE_TYPE_STORAGE_ZONE,
    FIXTURE_TYPE_SWING_DOOR,
    FLOAT_TOLERANCE,
    MAX_FIXTURE_HEIGHT_M,
    MAX_FIXTURE_WIDTH_M,
    MAX_ID_LENGTH,
    MAX_STORE_HEIGHT_M,
    MAX_STORE_WIDTH_M,
    MIN_FIXTURE_HEIGHT_M,
    MIN_FIXTURE_WIDTH_M,
    MIN_TEXT_LENGTH,
)
from app.exceptions import ValidationError
from app.models.geometry import Dimensions, FloorRect
from app.utils import (
    NumericBounds,
    TextLimits,
    validate_fixture_open_side,
    validate_fixture_type,
    validate_number_in_range,
    validate_optional_label,
    validate_shelf_rotation,
    validate_text,
)


@dataclass(frozen=True)
class StoreFixtureSpec:
    """Parameter object for StoreFixture creation."""

    fixture_id: str
    fixture_type: str
    rect: FloorRect
    label: str = ""
    rotation: int = DEFAULT_SHELF_ROTATION
    open_side: str = DEFAULT_FIXTURE_OPEN_SIDE


@dataclass(frozen=True)
class FixtureUpdateSpec:
    """Parameter object for StoreFixture updates."""

    fixture_type: str | None = None
    label: str | None = None
    rect: FloorRect | None = None
    rotation: int | None = None
    open_side: str | None = None


class StoreFixture:
    """Represent a non-product store fixture."""

    def __init__(self, spec: StoreFixtureSpec) -> None:
        """Initialize validated fixture instance."""
        if not isinstance(spec, StoreFixtureSpec):
            raise ValidationError(
                ERR_INVALID_TYPE.format(field="spec", expected="StoreFixtureSpec")
            )

        self._fixture_id = validate_text(
            spec.fixture_id,
            "fixture_id",
            TextLimits(MIN_TEXT_LENGTH, MAX_ID_LENGTH),
        )
        self._fixture_type = validate_fixture_type(spec.fixture_type)
        self._label = validate_optional_label(spec.label, "label")
        self._rect = self._validate_rect(spec.rect)
        self._rotation = validate_shelf_rotation(spec.rotation)
        self._open_side = validate_fixture_open_side(spec.open_side)

    @property
    def fixture_id(self) -> str:
        """Return immutable fixture ID."""
        return self._fixture_id

    @property
    def fixture_type(self) -> str:
        """Return fixture type."""
        return self._fixture_type

    @fixture_type.setter
    def fixture_type(self, value: str) -> None:
        """Update validated fixture type."""
        self._fixture_type = validate_fixture_type(value)

    @property
    def label(self) -> str:
        """Return fixture display label."""
        return self._label

    @label.setter
    def label(self, value: str) -> None:
        """Update validated fixture label."""
        self._label = validate_optional_label(value, "label")

    @property
    def rect(self) -> FloorRect:
        """Return fixture floor rectangle."""
        return self._rect

    @rect.setter
    def rect(self, value: FloorRect) -> None:
        """Update validated fixture rectangle."""
        self._rect = self._validate_rect(value)

    @property
    def x(self) -> float:
        """Return fixture X position."""
        return self._rect.x

    @property
    def y(self) -> float:
        """Return fixture Y position."""
        return self._rect.y

    @property
    def width(self) -> float:
        """Return fixture width."""
        return self._rect.width

    @property
    def height(self) -> float:
        """Return fixture height."""
        return self._rect.height

    @property
    def rotation(self) -> int:
        """Return fixture rotation angle."""
        return self._rotation

    @rotation.setter
    def rotation(self, value: int) -> None:
        """Update validated fixture rotation."""
        self._rotation = validate_shelf_rotation(value)

    @property
    def open_side(self) -> str:
        """Return door opening side."""
        return self._open_side

    @open_side.setter
    def open_side(self, value: str) -> None:
        """Update validated opening side."""
        self._open_side = validate_fixture_open_side(value)

    def is_solid(self) -> bool:
        """Return True when fixture blocks shelves."""
        return self._fixture_type != FIXTURE_TYPE_STORAGE_ZONE

    def has_swing_clearance(self) -> bool:
        """Return True for swing-arc doors."""
        return self._fixture_type in (FIXTURE_TYPE_SWING_DOOR, FIXTURE_TYPE_FIRE_EXIT)

    def blocks_clearance(self) -> bool:
        """Return True when swing clearance blocks shelves."""
        return self._fixture_type == FIXTURE_TYPE_FIRE_EXIT

    def fits_within(self, store_size: Dimensions) -> bool:
        """Return True when inside store dimensions."""
        if not isinstance(store_size, Dimensions):
            raise ValidationError(
                ERR_INVALID_TYPE.format(field="store_size", expected="Dimensions")
            )
        return self._rect.fits_within(store_size)

    def swing_clearance_rect(self, store_size: Dimensions | None = None) -> FloorRect | None:
        """Compute door swing clearance inside bounds."""
        if not self.has_swing_clearance():
            return None

        max_w = MAX_STORE_WIDTH_M if store_size is None else store_size.width
        max_h = MAX_STORE_HEIGHT_M if store_size is None else store_size.height

        if self._rotation == 0:
            raw_x, raw_y = self._rect.x, self._rect.bottom
            raw_w, raw_h = self._rect.width, min(self._rect.width, max(0.0, max_h - raw_y))
        elif self._rotation == 180:
            raw_h = min(self._rect.width, self._rect.y)
            raw_x, raw_y = self._rect.x, self._rect.y - raw_h
            raw_w = self._rect.width
        elif self._rotation == 270:
            raw_x, raw_y = self._rect.right, self._rect.y
            raw_w, raw_h = min(self._rect.height, max(0.0, max_w - raw_x)), self._rect.height
        else:
            raw_w = min(self._rect.height, self._rect.x)
            raw_x, raw_y = self._rect.x - raw_w, self._rect.y
            raw_h = self._rect.height

        if raw_w <= FLOAT_TOLERANCE or raw_h <= FLOAT_TOLERANCE:
            return None
        return FloorRect(raw_x, raw_y, raw_w, raw_h)

    def blocks_rect(self, other: FloorRect, store_size: Dimensions | None = None) -> bool:
        """Return True when fixture blocks rectangle."""
        if self.is_solid() and self._rect.overlaps_with(other):
            return True
        if self.blocks_clearance():
            clearance = self.swing_clearance_rect(store_size)
            if clearance is not None and clearance.overlaps_with(other):
                return True
        return False

    def warns_rect(self, other: FloorRect, store_size: Dimensions | None = None) -> bool:
        """Return True when normal door swing overlaps."""
        if self._fixture_type != FIXTURE_TYPE_SWING_DOOR:
            return False
        clearance = self.swing_clearance_rect(store_size)
        return clearance is not None and clearance.overlaps_with(other)

    def _validate_rect(self, value: FloorRect) -> FloorRect:
        if not isinstance(value, FloorRect):
            raise ValidationError(ERR_INVALID_TYPE.format(field="rect", expected="FloorRect"))
        validate_number_in_range(
            value.width,
            "fixture.width",
            NumericBounds(MIN_FIXTURE_WIDTH_M, MAX_FIXTURE_WIDTH_M),
        )
        validate_number_in_range(
            value.height,
            "fixture.height",
            NumericBounds(MIN_FIXTURE_HEIGHT_M, MAX_FIXTURE_HEIGHT_M),
        )
        return value
