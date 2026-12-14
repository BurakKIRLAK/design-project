"""System health and config routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.constants import API_V1_PREFIX, APP_VERSION
from app.schemas import ConfigResponse, HealthResponse
from app.services.config_service import get_public_config

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return service health status."""
    return HealthResponse(status="ok", version=APP_VERSION)


@router.get(f"{API_V1_PREFIX}/config", response_model=ConfigResponse)
async def read_config() -> ConfigResponse:
    """Return shared domain configuration."""
    return get_public_config()
