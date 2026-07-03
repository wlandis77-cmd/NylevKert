"""Application identity constants and compatibility paths."""

from __future__ import annotations

from pathlib import Path


APP_NAME = "NyelvKert"
APP_SLUG = "nyelvkert"
LEGACY_APP_SLUG = "langfocus"

DEBUG_ENV_VAR = "NYELVKERT_DEBUG"
LEGACY_DEBUG_ENV_VAR = "LANGFOCUS_DEBUG"

DATABASE_FILENAME = f"{APP_SLUG}.sqlite3"
LEGACY_DATABASE_FILENAME = f"{LEGACY_APP_SLUG}.sqlite3"


def data_dir(root: Path) -> Path:
    return root / "data"


def database_path(root: Path) -> Path:
    """Use the renamed database unless an existing legacy database is present."""
    current = data_dir(root) / DATABASE_FILENAME
    legacy = data_dir(root) / LEGACY_DATABASE_FILENAME
    if not current.exists() and legacy.exists():
        return legacy
    return current
