"""System health and config routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.constants import API_V1_PREFIX, APP_VERSION
from app.dependencies import get_app_settings
from app.schemas import ConfigResponse, HealthResponse
from app.services.config_service import get_public_config
from app.settings import Settings

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return service health status."""
    return HealthResponse(status="ok", version=APP_VERSION)


@router.get(f"{API_V1_PREFIX}/config", response_model=ConfigResponse)
async def read_config(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ConfigResponse:
    """Return shared domain configuration."""
    return get_public_config(settings)
