# Architecture

## OOP Domain Model

Core business rules live in `backend/app/models/` and stay isolated from FastAPI routes and SQLite persistence.

```mermaid
classDiagram
    class Dimensions {
        +float width
        +float height
    }

    class FloorRect {
        +float x
        +float y
        +float width
        +float height
        +right() float
        +bottom() float
        +overlaps_with(other) bool
        +fits_within(bounds) bool
    }

    class Supermarket {
        +str supermarket_id
        +str name
        +str location
        +Dimensions size
        +get_all_products() list~Product~
        +add_shelf(shelf) void
        +update_shelf_rect(shelf_number, new_rect) void
        +apply_batch_shelf_layout(updates) list~Shelf~
        +remove_shelf(shelf_number, force) Shelf
        +add_fixture(fixture) void
        +update_fixture(fixture_id, spec) StoreFixture
        +remove_fixture(fixture_id) StoreFixture
        +get_shelf_warnings(shelf_number) list~str~
        +clone_for_store(new_id, name, loc, include_products, id_gen) Supermarket
        +add_product(product) void
        +update_product(product_id, spec) Product
        +remove_product(product_id) Product
    }

    class Shelf {
        +int shelf_number
        +str label
        +FloorRect rect
        +str shape
        +int rotation
        +str shelf_type
        +str color
        +str icon
        +add_product(product) void
        +remove_product_by_id(product_id) Product
        +has_products() bool
        +overlaps_with(other) bool
        +fits_within(store_size) bool
    }

    class StoreFixture {
        +str fixture_id
        +str fixture_type
        +str label
        +FloorRect rect
        +int rotation
        +str open_side
        +is_solid() bool
        +swing_clearance_rect(store_size) FloorRect
        +blocks_rect(other, store_size) bool
        +warns_rect(other, store_size) bool
    }

    class ShelfTemplate {
        +str template_id
        +str name
        +float width
        +float height
        +str shape
        +str shelf_type
        +str color
        +str icon
    }

    class Product {
        +str product_id
        +str name
        +str barcode
        +date expiration_date
        +int shelf_number
        +float pos_x
        +float pos_y
        +is_front_row() bool
        +days_until_expiry(ref_date) int
        +is_expired(ref_date) bool
        +is_expiring_soon(ref_date) bool
    }

    class User {
        +str user_id
        +str username
        +str hashed_password
        +str role
    }

    Supermarket *-- "0..*" Shelf : contains
    Supermarket *-- "0..*" StoreFixture : contains
    Shelf *-- "0..*" Product : holds
    Supermarket --> Dimensions : floor size
    Shelf --> FloorRect : floor rect
    StoreFixture --> FloorRect : floor rect
    User "1" --> "0..*" Supermarket : owns in DB
    User "1" --> "0..*" ShelfTemplate : owns in DB
```

### Key Domain Invariants
* **Floor Geometry & Fixtures:** Shelves and fixtures stay within store bounds (`0 <= x`, `0 <= y`, `x + width <= store.width`, `y + height <= store.height`). Shelves cannot overlap each other (`ALLOW_SHELF_OVERLAP = False`) or solid fixtures (`checkout`, door bodies). `storage_zone` allows shelves inside; `fire_exit` swing clearance blocks shelves, while `swing_door` clearance emits soft warnings.
* **Shelf Styles & Product Positions:** Shelves store `shape` (`rectangle`, `circle`, `triangle`, `capsule`), `rotation` (`0`, `90`, `180`, `270`), and expiry-safe `shelf_type`, `color`, and `icon`. Products store normalized `[0.0, 1.0]` shelf coordinates (`pos_x`, `pos_y`; `pos_y >= 0.5` = Front row).
* **Barcode Scope & Safe Removal:** Barcodes (8–14 digits) are unique per supermarket `(supermarket_id, barcode)` and stay isolated across cloned stores. `Supermarket.get_all_products()` aggregates dynamically from shelves, and deleting a populated shelf requires `force=true`.

## SQL Migrations & Data Flow

The backend runs on a single `uvicorn` worker (`--workers 1`) so in-memory demo workspaces, per-owner locks, and IP rate-limit buckets stay consistent in process memory.

```text
Frontend (ui.js -> api.js)
  │
  ├── Authorization: Bearer <JWT> ──────▶ get_current_actor() ──▶ ActorContext(is_demo=False, user)
  │                                                                   │
  │                                                           StoreLockRegistry (per owner)
  │                                                                   │
  │                                                           Store / Template Repositories ──▶ SQLite (WAL + FK)
  │
  └── X-Demo-Session: <token> ──────────▶ get_current_actor() ──▶ ActorContext(is_demo=True, demo_id)
                                                                      │
                                                              DemoSessionManager (RAM + session Lock)
```

* **SQL Migrations & Cached Queries:** `backend/sql/migrations/` holds versioned DDL (`001_initial_schema.sql`, `002_shelf_shapes_and_product_positions.sql`, `003_shelf_styles_fixtures_and_templates.sql`) applied transactionally by `app/migrate.py` and tracked in `schema_migrations` (`version`, `filename`, `checksum`, `applied_at`). Parameterized SQL files in `backend/sql/queries/` are preloaded once by `sql_loader.py` to avoid runtime disk I/O.
* **Manager Mode (Persistent):** Authenticated via `bcrypt` and `HS256` JWT. `StoreRepository` and `TemplateRepository` use `aiosqlite` (`PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`) and batch queries (`list_by_owner`, `get_by_id`) without N+1 loops.
* **Demo Mode (Ephemeral RAM):** `DemoSessionManager` provides isolated pre-populated stores and starter templates with a 25-edit cap, 2-hour TTL, and 200-session cap. Expired sessions are purged every 300 seconds and return `410 Gone`.
* **Security & Protection:** Global exception handlers return a uniform JSON `ErrorResponse` (`code`, `message`, `details`). `InMemoryRateLimiter` protects general, login, and demo-creation routes per client IP.

## API Structure

All versioned endpoints live under `/api/v1` and follow `backend/app/schemas.py` and `frontend/js/api.js`.

| Group | Endpoints | Purpose |
| --- | --- | --- |
| System | `GET /health`, `GET /api/v1/config` | Service health and shared domain constants |
| Auth | `POST /api/v1/auth/login`, `GET /api/v1/auth/me` | Manager JWT sign-in and profile lookup |
| Demo | `POST/GET/DELETE /api/v1/demo/session` | Demo session lifecycle and remaining edits |
| Stores | `GET/POST /api/v1/stores`, `GET/PATCH/DELETE /api/v1/stores/{id}`, `POST /api/v1/stores/{id}/clone` | Supermarket CRUD, sizing, and transactional cloning |
| Shelves | `POST /api/v1/stores/{id}/shelves`, `PATCH /api/v1/stores/{id}/shelves/batch-layout`, `PATCH/DELETE /api/v1/stores/{id}/shelves/{shelf_number}` | Shelf placement, styling, atomic batch layout, and removal |
| Fixtures | `POST /api/v1/stores/{id}/fixtures`, `PATCH/DELETE /api/v1/stores/{id}/fixtures/{fixture_id}` | Architectural doors, checkouts, and storage zones |
| Products | `GET /api/v1/stores/{id}/products/search`, `POST /api/v1/stores/{id}/products`, `PATCH/DELETE /api/v1/stores/{id}/products/{product_id}` | Product CRUD, shelf placement, and debounced search |
| Templates | `GET/POST /api/v1/templates`, `DELETE /api/v1/templates/{template_id}` | Account-level reusable shelf presets |