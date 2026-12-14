"""Unified store, shelf, and product business service."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

from app.constants import ERR_EMPTY_UPDATE, ERR_ITEM_NOT_FOUND, ERR_UNAUTHORIZED
from app.exceptions import AuthenticationError, ItemNotFoundError, ValidationError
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
    User,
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
from app.storage.demo_store import DemoSession, DemoSessionManager
from app.storage.store_repository import StoreProductRef, StoreRepository

_T = TypeVar("_T")


@dataclass(frozen=True)
class ActorContext:
    """Caller identity for manager or demo."""

    is_demo: bool
    user: User | None = None
    demo_session_id: str | None = None


@dataclass(frozen=True)
class StoreTarget:
    """Target supermarket reference for actor."""

    actor: ActorContext
    supermarket_id: str


@dataclass(frozen=True)
class ShelfTarget:
    """Target shelf reference for actor."""

    actor: ActorContext
    supermarket_id: str
    shelf_number: int


@dataclass(frozen=True)
class ProductTarget:
    """Target product reference for actor."""

    actor: ActorContext
    supermarket_id: str
    product_id: str


class StoreLockRegistry:
    """Per-owner async locks for SQLite writes."""

    def __init__(self) -> None:
        """Initialize store lock registry."""
        self._locks: dict[str, asyncio.Lock] = {}

    def for_owner(self, owner_user_id: str) -> asyncio.Lock:
        """Return shared lock for owner."""
        lock = self._locks.get(owner_user_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[owner_user_id] = lock
        return lock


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
        store_repo: StoreRepository,
        demo_manager: DemoSessionManager,
        store_locks: StoreLockRegistry,
    ) -> None:
        """Initialize store service."""
        self._store_repo = store_repo
        self._demo_manager = demo_manager
        self._store_locks = store_locks

    async def list_stores(self, actor: ActorContext) -> SupermarketListResponse:
        """List supermarkets belonging to actor."""
        if actor.is_demo:
            stores, status = await self._run_demo_read(
                actor,
                lambda session: list(session.stores.values()),
            )
            return SupermarketListResponse(
                stores=[_store_to_response(store) for store in stores],
                demo_status=status,
            )

        owner_id = self._require_owner_id(actor)
        stores = await self._store_repo.list_by_owner(owner_id)
        return SupermarketListResponse(stores=[_store_to_response(store) for store in stores])

    async def create_store(
        self,
        actor: ActorContext,
        payload: SupermarketCreate,
    ) -> SupermarketResponse:
        """Create supermarket with floor dimensions."""
        store = Supermarket(
            SupermarketSpec(
                supermarket_id=str(uuid.uuid4()),
                name=payload.name,
                location=payload.location,
                size=Dimensions(width=payload.size.width, height=payload.size.height),
            )
        )
        if actor.is_demo:

            def _op(session: DemoSession) -> Supermarket:
                session.stores[store.supermarket_id] = store
                return store

            created, status = await self._run_demo_mutation(actor, _op)
            return _store_to_response(created, demo_status=status)

        created = await self._run_owner_mutation(
            actor,
            lambda owner_id: self._store_repo.create_supermarket(store, owner_id),
        )
        return _store_to_response(created)

    async def get_store(self, target: StoreTarget) -> SupermarketResponse:
        """Get single supermarket for actor."""
        if target.actor.is_demo:
            store, status = await self._run_demo_read(
                target.actor,
                lambda session: self._get_demo_store(session, target.supermarket_id),
            )
            return _store_to_response(store, demo_status=status)

        owner_id = self._require_owner_id(target.actor)
        store = await self._get_owned_store(target.supermarket_id, owner_id)
        return _store_to_response(store)

    async def update_store(
        self,
        target: StoreTarget,
        payload: SupermarketUpdate,
    ) -> SupermarketResponse:
        """Update supermarket metadata or floor size."""
        if payload.name is None and payload.location is None and payload.size is None:
            raise ValidationError(ERR_EMPTY_UPDATE)

        if target.actor.is_demo:

            def _op(session: DemoSession) -> Supermarket:
                store = self._get_demo_store(session, target.supermarket_id)
                self._apply_store_updates(store, payload)
                return store

            updated, status = await self._run_demo_mutation(target.actor, _op)
            return _store_to_response(updated, demo_status=status)

        async def _persist(owner_id: str) -> Supermarket:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            self._apply_store_updates(store, payload)
            return await self._store_repo.update_supermarket(store, owner_id)

        updated = await self._run_owner_mutation(target.actor, _persist)
        return _store_to_response(updated)

    async def delete_store(self, target: StoreTarget) -> DeleteResponse:
        """Delete owned supermarket and contents."""
        if target.actor.is_demo:

            def _op(session: DemoSession) -> None:
                if target.supermarket_id not in session.stores:
                    raise ItemNotFoundError(
                        ERR_ITEM_NOT_FOUND.format(
                            item="Supermarket",
                            identifier=target.supermarket_id,
                        )
                    )
                del session.stores[target.supermarket_id]

            _, status = await self._run_demo_mutation(target.actor, _op)
            return DeleteResponse(deleted=True, demo_status=status)

        await self._run_owner_mutation(
            target.actor,
            lambda owner_id: self._store_repo.delete_supermarket(target.supermarket_id, owner_id),
        )
        return DeleteResponse(deleted=True)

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
        if target.actor.is_demo:

            def _op(session: DemoSession) -> Shelf:
                store = self._get_demo_store(session, target.supermarket_id)
                store.add_shelf(shelf)
                return shelf

            created, status = await self._run_demo_mutation(target.actor, _op)
            return _shelf_to_response(created, demo_status=status)

        async def _persist(owner_id: str) -> Shelf:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.add_shelf(shelf)
            return await self._store_repo.add_shelf(target.supermarket_id, shelf)

        created = await self._run_owner_mutation(target.actor, _persist)
        return _shelf_to_response(created)

    async def update_shelf(self, target: ShelfTarget, payload: ShelfUpdate) -> ShelfResponse:
        """Update shelf geometry, shape, rotation, or label."""
        if (
            payload.label is None
            and payload.rect is None
            and payload.shape is None
            and payload.rotation is None
        ):
            raise ValidationError(ERR_EMPTY_UPDATE)

        if target.actor.is_demo:

            def _op(session: DemoSession) -> Shelf:
                store = self._get_demo_store(session, target.supermarket_id)
                return self._apply_shelf_updates(store, target.shelf_number, payload)

            updated, status = await self._run_demo_mutation(target.actor, _op)
            return _shelf_to_response(updated, demo_status=status)

        async def _persist(owner_id: str) -> Shelf:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            updated = self._apply_shelf_updates(store, target.shelf_number, payload)
            return await self._store_repo.update_shelf(target.supermarket_id, updated)

        updated = await self._run_owner_mutation(target.actor, _persist)
        return _shelf_to_response(updated)

    async def delete_shelf(self, target: ShelfTarget, force: bool = False) -> DeleteResponse:
        """Delete shelf enforcing emptiness guard."""
        if target.actor.is_demo:

            def _op(session: DemoSession) -> None:
                store = self._get_demo_store(session, target.supermarket_id)
                store.remove_shelf(target.shelf_number, force=force)

            _, status = await self._run_demo_mutation(target.actor, _op)
            return DeleteResponse(deleted=True, demo_status=status)

        async def _persist(owner_id: str) -> None:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.remove_shelf(target.shelf_number, force=force)
            await self._store_repo.remove_shelf(target.supermarket_id, target.shelf_number, force)

        await self._run_owner_mutation(target.actor, _persist)
        return DeleteResponse(deleted=True)

    async def add_product(
        self,
        target: StoreTarget,
        payload: ProductCreate,
    ) -> ProductResponse:
        """Add product to store shelf."""
        product = Product(
            ProductSpec(
                product_id=str(uuid.uuid4()),
                name=payload.name,
                barcode=payload.barcode,
                expiration_date=payload.expiration_date,
                shelf_number=payload.shelf_number,
                pos_x=payload.pos_x,
                pos_y=payload.pos_y,
            )
        )
        if target.actor.is_demo:

            def _op(session: DemoSession) -> Product:
                store = self._get_demo_store(session, target.supermarket_id)
                store.add_product(product)
                return product

            created, status = await self._run_demo_mutation(target.actor, _op)
            return _product_to_response(created, demo_status=status)

        async def _persist(owner_id: str) -> Product:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.add_product(product)
            return await self._store_repo.add_product(
                StoreProductRef(target.supermarket_id, product)
            )

        created = await self._run_owner_mutation(target.actor, _persist)
        return _product_to_response(created)

    async def update_product(
        self,
        target: ProductTarget,
        payload: ProductUpdate,
    ) -> ProductResponse:
        """Update product attributes or shelf assignment."""
        if (
            payload.name is None
            and payload.barcode is None
            and payload.expiration_date is None
            and payload.shelf_number is None
            and payload.pos_x is None
            and payload.pos_y is None
        ):
            raise ValidationError(ERR_EMPTY_UPDATE)

        update_spec = ProductUpdateSpec(
            name=payload.name,
            barcode=payload.barcode,
            expiration_date=payload.expiration_date,
            shelf_number=payload.shelf_number,
            pos_x=payload.pos_x,
            pos_y=payload.pos_y,
        )
        if target.actor.is_demo:

            def _op(session: DemoSession) -> Product:
                store = self._get_demo_store(session, target.supermarket_id)
                return store.update_product(target.product_id, update_spec)

            updated, status = await self._run_demo_mutation(target.actor, _op)
            return _product_to_response(updated, demo_status=status)

        async def _persist(owner_id: str) -> Product:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            updated = store.update_product(target.product_id, update_spec)
            return await self._store_repo.update_product(
                StoreProductRef(target.supermarket_id, updated)
            )

        updated = await self._run_owner_mutation(target.actor, _persist)
        return _product_to_response(updated)

    async def delete_product(self, target: ProductTarget) -> DeleteResponse:
        """Delete product from store shelf."""
        if target.actor.is_demo:

            def _op(session: DemoSession) -> None:
                store = self._get_demo_store(session, target.supermarket_id)
                store.remove_product(target.product_id)

            _, status = await self._run_demo_mutation(target.actor, _op)
            return DeleteResponse(deleted=True, demo_status=status)

        async def _persist(owner_id: str) -> None:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.remove_product(target.product_id)
            await self._store_repo.delete_product(target.supermarket_id, target.product_id)

        await self._run_owner_mutation(target.actor, _persist)
        return DeleteResponse(deleted=True)

    async def search_products(
        self,
        target: StoreTarget,
        query_text: str,
    ) -> ProductSearchResponse:
        """Search products by name or barcode."""
        cleaned = query_text.strip().lower()
        if target.actor.is_demo:

            def _op(session: DemoSession) -> list[Product]:
                store = self._get_demo_store(session, target.supermarket_id)
                products = store.get_all_products()
                if not cleaned:
                    return sorted(products, key=lambda item: item.name.lower())
                matches = [
                    item
                    for item in products
                    if cleaned in item.name.lower() or cleaned in item.barcode
                ]
                return sorted(matches, key=lambda item: item.name.lower())

            found, status = await self._run_demo_read(target.actor, _op)
            return ProductSearchResponse(
                products=[_product_to_response(product) for product in found],
                demo_status=status,
            )

        owner_id = self._require_owner_id(target.actor)
        await self._get_owned_store(target.supermarket_id, owner_id)
        found = await self._store_repo.search_products(target.supermarket_id, query_text)
        return ProductSearchResponse(products=[_product_to_response(product) for product in found])

    async def _run_demo_read(
        self,
        actor: ActorContext,
        operation: Callable[[DemoSession], _T],
    ) -> tuple[_T, DemoStatusResponse]:
        session_id = self._require_demo_id(actor)
        return await self._demo_manager.run_read_op(session_id, operation)

    async def _run_demo_mutation(
        self,
        actor: ActorContext,
        operation: Callable[[DemoSession], _T],
    ) -> tuple[_T, DemoStatusResponse]:
        session_id = self._require_demo_id(actor)
        return await self._demo_manager.run_mutating_op(session_id, operation)

    async def _run_owner_mutation(
        self,
        actor: ActorContext,
        operation: Callable[[str], Awaitable[_T]],
    ) -> _T:
        owner_id = self._require_owner_id(actor)
        async with self._store_locks.for_owner(owner_id):
            return await operation(owner_id)

    def _require_owner_id(self, actor: ActorContext) -> str:
        if actor.user is None:
            raise AuthenticationError(ERR_UNAUTHORIZED)
        return actor.user.user_id

    def _require_demo_id(self, actor: ActorContext) -> str:
        if not actor.demo_session_id:
            raise AuthenticationError(ERR_UNAUTHORIZED)
        return actor.demo_session_id

    def _get_demo_store(self, session: DemoSession, supermarket_id: str) -> Supermarket:
        store = session.stores.get(supermarket_id)
        if store is None:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Supermarket", identifier=supermarket_id)
            )
        return store

    async def _get_owned_store(self, supermarket_id: str, owner_user_id: str) -> Supermarket:
        store = await self._store_repo.get_by_id(supermarket_id, owner_user_id)
        if store is None:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Supermarket", identifier=supermarket_id)
            )
        return store

    def _apply_store_updates(self, store: Supermarket, payload: SupermarketUpdate) -> None:
        if payload.size is not None:
            store.size = Dimensions(width=payload.size.width, height=payload.size.height)
        if payload.name is not None:
            store.name = payload.name
        if payload.location is not None:
            store.location = payload.location

    def _apply_shelf_updates(
        self,
        store: Supermarket,
        shelf_number: int,
        payload: ShelfUpdate,
    ) -> Shelf:
        shelf = store.get_shelf(shelf_number)
        if payload.rect is not None:
            store.update_shelf_rect(
                shelf_number,
                FloorRect(
                    x=payload.rect.x,
                    y=payload.rect.y,
                    width=payload.rect.width,
                    height=payload.rect.height,
                ),
            )
        if payload.label is not None:
            shelf.label = payload.label
        if payload.shape is not None:
            shelf.shape = payload.shape
        if payload.rotation is not None:
            shelf.rotation = payload.rotation
        return shelf
