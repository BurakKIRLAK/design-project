"""In-memory demo session storage and lifecycle manager."""

from __future__ import annotations

import asyncio
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import TypeVar

from app.constants import (
    DEMO_MAX_ACTIVE_SESSIONS,
    DEMO_MAX_EDITS,
    DEMO_TOKEN_BYTES,
    DEMO_TTL_SECONDS,
    ERR_DEMO_CAPACITY_REACHED,
    ERR_DEMO_EXPIRED,
    ERR_DEMO_LIMIT_REACHED,
    FIXTURE_TYPE_CHECKOUT,
    FIXTURE_TYPE_FIRE_EXIT,
    FIXTURE_TYPE_SLIDING_DOOR,
    FIXTURE_TYPE_STORAGE_ZONE,
    FIXTURE_TYPE_SWING_DOOR,
    OPEN_SIDE_LEFT,
    OPEN_SIDE_NONE,
    SHELF_COLOR_EMERALD,
    SHELF_COLOR_INDIGO,
    SHELF_COLOR_SKY,
    SHELF_COLOR_TEAL,
    SHELF_ICON_BOTTLE,
    SHELF_ICON_BOX,
    SHELF_ICON_BREAD,
    SHELF_ICON_SNOWFLAKE,
    SHELF_SHAPE_CAPSULE,
    SHELF_SHAPE_CIRCLE,
    SHELF_SHAPE_RECTANGLE,
    SHELF_SHAPE_TRIANGLE,
    SHELF_TYPE_ISLAND_FRIDGE,
    SHELF_TYPE_STANDARD,
    SHELF_TYPE_WALL_COOLER,
)
from app.exceptions import (
    DemoCapacityError,
    DemoLimitReachedError,
    DemoSessionGoneError,
)
from app.models import (
    Dimensions,
    FloorRect,
    Product,
    ProductSpec,
    Shelf,
    ShelfSpec,
    ShelfTemplate,
    ShelfTemplateSpec,
    StoreFixture,
    StoreFixtureSpec,
    Supermarket,
    SupermarketSpec,
)
from app.schemas import DemoStatusResponse

T = TypeVar("T")


@dataclass
class DemoSession:
    """Isolated RAM workspace for demo user."""

    session_id: str
    expires_at: float
    remaining_edits: int
    stores: dict[str, Supermarket]
    templates: dict[str, ShelfTemplate] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


def _build_sample_stores(reference_date: date | None = None) -> dict[str, Supermarket]:
    today = date.today() if reference_date is None else reference_date

    central = Supermarket(
        SupermarketSpec(
            supermarket_id="demo-central",
            name="FreshMart Central",
            location="Istanbul - Kadikoy",
            size=Dimensions(width=20.0, height=14.0),
        )
    )
    dairy = Shelf(
        ShelfSpec(
            1,
            "Dairy & Eggs",
            FloorRect(1.0, 1.0, 4.0, 1.5),
            SHELF_SHAPE_RECTANGLE,
            0,
            SHELF_TYPE_WALL_COOLER,
            SHELF_COLOR_TEAL,
            SHELF_ICON_SNOWFLAKE,
        )
    )
    bakery = Shelf(
        ShelfSpec(
            2,
            "Bakery",
            FloorRect(1.0, 4.0, 4.0, 1.5),
            SHELF_SHAPE_CAPSULE,
            0,
            SHELF_TYPE_STANDARD,
            SHELF_COLOR_EMERALD,
            SHELF_ICON_BREAD,
        )
    )
    beverages = Shelf(
        ShelfSpec(
            3,
            "Beverages",
            FloorRect(7.0, 1.0, 5.0, 2.0),
            SHELF_SHAPE_RECTANGLE,
            90,
            SHELF_TYPE_ISLAND_FRIDGE,
            SHELF_COLOR_SKY,
            SHELF_ICON_BOTTLE,
        )
    )
    pantry = Shelf(
        ShelfSpec(
            4,
            "Pantry",
            FloorRect(7.0, 5.0, 5.0, 2.0),
            SHELF_SHAPE_CIRCLE,
            0,
            SHELF_TYPE_STANDARD,
            SHELF_COLOR_INDIGO,
            SHELF_ICON_BOX,
        )
    )
    for shelf in (dairy, bakery, beverages, pantry):
        central.add_shelf(shelf)

    central_fixtures = [
        StoreFixtureSpec(
            "demo-fix-1",
            FIXTURE_TYPE_SWING_DOOR,
            FloorRect(2.0, 13.5, 2.0, 0.5),
            "Main Entrance",
            180,
            OPEN_SIDE_LEFT,
        ),
        StoreFixtureSpec(
            "demo-fix-2",
            FIXTURE_TYPE_CHECKOUT,
            FloorRect(8.0, 11.0, 4.0, 1.5),
            "Checkout 1",
            0,
            OPEN_SIDE_NONE,
        ),
        StoreFixtureSpec(
            "demo-fix-3",
            FIXTURE_TYPE_FIRE_EXIT,
            FloorRect(19.5, 6.0, 0.5, 1.5),
            "Fire Exit",
            90,
            OPEN_SIDE_LEFT,
        ),
        StoreFixtureSpec(
            "demo-fix-4",
            FIXTURE_TYPE_STORAGE_ZONE,
            FloorRect(14.0, 0.5, 5.5, 4.0),
            "Back Storage",
            0,
            OPEN_SIDE_NONE,
        ),
    ]
    for fixture_spec in central_fixtures:
        central.add_fixture(StoreFixture(fixture_spec))

    central_products = [
        ProductSpec(
            "demo-p1", "Whole Milk 1L", "8690001000011", today + timedelta(days=3), 1, 0.25, 0.75
        ),
        ProductSpec(
            "demo-p2", "Greek Yogurt", "8690001000028", today - timedelta(days=2), 1, 0.5, 0.25
        ),
        ProductSpec(
            "demo-p3", "Free-Range Eggs", "8690001000035", today + timedelta(days=18), 1, 0.8, 0.7
        ),
        ProductSpec(
            "demo-p4", "Sourdough Bread", "8690001000042", today + timedelta(days=2), 2, 0.5, 0.65
        ),
        ProductSpec(
            "demo-p5", "Orange Juice 1L", "8690001000059", today + timedelta(days=45), 3, 0.35, 0.75
        ),
        ProductSpec(
            "demo-p6",
            "Extra Virgin Olive Oil",
            "8690001000066",
            today + timedelta(days=180),
            4,
            0.5,
            0.3,
        ),
    ]
    for spec in central_products:
        central.add_product(Product(spec))

    express = Supermarket(
        SupermarketSpec(
            supermarket_id="demo-express",
            name="FreshMart Express",
            location="Ankara - Cankaya",
            size=Dimensions(width=12.0, height=10.0),
        )
    )
    express_snacks = Shelf(
        ShelfSpec(1, "Snacks", FloorRect(1.0, 1.0, 3.5, 1.5), SHELF_SHAPE_TRIANGLE, 180)
    )
    express_cold = Shelf(
        ShelfSpec(2, "Cold Drinks", FloorRect(6.0, 1.0, 3.5, 1.5), SHELF_SHAPE_CAPSULE, 0)
    )
    express.add_shelf(express_snacks)
    express.add_shelf(express_cold)
    express.add_fixture(
        StoreFixture(
            StoreFixtureSpec(
                "demo-fix-5",
                FIXTURE_TYPE_SLIDING_DOOR,
                FloorRect(1.5, 9.5, 2.0, 0.5),
                "Entry",
                180,
                OPEN_SIDE_LEFT,
            )
        )
    )
    express.add_fixture(
        StoreFixture(
            StoreFixtureSpec(
                "demo-fix-6",
                FIXTURE_TYPE_CHECKOUT,
                FloorRect(7.0, 7.5, 3.5, 1.5),
                "Express Counter",
                0,
                OPEN_SIDE_NONE,
            )
        )
    )
    express.add_product(
        Product(
            ProductSpec(
                "demo-p7",
                "Roasted Almonds",
                "8690002000018",
                today + timedelta(days=90),
                1,
                0.5,
                0.7,
            )
        )
    )
    express.add_product(
        Product(
            ProductSpec(
                "demo-p8",
                "Sparkling Water 6x",
                "8690002000025",
                today + timedelta(days=5),
                2,
                0.3,
                0.25,
            )
        )
    )

    return {
        central.supermarket_id: central,
        express.supermarket_id: express,
    }


def _build_sample_templates() -> dict[str, ShelfTemplate]:
    starter = ShelfTemplate(
        ShelfTemplateSpec(
            template_id="demo-tpl-1",
            name="Standard Aisle 4x1.5",
            width=4.0,
            height=1.5,
            shape=SHELF_SHAPE_RECTANGLE,
            shelf_type=SHELF_TYPE_STANDARD,
            color=SHELF_COLOR_EMERALD,
            icon=SHELF_ICON_BOX,
        )
    )
    cooler = ShelfTemplate(
        ShelfTemplateSpec(
            template_id="demo-tpl-2",
            name="Wall Cooler 3x1.5",
            width=3.0,
            height=1.5,
            shape=SHELF_SHAPE_RECTANGLE,
            shelf_type=SHELF_TYPE_WALL_COOLER,
            color=SHELF_COLOR_TEAL,
            icon=SHELF_ICON_SNOWFLAKE,
        )
    )
    return {
        starter.template_id: starter,
        cooler.template_id: cooler,
    }


class DemoSessionManager:
    """Manage RAM demo sessions with TTL and locks."""

    def __init__(
        self,
        max_sessions: int = DEMO_MAX_ACTIVE_SESSIONS,
        max_edits: int = DEMO_MAX_EDITS,
        ttl_seconds: int = DEMO_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Initialize demo session manager."""
        self._max_sessions = max_sessions
        self._max_edits = max_edits
        self._ttl_seconds = ttl_seconds
        self._clock = clock
        self._sessions: dict[str, DemoSession] = {}
        self._manager_lock = asyncio.Lock()

    async def create_session(self) -> DemoSession:
        """Create pre-populated demo session."""
        async with self._manager_lock:
            now = self._clock()
            self._purge_expired_locked(now)
            if len(self._sessions) >= self._max_sessions:
                raise DemoCapacityError(ERR_DEMO_CAPACITY_REACHED)

            session_id = secrets.token_urlsafe(DEMO_TOKEN_BYTES)
            session = DemoSession(
                session_id=session_id,
                expires_at=now + self._ttl_seconds,
                remaining_edits=self._max_edits,
                stores=_build_sample_stores(),
                templates=_build_sample_templates(),
            )
            self._sessions[session_id] = session
            return session

    async def get_session(self, session_id: str) -> DemoSession:
        """Return active demo session or raise 410."""
        async with self._manager_lock:
            now = self._clock()
            session = self._sessions.get(session_id)
            if session is None:
                raise DemoSessionGoneError(ERR_DEMO_EXPIRED)
            if now >= session.expires_at:
                del self._sessions[session_id]
                raise DemoSessionGoneError(ERR_DEMO_EXPIRED)
            return session

    async def delete_session(self, session_id: str) -> None:
        """Delete active demo session."""
        async with self._manager_lock:
            now = self._clock()
            session = self._sessions.pop(session_id, None)
            if session is None or now >= session.expires_at:
                raise DemoSessionGoneError(ERR_DEMO_EXPIRED)

    async def cleanup_expired(self) -> int:
        """Remove expired demo sessions from RAM."""
        async with self._manager_lock:
            return self._purge_expired_locked(self._clock())

    async def active_count(self) -> int:
        """Return number of non-expired sessions."""
        async with self._manager_lock:
            self._purge_expired_locked(self._clock())
            return len(self._sessions)

    def build_status(self, session: DemoSession) -> DemoStatusResponse:
        """Build standardized demo usage metadata."""
        remaining_seconds = max(0, int(session.expires_at - self._clock()))
        return DemoStatusResponse(
            is_demo=True,
            remaining_edits=session.remaining_edits,
            max_edits=self._max_edits,
            expires_in_seconds=remaining_seconds,
        )

    async def run_read_op(
        self,
        session_id: str,
        operation: Callable[[DemoSession], T],
    ) -> tuple[T, DemoStatusResponse]:
        """Run locked read operation on demo session."""
        session = await self.get_session(session_id)
        async with session.lock:
            if self._clock() >= session.expires_at:
                await self._expire_if_matching(session_id, session)
                raise DemoSessionGoneError(ERR_DEMO_EXPIRED)
            result = operation(session)
            return result, self.build_status(session)

    async def run_mutating_op(
        self,
        session_id: str,
        operation: Callable[[DemoSession], T],
    ) -> tuple[T, DemoStatusResponse]:
        """Run locked edit operation consuming one edit."""
        session = await self.get_session(session_id)
        async with session.lock:
            if self._clock() >= session.expires_at:
                await self._expire_if_matching(session_id, session)
                raise DemoSessionGoneError(ERR_DEMO_EXPIRED)
            if session.remaining_edits <= 0:
                raise DemoLimitReachedError(ERR_DEMO_LIMIT_REACHED)
            result = operation(session)
            session.remaining_edits -= 1
            return result, self.build_status(session)

    async def _expire_if_matching(self, session_id: str, expected: DemoSession) -> None:
        async with self._manager_lock:
            if self._sessions.get(session_id) is expected:
                del self._sessions[session_id]

    def _purge_expired_locked(self, now: float) -> int:
        expired_ids = [sid for sid, session in self._sessions.items() if now >= session.expires_at]
        for sid in expired_ids:
            del self._sessions[sid]
        return len(expired_ids)
