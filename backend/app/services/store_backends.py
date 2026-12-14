"""Storage protocols and actor-scoped backends."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Protocol, TypeVar

from app.constants import ERR_ITEM_NOT_FOUND, ERR_UNAUTHORIZED
from app.exceptions import AuthenticationError, ItemNotFoundError
from app.models import (
    Dimensions,
    FixtureUpdateSpec,
    FloorRect,
    Product,
    ProductUpdateSpec,
    Shelf,
    ShelfLayoutItemSpec,
    StoreFixture,
    Supermarket,
    User,
)
from app.schemas import (
    DemoStatusResponse,
    FixtureUpdate,
    ShelfUpdate,
    SupermarketUpdate,
)
from app.storage.demo_store import DemoSession
from app.storage.store_repository import StoreProductRef

_T = TypeVar("_T")


class AsyncLockProtocol(Protocol):
    """Async context manager lock contract."""

    async def __aenter__(self) -> object: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
        /,
    ) -> object: ...


class StoreLockRegistryProtocol(Protocol):
    """Per-owner lock provider contract."""

    def for_owner(self, owner_user_id: str) -> AsyncLockProtocol: ...


class StoreRepositoryProtocol(Protocol):
    """Persistent supermarket repository contract."""

    async def create_supermarket(self, store: Supermarket, owner_user_id: str) -> Supermarket: ...

    async def list_by_owner(self, owner_user_id: str) -> list[Supermarket]: ...

    async def get_by_id(self, supermarket_id: str, owner_user_id: str) -> Supermarket | None: ...

    async def update_supermarket(self, store: Supermarket, owner_user_id: str) -> Supermarket: ...

    async def delete_supermarket(self, supermarket_id: str, owner_user_id: str) -> None: ...

    async def add_shelf(self, supermarket_id: str, shelf: Shelf) -> Shelf: ...

    async def update_shelf(self, supermarket_id: str, shelf: Shelf) -> Shelf: ...

    async def batch_update_shelves(
        self, supermarket_id: str, shelves: list[Shelf]
    ) -> list[Shelf]: ...

    async def clone_supermarket(self, store: Supermarket, owner_user_id: str) -> Supermarket: ...

    async def remove_shelf(self, supermarket_id: str, shelf_number: int, force: bool) -> None: ...

    async def add_fixture(self, supermarket_id: str, fixture: StoreFixture) -> StoreFixture: ...

    async def update_fixture(self, supermarket_id: str, fixture: StoreFixture) -> StoreFixture: ...

    async def delete_fixture(self, supermarket_id: str, fixture_id: str) -> None: ...

    async def add_product(self, ref: StoreProductRef) -> Product: ...

    async def update_product(self, ref: StoreProductRef) -> Product: ...

    async def delete_product(self, supermarket_id: str, product_id: str) -> None: ...

    async def search_products(self, supermarket_id: str, query_text: str) -> list[Product]: ...


class DemoSessionManagerProtocol(Protocol):
    """In-memory demo session manager contract."""

    async def run_read_op(
        self,
        session_id: str,
        operation: Callable[[DemoSession], _T],
    ) -> tuple[_T, DemoStatusResponse]: ...

    async def run_mutating_op(
        self,
        session_id: str,
        operation: Callable[[DemoSession], _T],
    ) -> tuple[_T, DemoStatusResponse]: ...


class ActorContext:
    """Caller identity for manager or demo."""

    def __init__(
        self,
        is_demo: bool,
        user: User | None = None,
        demo_session_id: str | None = None,
    ) -> None:
        self.is_demo = is_demo
        self.user = user
        self.demo_session_id = demo_session_id

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ActorContext):
            return NotImplemented
        return (
            self.is_demo == other.is_demo
            and self.user == other.user
            and self.demo_session_id == other.demo_session_id
        )


class StoreTarget:
    """Target supermarket reference for actor."""

    def __init__(self, actor: ActorContext, supermarket_id: str) -> None:
        self.actor = actor
        self.supermarket_id = supermarket_id


class ShelfTarget:
    """Target shelf reference for actor."""

    def __init__(self, actor: ActorContext, supermarket_id: str, shelf_number: int) -> None:
        self.actor = actor
        self.supermarket_id = supermarket_id
        self.shelf_number = shelf_number


class ProductTarget:
    """Target product reference for actor."""

    def __init__(self, actor: ActorContext, supermarket_id: str, product_id: str) -> None:
        self.actor = actor
        self.supermarket_id = supermarket_id
        self.product_id = product_id


class FixtureTarget:
    """Target fixture reference for actor."""

    def __init__(self, actor: ActorContext, supermarket_id: str, fixture_id: str) -> None:
        self.actor = actor
        self.supermarket_id = supermarket_id
        self.fixture_id = fixture_id


@dataclass(frozen=True)
class ShelfOpResult:
    """Shelf mutation outcome with warnings."""

    shelf: Shelf
    warnings: list[str]


@dataclass(frozen=True)
class BatchLayoutResult:
    """Batch shelf layout outcome with warnings."""

    shelves: list[Shelf]
    warnings: list[str]
    shelf_warnings: dict[int, list[str]]


@dataclass(frozen=True)
class CloneStoreSpec:
    """Parameters for store cloning."""

    new_store_id: str
    name: str
    location: str
    include_products: bool
    id_generator: Callable[[], str]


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


class StoreBackendProtocol(Protocol):
    """Unified store persistence strategy contract."""

    async def list_stores(
        self, actor: ActorContext
    ) -> tuple[list[Supermarket], DemoStatusResponse | None]: ...

    async def create_store(
        self, actor: ActorContext, store: Supermarket
    ) -> tuple[Supermarket, DemoStatusResponse | None]: ...

    async def get_store(
        self, target: StoreTarget
    ) -> tuple[Supermarket, DemoStatusResponse | None]: ...

    async def update_store(
        self, target: StoreTarget, payload: SupermarketUpdate
    ) -> tuple[Supermarket, DemoStatusResponse | None]: ...

    async def delete_store(self, target: StoreTarget) -> DemoStatusResponse | None: ...

    async def clone_store(
        self, target: StoreTarget, spec: CloneStoreSpec
    ) -> tuple[Supermarket, DemoStatusResponse | None]: ...

    async def add_shelf(
        self, target: StoreTarget, shelf: Shelf
    ) -> tuple[ShelfOpResult, DemoStatusResponse | None]: ...

    async def update_shelf(
        self, target: ShelfTarget, payload: ShelfUpdate
    ) -> tuple[ShelfOpResult, DemoStatusResponse | None]: ...

    async def batch_update_shelves(
        self, target: StoreTarget, updates: list[ShelfLayoutItemSpec]
    ) -> tuple[BatchLayoutResult, DemoStatusResponse | None]: ...

    async def delete_shelf(self, target: ShelfTarget, force: bool) -> DemoStatusResponse | None: ...

    async def add_fixture(
        self, target: StoreTarget, fixture: StoreFixture
    ) -> tuple[StoreFixture, DemoStatusResponse | None]: ...

    async def update_fixture(
        self, target: FixtureTarget, payload: FixtureUpdate
    ) -> tuple[StoreFixture, DemoStatusResponse | None]: ...

    async def delete_fixture(self, target: FixtureTarget) -> DemoStatusResponse | None: ...

    async def add_product(
        self, target: StoreTarget, product: Product
    ) -> tuple[Product, DemoStatusResponse | None]: ...

    async def update_product(
        self, target: ProductTarget, spec: ProductUpdateSpec
    ) -> tuple[Product, DemoStatusResponse | None]: ...

    async def delete_product(self, target: ProductTarget) -> DemoStatusResponse | None: ...

    async def search_products(
        self, target: StoreTarget, query_text: str
    ) -> tuple[list[Product], DemoStatusResponse | None]: ...


def apply_store_updates(store: Supermarket, payload: SupermarketUpdate) -> None:
    """Apply validated metadata and size changes."""
    if payload.size is not None:
        store.size = Dimensions(width=payload.size.width, height=payload.size.height)
    if payload.name is not None:
        store.name = payload.name
    if payload.location is not None:
        store.location = payload.location


def apply_shelf_updates(store: Supermarket, shelf_number: int, payload: ShelfUpdate) -> Shelf:
    """Apply validated shelf geometry and style changes."""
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
    if payload.shelf_type is not None:
        shelf.shelf_type = payload.shelf_type
    if payload.color is not None:
        shelf.color = payload.color
    if payload.icon is not None:
        shelf.icon = payload.icon
    return shelf


def build_fixture_update_spec(payload: FixtureUpdate) -> FixtureUpdateSpec:
    """Convert FixtureUpdate schema into domain spec."""
    rect = (
        None
        if payload.rect is None
        else FloorRect(
            x=payload.rect.x,
            y=payload.rect.y,
            width=payload.rect.width,
            height=payload.rect.height,
        )
    )
    return FixtureUpdateSpec(
        fixture_type=payload.fixture_type,
        label=payload.label,
        rect=rect,
        rotation=payload.rotation,
        open_side=payload.open_side,
    )


class DemoStoreBackend:
    """In-RAM demo store backend."""

    def __init__(self, demo_manager: DemoSessionManagerProtocol) -> None:
        """Initialize demo store backend."""
        self._demo_manager = demo_manager

    async def list_stores(
        self, actor: ActorContext
    ) -> tuple[list[Supermarket], DemoStatusResponse | None]:
        """List stores in demo session."""
        return await self._run_read(actor, lambda session: list(session.stores.values()))

    async def create_store(
        self, actor: ActorContext, store: Supermarket
    ) -> tuple[Supermarket, DemoStatusResponse | None]:
        """Store new supermarket in demo RAM."""

        def _op(session: DemoSession) -> Supermarket:
            session.stores[store.supermarket_id] = store
            return store

        return await self._run_mutation(actor, _op)

    async def get_store(self, target: StoreTarget) -> tuple[Supermarket, DemoStatusResponse | None]:
        """Load demo supermarket by ID."""
        return await self._run_read(
            target.actor,
            lambda session: self._get_store(session, target.supermarket_id),
        )

    async def update_store(
        self, target: StoreTarget, payload: SupermarketUpdate
    ) -> tuple[Supermarket, DemoStatusResponse | None]:
        """Update demo supermarket in RAM."""

        def _op(session: DemoSession) -> Supermarket:
            store = self._get_store(session, target.supermarket_id)
            apply_store_updates(store, payload)
            return store

        return await self._run_mutation(target.actor, _op)

    async def delete_store(self, target: StoreTarget) -> DemoStatusResponse | None:
        """Delete demo supermarket from RAM."""

        def _op(session: DemoSession) -> None:
            if target.supermarket_id not in session.stores:
                raise ItemNotFoundError(
                    ERR_ITEM_NOT_FOUND.format(item="Supermarket", identifier=target.supermarket_id)
                )
            del session.stores[target.supermarket_id]

        _, status = await self._run_mutation(target.actor, _op)
        return status

    async def clone_store(
        self, target: StoreTarget, spec: CloneStoreSpec
    ) -> tuple[Supermarket, DemoStatusResponse | None]:
        """Clone demo supermarket in RAM."""

        def _op(session: DemoSession) -> Supermarket:
            source = self._get_store(session, target.supermarket_id)
            cloned = source.clone_for_store(
                new_store_id=spec.new_store_id,
                name=spec.name,
                location=spec.location,
                include_products=spec.include_products,
                id_generator=spec.id_generator,
            )
            session.stores[cloned.supermarket_id] = cloned
            return cloned

        return await self._run_mutation(target.actor, _op)

    async def add_shelf(
        self, target: StoreTarget, shelf: Shelf
    ) -> tuple[ShelfOpResult, DemoStatusResponse | None]:
        """Add shelf to demo supermarket."""

        def _op(session: DemoSession) -> ShelfOpResult:
            store = self._get_store(session, target.supermarket_id)
            store.add_shelf(shelf)
            return ShelfOpResult(shelf=shelf, warnings=store.get_shelf_warnings(shelf.shelf_number))

        return await self._run_mutation(target.actor, _op)

    async def update_shelf(
        self, target: ShelfTarget, payload: ShelfUpdate
    ) -> tuple[ShelfOpResult, DemoStatusResponse | None]:
        """Update shelf inside demo supermarket."""

        def _op(session: DemoSession) -> ShelfOpResult:
            store = self._get_store(session, target.supermarket_id)
            updated = apply_shelf_updates(store, target.shelf_number, payload)
            return ShelfOpResult(
                shelf=updated,
                warnings=store.get_shelf_warnings(updated.shelf_number),
            )

        return await self._run_mutation(target.actor, _op)

    async def batch_update_shelves(
        self, target: StoreTarget, updates: list[ShelfLayoutItemSpec]
    ) -> tuple[BatchLayoutResult, DemoStatusResponse | None]:
        """Apply batch shelf layout atomically in RAM."""

        def _op(session: DemoSession) -> BatchLayoutResult:
            store = self._get_store(session, target.supermarket_id)
            updated = store.apply_batch_shelf_layout(updates)
            per_shelf = {
                shelf.shelf_number: store.get_shelf_warnings(shelf.shelf_number)
                for shelf in updated
            }
            warnings = [msg for msgs in per_shelf.values() for msg in msgs]
            return BatchLayoutResult(shelves=updated, warnings=warnings, shelf_warnings=per_shelf)

        return await self._run_mutation(target.actor, _op)

    async def delete_shelf(self, target: ShelfTarget, force: bool) -> DemoStatusResponse | None:
        """Delete shelf from demo supermarket."""

        def _op(session: DemoSession) -> None:
            store = self._get_store(session, target.supermarket_id)
            store.remove_shelf(target.shelf_number, force=force)

        _, status = await self._run_mutation(target.actor, _op)
        return status

    async def add_fixture(
        self, target: StoreTarget, fixture: StoreFixture
    ) -> tuple[StoreFixture, DemoStatusResponse | None]:
        """Add fixture to demo supermarket."""

        def _op(session: DemoSession) -> StoreFixture:
            store = self._get_store(session, target.supermarket_id)
            store.add_fixture(fixture)
            return fixture

        return await self._run_mutation(target.actor, _op)

    async def update_fixture(
        self, target: FixtureTarget, payload: FixtureUpdate
    ) -> tuple[StoreFixture, DemoStatusResponse | None]:
        """Update fixture inside demo supermarket."""

        def _op(session: DemoSession) -> StoreFixture:
            store = self._get_store(session, target.supermarket_id)
            return store.update_fixture(target.fixture_id, build_fixture_update_spec(payload))

        return await self._run_mutation(target.actor, _op)

    async def delete_fixture(self, target: FixtureTarget) -> DemoStatusResponse | None:
        """Delete fixture from demo supermarket."""

        def _op(session: DemoSession) -> None:
            store = self._get_store(session, target.supermarket_id)
            store.remove_fixture(target.fixture_id)

        _, status = await self._run_mutation(target.actor, _op)
        return status

    async def add_product(
        self, target: StoreTarget, product: Product
    ) -> tuple[Product, DemoStatusResponse | None]:
        """Add product to demo shelf."""

        def _op(session: DemoSession) -> Product:
            store = self._get_store(session, target.supermarket_id)
            store.add_product(product)
            return product

        return await self._run_mutation(target.actor, _op)

    async def update_product(
        self, target: ProductTarget, spec: ProductUpdateSpec
    ) -> tuple[Product, DemoStatusResponse | None]:
        """Update product inside demo store."""

        def _op(session: DemoSession) -> Product:
            store = self._get_store(session, target.supermarket_id)
            return store.update_product(target.product_id, spec)

        return await self._run_mutation(target.actor, _op)

    async def delete_product(self, target: ProductTarget) -> DemoStatusResponse | None:
        """Delete product from demo shelf."""

        def _op(session: DemoSession) -> None:
            store = self._get_store(session, target.supermarket_id)
            store.remove_product(target.product_id)

        _, status = await self._run_mutation(target.actor, _op)
        return status

    async def search_products(
        self, target: StoreTarget, query_text: str
    ) -> tuple[list[Product], DemoStatusResponse | None]:
        """Search demo store products in RAM."""
        cleaned = query_text.strip().lower()

        def _op(session: DemoSession) -> list[Product]:
            store = self._get_store(session, target.supermarket_id)
            products = store.get_all_products()
            if not cleaned:
                return sorted(products, key=lambda item: item.name.lower())
            matches = [
                item for item in products if cleaned in item.name.lower() or cleaned in item.barcode
            ]
            return sorted(matches, key=lambda item: item.name.lower())

        return await self._run_read(target.actor, _op)

    async def _run_read(
        self,
        actor: ActorContext,
        operation: Callable[[DemoSession], _T],
    ) -> tuple[_T, DemoStatusResponse]:
        return await self._demo_manager.run_read_op(self._require_demo_id(actor), operation)

    async def _run_mutation(
        self,
        actor: ActorContext,
        operation: Callable[[DemoSession], _T],
    ) -> tuple[_T, DemoStatusResponse]:
        return await self._demo_manager.run_mutating_op(self._require_demo_id(actor), operation)

    def _require_demo_id(self, actor: ActorContext) -> str:
        if not actor.demo_session_id:
            raise AuthenticationError(ERR_UNAUTHORIZED)
        return actor.demo_session_id

    def _get_store(self, session: DemoSession, supermarket_id: str) -> Supermarket:
        store = session.stores.get(supermarket_id)
        if store is None:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Supermarket", identifier=supermarket_id)
            )
        return store


class SqlStoreBackend:
    """Persistent SQLite store backend."""

    def __init__(
        self,
        store_repo: StoreRepositoryProtocol,
        store_locks: StoreLockRegistryProtocol,
    ) -> None:
        """Initialize persistent store backend."""
        self._store_repo = store_repo
        self._store_locks = store_locks

    async def list_stores(
        self, actor: ActorContext
    ) -> tuple[list[Supermarket], DemoStatusResponse | None]:
        """List supermarkets owned by manager."""
        owner_id = self._require_owner_id(actor)
        stores = await self._store_repo.list_by_owner(owner_id)
        return stores, None

    async def create_store(
        self, actor: ActorContext, store: Supermarket
    ) -> tuple[Supermarket, DemoStatusResponse | None]:
        """Persist new supermarket for owner."""
        created = await self._run_mutation(
            actor,
            lambda owner_id: self._store_repo.create_supermarket(store, owner_id),
        )
        return created, None

    async def get_store(self, target: StoreTarget) -> tuple[Supermarket, DemoStatusResponse | None]:
        """Load owned supermarket by ID."""
        owner_id = self._require_owner_id(target.actor)
        store = await self._get_owned_store(target.supermarket_id, owner_id)
        return store, None

    async def update_store(
        self, target: StoreTarget, payload: SupermarketUpdate
    ) -> tuple[Supermarket, DemoStatusResponse | None]:
        """Update owned supermarket in SQLite."""

        async def _persist(owner_id: str) -> Supermarket:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            apply_store_updates(store, payload)
            return await self._store_repo.update_supermarket(store, owner_id)

        updated = await self._run_mutation(target.actor, _persist)
        return updated, None

    async def delete_store(self, target: StoreTarget) -> DemoStatusResponse | None:
        """Delete owned supermarket from SQLite."""
        await self._run_mutation(
            target.actor,
            lambda owner_id: self._store_repo.delete_supermarket(target.supermarket_id, owner_id),
        )
        return None

    async def clone_store(
        self, target: StoreTarget, spec: CloneStoreSpec
    ) -> tuple[Supermarket, DemoStatusResponse | None]:
        """Clone owned supermarket in SQLite."""

        async def _persist(owner_id: str) -> Supermarket:
            source = await self._get_owned_store(target.supermarket_id, owner_id)
            cloned = source.clone_for_store(
                new_store_id=spec.new_store_id,
                name=spec.name,
                location=spec.location,
                include_products=spec.include_products,
                id_generator=spec.id_generator,
            )
            return await self._store_repo.clone_supermarket(cloned, owner_id)

        created = await self._run_mutation(target.actor, _persist)
        return created, None

    async def add_shelf(
        self, target: StoreTarget, shelf: Shelf
    ) -> tuple[ShelfOpResult, DemoStatusResponse | None]:
        """Add validated shelf to SQLite."""

        async def _persist(owner_id: str) -> ShelfOpResult:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.add_shelf(shelf)
            created = await self._store_repo.add_shelf(target.supermarket_id, shelf)
            return ShelfOpResult(
                shelf=created,
                warnings=store.get_shelf_warnings(created.shelf_number),
            )

        result = await self._run_mutation(target.actor, _persist)
        return result, None

    async def update_shelf(
        self, target: ShelfTarget, payload: ShelfUpdate
    ) -> tuple[ShelfOpResult, DemoStatusResponse | None]:
        """Update shelf in SQLite."""

        async def _persist(owner_id: str) -> ShelfOpResult:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            updated = apply_shelf_updates(store, target.shelf_number, payload)
            saved = await self._store_repo.update_shelf(target.supermarket_id, updated)
            return ShelfOpResult(
                shelf=saved,
                warnings=store.get_shelf_warnings(saved.shelf_number),
            )

        result = await self._run_mutation(target.actor, _persist)
        return result, None

    async def batch_update_shelves(
        self, target: StoreTarget, updates: list[ShelfLayoutItemSpec]
    ) -> tuple[BatchLayoutResult, DemoStatusResponse | None]:
        """Apply batch shelf layout atomically in SQLite."""

        async def _persist(owner_id: str) -> BatchLayoutResult:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            updated = store.apply_batch_shelf_layout(updates)
            saved = await self._store_repo.batch_update_shelves(target.supermarket_id, updated)
            per_shelf = {
                shelf.shelf_number: store.get_shelf_warnings(shelf.shelf_number)
                for shelf in saved
            }
            warnings = [msg for msgs in per_shelf.values() for msg in msgs]
            return BatchLayoutResult(shelves=saved, warnings=warnings, shelf_warnings=per_shelf)

        result = await self._run_mutation(target.actor, _persist)
        return result, None

    async def delete_shelf(self, target: ShelfTarget, force: bool) -> DemoStatusResponse | None:
        """Delete shelf from SQLite."""

        async def _persist(owner_id: str) -> None:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.remove_shelf(target.shelf_number, force=force)
            await self._store_repo.remove_shelf(target.supermarket_id, target.shelf_number, force)

        await self._run_mutation(target.actor, _persist)
        return None

    async def add_fixture(
        self, target: StoreTarget, fixture: StoreFixture
    ) -> tuple[StoreFixture, DemoStatusResponse | None]:
        """Add fixture to SQLite store."""

        async def _persist(owner_id: str) -> StoreFixture:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.add_fixture(fixture)
            return await self._store_repo.add_fixture(target.supermarket_id, fixture)

        created = await self._run_mutation(target.actor, _persist)
        return created, None

    async def update_fixture(
        self, target: FixtureTarget, payload: FixtureUpdate
    ) -> tuple[StoreFixture, DemoStatusResponse | None]:
        """Update fixture in SQLite store."""

        async def _persist(owner_id: str) -> StoreFixture:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            updated = store.update_fixture(target.fixture_id, build_fixture_update_spec(payload))
            return await self._store_repo.update_fixture(target.supermarket_id, updated)

        updated = await self._run_mutation(target.actor, _persist)
        return updated, None

    async def delete_fixture(self, target: FixtureTarget) -> DemoStatusResponse | None:
        """Delete fixture from SQLite store."""

        async def _persist(owner_id: str) -> None:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.remove_fixture(target.fixture_id)
            await self._store_repo.delete_fixture(target.supermarket_id, target.fixture_id)

        await self._run_mutation(target.actor, _persist)
        return None

    async def add_product(
        self, target: StoreTarget, product: Product
    ) -> tuple[Product, DemoStatusResponse | None]:
        """Add product to SQLite store."""

        async def _persist(owner_id: str) -> Product:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.add_product(product)
            return await self._store_repo.add_product(
                StoreProductRef(target.supermarket_id, product)
            )

        created = await self._run_mutation(target.actor, _persist)
        return created, None

    async def update_product(
        self, target: ProductTarget, spec: ProductUpdateSpec
    ) -> tuple[Product, DemoStatusResponse | None]:
        """Update product in SQLite store."""

        async def _persist(owner_id: str) -> Product:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            updated = store.update_product(target.product_id, spec)
            return await self._store_repo.update_product(
                StoreProductRef(target.supermarket_id, updated)
            )

        updated = await self._run_mutation(target.actor, _persist)
        return updated, None

    async def delete_product(self, target: ProductTarget) -> DemoStatusResponse | None:
        """Delete product from SQLite store."""

        async def _persist(owner_id: str) -> None:
            store = await self._get_owned_store(target.supermarket_id, owner_id)
            store.remove_product(target.product_id)
            await self._store_repo.delete_product(target.supermarket_id, target.product_id)

        await self._run_mutation(target.actor, _persist)
        return None

    async def search_products(
        self, target: StoreTarget, query_text: str
    ) -> tuple[list[Product], DemoStatusResponse | None]:
        """Search owned store products in SQLite."""
        owner_id = self._require_owner_id(target.actor)
        await self._get_owned_store(target.supermarket_id, owner_id)
        found = await self._store_repo.search_products(target.supermarket_id, query_text)
        return found, None

    async def _run_mutation(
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

    async def _get_owned_store(self, supermarket_id: str, owner_user_id: str) -> Supermarket:
        store = await self._store_repo.get_by_id(supermarket_id, owner_user_id)
        if store is None:
            raise ItemNotFoundError(
                ERR_ITEM_NOT_FOUND.format(item="Supermarket", identifier=supermarket_id)
            )
        return store
