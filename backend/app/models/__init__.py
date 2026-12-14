"""Public OOP domain models."""

from app.models.fixture import FixtureUpdateSpec, StoreFixture, StoreFixtureSpec
from app.models.geometry import Dimensions, FloorRect, Position
from app.models.product import Product, ProductSpec
from app.models.shelf import Shelf, ShelfSpec
from app.models.supermarket import (
    ProductUpdateSpec,
    ShelfLayoutItemSpec,
    Supermarket,
    SupermarketSpec,
)
from app.models.template import ShelfTemplate, ShelfTemplateSpec
from app.models.user import User, UserSpec

__all__ = [
    "Dimensions",
    "FixtureUpdateSpec",
    "FloorRect",
    "Position",
    "Product",
    "ProductSpec",
    "ProductUpdateSpec",
    "Shelf",
    "ShelfLayoutItemSpec",
    "ShelfSpec",
    "ShelfTemplate",
    "ShelfTemplateSpec",
    "StoreFixture",
    "StoreFixtureSpec",
    "Supermarket",
    "SupermarketSpec",
    "User",
    "UserSpec",
]
