"""Public configuration service."""

from __future__ import annotations

from app.constants import (
    ALLOW_SHELF_OVERLAP,
    API_V1_PREFIX,
    COORDINATE_UNIT,
    DEFAULT_AISLE_GAP_M,
    DEMO_MAX_EDITS,
    DEMO_TTL_SECONDS,
    EXPIRY_WARNING_DAYS,
    GRID_SNAP_STEP_M,
    MAX_AISLE_GAP_M,
    MAX_BARCODE_LENGTH,
    MAX_FIXTURE_HEIGHT_M,
    MAX_FIXTURE_WIDTH_M,
    MAX_SHELF_HEIGHT_M,
    MAX_SHELF_NUMBER,
    MAX_SHELF_WIDTH_M,
    MAX_STORE_HEIGHT_M,
    MAX_STORE_WIDTH_M,
    MIN_AISLE_GAP_M,
    MIN_BARCODE_LENGTH,
    MIN_FIXTURE_HEIGHT_M,
    MIN_FIXTURE_WIDTH_M,
    MIN_SHELF_HEIGHT_M,
    MIN_SHELF_NUMBER,
    MIN_SHELF_WIDTH_M,
    MIN_STORE_HEIGHT_M,
    MIN_STORE_WIDTH_M,
    SHELF_COLOR_PALETTE,
    VALID_FIXTURE_OPEN_SIDES,
    VALID_FIXTURE_TYPES,
    VALID_SHELF_COLORS,
    VALID_SHELF_ICONS,
    VALID_SHELF_ROTATIONS,
    VALID_SHELF_SHAPES,
    VALID_SHELF_TYPES,
)
from app.schemas import (
    AisleLimitsSchema,
    BarcodeLimitsSchema,
    ConfigResponse,
    DemoLimitsSchema,
    FixtureLimitsSchema,
    ShelfColorPresetSchema,
    ShelfLimitsSchema,
    StoreLimitsSchema,
)
from app.settings import Settings


def get_public_config(settings: Settings | None = None) -> ConfigResponse:
    """Build config response from constants and runtime settings."""
    max_edits = DEMO_MAX_EDITS if settings is None else settings.demo_max_edits
    ttl_seconds = DEMO_TTL_SECONDS if settings is None else settings.demo_ttl_seconds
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
            types=list(VALID_SHELF_TYPES),
            colors=list(VALID_SHELF_COLORS),
            icons=list(VALID_SHELF_ICONS),
        ),
        fixture_limits=FixtureLimitsSchema(
            min_width_m=MIN_FIXTURE_WIDTH_M,
            max_width_m=MAX_FIXTURE_WIDTH_M,
            min_height_m=MIN_FIXTURE_HEIGHT_M,
            max_height_m=MAX_FIXTURE_HEIGHT_M,
            types=list(VALID_FIXTURE_TYPES),
            open_sides=list(VALID_FIXTURE_OPEN_SIDES),
            rotations=list(VALID_SHELF_ROTATIONS),
        ),
        aisle_limits=AisleLimitsSchema(
            default_gap_m=DEFAULT_AISLE_GAP_M,
            min_gap_m=MIN_AISLE_GAP_M,
            max_gap_m=MAX_AISLE_GAP_M,
        ),
        shelf_color_palette=[
            ShelfColorPresetSchema(
                name=preset["name"],
                label=preset["label"],
                hex=preset["hex"],
            )
            for preset in SHELF_COLOR_PALETTE
        ],
        barcode_limits=BarcodeLimitsSchema(
            min_length=MIN_BARCODE_LENGTH,
            max_length=MAX_BARCODE_LENGTH,
        ),
        demo_limits=DemoLimitsSchema(
            max_edits=max_edits,
            ttl_seconds=ttl_seconds,
        ),
    )
