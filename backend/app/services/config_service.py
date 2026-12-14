"""Public configuration service."""

from __future__ import annotations

from app.constants import (
    ALLOW_SHELF_OVERLAP,
    API_V1_PREFIX,
    COORDINATE_UNIT,
    DEMO_MAX_EDITS,
    DEMO_TTL_SECONDS,
    EXPIRY_WARNING_DAYS,
    GRID_SNAP_STEP_M,
    MAX_BARCODE_LENGTH,
    MAX_SHELF_HEIGHT_M,
    MAX_SHELF_NUMBER,
    MAX_SHELF_WIDTH_M,
    MAX_STORE_HEIGHT_M,
    MAX_STORE_WIDTH_M,
    MIN_BARCODE_LENGTH,
    MIN_SHELF_HEIGHT_M,
    MIN_SHELF_NUMBER,
    MIN_SHELF_WIDTH_M,
    MIN_STORE_HEIGHT_M,
    MIN_STORE_WIDTH_M,
    VALID_SHELF_ROTATIONS,
    VALID_SHELF_SHAPES,
)
from app.schemas import (
    BarcodeLimitsSchema,
    ConfigResponse,
    DemoLimitsSchema,
    ShelfLimitsSchema,
    StoreLimitsSchema,
)


def get_public_config() -> ConfigResponse:
    """Build config response from constants."""
    return ConfigResponse(
        api_version=API_V1_PREFIX,
        coordinate_unit=COORDINATE_UNIT,
        grid_snap_step_m=GRID_SNAP_STEP_M,
        allow_shelf_overlap=ALLOW_SHELF_OVERLAP,
        expiry_warning_days=EXPIRY_WARNING_DAYS,
        store_limits=StoreLimitsSchema(
            min_width_m=MIN_STORE_WIDTH_M,
            max_width_m=MAX_STORE_WIDTH_M,
            min_height_m=MIN_STORE_HEIGHT_M,
            max_height_m=MAX_STORE_HEIGHT_M,
        ),
        shelf_limits=ShelfLimitsSchema(
            min_width_m=MIN_SHELF_WIDTH_M,
            max_width_m=MAX_SHELF_WIDTH_M,
            min_height_m=MIN_SHELF_HEIGHT_M,
            max_height_m=MAX_SHELF_HEIGHT_M,
            min_number=MIN_SHELF_NUMBER,
            max_number=MAX_SHELF_NUMBER,
            shapes=list(VALID_SHELF_SHAPES),
            rotations=list(VALID_SHELF_ROTATIONS),
        ),
        barcode_limits=BarcodeLimitsSchema(
            min_length=MIN_BARCODE_LENGTH,
            max_length=MAX_BARCODE_LENGTH,
        ),
        demo_limits=DemoLimitsSchema(
            max_edits=DEMO_MAX_EDITS,
            ttl_seconds=DEMO_TTL_SECONDS,
        ),
    )
