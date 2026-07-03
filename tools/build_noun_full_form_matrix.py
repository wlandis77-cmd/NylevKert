"""Materialise the full noun form matrix JSON from the verified source data.

Reads the plain noun-case database and the possessive base database, runs the
deterministic possessive case resolver, and writes one flat record per
``(noun, case, number, possessive_mode, person)`` combination to::

    data_static/hungarian/nouns/nyelvkert_selected_31_hungarian_noun_full_form_matrix.json

The practice engine reads this artifact at runtime.  Re-run this tool whenever
the case database or possessive base database changes.

Usage::

    python tools/build_noun_full_form_matrix.py            # write the matrix
    python tools/build_noun_full_form_matrix.py --check     # fail if out of date
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.noun_full_form_matrix import (  # noqa: E402
    DEFAULT_NOUN_FULL_FORM_MATRIX_PATH,
    build_full_form_matrix,
    matrix_to_payload,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Report drift without rewriting the matrix file.",
    )
    args = parser.parse_args()

    matrix = build_full_form_matrix()
    payload = matrix_to_payload(matrix)
    serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"

    path = DEFAULT_NOUN_FULL_FORM_MATRIX_PATH
    current = path.read_text(encoding="utf-8") if path.exists() else ""

    if args.check:
        if serialized == current:
            print("Full form matrix is up to date.")
            return 0
        print("Full form matrix is OUT OF DATE. Re-run without --check.")
        return 1

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(serialized, encoding="utf-8")

    counts = payload["counts"]
    print(f"Wrote {path}")
    print(f"  nouns: {len(payload['selected_nouns'])}")
    print(f"  total records: {counts['total_records']}")
    print(f"  available practice cards: {counts['available_records']}")
    print(f"    non-possessive available: {counts['non_possessive_available']}")
    print(f"    possessive available: {counts['possessive_available']}")
    print(f"  unavailable (null) records: {counts['unavailable_records']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
