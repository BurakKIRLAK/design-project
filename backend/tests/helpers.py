"""Shared domain test factories."""

from __future__ import annotations

from datetime import date

from app.constants import (
    DEFAULT_FIXTURE_OPEN_SIDE,
    DEFAULT_PRODUCT_POS_X,
    DEFAULT_PRODUCT_POS_Y,
    DEFAULT_SHELF_COLOR,
    DEFAULT_SHELF_ICON,
    DEFAULT_SHELF_ROTATION,
    DEFAULT_SHELF_SHAPE,
    DEFAULT_SHELF_TYPE,
    FIXTURE_TYPE_CHECKOUT,
    ROLE_MANAGER,
)
from app.models import (
    Dimensions,
    FloorRect,
    Product,
    ProductSpec,
    Shelf,
    ShelfSpec,
    ShelfTemplate,
    ShelfTemplateSpec,
    StoreFixture,
    StoreFixtureSpec,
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
    pos_x: float = DEFAULT_PRODUCT_POS_X,
    pos_y: float = DEFAULT_PRODUCT_POS_Y,
) -> Product:
    """Build default Product for tests."""
    return Product(
        ProductSpec(
            product_id=product_id,
            name="Whole Milk 1L",
            barcode=barcode,
            expiration_date=expiration_date,
            shelf_number=shelf_number,
            pos_x=pos_x,
            pos_y=pos_y,
        )
    )


def make_shelf(
    shelf_number: int = 1,
    rect: FloorRect | None = None,
    shape: str = DEFAULT_SHELF_SHAPE,
    rotation: int = DEFAULT_SHELF_ROTATION,
    shelf_type: str = DEFAULT_SHELF_TYPE,
    color: str = DEFAULT_SHELF_COLOR,
    icon: str = DEFAULT_SHELF_ICON,
) -> Shelf:
    """Build default Shelf for tests."""
    target_rect = FloorRect(0.0, 0.0, 2.0, 1.0) if rect is None else rect
    return Shelf(
        ShelfSpec(
            shelf_number=shelf_number,
            label="Dairy",
            rect=target_rect,
            shape=shape,
            rotation=rotation,
            shelf_type=shelf_type,
            color=color,
            icon=icon,
        )
    )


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


def make_fixture(
    fixture_id: str = "fix-1",
    fixture_type: str = FIXTURE_TYPE_CHECKOUT,
    rect: FloorRect | None = None,
    label: str = "Checkout",
    rotation: int = DEFAULT_SHELF_ROTATION,
    open_side: str = DEFAULT_FIXTURE_OPEN_SIDE,
) -> StoreFixture:
    """Build default StoreFixture for tests."""
    target_rect = FloorRect(0.0, 0.0, 2.0, 1.0) if rect is None else rect
    return StoreFixture(
        StoreFixtureSpec(
            fixture_id=fixture_id,
            fixture_type=fixture_type,
            rect=target_rect,
            label=label,
            rotation=rotation,
            open_side=open_side,
        )
    )


def make_template(
    template_id: str = "tpl-1",
    name: str = "Standard Aisle",
    width: float = 3.0,
    height: float = 1.5,
    shape: str = DEFAULT_SHELF_SHAPE,
    shelf_type: str = DEFAULT_SHELF_TYPE,
    color: str = DEFAULT_SHELF_COLOR,
    icon: str = DEFAULT_SHELF_ICON,
) -> ShelfTemplate:
    """Build default ShelfTemplate for tests."""
    return ShelfTemplate(
        ShelfTemplateSpec(
            template_id=template_id,
            name=name,
            width=width,
            height=height,
            shape=shape,
            shelf_type=shelf_type,
            color=color,
            icon=icon,
        )
    )
