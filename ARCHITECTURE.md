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
        +remove_shelf(shelf_number, force) Shelf
        +get_shelf(shelf_number) Shelf
        +add_product(product) void
        +update_product(product_id, spec) Product
        +remove_product(product_id) Product
        +find_product_by_barcode(barcode) Product
        +find_product_by_id(product_id) Product
    }

    class Shelf {
        +int shelf_number
        +str label
        +FloorRect rect
        +add_product(product) void
        +remove_product_by_id(product_id) Product
        +has_products() bool
        +has_barcode(barcode) bool
        +overlaps_with(other) bool
        +fits_within(store_size) bool
    }

    class Product {
        +str product_id
        +str name
        +str barcode
        +date expiration_date
        +int shelf_number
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
    Shelf *-- "0..*" Product : holds
    Supermarket --> Dimensions : floor size
    Shelf --> FloorRect : floor rect
    User "1" --> "0..*" Supermarket : owns in DB
```

### Key Domain Invariants
* **Floor Geometry:** Shelves must stay within store bounds (`0 <= x`, `0 <= y`, `x + width <= store.width`, `y + height <= store.height`) and cannot overlap (`ALLOW_SHELF_OVERLAP = False`).
* **Barcode Scope:** Product barcodes (8–14 digits) must be unique per supermarket `(supermarket_id, barcode)`, not globally across stores or demo sessions.
* **Single Product Source:** `Supermarket.get_all_products()` aggregates products dynamically from shelves to avoid stale duplicate lists.
* **Safe Shelf Removal:** Deleting a non-empty shelf requires `force=true`.

## Data Flow: Demo RAM vs. SQLite DB

The backend runs on a single `uvicorn` worker (`--workers 1`) so in-memory demo workspaces, per-owner locks, and IP rate-limit buckets remain consistent in process memory.

```text
Frontend (ui.js -> api.js)
  │
  ├── Authorization: Bearer <JWT> ──────▶ get_current_actor() ──▶ ActorContext(is_demo=False, user)
  │                                                                   │
  │                                                           StoreLockRegistry (per owner)
  │                                                                   │
  │                                                           StoreRepository ──▶ SQLite (WAL + FK)
  │
  └── X-Demo-Session: <token> ──────────▶ get_current_actor() ──▶ ActorContext(is_demo=True, demo_id)
                                                                      │
                                                              DemoSessionManager (RAM + session Lock)
```

* **Manager Mode (Persistent):** Authenticated via `bcrypt` password verification and `HS256` JWT. `StoreRepository` uses `aiosqlite` (`PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`) and batch queries (`list_by_owner`, `get_by_id`) to avoid N+1 queries.
* **Demo Mode (Ephemeral RAM):** `DemoSessionManager` creates isolated pre-populated stores with a 25-edit cap, 2-hour TTL, and a 200-session limit. Expired sessions are purged in the background every 300 seconds and return `410 Gone`.
* **Security & Protection:** Global exception handlers map domain errors to a uniform JSON `ErrorResponse` (`code`, `message`, `details`). `InMemoryRateLimiter` protects general, login, and demo-creation routes per client IP.

## API Structure

All versioned endpoints live under `/api/v1` and follow `backend/app/schemas.py` and `frontend/js/api.js`.

| Group | Endpoints | Purpose |
| --- | --- | --- |
| System | `GET /health`, `GET /api/v1/config` | Service health and shared domain constants |
| Auth | `POST /api/v1/auth/login`, `GET /api/v1/auth/me` | Manager JWT sign-in and profile lookup |
| Demo | `POST/GET/DELETE /api/v1/demo/session` | Demo session lifecycle and remaining edits |
| Stores | `GET/POST /api/v1/stores`, `GET/PATCH/DELETE /api/v1/stores/{id}` | Supermarket CRUD and floor sizing |
| Shelves | `POST /api/v1/stores/{id}/shelves`, `PATCH/DELETE /api/v1/stores/{id}/shelves/{shelf_number}` | Shelf placement, resize, and removal |
| Products | `GET /api/v1/stores/{id}/products/search`, `POST /api/v1/stores/{id}/products`, `PATCH/DELETE /api/v1/stores/{id}/products/{product_id}` | Product CRUD and debounced search |