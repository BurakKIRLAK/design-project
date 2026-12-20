"""FastAPI application entrypoint and factory."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.constants import (
    APP_VERSION,
    CORS_ALLOW_HEADERS,
    CORS_ALLOW_METHODS,
    DEMO_CLEANUP_INTERVAL_SECONDS,
)
from app.error_handlers import register_error_handlers
from app.logger import configure_logging, get_logger
from app.rate_limiter import InMemoryRateLimiter
from app.routes.auth import router as auth_router
from app.routes.demo import router as demo_router
from app.routes.stores import router as stores_router
from app.routes.system import router as system_router
from app.routes.templates import router as templates_router
from app.services.store_service import StoreLockRegistry
from app.settings import Settings, get_settings
from app.storage.database import DatabaseManager
from app.storage.demo_store import DemoSessionManager


async def _demo_cleanup_loop(demo_manager: DemoSessionManager, logger: logging.Logger) -> None:
    while True:
        await asyncio.sleep(DEMO_CLEANUP_INTERVAL_SECONDS)
        try:
            removed = await demo_manager.cleanup_expired()
            if removed > 0:
                logger.info("Cleaned up %d expired demo sessions from RAM.", removed)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Demo cleanup iteration failed.")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build configured FastAPI application."""
    resolved_settings = get_settings() if settings is None else settings
    configure_logging(resolved_settings)
    logger = get_logger(__name__)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        db_manager = DatabaseManager(resolved_settings.sqlite_db_path)
        await db_manager.initialize()
        demo_manager = DemoSessionManager(
            max_sessions=resolved_settings.demo_max_active_sessions,
            max_edits=resolved_settings.demo_max_edits,
            ttl_seconds=resolved_settings.demo_ttl_seconds,
        )
        application.state.settings = resolved_settings
        application.state.db = db_manager
        application.state.demo_manager = demo_manager
        application.state.rate_limiter = InMemoryRateLimiter()
        application.state.store_locks = StoreLockRegistry()
        cleanup_task = asyncio.create_task(_demo_cleanup_loop(demo_manager, logger))
        logger.info("Server initialized with SQLite DB at %s", resolved_settings.sqlite_db_path)
        try:
            yield
        finally:
            cleanup_task.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup_task
            await db_manager.close()
            logger.info("Server shutdown complete.")

    application = FastAPI(
        title=resolved_settings.app_name,
        version=APP_VERSION,
        debug=False,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved_settings.cors_allowed_origins),
        allow_credentials=False,
        allow_methods=list(CORS_ALLOW_METHODS),
        allow_headers=list(CORS_ALLOW_HEADERS),
    )

    register_error_handlers(application)
    application.include_router(system_router)
    application.include_router(auth_router)
    application.include_router(demo_router)
    application.include_router(stores_router)
    application.include_router(templates_router)

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    index_file = frontend_dir / "index.html"
    if index_file.is_file():
        css_dir = frontend_dir / "css"
        js_dir = frontend_dir / "js"
        if css_dir.is_dir():
            application.mount("/css", StaticFiles(directory=str(css_dir)), name="frontend-css")
        if js_dir.is_dir():
            application.mount("/js", StaticFiles(directory=str(js_dir)), name="frontend-js")

        no_cache_headers = {"Cache-Control": "no-cache, must-revalidate"}

        @application.get("/", include_in_schema=False)
        @application.get("/index.html", include_in_schema=False)
        async def serve_frontend_index() -> FileResponse:
            return FileResponse(index_file, headers=no_cache_headers)

    return application


app = create_app()
