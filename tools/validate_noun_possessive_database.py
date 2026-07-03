from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.noun_possessive_database import DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH, EXPECTED_SELECTED_NOUNS
from app.core.noun_possessive_database_validation import validate_noun_possessive_database


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    path = Path(argv[0]) if argv else DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH
    report = validate_noun_possessive_database(path)

    print("NyelvKert Noun Possessive Database Validation")
    print(f"Database path: {report.path}")
    print(f"Schema version: {report.schema_version or '(missing)'}")
    print(f"Noun count: {report.noun_count}")
    selected_ok = (
        not report.missing_nouns
        and not report.extra_nouns
        and not report.duplicate_noun_ids
        and not report.duplicate_noun_lemmas
        and report.noun_count == len(EXPECTED_SELECTED_NOUNS)
    )
    print(f"Selected noun list status: {'ok' if selected_ok else 'needs attention'}")
    print(f"Missing nouns: {', '.join(report.missing_nouns) if report.missing_nouns else 'none'}")
    print(f"Extra nouns: {', '.join(report.extra_nouns) if report.extra_nouns else 'none'}")
    print(f"Duplicate noun IDs: {', '.join(report.duplicate_noun_ids) if report.duplicate_noun_ids else 'none'}")
    print(
        "Duplicate noun lemmas: "
        f"{', '.join(report.duplicate_noun_lemmas) if report.duplicate_noun_lemmas else 'none'}"
    )
    print(f"Null/unavailable value count: {report.null_value_count}")
    if report.warnings:
        print("Warnings:")
        for warning in report.warnings:
            print(f"  - {warning}")
    if report.errors:
        print("Validation failed:")
        for error in report.errors:
            print(f"  - {error}")
        return 1
    print("Validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
