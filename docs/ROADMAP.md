# Supermarket Product Catalog and Management System

**Group Members:** Eray Günlü, Burak Ahmet Han Kırlak  
**Language Level:** B2 English (All UI texts, messages, and documents)  
**Tech Stack:** Python (FastAPI) · SQLite (`aiosqlite`) · Docker · HTML/CSS/JS (Konva.js) · Vercel & 1GB RAM Server  
**Build Strategy (MVP First):** Complete core working flow (Phase 1 + core Phase 2/3) before polishing advanced touch gestures, haptics, and Phase 5 audits.

---

## Completed Foundation (Phases 1–6 & Phase 7 UI/Config)

### Phase 1: Project Setup, Constants & Core OOP Structure (Python)
- [x] Create the Git repository, Python virtual environment, and clean project folders (`backend/`, `frontend/`).
- [x] Create a central `constants.py` file for shared limits and rules (store min/max sizes, shelf limits, coordinate unit in meters and grid snap step like `0.5m`, overlap policy, expiration warning days) so no unexplained numbers are written inside class methods.
- [x] Create a central `utils.py` file for shared helper functions (standard `YYYY-MM-DD` date parsing, barcode formatting, and text checks) instead of repeating helper code in multiple classes.
- [x] Build the `Product` class with ID, name, barcode number, expiration date, shelf number, and simple input checks using `constants.py` and `utils.py`.
- [x] Add date check methods (`is_expired`, `days_until_expiry`) that accept an optional reference date parameter so tests do not depend on the system clock.
- [x] Build the `Shelf` class with shelf number, label, position (`x`, `y`), size (`width`, `height`), and a list of products.
- [x] Build the `Supermarket` class with ID, name, location, floor size (`width`, `height`), and shelves, plus a `get_all_products()` helper that collects products dynamically from its shelves (avoiding a duplicate `products` list that can get out of sync).
- [x] Enforce 2D floor rules in OOP logic: keep shelves inside store boundaries (`x >= 0`, `y >= 0`, `x + width <= store.width`, `y + height <= store.height`) and check shelf overlap rules from `constants.py`, plus barcode uniqueness per supermarket `(supermarket_id, barcode)` rather than globally.
- [x] Build the `User` class for manager accounts (ID, username, hashed password, role).
- [x] Follow clean Python OOP standards (private attributes, `@property` getters/setters, clean constructors) and give each class one clear responsibility (SRP).
- [x] Keep pure OOP models separate from file/database saving code so core logic stays easy to test.
- [x] Write isolated unit tests using only the installed Python test runner (`pytest` / `unittest`) and built-in mocks to check OOP classes, empty/null inputs, limit values (e.g., exact expiry today, min/max store and shelf sizes, boundary overflow, duplicate barcodes in the same store vs. different stores), and expected exceptions.

### Phase 2: Backend API, Security & Demo Memory Storage (Python)
- [x] Set up a FastAPI server (running on `--workers 1` so RAM data stays shared) and allow CORS only for the frontend URL (including custom headers like `Authorization` and `X-Demo-Session`).
- [x] Create one central `settings.py` file to load all environment variables (`.env` secrets like the JWT key, SQLite database file path, seeded manager credentials, and allowed URLs) instead of reading `os.getenv` across different files.
- [x] Set up one central `logger.py` with a standard log format (and rotating file handler if saving to disk) for all server logs (never use scattered `print()` statements).
- [x] Keep all API limits, token times, demo limits, and standard B2 English error messages inside `constants.py`, and use one global error handler so every failed API request returns the same clean JSON error format.
- [x] Define shared API data models in one central `schemas.py` file (Supermarket, Shelf, Product, Error, and Demo Status payloads) using consistent field names, `YYYY-MM-DD` dates, and API version (`/api/v1`) so client and server follow the exact same contract without duplicating validation logic unnecessarily.
- [x] Separate API routes, business rules (services), and storage layers into small, single-purpose modules, and pass storage/DB dependencies via FastAPI `Depends` (Dependency Injection) for easy testing.
- [x] Add a `/config` (or `/constants`) endpoint to share store limits, grid step, warning days, and demo rules with the frontend from one single source so client and server values always match.
- [x] Add permanent **SQLite** database storage using **`aiosqlite`** (with `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`) so database queries inside `async def` routes never block the single worker's event loop; use safe transactions, parameterized queries, batched queries (avoiding N+1 loops), and a composite unique constraint on `(supermarket_id, barcode)`.
- [x] Add JWT login security and password hashing using `bcrypt` directly (or `pwdlib`, avoiding unmaintained `passlib` issues on Python 3.12+) for manager accounts, plus a seed script/CLI command to create initial manager accounts safely (no open public registration that could fill up the 1GB server DB).
- [x] Check user permissions and ownership on every protected route so demo users cannot access or change permanent manager stores.
- [x] Add API protection: validate all incoming data and limit repeated requests from the same IP address (including a strict rate limit on new demo session creation so bots cannot fill the active session cap).
- [x] Prevent silent failures: catch errors properly, log them with the central logger, and return clear HTTP error codes instead of ignoring failures.
- [x] Build an automatic **Demo Mode in RAM**: issue a server-generated demo session ID/token passed via the `X-Demo-Session` HTTP header (never cross-site cookies, which break on mobile Safari/Vercel) with sample stores and products using lightweight data structures without needing a login.
- [x] Return a clear HTTP status (e.g., `410 Gone`) if an expired or unknown `X-Demo-Session` token is sent, so the frontend can offer a clean restart.
- [x] Prevent memory leaks in RAM: run a background cleanup task to delete expired demo data (e.g., after 2 hours) and enforce a maximum active session limit to keep the 1GB RAM server safe.
- [x] Prevent race conditions: use thread/async locks (`asyncio.Lock`) when updating demo edit counters or editing shelves/products at the same time.
- [x] Add a usage limit per demo session (e.g., max 25 edits) and return the remaining edits and time left in a standard format on API responses.
- [x] Build endpoints for Supermarkets (create with X-Y size, list, switch, update, delete), Shelves (add, move/resize with boundary checks, delete), and Products (add, edit, delete, search with fast lookups).
- [x] Stop users from deleting a shelf if it still has products inside, or show a clear warning first.
- [x] Write API and service tests (using FastAPI `TestClient` and mocked/in-memory SQLite storage) covering auth errors, expired tokens, duplicate barcodes within the same store vs. across different stores/sessions, non-empty shelf deletion errors, exact `25/25` demo limits, expired session cleanup (`410`), and simultaneous edit requests.

### Phase 3: Mobile-Friendly 2D Store Map (Frontend)
- [x] Build a portrait-first responsive layout using CSS Flexbox/Grid, dynamic height (`100dvh`), and phone Safe Area margins (`env(safe-area-inset-*)`) so notches and virtual keyboards never break the screen.
- [x] Clamp layout and panel sizes with shared `max-width` limits (e.g., `1280px` main container, clamped side panels) so the UI shrinks smoothly on small phones and never stretches too wide on big monitors.
- [x] Split frontend JavaScript into small, single-purpose ES modules (`constants.js`, `api.js`, `canvas.js`, `ui.js`, `helpers.js`), detect `API_BASE_URL` cleanly in `constants.js` via `window.location.hostname` (local dev vs. production backend URL, since static JS has no build-time `.env`), and load shared limits from the backend `/config` endpoint.
- [x] Build one central `apiRequest()` helper in `api.js` that attaches `Authorization` or `X-Demo-Session` (stored in `localStorage`), handles expired demo (`410`) cleanly, and uses the exact same JSON field names, `YYYY-MM-DD` date format, error codes, and demo-status structure as backend `schemas.py`.
- [x] Put shared frontend utilities (`formatDate`, `showAlert`, `setLoading`, and client-side validation matching backend rules) in `helpers.js` so every screen and popup uses the same behavior.
- [x] Add a top bar with a Supermarket Switcher, a "New Supermarket" button (X-Y size, name, location), and a Login button (showing seeded demo-manager instructions if applicable).
- [x] Add a **Demo Limit badge in the top-right corner** (for example: `Demo: 20/25 edits left · 2h`) that updates after each change.
- [x] Show a clear message when the demo limit is reached or expired, giving options to restart the demo or sign in.
- [x] Build a 2D store map using **Konva.js** with a grid matching the selected supermarket's X-Y size, `touch-action: none`, and capped high-DPI scaling (`devicePixelRatio` max `2`) so shapes and text stay sharp across phones and monitors.
- [x] Keep map rendering fast on phones: draw the static floor grid on a separate non-interactive `Konva.Layer` (`listening: false`) so moving or zooming shelves does not redraw the background every frame.
- [x] Scale the map cleanly using flexible anchors and container sizes so X-Y coordinates fit accurately on mobile phones, tablets, and desktop monitors.
- [x] Separate two-finger pinch-zoom/pan gestures from single-finger shelf dragging so mobile users never move a shelf while zooming.
- [x] Keep main mobile action buttons (Add Shelf, Edit/View switch, Zoom Reset) at the bottom within easy thumb reach on portrait phones, and keep mouse/keyboard controls in sync on desktop.
- [x] Let users add, drag, and resize rectangular shelves on the map (with grid snapping and boundary limits, plus number boxes for easy editing on mobile).
- [x] Keep sync smooth and prevent ghost items: send API updates only when dragging or resizing ends, temporarily lock `draggable` on that shelf while its save request is running, show a saving indicator, and cleanly revert to its stored previous coordinates if the request fails.
- [x] Prevent spam-click bugs: lock action buttons while an API request is running so fast double-taps do not create duplicate shelves or products.
- [x] Add an "Edit Mode / View Mode" switch so mobile users do not drag shelves by mistake.
- [x] Put an easy-to-tap button (at least 44x44px on mobile) on each shelf to open its product list without triggering a drag (configure `Konva.dragDistance` around `8–10px` and stop event bubbling with `cancelBubble = true`).
- [x] Build a clamped side panel (desktop) and Safe-Area bottom drawer (mobile) with proper focus handling inside open popups to view, add, edit, and remove products on that shelf.
- [x] Prevent XSS security bugs: display all user inputs (product, shelf, and store names) as plain text (`textContent`), never raw HTML (`innerHTML`).

### Phase 4: Smart Store Features & User Experience
- [x] Show shelves in yellow or red on the map if they hold soon-to-expire or expired products (using the shared warning days from backend `/config`).
- [x] Add a search bar to find any product by name or barcode using **300ms debouncing** plus `AbortController` to cancel outdated requests (preventing rapid typing from triggering IP rate limits), and highlight the matching shelf on the map.
- [x] Show a short summary for each store (total shelves, total products, and expired item alerts).
- [x] Always explain blocked actions clearly in B2 English (for example: *"Switch to Edit Mode to move shelves"* or *"Remove products before deleting this shelf"*).
- [x] Add loading badges, delete confirmation popups, clear success/error alerts, and optional light mobile vibration on key touch actions.

### Phase 5: Code Audits & Architecture Docs
- [x] Run a **Constants & Magic Literal Audit** across Python and JS files to move hidden hardcoded values into `constants.py` or `constants.js` and verify client-server sync.
- [x] Run a **Centralization & Standardization (SSOT) Audit** to merge duplicate helpers, scattered env/log calls, and uneven error/response formats into shared modules without breaking API contracts or business logic.
- [x] Run a **Cross-Layer & Protocol Sync Audit** to verify that all JSON field names, date formats, validation rules, error codes, and response handlers match 100% between Python `schemas.py` and JS `api.js` with zero silent mismatches.
- [x] Run a **Safe Refactoring (SRP & Testability) Audit** to split oversized functions into small helpers, verify clean dependency injection, keep public API signatures unchanged, and confirm all tests still pass.
- [x] Run a **Test Quality & Coverage Audit** to fix any fake-passing tests, verify empty/null inputs, limit values, and error cases are tested without adding extra external test libraries.
- [x] Run a **Bug & Security Code Review** across all backend and frontend files to fix logic bugs, silent failures, memory leaks, infinite loops, race conditions, and security flaws.
- [x] Run a **UI/UX, Touch, Responsive Clamping & Sync Audit** across portrait phones, tablets, and wide monitors to test Safe Area margins, max-width limits, thumb-zone controls, DPI sharpness, multi-touch conflicts, virtual keyboards, spam clicks, and failed request recovery.
- [x] Run a **Performance & Hot-Path Audit** on frequently used paths (canvas drawing, debounced search, SQLite batched loading, and RAM demo cleanup) to cut CPU/RAM waste without over-complicating simple CRUD code.
- [x] Write `ARCHITECTURE.md` in short, clear B2 English containing the OOP UML class diagram (`Supermarket`, `Shelf`, `Product`, `User`), data flow (RAM Demo vs. SQLite DB), and API structure.

### Phase 6: SQL Migrations, Minimalist UI/UX, Themes, Shelf Shapes & Product Placement
- [x] **Separate `.sql` Files & SQLite Migration System:**
  - Move all SQL table definitions and runtime SQL queries out of Python strings into dedicated `.sql` files (`backend/sql/migrations/` and `backend/sql/queries/`), loading and caching query files once at startup so hot paths do zero extra disk reads.
  - Build a lightweight, transactional SQLite migration runner (`migrate.py`) tracked by a `schema_migrations` table (`version`, `filename`, `checksum`, `applied_at`) with `PRAGMA foreign_keys=ON`.
  - Move the base schema (`users`, `supermarkets`, `shelves`, `products`, indexes, and composite constraints) into `001_initial_schema.sql`, and put the new fields (`shape`, `rotation`, `pos_x`, `pos_y`) into `002_shelf_shapes_and_product_positions.sql`.
  - Add a root `Makefile` with `make migration` (apply pending `.sql` migrations), `make new-migration` (generate the next numbered `.sql` template), and `make test` (delegating to Python CLI modules so Windows/Docker/CI all work reliably).
  - Ensure FastAPI startup and `pytest` in-memory/test databases initialize from the exact same `.sql` migration pipeline.
- [x] **Backend Support for Shelf Shapes, Rotation & Product Positions:**
  - Add `shape` (`"rectangle"`, `"circle"`, `"triangle"`, `"capsule"`, defined in `constants.py` and shared via `/config`) and `rotation` (`0`, `90`, `180`, `270`) to `Shelf` OOP model, `schemas.py`, RAM Demo, and SQL queries.
  - Add relative shelf product coordinates `pos_x`, `pos_y` (`0.0` to `1.0` inside the shelf, defaulting to `0.5`, with `pos_y >= 0.5` representing **Front / Aisle side** and `pos_y < 0.5` representing **Back side**) to `Product` OOP model, `schemas.py`, RAM Demo, and SQL queries.
  - Update Phase 1 & Phase 2 unit/API tests to verify migrations, new fields, and backward-compatible defaults.
- [x] **Supermarket Color System & Light/Dark Theme Tokens:** Define one cohesive supermarket palette (Fresh Emerald Green primary + Neutral Slate surfaces/borders + Amber/Crimson expiry accents) with exact Light and Dark shades in central CSS custom properties (`:root` / `[data-theme="dark"]`) and a single `getThemeColors()` helper in `constants.js`. Remove all hardcoded hex colors and magic UI numbers from CSS, `canvas.js`, and `ui.js`.
- [x] **Theme Switcher & Persistence:** Add a clean Light/Dark toggle button in the top bar (respecting `prefers-color-scheme` by default, saving choice in `localStorage`) that smoothly updates DOM styles and redraws the Konva floor/shelf layers.
- [x] **Minimalist UI Redesign:** Compact the top bar, form inputs, and action buttons into a sleek, airy, low-clutter layout using central spacing/radius/size constants (smaller, crisp icon+label buttons on desktop and a slim floating bottom control pill on mobile while keeping touch hit-areas comfortable).
- [x] **Multi-Shape Shelf Rendering on Konva.js:** Render shelves as `rectangle`, `circle`, `triangle`, or `capsule` inside their `(x, y, width, height)` bounding box with `rotation`, clear **Front Edge** indicator stripe, and shape-aware label/button centering (e.g., triangle centroid) so text never overflows edges.
- [x] **Smart Shelf Dragging & Layout Helpers:**
  - Show temporary dashed alignment guide lines while dragging near other shelves' edges/centers.
  - Show real-time red dashed boundary/overlap preview *during* drag/resize before dropping, plus a subtle live `(x, y · w×h)` HUD chip.
  - Add quick 90° Rotate, Duplicate Shelf (empty copy), Snap-to-Grid toggle, "Fit Map to Screen" button, meter ruler ticks along store edges, keyboard arrow-key nudging (`0.5m` / `Shift` fine step), and single-step **Undo Last Move**.
- [x] **Visual Front/Back Product Placement Inside Shelves:**
  - Inside the shelf drawer/panel, add an interactive **2D Top-Down Shelf Mini-Map** divided clearly into **Back Row** and **Front Row** (with Left/Center/Right visual slots) where users can tap or drag product pins to position items visually, plus quick `Front` / `Back` filter tabs and a one-tap **Swap Front ↔ Back** action for easy stock rotation.
  - On the main 2D store map (when zoomed in / LOD threshold from `constants.js`), display mini color-coded product dots at their relative `pos_x, pos_y` positions inside each shelf so Front vs. Back items and expiry alerts are visible at a glance.
- [x] **UX Polish & Feedback:** Add subtle non-blocking toast notifications, clean empty-state prompts for empty stores/shelves, and keyboard shortcuts (`Esc` to close drawer, `Ctrl+Z` to undo layout change, `Delete` with confirm).

### Phase 7: Store Fixtures, Shelf Styles, Auto-Layout, Cloning & Export (Completed Items)
- [x] Extend `constants.py`, `constants.js`, and `/api/v1/config` with shelf types (`standard`, `island_fridge`, `wall_cooler`), fixture types (`swing_door`, `sliding_door`, `fire_exit`, `checkout`, `storage_zone`), an expiry-safe shelf color/icon palette (strictly excluding yellow/red alert hues), and supermarket aisle gap defaults (`DEFAULT_AISLE_GAP_M`, `MIN_AISLE_GAP_M`, `MAX_AISLE_GAP_M`) — *Verify: client and server load identical enum values, color presets, and gap limits from `/config` with zero hardcoded duplicates* (`Target: Full-Stack`)
- [x] Add shelf visual customization UI: smart type-based defaults or expiry-safe pastel random colors on creation, a sticky "Active Style / Brush" mode for batch placement, and one-click Shelf Templates (save/apply size, shape, type, color, icon) — *Verify: yellow/red expiry alert borders and warning badges stay visually dominant over every preset shelf color* (`Target: Frontend`)
- [x] Render architectural store fixtures on Konva.js including CAD-style 90° door swing arcs (`swing_door`), side-opening tracks (`sliding_door`), `fire_exit`, `checkout`, and background `storage_zone` layers — *Verify: fixtures follow grid snapping, rotation, Light/Dark theme tokens, and `storage_zone` stays below shelf interaction layers* (`Target: Frontend`)
- [x] Implement touch-friendly Multi-Select (toolbar toggle on mobile + `Shift`/box select on desktop), Quick Alignment controls (Align Top/Bottom/Left/Center + Equalize Gaps), and obstacle-aware Auto-Layout (arranging store corridors within configurable min/max aisle gaps, avoiding solid fixtures, and leaving leftover space to the right of the last shelf) — *Verify: impossible min/max gaps show a clear B2 English warning without mutating any coordinates, and `Ctrl+Z` undoes the entire batch change in one step* (`Target: Full-Stack`)
- [x] Add toggleable vector aisle dimension lines showing exact distances in meters (`m`) between adjacent or selected shelves on Konva.js — *Verify: labels scale cleanly across zoom levels without interfering with shelf tap or drag hit-areas* (`Target: Frontend`)
- [x] Add a Store Clone modal (layout-only or full copy with products) and a clean "Preview & Export PNG" modal powered by client-side Konva export (`stage.toDataURL`) that appends an automatic Store Header (name and `W × H` size) and Symbol Legend strip — *Verify: exported PNG hides edit/drag handles, supports optional dimension-line inclusion, respects Light/Dark theme styling, and adds zero RAM/CPU load to the 1GB server* (`Target: Frontend`)

---

## Remaining Work — Prioritized Execution Plan

### Phase 1 (MVP / Core)
*Goal: Unblock the completed Phase 7 frontend by delivering database persistence, domain validation, RAM Demo support, and core CRUD endpoints.*

- [x] **Migration `003` & Cached SQL Queries (`Target: DB`):** Create migration `003_shelf_styles_fixtures_and_templates.sql` and update cached `.sql` query files to store shelf styling (`shelf_type`, `color`, `icon`), `store_fixtures` (`fixture_type`, `x`, `y`, `width`, `height`, `rotation`, `open_side`), and `shelf_templates` — *Verify: existing Phase 1–6 databases migrate cleanly with backward-compatible defaults and `PRAGMA foreign_keys=ON`*.
- [x] **OOP Models, Fixture Validation & RAM Demo Support (`Target: Backend`):** Add OOP domain models, validation rules, and RAM Demo support for `StoreFixture` and `ShelfTemplate`, isolating non-product fixtures from `Shelf` so `get_all_products()` and shelf deletion checks remain unaffected — *Verify: solid fixtures (`checkout`, door bodies) block shelf overlap, `storage_zone` allows shelves inside, and `fire_exit` swing clearance blocks overlapping shelves while normal doors show a soft warning*.
- [x] **Store Fixtures & Shelf Templates CRUD Endpoints (`Target: Backend`):** Build CRUD endpoints for store fixtures and account-level shelf templates (with JWT/ownership checks, `asyncio.Lock`, and RAM Demo support) — *Verify: validation rules match OOP constraints, demo users cannot touch manager stores, and each create/update/delete action counts as 1 edit in Demo mode*.

### Phase 2 (Enhancements)
*Goal: Deliver atomic batch layout and full store cloning workflows on top of core persistence.*

- [x] **Atomic Batch Layout & Transactional Store Clone Endpoints (`Target: Backend`):** Build an atomic batch layout endpoint (`PATCH /api/v1/stores/{id}/shelves/batch-layout`) and a transactional store clone endpoint (`POST /api/v1/stores/{id}/clone` with `include_products` flag) under `asyncio.Lock` — *Verify: batch layout validates all bounds, overlaps, and solid fixtures before saving (rolling back cleanly on error), clone preserves `(supermarket_id, barcode)` uniqueness, and each action counts as 1 edit in Demo mode*.

### Tech Debt / Hardening
*Goal: Verify backward compatibility and transactional safety via automated tests, and prepare synchronized project documentation.*

- [x] **Phase 7 Unit, Migration & API Test Suite (`Target: Backend`):** Add unit, migration, and API tests covering `003` SQL migration, fixture and door-clearance rules, atomic batch layout rollback on collision/bounds errors, store cloning integrity, and 1-edit demo accounting — *Verify: all existing Phase 1–6 tests and new Phase 7 tests pass cleanly*.
- [x] **Project Documentation (`README.md`, `ARCHITECTURE.md`) & Roadmap Sync Audit (`Target: Docs`):**
  - Write `README.md` in short, clear B2 English containing only project overview and quick Docker/local setup steps (`make migration`, etc.) with no duplicate architecture text *(add live demo link and screenshots once `FINAL` deploy is complete)*.
  - Run a **Docs & Roadmap Sync Audit** to update `ARCHITECTURE.md` (with `.sql` migration structure, shelf shape/rotation, and product position fields), remove duplicated or outdated notes across `README.md`, `ARCHITECTURE.md`, and `ROADMAP.md`, remove broken file links, and mark `[x]` only on 100% working, tested tasks.

### Pre-Deploy Code & Config Readiness (Before Handing Off to Deploy)
*Goal: Ensure the codebase works seamlessly behind Cloudflare Tunnel, Vercel static hosting, and non-root Docker on a 1GB RAM server.*

- [x] **Proxy-Aware Client IP & Rate Limiter Audit (`Target: Backend`):** Verify `rate_limiter.py` / `dependencies.py` correctly resolves real client IPs from `CF-Connecting-IP` / `X-Forwarded-For` behind `cloudflared` (preventing all users from sharing `127.0.0.1` and hitting the `5/300s` demo limit), ensure `OPTIONS` preflight requests are not throttled, and verify `--proxy-headers` is set safely in `uvicorn`.
- [x] **Production `settings.py`, CORS & `.env.example` Check (`Target: Backend`):** Verify `.env.example` includes all production-required keys (`JWT_SECRET`, seeded manager credentials, `ALLOWED_ORIGINS` without trailing slash, demo limits) and test production startup validation locally.
- [x] **Docker Non-Root Volume Permissions & Startup Flow (`Target: Infra/Backend`):** Confirm `Dockerfile` pre-creates `/app/data` with non-root ownership (`chown`) for SQLite persistence, and run idempotent `python -m app.seed` on startup when seed credentials are configured after `python -m app.migrate up`.
- [ ] **Frontend Production API URL & Vercel Root Setup (`Target: Frontend`):** Verified relative asset paths inside `frontend/`, added `frontend/vercel.json` for `frontend/` as the Vercel Root Directory, and hardened `frontend/js/constants.js` URL resolution; paste final HTTPS Cloudflare Tunnel URL into `PRODUCTION_API_BASE_URL` during `FINAL` deploy.

### FINAL: Docker, Cloudflare Tunnel & Hosting (Owner: Burak)
*Goal: Containerize the tested backend, expose it over HTTPS via Cloudflare Tunnel, and deploy the frontend to Vercel.*

- [x] **Containerize Python Backend with Docker (`Target: Infra`):** Create a lightweight `Dockerfile` (based on `python:3.12-slim`, `--no-cache-dir`, non-root user), a `.dockerignore`, and a `docker-compose.yml` running pending SQL migrations (`make migration` / migration CLI) against the **persistent Docker volume** before starting `uvicorn` with `--workers 1`, `.env` config, and `/health` check.
- [ ] **Prepare 1GB RAM Server & Production `.env` (`Target: Infra`):** Provision swap (e.g., 1–2GB) on the 1GB RAM server to prevent OOM during builds/spikes, create the production `.env` (strong `JWT_SECRET`, manager credentials, `ALLOWED_ORIGINS=https://<app>.vercel.app`), and verify container RAM limits.
- [ ] **Deploy Dockerized Backend & Seed Manager (`Target: Infra`):** Start the backend container with `docker compose up -d --build`, run `python -m app.seed` (if not automated in entrypoint), verify `GET /health` locally on the server, and confirm SQLite data persists across `docker compose restart`.
- [ ] **Expose Backend via Cloudflare Tunnel (HTTPS) (`Target: Infra`):** Install/run `cloudflared` (named tunnel preferred so the URL never changes on restart; keep origin port closed to public firewall), route `https://<api-domain>` to the local backend container (`http://127.0.0.1:<port>`), and verify `https://<api-domain>/health` & `/api/v1/config` externally.
- [ ] **Host Frontend on Vercel (`Target: Infra`):** Connect the repository to Vercel with Root Directory set to `frontend` (Static / No Build), ensure `frontend/js/constants.js` points to the live `https://<api-domain>` Cloudflare Tunnel URL, and deploy to `.vercel.app`.
- [ ] **End-to-End Live Verification & README Update (`Target: Infra/Docs`):** Test Demo session creation (`X-Demo-Session`), JWT manager login, shelf drag/save, refresh persistence, and PNG export on desktop and mobile Safari/Chrome; confirm no CORS, Mixed Content, or `429` proxy-IP issues; then add the live URL and screenshots to `README.md`.