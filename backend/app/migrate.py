"""Transactional SQLite migration runner and CLI."""

from __future__ import annotations

import asyncio
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from app.constants import ERR_INVALID_MIGRATION_NAME, ERR_MIGRATION_CHECKSUM
from app.exceptions import DomainError, ValidationError
from app.logger import configure_logging, get_logger
from app.settings import Settings, get_settings
from app.storage.sql_loader import (
    MIGRATIONS_DIR,
    MigrationFile,
    get_query,
    load_migration_files,
    preload_queries,
)

if TYPE_CHECKING:
    from app.storage.database import DatabaseManager

_SLUG_CLEANUP_REGEX = re.compile(r"[^a-z0-9_]+")
_MULTI_UNDERSCORE_REGEX = re.compile(r"_+")


def split_sql_statements(sql: str) -> list[str]:
    """Split SQL script into executable statements."""
    statements: list[str] = []
    buf: list[str] = []
    has_code = False
    i = 0
    length = len(sql)
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False

    while i < length:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < length else ""

        if in_line_comment:
            buf.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            buf.append(ch)
            if ch == "*" and nxt == "/":
                buf.append(nxt)
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if in_single:
            buf.append(ch)
            if ch == "'":
                if nxt == "'":
                    buf.append(nxt)
                    i += 2
                    continue
                in_single = False
            i += 1
            continue

        if in_double:
            buf.append(ch)
            if ch == '"':
                if nxt == '"':
                    buf.append(nxt)
                    i += 2
                    continue
                in_double = False
            i += 1
            continue

        if ch == "-" and nxt == "-":
            buf.append(ch)
            buf.append(nxt)
            in_line_comment = True
            i += 2
            continue

        if ch == "/" and nxt == "*":
            buf.append(ch)
            buf.append(nxt)
            in_block_comment = True
            i += 2
            continue

        if ch == "'":
            buf.append(ch)
            in_single = True
            has_code = True
            i += 1
            continue

        if ch == '"':
            buf.append(ch)
            in_double = True
            has_code = True
            i += 1
            continue

        if ch == ";":
            stmt = "".join(buf).strip()
            if has_code and stmt:
                statements.append(stmt)
            buf.clear()
            has_code = False
            i += 1
            continue

        buf.append(ch)
        if not ch.isspace():
            has_code = True
        i += 1

    trailing = "".join(buf).strip()
    if has_code and trailing:
        statements.append(trailing)
    return statements


async def _ensure_tracking_table(db: DatabaseManager) -> None:
    async with db.transaction() as conn:
        await conn.execute(get_query("migrations/create_schema_migrations.sql"))


async def get_applied_migrations(db: DatabaseManager) -> dict[int, tuple[str, str]]:
    """Return applied version to metadata map."""
    await _ensure_tracking_table(db)
    async with (
        db.connection() as conn,
        conn.execute(get_query("migrations/list_applied_migrations.sql")) as cursor,
    ):
        rows = await cursor.fetchall()
    return {
        int(row["version"]): (str(row["filename"]), str(row["checksum"]))
        for row in rows
    }


async def apply_migrations(
    db: DatabaseManager,
    migrations_dir: Path | None = None,
) -> list[str]:
    """Apply pending SQL migrations transactionally."""
    preload_queries()
    applied = await get_applied_migrations(db)
    migration_files = load_migration_files(migrations_dir)
    newly_applied: list[str] = []

    for migration in migration_files:
        existing = applied.get(migration.version)
        if existing is not None:
            existing_filename, existing_checksum = existing
            if existing_filename != migration.filename or existing_checksum != migration.checksum:
                raise ValidationError(
                    ERR_MIGRATION_CHECKSUM.format(filename=migration.filename)
                )
            continue

        await _apply_single_migration(db, migration)
        newly_applied.append(migration.filename)

    return newly_applied


async def _apply_single_migration(db: DatabaseManager, migration: MigrationFile) -> None:
    statements = split_sql_statements(migration.sql)
    applied_at = datetime.now(UTC).isoformat()
    insert_sql = get_query("migrations/insert_schema_migration.sql")
    async with db.transaction() as conn:
        for stmt in statements:
            await conn.execute(stmt)
        await conn.execute(
            insert_sql,
            (migration.version, migration.filename, migration.checksum, applied_at),
        )


def create_migration_template(
    raw_name: str,
    migrations_dir: Path | None = None,
) -> Path:
    """Create next numbered SQL migration file."""
    target_dir = MIGRATIONS_DIR if migrations_dir is None else migrations_dir
    target_dir.mkdir(parents=True, exist_ok=True)

    normalized = raw_name.strip().lower().replace("-", "_").replace(" ", "_")
    slug = _MULTI_UNDERSCORE_REGEX.sub("_", _SLUG_CLEANUP_REGEX.sub("_", normalized)).strip("_")
    if not slug:
        raise ValidationError(ERR_INVALID_MIGRATION_NAME)

    existing = load_migration_files(target_dir)
    next_version = max((item.version for item in existing), default=0) + 1
    filename = f"{next_version:03d}_{slug}.sql"
    file_path = target_dir / filename
    content = (
        f"-- Migration {next_version:03d}: {slug}\n"
        "-- Add transactional SQLite DDL/DML statements below.\n\n"
    )
    file_path.write_text(content, encoding="utf-8")
    return file_path


async def _run_up(settings: Settings) -> list[str]:
    from app.storage.database import DatabaseManager

    db = DatabaseManager(settings.sqlite_db_path)
    if db.db_path != ":memory:":
        Path(db.db_path).parent.mkdir(parents=True, exist_ok=True)
    try:
        return await apply_migrations(db)
    finally:
        await db.close()


async def _run_status(settings: Settings) -> tuple[dict[int, tuple[str, str]], list[MigrationFile]]:
    from app.storage.database import DatabaseManager

    preload_queries()
    db = DatabaseManager(settings.sqlite_db_path)
    if db.db_path != ":memory:":
        Path(db.db_path).parent.mkdir(parents=True, exist_ok=True)
    try:
        applied = await get_applied_migrations(db)
        available = load_migration_files()
        return applied, available
    finally:
        await db.close()


def main(argv: list[str] | None = None) -> int:
    """Run SQLite migration CLI."""
    args = sys.argv[1:] if argv is None else argv
    command = args[0].strip().lower() if args else "up"
    settings = get_settings()
    configure_logging(settings)
    logger = get_logger(__name__)

    try:
        if command == "up":
            applied = asyncio.run(_run_up(settings))
            if applied:
                logger.info("Applied %d migration(s): %s", len(applied), ", ".join(applied))
            else:
                logger.info("Database schema is up to date.")
            return 0

        if command == "new":
            raw_name = " ".join(args[1:]).strip() if len(args) > 1 else ""
            if not raw_name:
                raw_name = input("Migration name: ").strip()
            created_path = create_migration_template(raw_name)
            logger.info("Created migration template: %s", created_path)
            return 0

        if command == "status":
            applied_map, available = asyncio.run(_run_status(settings))
            for item in available:
                state = "APPLIED" if item.version in applied_map else "PENDING"
                logger.info("[%s] %s", state, item.filename)
            return 0

        logger.error("Unknown migration command '%s'. Use: up, new, status.", command)
        return 1
    except (DomainError, sqlite3.Error, OSError, EOFError) as err:
        logger.error("Migration command failed: %s", err)
        return 1


if __name__ == "__main__":
    sys.exit(main())