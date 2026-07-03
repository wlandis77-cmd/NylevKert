from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.core.dictionary_lookup import DEFAULT_KAIKKI_SQLITE_PATH, HungarianDictionaryLookupService

DEFAULT_SQLITE = PROJECT_ROOT / DEFAULT_KAIKKI_SQLITE_PATH
REQUIRED_TABLES = {"entries", "forms", "lookup_index"}
REQUIRED_INDEXES = {
    "idx_entries_word",
    "idx_entries_lemma",
    "idx_forms_surface_form",
    "idx_forms_lemma",
    "idx_lookup_index_normalized_form",
}
SAMPLE_WORDS = ["ház", "házban", "jegy", "jegyet", "város", "városban", "könyv", "könyvben", "kérek"]


def validate_dictionary(sqlite_path: str | Path = DEFAULT_SQLITE) -> bool:
    sqlite_path = Path(sqlite_path)
    errors: list[str] = []
    warnings: list[str] = []

    if not sqlite_path.exists():
        print(f"Dictionary SQLite missing: {sqlite_path}")
        print("Validation failed")
        return False

    try:
        with sqlite3.connect(sqlite_path) as connection:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            indexes = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'index'"
                ).fetchall()
            }
            missing_tables = REQUIRED_TABLES - tables
            missing_indexes = REQUIRED_INDEXES - indexes
            if missing_tables:
                errors.append(f"Missing tables: {', '.join(sorted(missing_tables))}")
            if missing_indexes:
                errors.append(f"Missing indexes: {', '.join(sorted(missing_indexes))}")

            entry_count = _safe_count(connection, "entries", errors)
            form_count = _safe_count(connection, "forms", errors)
            if entry_count == 0:
                errors.append("Dictionary database is empty.")
            print(f"Entry count: {entry_count:,}")
            print(f"Form count:  {form_count:,}")

            try:
                connection.execute("SELECT id FROM entries WHERE word = ? LIMIT 1", ("ház",)).fetchone()
                connection.execute("SELECT id FROM forms WHERE surface_form = ? LIMIT 1", ("házban",)).fetchone()
                connection.execute(
                    "SELECT entry_id FROM lookup_index WHERE normalized_form = ? LIMIT 1",
                    ("ház",),
                ).fetchone()
            except sqlite3.Error as exc:
                errors.append(f"Required lookup query failed: {exc}")
    except sqlite3.Error as exc:
        errors.append(f"Could not open SQLite database: {exc}")
        entry_count = 0

    if not errors and entry_count:
        service = HungarianDictionaryLookupService(sqlite_path)
        try:
            for word in SAMPLE_WORDS:
                result = service.lookup(word)
                if result.confidence == "none":
                    warnings.append(f"Sample lookup missing: {word}")
                else:
                    lemma = result.lemma or "(no lemma)"
                    definition = result.short_definition or "(no definition)"
                    print(f"{word}: {lemma} [{result.confidence}] - {definition}")
        finally:
            service.close()

    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")

    ok = not errors
    print("Validation passed" if ok else "Validation failed")
    return ok


def _safe_count(connection: sqlite3.Connection, table: str, errors: list[str]) -> int:
    try:
        return int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    except sqlite3.Error as exc:
        errors.append(f"Could not count {table}: {exc}")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the local Kaikki Hungarian SQLite dictionary.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE, help="Dictionary SQLite path.")
    args = parser.parse_args()
    return 0 if validate_dictionary(args.sqlite) else 1


if __name__ == "__main__":
    raise SystemExit(main())
