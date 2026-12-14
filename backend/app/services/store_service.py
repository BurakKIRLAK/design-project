"""Unified store, shelf, and product business service."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from app.constants import ERR_EMPTY_UPDATE
from app.exceptions import ValidationError
from app.models import (
    Dimensions,
    FloorRect,
    Product,
    ProductSpec,
    ProductUpdateSpec,
    Shelf,
    ShelfSpec,
    Supermarket,
    SupermarketSpec,
)
from app.schemas import (
    DeleteResponse,
    DemoStatusResponse,
    ProductCreate,
    ProductResponse,
    ProductSearchResponse,
    ProductUpdate,
    ShelfCreate,
    ShelfResponse,
    ShelfUpdate,
    SupermarketCreate,
    SupermarketListResponse,
    SupermarketResponse,
    SupermarketUpdate,
)
from app.services.store_backends import (
    ActorContext,
    DemoSessionManagerProtocol,
    DemoStoreBackend,
    ProductTarget,
    ShelfTarget,
    SqlStoreBackend,
    StoreBackendProtocol,
    StoreLockRegistry,
    StoreLockRegistryProtocol,
    StoreRepositoryProtocol,
    StoreTarget,
)

__all__ = [
    "ActorContext",
    "ProductTarget",
    "ShelfTarget",
    "StoreLockRegistry",
    "StoreService",
    "StoreTarget",
]


def _default_id_generator() -> str:
    return str(uuid.uuid4())


def _require_any_field(*values: object) -> None:
    if all(value is None for value in values):
        raise ValidationError(ERR_EMPTY_UPDATE)


def _product_to_response(
    product: Product,
    demo_status: DemoStatusResponse | None = None,
) -> ProductResponse:
    return ProductResponse(
        product_id=product.product_id,
        name=product.name,
        barcode=product.barcode,
        expiration_date=product.expiration_date,
        shelf_number=product.shelf_number,
        pos_x=product.pos_x,
        pos_y=product.pos_y,
        demo_status=demo_status,
    )


def _shelf_to_response(
    shelf: Shelf,
    demo_status: DemoStatusResponse | None = None,
) -> ShelfResponse:
    return ShelfResponse(
        shelf_number=shelf.shelf_number,
        label=shelf.label,
        x=shelf.x,
        y=shelf.y,
        width=shelf.width,
        height=shelf.height,
        shape=shelf.shape,
        rotation=shelf.rotation,
        products=[_product_to_response(product) for product in shelf.products],
        demo_status=demo_status,
    )


def _store_to_response(
    store: Supermarket,
    demo_status: DemoStatusResponse | None = None,
) -> SupermarketResponse:
    return SupermarketResponse(
        supermarket_id=store.supermarket_id,
        name=store.name,
        location=store.location,
        width=store.width,
        height=store.height,
        shelves=[_shelf_to_response(shelf) for shelf in store.shelves],
        demo_status=demo_status,
    )


class StoreService:
    """Coordinate store operations for manager and demo."""

    def __init__(
        self,
        store_repo: StoreRepositoryProtocol,
        demo_manager: DemoSessionManagerProtocol,
        store_locks: StoreLockRegistryProtocol,
        id_generator: Callable[[], str] | None = None,
    ) -> None:
        """Initialize store service."""
        self._id_generator = _default_id_generator if id_generator is None else id_generator
        self._demo_backend: StoreBackendProtocol = DemoStoreBackend(demo_manager)
        self._sql_backend: StoreBackendProtocol = SqlStoreBackend(store_repo, store_locks)

    async def list_stores(self, actor: ActorContext) -> SupermarketListResponse:
        """List supermarkets belonging to actor."""
        stores, demo_status = await self._backend_for(actor).list_stores(actor)
        return SupermarketListResponse(
            stores=[_store_to_response(store) for store in stores],
            demo_status=demo_status,
        )

    async def create_store(
        self,
        actor: ActorContext,
        payload: SupermarketCreate,
    ) -> SupermarketResponse:
        """Create supermarket with floor dimensions."""
        store = Supermarket(
            SupermarketSpec(
                supermarket_id=self._id_generator(),
                name=payload.name,
                location=payload.location,
                size=Dimensions(width=payload.size.width, height=payload.size.height),
            )
        )
        created, demo_status = await self._backend_for(actor).create_store(actor, store)
        return _store_to_response(created, demo_status=demo_status)

    async def get_store(self, target: StoreTarget) -> SupermarketResponse:
        """Get single supermarket for actor."""
        store, demo_status = await self._backend_for(target.actor).get_store(target)
        return _store_to_response(store, demo_status=demo_status)

    async def update_store(
        self,
        target: StoreTarget,
        payload: SupermarketUpdate,
    ) -> SupermarketResponse:
        """Update supermarket metadata or floor size."""
        _require_any_field(payload.name, payload.location, payload.size)
        updated, demo_status = await self._backend_for(target.actor).update_store(target, payload)
        return _store_to_response(updated, demo_status=demo_status)

    async def delete_store(self, target: StoreTarget) -> DeleteResponse:
        """Delete owned supermarket and contents."""
        demo_status = await self._backend_for(target.actor).delete_store(target)
        return DeleteResponse(deleted=True, demo_status=demo_status)

    async def add_shelf(self, target: StoreTarget, payload: ShelfCreate) -> ShelfResponse:
        """Add validated shelf to supermarket."""
        shelf = Shelf(
            ShelfSpec(
                shelf_number=payload.shelf_number,
                label=payload.label,
                rect=FloorRect(
                    x=payload.rect.x,
                    y=payload.rect.y,
                    width=payload.rect.width,
                    height=payload.rect.height,
                ),
                shape=payload.shape,
                rotation=payload.rotation,
            )
        )
        created, demo_status = await self._backend_for(target.actor).add_shelf(target, shelf)
        return _shelf_to_response(created, demo_status=demo_status)

    async def update_shelf(self, target: ShelfTarget, payload: ShelfUpdate) -> ShelfResponse:
        """Update shelf geometry, shape, rotation, or label."""
        _require_any_field(payload.label, payload.rect, payload.shape, payload.rotation)
        updated, demo_status = await self._backend_for(target.actor).update_shelf(target, payload)
        return _shelf_to_response(updated, demo_status=demo_status)

    async def delete_shelf(self, target: ShelfTarget, force: bool = False) -> DeleteResponse:
        """Delete shelf enforcing emptiness guard."""
        demo_status = await self._backend_for(target.actor).delete_shelf(target, force)
        return DeleteResponse(deleted=True, demo_status=demo_status)

    async def add_product(
        self,
        target: StoreTarget,
        payload: ProductCreate,
    ) -> ProductResponse:
        """Add product to store shelf."""
        product = Product(
            ProductSpec(
                product_id=self._id_generator(),
                name=payload.name,
                barcode=payload.barcode,
                expiration_date=payload.expiration_date,
                shelf_number=payload.shelf_number,
                pos_x=payload.pos_x,
                pos_y=payload.pos_y,
            )
        )
        created, demo_status = await self._backend_for(target.actor).add_product(target, product)
        return _product_to_response(created, demo_status=demo_status)

    async def update_product(
        self,
        target: ProductTarget,
        payload: ProductUpdate,
    ) -> ProductResponse:
        """Update product attributes or shelf assignment."""
        _require_any_field(
            payload.name,
            payload.barcode,
            payload.expiration_date,
            payload.shelf_number,
            payload.pos_x,
            payload.pos_y,
        )
        update_spec = ProductUpdateSpec(
            name=payload.name,
            barcode=payload.barcode,
            expiration_date=payload.expiration_date,
            shelf_number=payload.shelf_number,
            pos_x=payload.pos_x,
            pos_y=payload.pos_y,
        )
        updated, demo_status = await self._backend_for(target.actor).update_product(
            target, update_spec
        )
        return _product_to_response(updated, demo_status=demo_status)

    async def delete_product(self, target: ProductTarget) -> DeleteResponse:
        """Delete product from store shelf."""
        demo_status = await self._backend_for(target.actor).delete_product(target)
        return DeleteResponse(deleted=True, demo_status=demo_status)

    async def search_products(
        self,
        target: StoreTarget,
        query_text: str,
    ) -> ProductSearchResponse:
        """Search products by name or barcode."""
        found, demo_status = await self._backend_for(target.actor).search_products(
            target, query_text
        )
        return ProductSearchResponse(
            products=[_product_to_response(product) for product in found],
            demo_status=demo_status,
        )

    def _backend_for(self, actor: ActorContext) -> StoreBackendProtocol:
        return self._demo_backend if actor.is_demo else self._sql_backend
