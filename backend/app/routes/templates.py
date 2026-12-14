"""Account-level shelf template API routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.constants import API_V1_PREFIX
from app.dependencies import (
    check_general_rate_limit,
    get_current_actor,
    get_template_service,
)
from app.schemas import (
    DeleteResponse,
    ShelfTemplateCreate,
    ShelfTemplateListResponse,
    ShelfTemplateResponse,
)
from app.services.store_service import ActorContext
from app.services.template_service import TemplateService

router = APIRouter(
    prefix=f"{API_V1_PREFIX}/templates",
    tags=["templates"],
    dependencies=[Depends(check_general_rate_limit)],
)


@router.get("", response_model=ShelfTemplateListResponse)
async def list_templates(
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[TemplateService, Depends(get_template_service)],
) -> ShelfTemplateListResponse:
    """List saved shelf templates."""
    return await service.list_templates(actor)


@router.post(
    "",
    response_model=ShelfTemplateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_template(
    payload: ShelfTemplateCreate,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[TemplateService, Depends(get_template_service)],
) -> ShelfTemplateResponse:
    """Save new shelf template."""
    return await service.create_template(actor, payload)


@router.delete("/{template_id}", response_model=DeleteResponse)
async def delete_template(
    template_id: str,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[TemplateService, Depends(get_template_service)],
) -> DeleteResponse:
    """Delete shelf template by ID."""
    return await service.delete_template(actor, template_id)
