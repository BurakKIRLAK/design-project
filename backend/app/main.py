"""FastAPI application entrypoint and factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.constants import (
    APP_VERSION,
    CORS_ALLOW_HEADERS,
    CORS_ALLOW_METHODS,
)
from app.error_handlers import register_error_handlers
from app.logger import configure_logging, get_logger
from app.routes.auth import router as auth_router
from app.routes.system import router as system_router
from app.settings import Settings, get_settings
from app.storage.database import DatabaseManager


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build configured FastAPI application."""
    resolved_settings = get_settings() if settings is None else settings
    configure_logging(resolved_settings)
    logger = get_logger(__name__)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        db_manager = DatabaseManager(resolved_settings.sqlite_db_path)
        await db_manager.initialize()
        application.state.settings = resolved_settings
        application.state.db = db_manager
        logger.info("Server initialized with SQLite DB at %s", resolved_settings.sqlite_db_path)
        try:
            yield
        finally:
            await db_manager.close()
            logger.info("Server shutdown complete.")

    application = FastAPI(
        title=resolved_settings.app_name,
        version=APP_VERSION,
        debug=resolved_settings.app_debug,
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

    return application


app = create_app()