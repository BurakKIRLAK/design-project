"""Cached loader for .sql files."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from app.constants import ERR_DUPLICATE_MIGRATION_VERSION, ERR_INVALID_MIGRATION_FILE
from app.exceptions import ValidationError

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"
QUERIES_DIR = SQL_DIR / "queries"
MIGRATIONS_DIR = SQL_DIR / "migrations"

_MIGRATION_FILE_REGEX = re.compile(r"^(\d+)_([a-zA-Z0-9_]+)\.sql$")
_QUERY_CACHE: dict[str, str] = {}


@dataclass(frozen=True)
class MigrationFile:
    """Parsed SQL migration metadata."""

    version: int
    filename: str
    checksum: str
    sql: str


def preload_queries(queries_dir: Path | None = None) -> dict[str, str]:
    """Read and cache all query files."""
    target_dir = QUERIES_DIR if queries_dir is None else queries_dir
    if not target_dir.is_dir():
        raise FileNotFoundError(f"SQL queries directory not found: {target_dir}")

    for path in sorted(target_dir.rglob("*.sql")):
        key = path.relative_to(target_dir).as_posix()
        if key not in _QUERY_CACHE:
            _QUERY_CACHE[key] = path.read_text(encoding="utf-8").strip()
    return _QUERY_CACHE


def get_query(relative_path: str, queries_dir: Path | None = None) -> str:
    """Return cached SQL query text."""
    normalized_key = relative_path.replace("\\", "/").lstrip("/")
    cached = _QUERY_CACHE.get(normalized_key)
    if cached is not None:
        return cached

    target_dir = QUERIES_DIR if queries_dir is None else queries_dir
    file_path = target_dir / normalized_key
    if not file_path.is_file():
        raise FileNotFoundError(f"SQL query file not found: {file_path}")

    sql_text = file_path.read_text(encoding="utf-8").strip()
    if not sql_text:
        raise ValueError(f"SQL query file is empty: {file_path}")
    _QUERY_CACHE[normalized_key] = sql_text
    return sql_text


def clear_query_cache() -> None:
    """Clear cached SQL query strings."""
    _QUERY_CACHE.clear()


def compute_sql_checksum(sql_text: str) -> str:
    """Hash LF-normalized SQL content."""
    normalized = sql_text.replace("\r\n", "\n").encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()


def load_migration_files(migrations_dir: Path | None = None) -> list[MigrationFile]:
    """Load sorted versioned SQL migrations."""
    target_dir = MIGRATIONS_DIR if migrations_dir is None else migrations_dir
    if not target_dir.is_dir():
        raise FileNotFoundError(f"SQL migrations directory not found: {target_dir}")

    parsed: list[MigrationFile] = []
    seen_versions: set[int] = set()
    for path in sorted(target_dir.glob("*.sql")):
        match = _MIGRATION_FILE_REGEX.match(path.name)
        if not match:
            raise ValidationError(ERR_INVALID_MIGRATION_FILE.format(filename=path.name))

        version = int(match.group(1))
        if version in seen_versions:
            raise ValidationError(ERR_DUPLICATE_MIGRATION_VERSION.format(version=version))
        seen_versions.add(version)

        raw_sql = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        parsed.append(
            MigrationFile(
                version=version,
                filename=path.name,
                checksum=compute_sql_checksum(raw_sql),
                sql=raw_sql,
            )
        )

    return sorted(parsed, key=lambda item: item.version)
