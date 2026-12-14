"""Supermarket domain model."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from app.constants import (
    ALLOW_SHELF_OVERLAP,
    ERR_DOOR_CLEARANCE_WARNING,
    ERR_DUPLICATE_BARCODE,
    ERR_DUPLICATE_BATCH_SHELF,
    ERR_DUPLICATE_FIXTURE,
    ERR_DUPLICATE_SHELF,
    ERR_EMPTY_UPDATE,
    ERR_FIXTURE_OUT_OF_BOUNDS,
    ERR_FIXTURE_OVERLAP,
    ERR_FIXTURE_SHELF_OVERLAP,
    ERR_INVALID_TYPE,
    ERR_ITEM_NOT_FOUND,
    ERR_SHELF_FIRE_EXIT_CLEARANCE,
    ERR_SHELF_FIXTURE_OVERLAP,
    ERR_SHELF_NOT_EMPTY,
    ERR_SHELF_OUT_OF_BOUNDS,
    ERR_SHELF_OVERLAP,
    ERR_STORE_TOO_SMALL,
    ERR_STORE_TOO_SMALL_FIXTURE,
    MAX_ID_LENGTH,
    MAX_LOCATION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_SHELF_HEIGHT_M,
    MAX_SHELF_WIDTH_M,
    MAX_STORE_HEIGHT_M,
    MAX_STORE_WIDTH_M,
    MIN_SHELF_HEIGHT_M,
    MIN_SHELF_WIDTH_M,
    MIN_STORE_HEIGHT_M,
    MIN_STORE_WIDTH_M,
    MIN_TEXT_LENGTH,
)
from app.exceptions import (
    BoundaryError,
    DuplicateBarcodeError,
    DuplicateFixtureError,
    DuplicateShelfError,
    ItemNotFoundError,
    OverlapError,
    ShelfNotEmptyError,
    ValidationError,
)
from app.models.fixture import FixtureUpdateSpec, StoreFixture, StoreFixtureSpec
from app.models.geometry import Dimensions, FloorRect
from app.models.product import Product, ProductSpec
from app.models.shelf import Shelf, ShelfSpec
from app.utils import (
    NumericBounds,
    TextLimits,
    validate_number_in_range,
    validate_shelf_rotation,
    validate_text,
)


@dataclass(frozen=True)
class SupermarketSpec:
    """Parameter object for Supermarket creation."""

    supermarket_id: str
    name: str
    location: str
    size: Dimensions


@dataclass(frozen=True)
class ProductUpdateSpec:
    """Parameter object for Product updates."""

    name: str | None = None
    barcode: str | None = None
    expiration_date: str | date | None = None
    shelf_number: int | None = None
    pos_x: float | None = None
    pos_y: float | None = None


@dataclass(frozen=True)
class ShelfLayoutItemSpec:
    """Parameter object for batch shelf layout."""

    shelf_number: int
    rect: FloorRect
    rotation: int | None = None


class Supermarket:
    """Represent a supermarket floor."""

    def __init__(self, spec: SupermarketSpec) -> None:
        """Initialize validated supermarket instance."""
        if not isinstance(spec, SupermarketSpec):
            raise ValidationError(ERR_INVALID_TYPE.format(field="spec", expected="SupermarketSpec"))

        self._supermarket_id = validate_text(
            spec.supermarket_id,
            "supermarket_id",
            TextLimits(MIN_TEXT_LENGTH, MAX_ID_LENGTH),
        )
        self._name = self._validate_name(spec.name)
        self._location = self._validate_location(spec.location)
        self._size = self._validate_size(spec.size)
        self._shelves: dict[int, Shelf] = {}
        self._fixtures: dict[str, StoreFixture] = {}
        self._barcodes: set[str] = set()

    @property
    def supermarket_id(self) -> str:
        """Return immutable supermarket ID."""
        return self._supermarket_id

    @property
    def name(self) -> str:
        """Return supermarket name."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Update validated supermarket name."""
        self._name = self._validate_name(value)

    @property
    def location(self) -> str:
        """Return supermarket location."""
        return self._location

    @location.setter
    def location(self, value: str) -> None:
        """Update validated supermarket location."""
        self._location = self._validate_location(value)

    @property
    def size(self) -> Dimensions:
        """Return floor dimensions."""
        return self._size

    @size.setter
    def size(self, value: Dimensions) -> None:
        """Resize store if shelves and fixtures fit."""
        validated = self._validate_size(value)
        for shelf in self._shelves.values():
            if not shelf.fits_within(validated):
                raise BoundaryError(ERR_STORE_TOO_SMALL.format(shelf_number=shelf.shelf_number))
        for fixture in self._fixtures.values():
            if not fixture.fits_within(validated):
                raise BoundaryError(
                    ERR_STORE_TOO_SMALL_FIXTURE.format(fixture_id=fixture.fixture_id)
                )
        self._size = validated

    @property
    def width(self) -> float:
        """Return store floor width."""
        return self._size.width

    @property
    def height(self) -> float:
        """Return store floor height."""
        return self._size.height

    @property
    def shelves(self) -> tuple[Shelf, ...]:
        """Return read-only shelf snapshot."""
        return tuple(self._shelves.values())

    @property
    def fixtures(self) -> tuple[StoreFixture, ...]:
        """Return read-only fixture snapshot."""
        return tuple(self._fixtures.values())

    def get_all_products(self) -> list[Product]:
        """Collect all products from shelves."""
        return [product for shelf in self._shelves.values() for product in shelf.products]

    def add_shelf(self, shelf: Shelf) -> None:
        """Add shelf after boundary and overlap checks."""
        if not isinstance(shelf, Shelf):
            raise ValidationError(ERR_INVALID_TYPE.format(field="shelf", expected="Shelf"))

        if shelf.shelf_number in self._shelves:
            raise DuplicateShelfError(ERR_DUPLICATE_SHELF.format(shelf_number=shelf.shelf_number))

        if not shelf.fits_within(self._size):
            raise BoundaryError(ERR_SHELF_OUT_OF_BOUNDS.format(shelf_number=shelf.shelf_number))

        self._ensure_no_overlap(shelf.shelf_number, shelf.rect)
        self._ensure_no_fixture_conflict(shelf.shelf_number, shelf.rect)
        self._ensure_shelf_barcodes_unique(shelf)
        self._shelves[shelf.shelf_number] = shelf
        for product in shelf.products:
            self._barcodes.add(product.barcode)

    def update_shelf_rect(self, shelf_number: int, new_rect: FloorRect) -> None:
        """Move or resize shelf safely."""
        shelf = self.get_shelf(shelf_number)
        if not isinstance(new_rect, FloorRect):
            raise ValidationError(ERR_INVALID_TYPE.format(field="new_rect", expected="FloorRect"))

        if not new_rect.fits_within(self._size):
            raise BoundaryError(ERR_SHELF_OUT_OF_BOUNDS.format(shelf_number=shelf_number))

        self._ensure_no_overlap(shelf_number, new_rect)
        self._ensure_no_fixture_conflict(shelf_number, new_rect)
        shelf.rect = new_rect

    def apply_batch_shelf_layout(self, updates: list[ShelfLayoutItemSpec]) -> list[Shelf]:
        """Validate and apply multi-shelf move atomically."""
        if not updates:
            raise ValidationError(ERR_EMPTY_UPDATE)

        seen_numbers: set[int] = set()
        planned_rects: dict[int, FloorRect] = {
            num: shelf.rect for num, shelf in self._shelves.items()
        }
        planned_rotations: dict[int, int] = {}

        for item in updates:
            if not isinstance(item, ShelfLayoutItemSpec):
                raise ValidationError(
                    ERR_INVALID_TYPE.format(field="item", expected="ShelfLayoutItemSpec")
                )
            if item.shelf_number in seen_numbers:
                raise ValidationError(
                    ERR_DUPLICATE_BATCH_SHELF.format(shelf_number=item.shelf_number)
                )
            seen_numbers.add(item.shelf_number)
            self.get_shelf(item.shelf_number)
            self._validate_shelf_rect_bounds(item.rect)
            if not item.rect.fits_within(self._size):
                raise BoundaryError(ERR_SHELF_OUT_OF_BOUNDS.format(shelf_number=item.shelf_number))
            if item.rotation is not None:
                planned_rotations[item.shelf_number] = validate_shelf_rotation(item.rotation)
            planned_rects[item.shelf_number] = item.rect

        for shelf_number in seen_numbers:
            target_rect = planned_rects[shelf_number]
            if not ALLOW_SHELF_OVERLAP:
                for other_number, other_rect in planned_rects.items():
                    if other_number == shelf_number:
                        continue
                    if target_rect.overlaps_with(other_rect):
                        raise OverlapError(ERR_SHELF_OVERLAP.format(shelf_number=shelf_number))
            self._ensure_no_fixture_conflict(shelf_number, target_rect)

        updated_shelves: list[Shelf] = []
        for shelf_number in seen_numbers:
            shelf = self._shelves[shelf_number]
            shelf.rect = planned_rects[shelf_number]
            if shelf_number in planned_rotations:
                shelf.rotation = planned_rotations[shelf_number]
            updated_shelves.append(shelf)
        return sorted(updated_shelves, key=lambda item: item.shelf_number)

    def add_fixture(self, fixture: StoreFixture) -> None:
        """Add fixture after boundary and conflict checks."""
        if not isinstance(fixture, StoreFixture):
            raise ValidationError(ERR_INVALID_TYPE.format(field="fixture", expected="StoreFixture"))
        if fixture.fixture_id in self._fixtures:
            raise DuplicateFixtureError(ERR_DUPLICATE_FIXTURE.format(fixture_id=fixture.fixture_id))
        self._validate_fixture_placement(fixture, ignore_fixture_id=None)
        self._fixtures[fixture.fixture_id] = fixture

    def get_fixture(self, fixture_id: str) -> StoreFixture:
        """Return fixture by ID."""
        fixture = self._fixtures.get(fixture_id)
        if fixture is None:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Fixture", identifier=fixture_id)
            )
        return fixture

    def update_fixture(self, fixture_id: str, spec: FixtureUpdateSpec) -> StoreFixture:
        """Update fixture atomically enforcing geometry rules."""
        if not isinstance(spec, FixtureUpdateSpec):
            raise ValidationError(
                ERR_INVALID_TYPE.format(field="spec", expected="FixtureUpdateSpec")
            )
        current = self.get_fixture(fixture_id)
        candidate = StoreFixture(
            StoreFixtureSpec(
                fixture_id=current.fixture_id,
                fixture_type=(
                    current.fixture_type if spec.fixture_type is None else spec.fixture_type
                ),
                rect=current.rect if spec.rect is None else spec.rect,
                label=current.label if spec.label is None else spec.label,
                rotation=current.rotation if spec.rotation is None else spec.rotation,
                open_side=current.open_side if spec.open_side is None else spec.open_side,
            )
        )
        self._validate_fixture_placement(candidate, ignore_fixture_id=fixture_id)
        self._fixtures[fixture_id] = candidate
        return candidate

    def remove_fixture(self, fixture_id: str) -> StoreFixture:
        """Remove fixture from store."""
        self.get_fixture(fixture_id)
        return self._fixtures.pop(fixture_id)

    def get_shelf_warnings(self, shelf_number: int) -> list[str]:
        """Return soft door-clearance warnings for shelf."""
        shelf = self.get_shelf(shelf_number)
        warnings: list[str] = []
        for fixture in self._fixtures.values():
            if fixture.warns_rect(shelf.rect, self._size):
                door_label = fixture.label or fixture.fixture_type
                warnings.append(
                    ERR_DOOR_CLEARANCE_WARNING.format(
                        shelf_number=shelf.shelf_number,
                        door_label=door_label,
                    )
                )
        return warnings

    def get_store_warnings(self) -> list[str]:
        """Collect all soft door-clearance warnings."""
        warnings: list[str] = []
        for shelf in self._shelves.values():
            warnings.extend(self.get_shelf_warnings(shelf.shelf_number))
        return warnings

    def clone_for_store(
        self,
        new_store_id: str,
        name: str,
        location: str,
        include_products: bool,
        id_generator: Callable[[], str],
    ) -> Supermarket:
        """Create cloned store with fresh IDs."""
        cloned = Supermarket(
            SupermarketSpec(
                supermarket_id=new_store_id,
                name=name,
                location=location,
                size=Dimensions(width=self.width, height=self.height),
            )
        )
        for fixture in self._fixtures.values():
            cloned.add_fixture(
                StoreFixture(
                    StoreFixtureSpec(
                        fixture_id=id_generator(),
                        fixture_type=fixture.fixture_type,
                        rect=fixture.rect,
                        label=fixture.label,
                        rotation=fixture.rotation,
                        open_side=fixture.open_side,
                    )
                )
            )
        for shelf in self._shelves.values():
            cloned_shelf = Shelf(
                ShelfSpec(
                    shelf_number=shelf.shelf_number,
                    label=shelf.label,
                    rect=shelf.rect,
                    shape=shelf.shape,
                    rotation=shelf.rotation,
                    shelf_type=shelf.shelf_type,
                    color=shelf.color,
                    icon=shelf.icon,
                )
            )
            cloned.add_shelf(cloned_shelf)
            if include_products:
                for product in shelf.products:
                    cloned.add_product(
                        Product(
                            ProductSpec(
                                product_id=id_generator(),
                                name=product.name,
                                barcode=product.barcode,
                                expiration_date=product.expiration_date,
                                shelf_number=shelf.shelf_number,
                                pos_x=product.pos_x,
                                pos_y=product.pos_y,
                            )
                        )
                    )
        return cloned

    def remove_shelf(self, shelf_number: int, force: bool = False) -> Shelf:
        """Remove empty shelf or raise error."""
        shelf = self.get_shelf(shelf_number)
        if shelf.has_products() and not force:
            raise ShelfNotEmptyError(ERR_SHELF_NOT_EMPTY.format(shelf_number=shelf_number))
        removed = self._shelves.pop(shelf_number)
        for product in removed.products:
            self._barcodes.discard(product.barcode)
        return removed

    def get_shelf(self, shelf_number: int) -> Shelf:
        """Return shelf by number."""
        shelf = self._shelves.get(shelf_number)
        if shelf is None:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Shelf", identifier=shelf_number)
            )
        return shelf

    def add_product(self, product: Product) -> None:
        """Add product enforcing store-wide barcode uniqueness."""
        if not isinstance(product, Product):
            raise ValidationError(ERR_INVALID_TYPE.format(field="product", expected="Product"))

        shelf = self.get_shelf(product.shelf_number)
        if self.has_barcode(product.barcode):
            raise DuplicateBarcodeError(ERR_DUPLICATE_BARCODE.format(barcode=product.barcode))
        shelf.add_product(product)
        self._barcodes.add(product.barcode)

    def has_barcode(self, barcode: str) -> bool:
        """Return True when barcode exists in store."""
        return barcode in self._barcodes

    def find_product_by_barcode(self, barcode: str) -> Product | None:
        """Find product by barcode across shelves."""
        for shelf in self._shelves.values():
            for product in shelf.products:
                if product.barcode == barcode:
                    return product
        return None

    def find_product_by_id(self, product_id: str) -> Product:
        """Find product by ID across shelves."""
        _, product = self._locate_product(product_id)
        return product

    def update_product(self, product_id: str, spec: ProductUpdateSpec) -> Product:
        """Update product atomically enforcing rules."""
        if not isinstance(spec, ProductUpdateSpec):
            raise ValidationError(
                ERR_INVALID_TYPE.format(field="spec", expected="ProductUpdateSpec")
            )

        current_shelf, current_product = self._locate_product(product_id)
        target_shelf_number = (
            current_product.shelf_number if spec.shelf_number is None else spec.shelf_number
        )
        candidate = Product(
            ProductSpec(
                product_id=current_product.product_id,
                name=current_product.name if spec.name is None else spec.name,
                barcode=current_product.barcode if spec.barcode is None else spec.barcode,
                expiration_date=(
                    current_product.expiration_date
                    if spec.expiration_date is None
                    else spec.expiration_date
                ),
                shelf_number=target_shelf_number,
                pos_x=current_product.pos_x if spec.pos_x is None else spec.pos_x,
                pos_y=current_product.pos_y if spec.pos_y is None else spec.pos_y,
            )
        )
        target_shelf = self.get_shelf(candidate.shelf_number)
        barcode_changed = candidate.barcode != current_product.barcode
        if barcode_changed and self.has_barcode(candidate.barcode):
            raise DuplicateBarcodeError(ERR_DUPLICATE_BARCODE.format(barcode=candidate.barcode))

        if target_shelf.shelf_number != current_shelf.shelf_number:
            target_shelf.add_product(candidate)
            current_shelf.remove_product_by_id(product_id)
            if barcode_changed:
                self._barcodes.discard(current_product.barcode)
                self._barcodes.add(candidate.barcode)
            return candidate

        old_barcode = current_product.barcode
        current_product.name = candidate.name
        current_product.barcode = candidate.barcode
        current_product.expiration_date = candidate.expiration_date
        current_product.pos_x = candidate.pos_x
        current_product.pos_y = candidate.pos_y
        if barcode_changed:
            self._barcodes.discard(old_barcode)
            self._barcodes.add(candidate.barcode)
        return current_product

    def remove_product(self, product_id: str) -> Product:
        """Remove product from its shelf."""
        shelf, _ = self._locate_product(product_id)
        removed = shelf.remove_product_by_id(product_id)
        self._barcodes.discard(removed.barcode)
        return removed

    def _locate_product(self, product_id: str) -> tuple[Shelf, Product]:
        for shelf in self._shelves.values():
            for product in shelf.products:
                if product.product_id == product_id:
                    return shelf, product
        raise ItemNotFoundError(ERR_ITEM_NOT_FOUND.format(item="Product", identifier=product_id))

    def _validate_name(self, value: str) -> str:
        return validate_text(value, "name", TextLimits(MIN_TEXT_LENGTH, MAX_NAME_LENGTH))

    def _validate_location(self, value: str) -> str:
        return validate_text(value, "location", TextLimits(MIN_TEXT_LENGTH, MAX_LOCATION_LENGTH))

    def _validate_size(self, value: Dimensions) -> Dimensions:
        if not isinstance(value, Dimensions):
            raise ValidationError(ERR_INVALID_TYPE.format(field="size", expected="Dimensions"))
        validate_number_in_range(
            value.width,
            "store.width",
            NumericBounds(MIN_STORE_WIDTH_M, MAX_STORE_WIDTH_M),
        )
        validate_number_in_range(
            value.height,
            "store.height",
            NumericBounds(MIN_STORE_HEIGHT_M, MAX_STORE_HEIGHT_M),
        )
        return value

    def _ensure_no_overlap(self, shelf_number: int, rect: FloorRect) -> None:
        if ALLOW_SHELF_OVERLAP:
            return
        for other_number, other_shelf in self._shelves.items():
            if other_number == shelf_number:
                continue
            if rect.overlaps_with(other_shelf.rect):
                raise OverlapError(ERR_SHELF_OVERLAP.format(shelf_number=shelf_number))

    def _ensure_shelf_barcodes_unique(self, shelf: Shelf) -> None:
        for product in shelf.products:
            if self.has_barcode(product.barcode):
                raise DuplicateBarcodeError(ERR_DUPLICATE_BARCODE.format(barcode=product.barcode))

    def _validate_shelf_rect_bounds(self, rect: FloorRect) -> None:
        if not isinstance(rect, FloorRect):
            raise ValidationError(ERR_INVALID_TYPE.format(field="rect", expected="FloorRect"))
        validate_number_in_range(
            rect.width,
            "shelf.width",
            NumericBounds(MIN_SHELF_WIDTH_M, MAX_SHELF_WIDTH_M),
        )
        validate_number_in_range(
            rect.height,
            "shelf.height",
            NumericBounds(MIN_SHELF_HEIGHT_M, MAX_SHELF_HEIGHT_M),
        )

    def _ensure_no_fixture_conflict(self, shelf_number: int, rect: FloorRect) -> None:
        for fixture in self._fixtures.values():
            if not fixture.blocks_rect(rect, self._size):
                continue
            if fixture.is_solid() and fixture.rect.overlaps_with(rect):
                raise OverlapError(
                    ERR_SHELF_FIXTURE_OVERLAP.format(
                        shelf_number=shelf_number,
                        fixture_type=fixture.fixture_type,
                    )
                )
            raise OverlapError(ERR_SHELF_FIRE_EXIT_CLEARANCE.format(shelf_number=shelf_number))

    def _validate_fixture_placement(
        self,
        fixture: StoreFixture,
        ignore_fixture_id: str | None,
    ) -> None:
        if not fixture.fits_within(self._size):
            raise BoundaryError(ERR_FIXTURE_OUT_OF_BOUNDS.format(fixture_id=fixture.fixture_id))
        if fixture.is_solid():
            for other_id, other in self._fixtures.items():
                if other_id == ignore_fixture_id or not other.is_solid():
                    continue
                if fixture.rect.overlaps_with(other.rect):
                    raise OverlapError(ERR_FIXTURE_OVERLAP.format(fixture_id=fixture.fixture_id))
        for shelf in self._shelves.values():
            if fixture.blocks_rect(shelf.rect, self._size):
                raise OverlapError(
                    ERR_FIXTURE_SHELF_OVERLAP.format(shelf_number=shelf.shelf_number)
                )
