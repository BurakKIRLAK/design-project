"""Centralized API request and response schemas."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.constants import (
    DEFAULT_FIXTURE_OPEN_SIDE,
    DEFAULT_PRODUCT_POS_X,
    DEFAULT_PRODUCT_POS_Y,
    DEFAULT_SHELF_COLOR,
    DEFAULT_SHELF_ICON,
    DEFAULT_SHELF_ROTATION,
    DEFAULT_SHELF_SHAPE,
    DEFAULT_SHELF_TYPE,
    MAX_FIXTURE_HEIGHT_M,
    MAX_FIXTURE_WIDTH_M,
    MAX_ID_LENGTH,
    MAX_LABEL_LENGTH,
    MAX_LOCATION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_PASSWORD_BYTES,
    MAX_SHELF_HEIGHT_M,
    MAX_SHELF_NUMBER,
    MAX_SHELF_WIDTH_M,
    MAX_STORE_HEIGHT_M,
    MAX_STORE_WIDTH_M,
    MAX_USERNAME_LENGTH,
    MIN_COORDINATE_M,
    MIN_FIXTURE_HEIGHT_M,
    MIN_FIXTURE_WIDTH_M,
    MIN_PASSWORD_LENGTH,
    MIN_SHELF_HEIGHT_M,
    MIN_SHELF_NUMBER,
    MIN_SHELF_WIDTH_M,
    MIN_STORE_HEIGHT_M,
    MIN_STORE_WIDTH_M,
    MIN_TEXT_LENGTH,
    MIN_USERNAME_LENGTH,
    TOKEN_TYPE_BEARER,
)
from app.utils import (
    normalize_barcode,
    parse_iso_date,
    validate_fixture_open_side,
    validate_fixture_type,
    validate_shelf_color,
    validate_shelf_icon,
    validate_shelf_rotation,
    validate_shelf_shape,
    validate_shelf_type,
    validate_unit_position,
)

StrictIsoDate = Annotated[date, BeforeValidator(parse_iso_date)]
NormalizedBarcode = Annotated[str, BeforeValidator(normalize_barcode)]
ShelfShape = Annotated[str, BeforeValidator(validate_shelf_shape)]
ShelfRotation = Annotated[int, BeforeValidator(validate_shelf_rotation)]
ShelfType = Annotated[str, BeforeValidator(validate_shelf_type)]
ShelfColor = Annotated[str, BeforeValidator(validate_shelf_color)]
ShelfIcon = Annotated[str, BeforeValidator(validate_shelf_icon)]
FixtureType = Annotated[str, BeforeValidator(validate_fixture_type)]
FixtureOpenSide = Annotated[str, BeforeValidator(validate_fixture_open_side)]
UnitCoordinate = Annotated[float, BeforeValidator(validate_unit_position)]


class ErrorDetail(BaseModel):
    """Single field validation error."""

    field: str
    message: str


class ErrorResponse(BaseModel):
    """Standard JSON error payload."""

    code: str
    message: str
    details: list[ErrorDetail] | None = None


class HealthResponse(BaseModel):
    """Service health check payload."""

    status: str
    version: str


class DemoStatusResponse(BaseModel):
    """Demo session usage metadata."""

    is_demo: bool
    remaining_edits: int
    max_edits: int
    expires_in_seconds: int


class StoreLimitsSchema(BaseModel):
    """Store floor size bounds."""

    min_width_m: float
    max_width_m: float
    min_height_m: float
    max_height_m: float


class ShelfColorPresetSchema(BaseModel):
    """Expiry-safe shelf color preset."""

    name: str
    label: str
    hex: str


class ShelfLimitsSchema(BaseModel):
    """Shelf size, style, and number bounds."""

    min_width_m: float
    max_width_m: float
    min_height_m: float
    max_height_m: float
    min_number: int
    max_number: int
    shapes: list[str]
    rotations: list[int]
    types: list[str]
    colors: list[str]
    icons: list[str]


class FixtureLimitsSchema(BaseModel):
    """Architectural fixture limits and enums."""

    min_width_m: float
    max_width_m: float
    min_height_m: float
    max_height_m: float
    types: list[str]
    open_sides: list[str]
    rotations: list[int]


class AisleLimitsSchema(BaseModel):
    """Aisle gap limits in meters."""

    default_gap_m: float
    min_gap_m: float
    max_gap_m: float


class BarcodeLimitsSchema(BaseModel):
    """Barcode length bounds."""

    min_length: int
    max_length: int


class DemoLimitsSchema(BaseModel):
    """Demo mode capacity limits."""

    max_edits: int
    ttl_seconds: int


class ConfigResponse(BaseModel):
    """Shared frontend-backend configuration contract."""

    api_version: str
    coordinate_unit: str
    grid_snap_step_m: float
    allow_shelf_overlap: bool
    expiry_warning_days: int
    store_limits: StoreLimitsSchema
    shelf_limits: ShelfLimitsSchema
    fixture_limits: FixtureLimitsSchema
    aisle_limits: AisleLimitsSchema
    shelf_color_palette: list[ShelfColorPresetSchema]
    barcode_limits: BarcodeLimitsSchema
    demo_limits: DemoLimitsSchema


class DimensionsSchema(BaseModel):
    """2D store floor dimensions."""

    width: float = Field(ge=MIN_STORE_WIDTH_M, le=MAX_STORE_WIDTH_M)
    height: float = Field(ge=MIN_STORE_HEIGHT_M, le=MAX_STORE_HEIGHT_M)


class FloorRectSchema(BaseModel):
    """2D shelf floor rectangle."""

    x: float = Field(ge=MIN_COORDINATE_M, le=MAX_STORE_WIDTH_M)
    y: float = Field(ge=MIN_COORDINATE_M, le=MAX_STORE_HEIGHT_M)
    width: float = Field(ge=MIN_SHELF_WIDTH_M, le=MAX_SHELF_WIDTH_M)
    height: float = Field(ge=MIN_SHELF_HEIGHT_M, le=MAX_SHELF_HEIGHT_M)


class SupermarketCreate(BaseModel):
    """Create supermarket request payload."""

    name: str = Field(min_length=MIN_TEXT_LENGTH, max_length=MAX_NAME_LENGTH)
    location: str = Field(min_length=MIN_TEXT_LENGTH, max_length=MAX_LOCATION_LENGTH)
    size: DimensionsSchema


class SupermarketUpdate(BaseModel):
    """Update supermarket request payload."""

    name: str | None = Field(default=None, min_length=MIN_TEXT_LENGTH, max_length=MAX_NAME_LENGTH)
    location: str | None = Field(
        default=None, min_length=MIN_TEXT_LENGTH, max_length=MAX_LOCATION_LENGTH
    )
    size: DimensionsSchema | None = None


class DemoSessionResponse(BaseModel):
    """Created demo session payload."""

    session_id: str
    demo_status: DemoStatusResponse


class DeleteResponse(BaseModel):
    """Standard delete operation payload."""

    deleted: bool = True
    demo_status: DemoStatusResponse | None = None


class ProductCreate(BaseModel):
    """Create product request payload."""

    name: str = Field(min_length=MIN_TEXT_LENGTH, max_length=MAX_NAME_LENGTH)
    barcode: NormalizedBarcode
    expiration_date: StrictIsoDate
    shelf_number: int = Field(ge=MIN_SHELF_NUMBER, le=MAX_SHELF_NUMBER)
    pos_x: UnitCoordinate = DEFAULT_PRODUCT_POS_X
    pos_y: UnitCoordinate = DEFAULT_PRODUCT_POS_Y


class ProductUpdate(BaseModel):
    """Update product request payload."""

    name: str | None = Field(default=None, min_length=MIN_TEXT_LENGTH, max_length=MAX_NAME_LENGTH)
    barcode: NormalizedBarcode | None = None
    expiration_date: StrictIsoDate | None = None
    shelf_number: int | None = Field(default=None, ge=MIN_SHELF_NUMBER, le=MAX_SHELF_NUMBER)
    pos_x: UnitCoordinate | None = None
    pos_y: UnitCoordinate | None = None


class ProductResponse(BaseModel):
    """Product API response payload."""

    model_config = ConfigDict(from_attributes=True)

    product_id: str = Field(max_length=MAX_ID_LENGTH)
    name: str
    barcode: str
    expiration_date: date
    shelf_number: int
    pos_x: float = DEFAULT_PRODUCT_POS_X
    pos_y: float = DEFAULT_PRODUCT_POS_Y
    demo_status: DemoStatusResponse | None = None


class ProductSearchResponse(BaseModel):
    """Product search result payload."""

    products: list[ProductResponse] = Field(default_factory=list)
    demo_status: DemoStatusResponse | None = None


class ShelfCreate(BaseModel):
    """Create shelf request payload."""

    shelf_number: int = Field(ge=MIN_SHELF_NUMBER, le=MAX_SHELF_NUMBER)
    label: str = Field(min_length=MIN_TEXT_LENGTH, max_length=MAX_LABEL_LENGTH)
    rect: FloorRectSchema
    shape: ShelfShape = DEFAULT_SHELF_SHAPE
    rotation: ShelfRotation = DEFAULT_SHELF_ROTATION
    shelf_type: ShelfType = DEFAULT_SHELF_TYPE
    color: ShelfColor = DEFAULT_SHELF_COLOR
    icon: ShelfIcon = DEFAULT_SHELF_ICON


class ShelfUpdate(BaseModel):
    """Update shelf request payload."""

    label: str | None = Field(default=None, min_length=MIN_TEXT_LENGTH, max_length=MAX_LABEL_LENGTH)
    rect: FloorRectSchema | None = None
    shape: ShelfShape | None = None
    rotation: ShelfRotation | None = None
    shelf_type: ShelfType | None = None
    color: ShelfColor | None = None
    icon: ShelfIcon | None = None


class ShelfResponse(BaseModel):
    """Shelf API response payload."""

    model_config = ConfigDict(from_attributes=True)

    shelf_number: int
    label: str
    x: float
    y: float
    width: float
    height: float
    shape: str = DEFAULT_SHELF_SHAPE
    rotation: int = DEFAULT_SHELF_ROTATION
    shelf_type: str = DEFAULT_SHELF_TYPE
    color: str = DEFAULT_SHELF_COLOR
    icon: str = DEFAULT_SHELF_ICON
    products: list[ProductResponse] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    demo_status: DemoStatusResponse | None = None


class ShelfBatchLayoutItem(BaseModel):
    """Single shelf position in batch layout."""

    shelf_number: int = Field(ge=MIN_SHELF_NUMBER, le=MAX_SHELF_NUMBER)
    rect: FloorRectSchema
    rotation: ShelfRotation | None = None


class ShelfBatchLayoutRequest(BaseModel):
    """Atomic batch layout update payload."""

    shelves: list[ShelfBatchLayoutItem] = Field(min_length=1)


class ShelfBatchLayoutResponse(BaseModel):
    """Batch layout update response payload."""

    shelves: list[ShelfResponse] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    demo_status: DemoStatusResponse | None = None


class FixtureRectSchema(BaseModel):
    """2D fixture floor rectangle."""

    x: float = Field(ge=MIN_COORDINATE_M, le=MAX_STORE_WIDTH_M)
    y: float = Field(ge=MIN_COORDINATE_M, le=MAX_STORE_HEIGHT_M)
    width: float = Field(ge=MIN_FIXTURE_WIDTH_M, le=MAX_FIXTURE_WIDTH_M)
    height: float = Field(ge=MIN_FIXTURE_HEIGHT_M, le=MAX_FIXTURE_HEIGHT_M)


class FixtureCreate(BaseModel):
    """Create store fixture request payload."""

    fixture_type: FixtureType
    label: str = Field(default="", max_length=MAX_LABEL_LENGTH)
    rect: FixtureRectSchema
    rotation: ShelfRotation = DEFAULT_SHELF_ROTATION
    open_side: FixtureOpenSide = DEFAULT_FIXTURE_OPEN_SIDE


class FixtureUpdate(BaseModel):
    """Update store fixture request payload."""

    fixture_type: FixtureType | None = None
    label: str | None = Field(default=None, max_length=MAX_LABEL_LENGTH)
    rect: FixtureRectSchema | None = None
    rotation: ShelfRotation | None = None
    open_side: FixtureOpenSide | None = None


class FixtureResponse(BaseModel):
    """Store fixture API response payload."""

    model_config = ConfigDict(from_attributes=True)

    fixture_id: str
    fixture_type: str
    label: str
    x: float
    y: float
    width: float
    height: float
    rotation: int
    open_side: str
    demo_status: DemoStatusResponse | None = None


class SupermarketCloneRequest(BaseModel):
    """Clone supermarket request payload."""

    name: str = Field(min_length=MIN_TEXT_LENGTH, max_length=MAX_NAME_LENGTH)
    location: str = Field(min_length=MIN_TEXT_LENGTH, max_length=MAX_LOCATION_LENGTH)
    include_products: bool = True


class ShelfTemplateCreate(BaseModel):
    """Create shelf template request payload."""

    name: str = Field(min_length=MIN_TEXT_LENGTH, max_length=MAX_LABEL_LENGTH)
    width: float = Field(ge=MIN_SHELF_WIDTH_M, le=MAX_SHELF_WIDTH_M)
    height: float = Field(ge=MIN_SHELF_HEIGHT_M, le=MAX_SHELF_HEIGHT_M)
    shape: ShelfShape = DEFAULT_SHELF_SHAPE
    shelf_type: ShelfType = DEFAULT_SHELF_TYPE
    color: ShelfColor = DEFAULT_SHELF_COLOR
    icon: ShelfIcon = DEFAULT_SHELF_ICON


class ShelfTemplateResponse(BaseModel):
    """Shelf template API response payload."""

    model_config = ConfigDict(from_attributes=True)

    template_id: str
    name: str
    width: float
    height: float
    shape: str
    shelf_type: str
    color: str
    icon: str
    demo_status: DemoStatusResponse | None = None


class ShelfTemplateListResponse(BaseModel):
    """Shelf template collection response payload."""

    templates: list[ShelfTemplateResponse] = Field(default_factory=list)
    demo_status: DemoStatusResponse | None = None


class SupermarketResponse(BaseModel):
    """Supermarket API response payload."""

    model_config = ConfigDict(from_attributes=True)

    supermarket_id: str
    name: str
    location: str
    width: float
    height: float
    shelves: list[ShelfResponse] = Field(default_factory=list)
    fixtures: list[FixtureResponse] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    demo_status: DemoStatusResponse | None = None


class SupermarketListResponse(BaseModel):
    """Supermarket collection response payload."""

    stores: list[SupermarketResponse] = Field(default_factory=list)
    demo_status: DemoStatusResponse | None = None


class LoginRequest(BaseModel):
    """Manager login credentials payload."""

    username: str = Field(min_length=MIN_USERNAME_LENGTH, max_length=MAX_USERNAME_LENGTH)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_BYTES)


class UserResponse(BaseModel):
    """Authenticated user profile payload."""

    user_id: str
    username: str
    role: str


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str = TOKEN_TYPE_BEARER
    expires_in_seconds: int
    user: UserResponse
