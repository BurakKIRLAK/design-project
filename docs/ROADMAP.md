Haklısın, onu tamamen temizledim. Docker'ı da **Tech Stack**'e ve **Phase 5**'teki deploy adımının önüne ekledim.

Docker tarafında SQLite için kritik iki detayı da özellikle maddeye koydum: `python:3.12-slim` ile küçük imaj ve **persistent volume** (yoksa container her yeniden başlatıldığında SQLite `.db` dosyan silinir). Bu arada önceki 7 adımlı prompt listendeki **7. prompt ("deploy ayarları")** bunu otomatik kapsayacağı için promptları değiştirmene gerek yok.

Güncel **`ROADMAP.md`**:

```markdown
# Supermarket Product Catalog and Management System

**Group Members:** Eray Günlü, Burak Ahmet Han Kırlak  
**Language Level:** B2 English (All UI texts, messages, and documents)  
**Tech Stack:** Python (FastAPI) · SQLite (`aiosqlite`) · Docker · HTML/CSS/JS (Konva.js) · Vercel & 1GB RAM Server  
**Build Strategy (MVP First):** Complete core working flow (Phase 1 + core Phase 2/3) before polishing advanced touch gestures, haptics, and Phase 5 audits.

---

## Phase 1: Project Setup, Constants & Core OOP Structure (Python)
- [ ] Create the Git repository, Python virtual environment, and clean project folders (`backend/`, `frontend/`).
- [ ] Create a central `constants.py` file for shared limits and rules (store min/max sizes, shelf limits, coordinate unit in meters and grid snap step like `0.5m`, overlap policy, expiration warning days) so no unexplained numbers are written inside class methods.
- [ ] Create a central `utils.py` file for shared helper functions (standard `YYYY-MM-DD` date parsing, barcode formatting, and text checks) instead of repeating helper code in multiple classes.
- [ ] Build the `Product` class with ID, name, barcode number, expiration date, shelf number, and simple input checks using `constants.py` and `utils.py`.
- [ ] Add date check methods (`is_expired`, `days_until_expiry`) that accept an optional reference date parameter so tests do not depend on the system clock.
- [ ] Build the `Shelf` class with shelf number, label, position (`x`, `y`), size (`width`, `height`), and a list of products.
- [ ] Build the `Supermarket` class with ID, name, location, floor size (`width`, `height`), and shelves, plus a `get_all_products()` helper that collects products dynamically from its shelves (avoiding a duplicate `products` list that can get out of sync).
- [ ] Enforce 2D floor rules in OOP logic: keep shelves inside store boundaries (`x >= 0`, `y >= 0`, `x + width <= store.width`, `y + height <= store.height`) and check shelf overlap rules from `constants.py`, plus barcode uniqueness per supermarket `(supermarket_id, barcode)` rather than globally.
- [ ] Build the `User` class for manager accounts (ID, username, hashed password, role).
- [ ] Follow clean Python OOP standards (private attributes, `@property` getters/setters, clean constructors) and give each class one clear responsibility (SRP).
- [ ] Keep pure OOP models separate from file/database saving code so core logic stays easy to test.
- [ ] Write isolated unit tests using only the installed Python test runner (`pytest` / `unittest`) and built-in mocks to check OOP classes, empty/null inputs, limit values (e.g., exact expiry today, min/max store and shelf sizes, boundary overflow, duplicate barcodes in the same store vs. different stores), and expected exceptions.

## Phase 2: Backend API, Security & Demo Memory Storage (Python)
- [ ] Set up a FastAPI server (running on `--workers 1` so RAM data stays shared) and allow CORS only for the frontend URL (including custom headers like `Authorization` and `X-Demo-Session`).
- [ ] Create one central `settings.py` file to load all environment variables (`.env` secrets like the JWT key, SQLite database file path, seeded manager credentials, and allowed URLs) instead of reading `os.getenv` across different files.
- [ ] Set up one central `logger.py` with a standard log format (and rotating file handler if saving to disk) for all server logs (never use scattered `print()` statements).
- [ ] Keep all API limits, token times, demo limits, and standard B2 English error messages inside `constants.py`, and use one global error handler so every failed API request returns the same clean JSON error format.
- [ ] Define shared API data models in one central `schemas.py` file (Supermarket, Shelf, Product, Error, and Demo Status payloads) using consistent field names, `YYYY-MM-DD` dates, and API version (`/api/v1`) so client and server follow the exact same contract without duplicating validation logic unnecessarily.
- [ ] Separate API routes, business rules (services), and storage layers into small, single-purpose modules, and pass storage/DB dependencies via FastAPI `Depends` (Dependency Injection) for easy testing.
- [ ] Add a `/config` (or `/constants`) endpoint to share store limits, grid step, warning days, and demo rules with the frontend from one single source so client and server values always match.
- [ ] Add permanent **SQLite** database storage using **`aiosqlite`** (with `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`) so database queries inside `async def` routes never block the single worker's event loop; use safe transactions, parameterized queries, batched queries (avoiding N+1 loops), and a composite unique constraint on `(supermarket_id, barcode)`.
- [ ] Add JWT login security and password hashing using `bcrypt` directly (or `pwdlib`, avoiding unmaintained `passlib` issues on Python 3.12+) for manager accounts, plus a seed script/CLI command to create initial manager accounts safely (no open public registration that could fill up the 1GB server DB).
- [ ] Check user permissions and ownership on every protected route so demo users cannot access or change permanent manager stores.
- [ ] Add API protection: validate all incoming data and limit repeated requests from the same IP address (including a strict rate limit on new demo session creation so bots cannot fill the active session cap).
- [ ] Prevent silent failures: catch errors properly, log them with the central logger, and return clear HTTP error codes instead of ignoring failures.
- [ ] Build an automatic **Demo Mode in RAM**: issue a server-generated demo session ID/token passed via the `X-Demo-Session` HTTP header (never cross-site cookies, which break on mobile Safari/Vercel) with sample stores and products using lightweight data structures without needing a login.
- [ ] Return a clear HTTP status (e.g., `410 Gone`) if an expired or unknown `X-Demo-Session` token is sent, so the frontend can offer a clean restart.
- [ ] Prevent memory leaks in RAM: run a background cleanup task to delete expired demo data (e.g., after 2 hours) and enforce a maximum active session limit to keep the 1GB RAM server safe.
- [ ] Prevent race conditions: use thread/async locks (`asyncio.Lock`) when updating demo edit counters or editing shelves/products at the same time.
- [ ] Add a usage limit per demo session (e.g., max 25 edits) and return the remaining edits and time left in a standard format on API responses.
- [ ] Build endpoints for Supermarkets (create with X-Y size, list, switch, update, delete), Shelves (add, move/resize with boundary checks, delete), and Products (add, edit, delete, search with fast lookups).
- [ ] Stop users from deleting a shelf if it still has products inside, or show a clear warning first.
- [ ] Write API and service tests (using FastAPI `TestClient` and mocked/in-memory SQLite storage) covering auth errors, expired tokens, duplicate barcodes within the same store vs. across different stores/sessions, non-empty shelf deletion errors, exact `25/25` demo limits, expired session cleanup (`410`), and simultaneous edit requests.

## Phase 3: Mobile-Friendly 2D Store Map (Frontend)
- [ ] Build a portrait-first responsive layout using CSS Flexbox/Grid, dynamic height (`100dvh`), and phone Safe Area margins (`env(safe-area-inset-*)`) so notches and virtual keyboards never break the screen.
- [ ] Clamp layout and panel sizes with shared `max-width` limits (e.g., `1280px` main container, clamped side panels) so the UI shrinks smoothly on small phones and never stretches too wide on big monitors.
- [ ] Split frontend JavaScript into small, single-purpose ES modules (`constants.js`, `api.js`, `canvas.js`, `ui.js`, `helpers.js`), detect `API_BASE_URL` cleanly in `constants.js` via `window.location.hostname` (local dev vs. production backend URL, since static JS has no build-time `.env`), and load shared limits from the backend `/config` endpoint.
- [ ] Build one central `apiRequest()` helper in `api.js` that attaches `Authorization` or `X-Demo-Session` (stored in `localStorage`), handles expired demo (`410`) cleanly, and uses the exact same JSON field names, `YYYY-MM-DD` date format, error codes, and demo-status structure as backend `schemas.py`.
- [ ] Put shared frontend utilities (`formatDate`, `showAlert`, `setLoading`, and client-side validation matching backend rules) in `helpers.js` so every screen and popup uses the same behavior.
- [ ] Add a top bar with a Supermarket Switcher, a "New Supermarket" button (X-Y size, name, location), and a Login button (showing seeded demo-manager instructions if applicable).
- [ ] Add a **Demo Limit badge in the top-right corner** (for example: `Demo: 20/25 edits left · 2h`) that updates after each change.
- [ ] Show a clear message when the demo limit is reached or expired, giving options to restart the demo or sign in.
- [ ] Build a 2D store map using **Konva.js** with a grid matching the selected supermarket's X-Y size, `touch-action: none`, and capped high-DPI scaling (`devicePixelRatio` max `2`) so shapes and text stay sharp across phones and monitors.
- [ ] Keep map rendering fast on phones: draw the static floor grid on a separate non-interactive `Konva.Layer` (`listening: false`) so moving or zooming shelves does not redraw the background every frame.
- [ ] Scale the map cleanly using flexible anchors and container sizes so X-Y coordinates fit accurately on mobile phones, tablets, and desktop monitors.
- [ ] Separate two-finger pinch-zoom/pan gestures from single-finger shelf dragging so mobile users never move a shelf while zooming.
- [ ] Keep main mobile action buttons (Add Shelf, Edit/View switch, Zoom Reset) at the bottom within easy thumb reach on portrait phones, and keep mouse/keyboard controls in sync on desktop.
- [ ] Let users add, drag, and resize rectangular shelves on the map (with grid snapping and boundary limits, plus number boxes for easy editing on mobile).
- [ ] Keep sync smooth and prevent ghost items: send API updates only when dragging or resizing ends, temporarily lock `draggable` on that shelf while its save request is running, show a saving indicator, and cleanly revert to its stored previous coordinates if the request fails.
- [ ] Prevent spam-click bugs: lock action buttons while an API request is running so fast double-taps do not create duplicate shelves or products.
- [ ] Add an "Edit Mode / View Mode" switch so mobile users do not drag shelves by mistake.
- [ ] Put an easy-to-tap button (at least 44x44px on mobile) on each shelf to open its product list without triggering a drag (configure `Konva.dragDistance` around `8–10px` and stop event bubbling with `cancelBubble = true`).
- [ ] Build a clamped side panel (desktop) and Safe-Area bottom drawer (mobile) with proper focus handling inside open popups to view, add, edit, and remove products on that shelf.
- [ ] Prevent XSS security bugs: display all user inputs (product, shelf, and store names) as plain text (`textContent`), never raw HTML (`innerHTML`).

## Phase 4: Smart Store Features & User Experience
- [ ] Show shelves in yellow or red on the map if they hold soon-to-expire or expired products (using the shared warning days from backend `/config`).
- [ ] Add a search bar to find any product by name or barcode using **300ms debouncing** plus `AbortController` to cancel outdated requests (preventing rapid typing from triggering IP rate limits), and highlight the matching shelf on the map.
- [ ] Show a short summary for each store (total shelves, total products, and expired item alerts).
- [ ] Always explain blocked actions clearly in B2 English (for example: *"Switch to Edit Mode to move shelves"* or *"Remove products before deleting this shelf"*).
- [ ] Add loading badges, delete confirmation popups, clear success/error alerts, and optional light mobile vibration on key touch actions.

## Phase 5: Code Audits, Testing, Docker, Hosting & Final Docs
- [ ] Run a **Constants & Magic Literal Audit** across Python and JS files to move hidden hardcoded values into `constants.py` or `constants.js` and verify client-server sync.
- [ ] Run a **Centralization & Standardization (SSOT) Audit** to merge duplicate helpers, scattered env/log calls, and uneven error/response formats into shared modules without breaking API contracts or business logic.
- [ ] Run a **Cross-Layer & Protocol Sync Audit** to verify that all JSON field names, date formats, validation rules, error codes, and response handlers match 100% between Python `schemas.py` and JS `api.js` with zero silent mismatches.
- [ ] Run a **Safe Refactoring (SRP & Testability) Audit** to split oversized functions into small helpers, verify clean dependency injection, keep public API signatures unchanged, and confirm all tests still pass.
- [ ] Run a **Test Quality & Coverage Audit** to fix any fake-passing tests, verify empty/null inputs, limit values, and error cases are tested without adding extra external test libraries.
- [ ] Run a **Bug & Security Code Review** across all backend and frontend files to fix logic bugs, silent failures, memory leaks, infinite loops, race conditions, and security flaws.
- [ ] Run a **UI/UX, Touch, Responsive Clamping & Sync Audit** across portrait phones, tablets, and wide monitors to test Safe Area margins, max-width limits, thumb-zone controls, DPI sharpness, multi-touch conflicts, virtual keyboards, spam clicks, and failed request recovery.
- [ ] Run a **Performance & Hot-Path Audit** on frequently used paths (canvas drawing, debounced search, SQLite batched loading, and RAM demo cleanup) to cut CPU/RAM waste without over-complicating simple CRUD code.
- [ ] Containerize the Python backend with **Docker**: create a lightweight `Dockerfile` (based on `python:3.12-slim`, `--no-cache-dir`, non-root user), a `.dockerignore`, and a `docker-compose.yml` running `uvicorn` with `--workers 1`, `.env` config, `/health` check, and a **persistent Docker volume** for the SQLite database file so container rebuilds never lose data.
- [ ] Deploy the Dockerized backend on the 1GB RAM server and verify low RAM/disk usage and persistent SQLite data across container restarts.
- [ ] Host the responsive frontend on Vercel with a free `.vercel.app` domain and verify cross-origin `X-Demo-Session` and JWT auth on desktop and mobile Safari/Chrome.
- [ ] Write `ARCHITECTURE.md` in short, clear B2 English containing the OOP UML class diagram (`Supermarket`, `Shelf`, `Product`, `User`), data flow (RAM Demo vs. SQLite DB), and API structure.
- [ ] Write `README.md` in short, clear B2 English containing only project overview, quick Docker/local setup steps, live demo link, and screenshots (no duplicate architecture text).
- [ ] Run a **Docs & Roadmap Sync Audit** to remove duplicated or outdated notes across `README.md`, `ARCHITECTURE.md`, and `ROADMAP.md`, remove broken file links, and mark `[x]` only on 100% working, tested tasks.
```