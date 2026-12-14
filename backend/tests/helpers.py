"""Shared domain test factories."""

from __future__ import annotations

from datetime import date

from app.constants import ROLE_MANAGER
from app.models import (
    Dimensions,
    FloorRect,
    Product,
    ProductSpec,
    Shelf,
    ShelfSpec,
    Supermarket,
    SupermarketSpec,
    User,
    UserSpec,
)


def make_product(
    product_id: str = "prod-1",
    barcode: str = "8690123456789",
    expiration_date: str | date = "2027-01-15",
    shelf_number: int = 1,
) -> Product:
    """Build default Product for tests."""
    return Product(
        ProductSpec(
            product_id=product_id,
            name="Whole Milk 1L",
            barcode=barcode,
            expiration_date=expiration_date,
            shelf_number=shelf_number,
        )
    )


def make_shelf(
    shelf_number: int = 1,
    rect: FloorRect | None = None,
) -> Shelf:
    """Build default Shelf for tests."""
    target_rect = FloorRect(0.0, 0.0, 2.0, 1.0) if rect is None else rect
    return Shelf(ShelfSpec(shelf_number=shelf_number, label="Dairy", rect=target_rect))


def make_supermarket(
    supermarket_id: str = "store-1",
    width: float = 20.0,
    height: float = 15.0,
) -> Supermarket:
    """Build default Supermarket for tests."""
    return Supermarket(
        SupermarketSpec(
            supermarket_id=supermarket_id,
            name="Central Market",
            location="Istanbul",
            size=Dimensions(width=width, height=height),
        )
    )


def make_user(
    user_id: str = "user-1",
    username: str = "manager_eray",
    role: str = ROLE_MANAGER,
) -> User:
    """Build default User for tests."""
    return User(
        UserSpec(
            user_id=user_id,
            username=username,
            hashed_password="$2b$12$examplehashedpasswordvalue",
            role=role,
        )
    )
