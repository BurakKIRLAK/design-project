"""Centralized API request and response schemas."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.constants import (
    DEFAULT_PRODUCT_POS_X,
    DEFAULT_PRODUCT_POS_Y,
    DEFAULT_SHELF_ROTATION,
    DEFAULT_SHELF_SHAPE,
    ERR_INVALID_SHELF_ROTATION,
    ERR_INVALID_SHELF_SHAPE,
    ERR_INVALID_TYPE,
    MAX_ID_LENGTH,
    MAX_LABEL_LENGTH,
    MAX_LOCATION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_PASSWORD_BYTES,
    MAX_PRODUCT_POS,
    MAX_SHELF_HEIGHT_M,
    MAX_SHELF_NUMBER,
    MAX_SHELF_WIDTH_M,
    MAX_STORE_HEIGHT_M,
    MAX_STORE_WIDTH_M,
    MAX_USERNAME_LENGTH,
    MIN_COORDINATE_M,
    MIN_PASSWORD_LENGTH,
    MIN_PRODUCT_POS,
    MIN_SHELF_HEIGHT_M,
    MIN_SHELF_NUMBER,
    MIN_SHELF_WIDTH_M,
    MIN_STORE_HEIGHT_M,
    MIN_STORE_WIDTH_M,
    MIN_TEXT_LENGTH,
    MIN_USERNAME_LENGTH,
    TOKEN_TYPE_BEARER,
    VALID_SHELF_ROTATIONS,
    VALID_SHELF_SHAPES,
)
from app.exceptions import ValidationError
from app.utils import (
    NumericBounds,
    normalize_barcode,
    parse_iso_date,
    validate_number_in_range,
)


def _validate_shelf_shape(raw_shape: object) -> str:
    if not isinstance(raw_shape, str):
        raise ValidationError(ERR_INVALID_TYPE.format(field="shape", expected="string"))
    cleaned = raw_shape.strip()
    if cleaned not in VALID_SHELF_SHAPES:
        raise ValidationError(ERR_INVALID_SHELF_SHAPE.format(value=cleaned))
    return cleaned


def _validate_shelf_rotation(raw_rotation: object) -> int:
    if isinstance(raw_rotation, bool) or not isinstance(raw_rotation, int):
        raise ValidationError(ERR_INVALID_TYPE.format(field="rotation", expected="integer"))
    if raw_rotation not in VALID_SHELF_ROTATIONS:
        raise ValidationError(ERR_INVALID_SHELF_ROTATION.format(value=raw_rotation))
    return raw_rotation


def _validate_unit_coord(raw_value: object) -> float:
    return validate_number_in_range(
        raw_value,
        "position",
        NumericBounds(MIN_PRODUCT_POS, MAX_PRODUCT_POS),
    )


StrictIsoDate = Annotated[date, BeforeValidator(parse_iso_date)]
NormalizedBarcode = Annotated[str, BeforeValidator(normalize_barcode)]
ShelfShape = Annotated[str, BeforeValidator(_validate_shelf_shape)]
ShelfRotation = Annotated[int, BeforeValidator(_validate_shelf_rotation)]
UnitCoordinate = Annotated[float, BeforeValidator(_validate_unit_coord)]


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


class ShelfLimitsSchema(BaseModel):
    """Shelf size and number bounds."""

    min_width_m: float
    max_width_m: float
    min_height_m: float
    max_height_m: float
    min_number: int
    max_number: int
    shapes: list[str]
    rotations: list[int]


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


class ShelfUpdate(BaseModel):
    """Update shelf request payload."""

    label: str | None = Field(default=None, min_length=MIN_TEXT_LENGTH, max_length=MAX_LABEL_LENGTH)
    rect: FloorRectSchema | None = None
    shape: ShelfShape | None = None
    rotation: ShelfRotation | None = None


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
    products: list[ProductResponse] = Field(default_factory=list)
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
