"""2D floor geometry value objects."""

from __future__ import annotations

from dataclasses import dataclass

from app.constants import (
    FLOAT_TOLERANCE,
    MAX_STORE_HEIGHT_M,
    MAX_STORE_WIDTH_M,
    MIN_COORDINATE_M,
)
from app.utils import NumericBounds, validate_number_in_range


@dataclass(frozen=True)
class Position:
    """Non-negative 2D coordinate in meters."""

    x: float
    y: float

    def __post_init__(self) -> None:
        coord_bounds = NumericBounds(MIN_COORDINATE_M, MAX_STORE_WIDTH_M)
        object.__setattr__(self, "x", validate_number_in_range(self.x, "x", coord_bounds))
        y_bounds = NumericBounds(MIN_COORDINATE_M, MAX_STORE_HEIGHT_M)
        object.__setattr__(self, "y", validate_number_in_range(self.y, "y", y_bounds))


@dataclass(frozen=True)
class Dimensions:
    """2D width and height in meters."""

    width: float
    height: float

    def __post_init__(self) -> None:
        w_bounds = NumericBounds(FLOAT_TOLERANCE, MAX_STORE_WIDTH_M)
        h_bounds = NumericBounds(FLOAT_TOLERANCE, MAX_STORE_HEIGHT_M)
        object.__setattr__(self, "width", validate_number_in_range(self.width, "width", w_bounds))
        object.__setattr__(
            self, "height", validate_number_in_range(self.height, "height", h_bounds)
        )


@dataclass(frozen=True)
class FloorRect:
    """2D floor rectangle in meters."""

    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        pos = Position(self.x, self.y)
        size = Dimensions(self.width, self.height)
        object.__setattr__(self, "x", pos.x)
        object.__setattr__(self, "y", pos.y)
        object.__setattr__(self, "width", size.width)
        object.__setattr__(self, "height", size.height)

    @property
    def right(self) -> float:
        """Return right edge coordinate."""
        return self.x + self.width

    @property
    def bottom(self) -> float:
        """Return bottom edge coordinate."""
        return self.y + self.height

    def overlaps_with(self, other: FloorRect) -> bool:
        """Return True when interiors intersect."""
        separated_x = (
            self.right <= other.x + FLOAT_TOLERANCE or other.right <= self.x + FLOAT_TOLERANCE
        )
        separated_y = (
            self.bottom <= other.y + FLOAT_TOLERANCE or other.bottom <= self.y + FLOAT_TOLERANCE
        )
        return not (separated_x or separated_y)

    def fits_within(self, bounds: Dimensions) -> bool:
        """Return True when inside store limits."""
        return (
            self.x >= MIN_COORDINATE_M - FLOAT_TOLERANCE
            and self.y >= MIN_COORDINATE_M - FLOAT_TOLERANCE
            and self.right <= bounds.width + FLOAT_TOLERANCE
            and self.bottom <= bounds.height + FLOAT_TOLERANCE
        )
