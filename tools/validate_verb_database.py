from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.verb_database import DEFAULT_VERB_DATABASE_PATH, EXPECTED_SELECTED_VERBS
from app.core.verb_database_validation import validate_verb_database


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    path = Path(argv[0]) if argv else DEFAULT_VERB_DATABASE_PATH
    report = validate_verb_database(path)

    print("NyelvKert Verb Database Validation")
    print(f"Database path: {report.path}")
    print(f"Schema version: {report.schema_version or '(missing)'}")
    print(f"Verb count: {report.verb_count}")
    selected_ok = not report.missing_verbs and not report.extra_verbs and report.verb_count == len(EXPECTED_SELECTED_VERBS)
    print(f"Selected verb list status: {'ok' if selected_ok else 'needs attention'}")
    print(f"Missing verbs: {', '.join(report.missing_verbs) if report.missing_verbs else 'none'}")
    print(f"Extra verbs: {', '.join(report.extra_verbs) if report.extra_verbs else 'none'}")
    print(f"Invalid branches: {len(report.invalid_branches)}")
    for item in report.invalid_branches:
        print(f"  - {item}")
    print(f"Invalid second-object entries: {len(report.invalid_second_object_entries)}")
    for item in report.invalid_second_object_entries:
        print(f"  - {item}")
    print(f"Intransitive verbs with object branches: {len(report.intransitive_definite_entries)}")
    for item in report.intransitive_definite_entries:
        print(f"  - {item}")
    print(f"Null/missing form count: {report.null_or_missing_form_count}")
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
