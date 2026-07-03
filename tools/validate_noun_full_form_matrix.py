from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.noun_full_form_matrix import DEFAULT_NOUN_FULL_FORM_MATRIX_PATH
from app.core.noun_full_form_matrix_validation import validate_noun_full_form_matrix


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    path = Path(argv[0]) if argv else DEFAULT_NOUN_FULL_FORM_MATRIX_PATH
    report = validate_noun_full_form_matrix(path)

    print("NyelvKert Noun Full Form Matrix Validation")
    print(f"Matrix path: {report.path}")
    print(f"Noun count: {report.noun_count}")
    print(f"Non-possessive available form count: {report.non_possessive_form_count}")
    print(f"Possessive available form count: {report.possessive_form_count}")
    print(f"Total available practice cards: {report.total_available}")
    print(f"Unavailable/null record count: {report.unavailable_count}")
    print(f"Missing combination count: {report.missing_combination_count}")
    print(f"Duplicate row count: {report.duplicate_count}")
    print(f"Empty answer count: {report.empty_answer_count}")
    if report.warnings:
        print("Warnings:")
        for warning in report.warnings:
            print(f"  - {warning}")
    if report.errors:
        print("Validation failed:")
        for error in report.errors[:50]:
            print(f"  - {error}")
        remaining = len(report.errors) - 50
        if remaining > 0:
            print(f"  ... and {remaining} more.")
        return 1
    print("Validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
