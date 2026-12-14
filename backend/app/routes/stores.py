"""Supermarket, shelf, and product CRUD API routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.constants import API_V1_PREFIX, MAX_NAME_LENGTH
from app.dependencies import (
    check_general_rate_limit,
    get_current_actor,
    get_store_service,
)
from app.schemas import (
    DeleteResponse,
    FixtureCreate,
    FixtureResponse,
    FixtureUpdate,
    ProductCreate,
    ProductResponse,
    ProductSearchResponse,
    ProductUpdate,
    ShelfBatchLayoutRequest,
    ShelfBatchLayoutResponse,
    ShelfCreate,
    ShelfResponse,
    ShelfUpdate,
    SupermarketCloneRequest,
    SupermarketCreate,
    SupermarketListResponse,
    SupermarketResponse,
    SupermarketUpdate,
)
from app.services.store_service import (
    ActorContext,
    FixtureTarget,
    ProductTarget,
    ShelfTarget,
    StoreService,
    StoreTarget,
)

router = APIRouter(
    prefix=f"{API_V1_PREFIX}/stores",
    tags=["stores"],
    dependencies=[Depends(check_general_rate_limit)],
)


@router.get("", response_model=SupermarketListResponse)
async def list_stores(
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> SupermarketListResponse:
    """List stores for current actor."""
    return await service.list_stores(actor)


@router.post(
    "",
    response_model=SupermarketResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_store(
    payload: SupermarketCreate,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> SupermarketResponse:
    """Create new supermarket."""
    return await service.create_store(actor, payload)


@router.get("/{supermarket_id}", response_model=SupermarketResponse)
async def get_store(
    supermarket_id: str,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> SupermarketResponse:
    """Get single supermarket with shelves."""
    return await service.get_store(StoreTarget(actor, supermarket_id))


@router.patch("/{supermarket_id}", response_model=SupermarketResponse)
async def update_store(
    supermarket_id: str,
    payload: SupermarketUpdate,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> SupermarketResponse:
    """Update supermarket metadata or dimensions."""
    return await service.update_store(StoreTarget(actor, supermarket_id), payload)


@router.delete("/{supermarket_id}", response_model=DeleteResponse)
async def delete_store(
    supermarket_id: str,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> DeleteResponse:
    """Delete supermarket."""
    return await service.delete_store(StoreTarget(actor, supermarket_id))


@router.post(
    "/{supermarket_id}/clone",
    response_model=SupermarketResponse,
    status_code=status.HTTP_201_CREATED,
)
async def clone_store(
    supermarket_id: str,
    payload: SupermarketCloneRequest,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> SupermarketResponse:
    """Clone store layout and optional products."""
    return await service.clone_store(StoreTarget(actor, supermarket_id), payload)


@router.post(
    "/{supermarket_id}/shelves",
    response_model=ShelfResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_shelf(
    supermarket_id: str,
    payload: ShelfCreate,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> ShelfResponse:
    """Add shelf to supermarket."""
    return await service.add_shelf(StoreTarget(actor, supermarket_id), payload)


@router.patch("/{supermarket_id}/shelves/batch-layout", response_model=ShelfBatchLayoutResponse)
async def batch_update_shelves(
    supermarket_id: str,
    payload: ShelfBatchLayoutRequest,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> ShelfBatchLayoutResponse:
    """Move or rotate multiple shelves atomically."""
    return await service.batch_update_shelves(StoreTarget(actor, supermarket_id), payload)


@router.patch("/{supermarket_id}/shelves/{shelf_number}", response_model=ShelfResponse)
async def update_shelf(
    supermarket_id: str,
    shelf_number: int,
    payload: ShelfUpdate,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> ShelfResponse:
    """Move, resize, restyle, or relabel shelf."""
    return await service.update_shelf(ShelfTarget(actor, supermarket_id, shelf_number), payload)


@router.delete("/{supermarket_id}/shelves/{shelf_number}", response_model=DeleteResponse)
async def delete_shelf(
    supermarket_id: str,
    shelf_number: int,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
    force: bool = False,
) -> DeleteResponse:
    """Delete shelf from supermarket."""
    return await service.delete_shelf(ShelfTarget(actor, supermarket_id, shelf_number), force=force)


@router.post(
    "/{supermarket_id}/fixtures",
    response_model=FixtureResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_fixture(
    supermarket_id: str,
    payload: FixtureCreate,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> FixtureResponse:
    """Add architectural fixture to supermarket."""
    return await service.add_fixture(StoreTarget(actor, supermarket_id), payload)


@router.patch("/{supermarket_id}/fixtures/{fixture_id}", response_model=FixtureResponse)
async def update_fixture(
    supermarket_id: str,
    fixture_id: str,
    payload: FixtureUpdate,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> FixtureResponse:
    """Update architectural fixture."""
    return await service.update_fixture(FixtureTarget(actor, supermarket_id, fixture_id), payload)


@router.delete("/{supermarket_id}/fixtures/{fixture_id}", response_model=DeleteResponse)
async def delete_fixture(
    supermarket_id: str,
    fixture_id: str,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> DeleteResponse:
    """Delete architectural fixture."""
    return await service.delete_fixture(FixtureTarget(actor, supermarket_id, fixture_id))


@router.get("/{supermarket_id}/products/search", response_model=ProductSearchResponse)
async def search_products(
    supermarket_id: str,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
    q: Annotated[str, Query(max_length=MAX_NAME_LENGTH)] = "",
) -> ProductSearchResponse:
    """Search store products by name or barcode."""
    return await service.search_products(StoreTarget(actor, supermarket_id), q)


@router.post(
    "/{supermarket_id}/products",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_product(
    supermarket_id: str,
    payload: ProductCreate,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> ProductResponse:
    """Add product to shelf."""
    return await service.add_product(StoreTarget(actor, supermarket_id), payload)


@router.patch("/{supermarket_id}/products/{product_id}", response_model=ProductResponse)
async def update_product(
    supermarket_id: str,
    product_id: str,
    payload: ProductUpdate,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> ProductResponse:
    """Edit product details or move shelf."""
    return await service.update_product(ProductTarget(actor, supermarket_id, product_id), payload)


@router.delete("/{supermarket_id}/products/{product_id}", response_model=DeleteResponse)
async def delete_product(
    supermarket_id: str,
    product_id: str,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    service: Annotated[StoreService, Depends(get_store_service)],
) -> DeleteResponse:
    """Delete product from shelf."""
    return await service.delete_product(ProductTarget(actor, supermarket_id, product_id))
