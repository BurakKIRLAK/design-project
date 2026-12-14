"""CLI script for seeding manager account."""

from __future__ import annotations

import asyncio
import sqlite3
import sys

from app.constants import ERR_MISSING_SEED_PASSWORD
from app.exceptions import DomainError, ValidationError
from app.logger import configure_logging, get_logger
from app.services.auth_service import AuthService, SeedAccountSpec
from app.settings import Settings, get_settings
from app.storage.database import DatabaseManager
from app.storage.user_repository import UserRepository


async def run_seed(settings: Settings) -> None:
    """Seed initial manager account safely."""
    logger = get_logger(__name__)
    if not settings.seed_manager_username or not settings.seed_manager_password:
        raise ValidationError(ERR_MISSING_SEED_PASSWORD)

    db_manager = DatabaseManager(settings.sqlite_db_path)
    await db_manager.initialize()
    try:
        user_repo = UserRepository(db_manager)
        auth_service = AuthService(user_repo=user_repo, settings=settings)
        seeded = await auth_service.seed_manager(
            SeedAccountSpec(
                username=settings.seed_manager_username,
                raw_password=settings.seed_manager_password,
                role=settings.seed_manager_role,
            )
        )
        logger.info("Seeded manager account '%s' (%s).", seeded.username, seeded.role)
    finally:
        await db_manager.close()


def main() -> int:
    """Run manager seed CLI command."""
    settings = get_settings()
    configure_logging(settings)
    logger = get_logger(__name__)
    try:
        asyncio.run(run_seed(settings))
    except (DomainError, sqlite3.Error, OSError) as err:
        logger.error("Manager seed failed: %s", err)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
