"""Validation for the materialised full noun form matrix.

Confirms the matrix is a complete, data-driven practice table:

    * exactly 31 nouns, all expected lemmas present
    * a row exists for every non-possessive (noun x number x case) and every
      possessive (noun x number x person x case) combination
    * every supported combination is available for all nouns / numbers / persons;
      the only unavailable rows are the genuinely null ``essive_modal`` forms
    * no duplicate rows, no empty answer strings
    * unavailable rows carry ``answer: null`` and are excluded from the practice
      pool
    * the materialised file matches a fresh build of the source databases
      (i.e. it is not stale)
    * all known fixture forms resolve correctly
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from app.core.noun_case_database import CASE_ORDER, EXPECTED_SELECTED_NOUNS
from app.core.noun_full_form_matrix import (
    DEFAULT_NOUN_FULL_FORM_MATRIX_PATH,
    NON_POSSESSIVE,
    NUMBER_VALUES,
    POSSESSIVE,
    NounFullFormMatrix,
    build_full_form_matrix,
    load_full_form_matrix,
)
from app.core.noun_possessive_database import PERSON_ORDER, POSSESSED_NUMBER_ORDER

UNAVAILABLE_CASES = {"essive_modal"}

# (lemma, number, possessive_mode, person, case_id, expected_answer)
KNOWN_FIXTURES: tuple[tuple[str, str, str, str | None, str, str], ...] = (
    # Non-possessive plain case forms.
    ("ház", "singular", NON_POSSESSIVE, None, "inessive", "házban"),
    ("ház", "plural", NON_POSSESSIVE, None, "inessive", "házakban"),
    ("sör", "singular", NON_POSSESSIVE, None, "inessive", "sörben"),
    ("sör", "plural", NON_POSSESSIVE, None, "inessive", "sörökben"),
    # Possessive nominative.
    ("ház", "singular", POSSESSIVE, "1sg", "nominative", "házam"),
    ("ház", "plural", POSSESSIVE, "1sg", "nominative", "házaim"),
    ("könyv", "singular", POSSESSIVE, "1sg", "nominative", "könyvem"),
    ("sör", "singular", POSSESSIVE, "1sg", "nominative", "söröm"),
    ("sör", "plural", POSSESSIVE, "1sg", "nominative", "söreim"),
    # Possessive inessive.
    ("ház", "singular", POSSESSIVE, "1sg", "inessive", "házamban"),
    ("ház", "plural", POSSESSIVE, "1sg", "inessive", "házaimban"),
    ("könyv", "singular", POSSESSIVE, "1sg", "inessive", "könyvemben"),
    ("sör", "singular", POSSESSIVE, "1sg", "inessive", "sörömben"),
    ("sör", "plural", POSSESSIVE, "1sg", "inessive", "söreimben"),
    # Possessive instrumental.
    ("ház", "singular", POSSESSIVE, "1sg", "instrumental", "házammal"),
    ("ház", "plural", POSSESSIVE, "1sg", "instrumental", "házaimmal"),
    ("könyv", "singular", POSSESSIVE, "1sg", "instrumental", "könyvemmel"),
    ("sör", "singular", POSSESSIVE, "1sg", "instrumental", "sörömmel"),
    ("sör", "plural", POSSESSIVE, "1sg", "instrumental", "söreimmel"),
    # Possessive accusative.
    ("ház", "singular", POSSESSIVE, "1sg", "accusative", "házamat"),
    ("könyv", "singular", POSSESSIVE, "1sg", "accusative", "könyvemet"),
    ("sör", "singular", POSSESSIVE, "1sg", "accusative", "sörömet"),
)


@dataclass(frozen=True)
class NounFullFormMatrixValidationReport:
    path: Path
    noun_count: int = 0
    non_possessive_form_count: int = 0
    possessive_form_count: int = 0
    total_available: int = 0
    unavailable_count: int = 0
    missing_combination_count: int = 0
    duplicate_count: int = 0
    empty_answer_count: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_noun_full_form_matrix(
    path: Path | str = DEFAULT_NOUN_FULL_FORM_MATRIX_PATH,
) -> NounFullFormMatrixValidationReport:
    matrix_path = Path(path)
    errors: list[str] = []
    warnings: list[str] = []

    if not matrix_path.exists():
        return NounFullFormMatrixValidationReport(
            path=matrix_path,
            errors=[f"Full form matrix not found: {matrix_path}. Run tools/build_noun_full_form_matrix.py."],
        )

    try:
        matrix = load_full_form_matrix(matrix_path)
    except json.JSONDecodeError as exc:
        return NounFullFormMatrixValidationReport(path=matrix_path, errors=[f"Invalid JSON: {exc}"])
    except OSError as exc:
        return NounFullFormMatrixValidationReport(path=matrix_path, errors=[f"Could not read file: {exc}"])

    records = matrix.all_records()

    # Duplicate detection.
    seen: set[tuple[str, str, str, str, str | None]] = set()
    duplicate_count = 0
    for record in records:
        if record.key in seen:
            duplicate_count += 1
            errors.append(
                "Duplicate row for "
                f"{record.noun_id}/{record.case_id}/{record.number}/"
                f"{record.possessive_mode}/{record.person}."
            )
        seen.add(record.key)

    # Answer hygiene + unavailable handling.
    empty_answer_count = 0
    for record in records:
        if record.available:
            if record.answer is None:
                errors.append(f"Available row has null answer: {record.key}.")
            elif not str(record.answer).strip():
                empty_answer_count += 1
                errors.append(f"Available row has empty answer: {record.key}.")
        else:
            if record.answer is not None:
                errors.append(f"Unavailable row must have null answer: {record.key} -> {record.answer!r}.")

    # essive_modal must never be available / practiced.
    for record in records:
        if record.case_id in UNAVAILABLE_CASES and record.available:
            errors.append(f"essive_modal must be unavailable, found available row: {record.key}.")

    # Noun coverage.
    lemmas_in_order: list[str] = []
    for record in records:
        if record.lemma not in lemmas_in_order:
            lemmas_in_order.append(record.lemma)
    noun_count = len(lemmas_in_order)
    if noun_count != len(EXPECTED_SELECTED_NOUNS):
        errors.append(f"Expected exactly {len(EXPECTED_SELECTED_NOUNS)} nouns, found {noun_count}.")
    missing_nouns = [lemma for lemma in EXPECTED_SELECTED_NOUNS if lemma not in lemmas_in_order]
    extra_nouns = [lemma for lemma in lemmas_in_order if lemma not in EXPECTED_SELECTED_NOUNS]
    if missing_nouns:
        errors.append(f"Missing nouns: {', '.join(missing_nouns)}.")
    if extra_nouns:
        errors.append(f"Unexpected nouns: {', '.join(extra_nouns)}.")

    # Full grid coverage: every combination must have a row, and every supported
    # (non-essive_modal) combination must be available.
    lemma_to_noun_id: dict[str, str] = {}
    for record in records:
        lemma_to_noun_id.setdefault(record.lemma, record.noun_id)

    missing_combination_count = 0
    for lemma in EXPECTED_SELECTED_NOUNS:
        noun_id = lemma_to_noun_id.get(lemma)
        if noun_id is None:
            continue
        for case_id in CASE_ORDER:
            supported = case_id not in UNAVAILABLE_CASES
            for number in NUMBER_VALUES:
                missing_combination_count += _check_cell(
                    matrix, noun_id, case_id, number, NON_POSSESSIVE, None, supported, errors
                )
            for number in POSSESSED_NUMBER_ORDER:
                for person in PERSON_ORDER:
                    missing_combination_count += _check_cell(
                        matrix, noun_id, case_id, number, POSSESSIVE, person, supported, errors
                    )

    # Staleness check: the materialised matrix must equal a fresh build.
    try:
        fresh = build_full_form_matrix()
        _compare_to_fresh(matrix, fresh, errors)
    except Exception as exc:  # pragma: no cover - defensive
        warnings.append(f"Could not rebuild matrix for staleness check: {exc}")

    # Known fixtures.
    _check_fixtures(matrix, lemma_to_noun_id, errors)

    available = matrix.available_records()
    non_possessive_available = sum(1 for r in available if r.possessive_mode == NON_POSSESSIVE)
    possessive_available = sum(1 for r in available if r.possessive_mode == POSSESSIVE)
    unavailable_count = len(records) - len(available)

    return NounFullFormMatrixValidationReport(
        path=matrix_path,
        noun_count=noun_count,
        non_possessive_form_count=non_possessive_available,
        possessive_form_count=possessive_available,
        total_available=len(available),
        unavailable_count=unavailable_count,
        missing_combination_count=missing_combination_count,
        duplicate_count=duplicate_count,
        empty_answer_count=empty_answer_count,
        errors=errors,
        warnings=warnings,
    )


def _check_cell(
    matrix: NounFullFormMatrix,
    noun_id: str,
    case_id: str,
    number: str,
    possessive_mode: str,
    person: str | None,
    supported: bool,
    errors: list[str],
) -> int:
    record = matrix.get(noun_id, case_id, number, possessive_mode, person)
    key = (noun_id, case_id, number, possessive_mode, person)
    if record is None:
        errors.append(f"Missing row for combination: {key}.")
        return 1 if supported else 0
    if supported and not record.available:
        errors.append(f"Supported combination is not available: {key}.")
        return 1
    if not supported and record.available:
        # Already reported by the essive_modal check; still count as a defect.
        return 1
    return 0


def _compare_to_fresh(
    materialised: NounFullFormMatrix,
    fresh: NounFullFormMatrix,
    errors: list[str],
) -> None:
    fresh_index = {record.key: record for record in fresh.all_records()}
    materialised_index = {record.key: record for record in materialised.all_records()}
    if fresh_index.keys() != materialised_index.keys():
        missing = fresh_index.keys() - materialised_index.keys()
        extra = materialised_index.keys() - fresh_index.keys()
        if missing:
            errors.append(f"Matrix is stale: {len(missing)} combinations missing vs fresh build.")
        if extra:
            errors.append(f"Matrix is stale: {len(extra)} unexpected combinations vs fresh build.")
        return
    mismatches = 0
    for key, fresh_record in fresh_index.items():
        current = materialised_index[key]
        if current.answer != fresh_record.answer or current.available != fresh_record.available:
            mismatches += 1
    if mismatches:
        errors.append(
            f"Matrix is stale: {mismatches} rows differ from a fresh build. "
            "Re-run tools/build_noun_full_form_matrix.py."
        )


def _check_fixtures(
    matrix: NounFullFormMatrix,
    lemma_to_noun_id: dict[str, str],
    errors: list[str],
) -> None:
    for lemma, number, mode, person, case_id, expected in KNOWN_FIXTURES:
        noun_id = lemma_to_noun_id.get(lemma)
        if noun_id is None:
            errors.append(f"Fixture noun missing from matrix: {lemma}.")
            continue
        record = matrix.get(noun_id, case_id, number, mode, person)
        actual = record.answer if record is not None else None
        if actual != expected:
            errors.append(
                f"Fixture failed: {lemma} {number} {mode} {person} {case_id}: "
                f"expected {expected!r}, found {actual!r}."
            )
