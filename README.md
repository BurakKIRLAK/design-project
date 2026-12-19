# Supermarket Catalog & 2D Floor Map

Responsive 2D supermarket floor planner and inventory manager built with FastAPI, async SQLite, and Konva.js.

## Overview

Store managers can design 2D store layouts with grid-snapped shelves, manage products and barcodes, and spot expired or soon-to-expire stock directly on the floor map. Visitors can explore the app immediately in an isolated in-memory demo mode (25 edits, 2-hour TTL) or sign in as a seeded manager to persist stores in SQLite.

* **Backend:** Python 3.12, FastAPI, `aiosqlite` (WAL mode), `bcrypt`, `PyJWT`
* **Frontend:** Vanilla ES Modules, Konva.js 9, responsive `100dvh` mobile-first layout
* **Architecture Details:** See [ARCHITECTURE.md](ARCHITECTURE.md) and [docs/ROADMAP.md](docs/ROADMAP.md).

## Quick Start (Docker)

1. Create `.env` from the template and set `APP_ENV=production`, a 32+ character `JWT_SECRET`, and `SEED_MANAGER_PASSWORD`:

```bash
cp .env.example .env
```

2. Build and start the single-worker API container (runs pending SQL migrations and auto-seeds when `SEED_MANAGER_USERNAME` and `SEED_MANAGER_PASSWORD` are set before starting `uvicorn`):

```bash
docker compose up -d --build
```

3. Optionally run or re-sync the manager seed manually inside the running container:

```bash
docker compose exec api python -m app.seed
```

4. Verify health and shared config:

```bash
curl -fsS http://127.0.0.1:8000/health
```

## Quick Start (Local Development)

Requires Python 3.12+ and GNU Make.

```bash
cp .env.example .env
# Set JWT_SECRET (or keep dev default) and SEED_MANAGER_PASSWORD in .env
make setup
make migration
make seed
make dev
```

* Frontend: `http://localhost:3000`
* Backend API: `http://127.0.0.1:8000`
* API Docs: `http://127.0.0.1:8000/docs`

Run linters (`ruff`, `mypy`) and tests, or generate a new SQL migration:

```bash
make check
make new-migration NAME=your_migration_name
```

## Deployment Notes (1 GB RAM VPS + Vercel)

1. **Backend (1 GB RAM Server):**
   * Run behind an HTTPS reverse proxy (Nginx or Caddy) forwarding to `127.0.0.1:8000`.
   * Set `APP_ENV=production`, `TRUST_PROXY_HEADERS=true`, and add your Vercel origin to `CORS_ALLOWED_ORIGINS` in `.env`.
   * Start with `docker compose up -d --build`; SQLite data persists in the `supermarket_data` Docker volume across container rebuilds.
2. **Frontend (Vercel):**
   * Update `PRODUCTION_API_BASE_URL` in `frontend/js/constants.js` to your HTTPS Cloudflare Tunnel backend domain.
   * Deploy the `frontend` directory as a static site on Vercel (Root Directory: `frontend`, Framework Preset: `Other`; uses `frontend/vercel.json`).

## Live Demo & Screenshots

* **Live Demo:** Pending Vercel and VPS deployment.
* **Screenshots:** Pending final deployment capture.