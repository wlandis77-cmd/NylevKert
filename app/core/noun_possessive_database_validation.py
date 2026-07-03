from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.noun_possessive_case_resolver import resolve_possessive_case_form
from app.core.noun_possessive_database import (
    EXPECTED_SELECTED_NOUNS,
    PERSON_ORDER,
    POSSESSED_NUMBER_ORDER,
    SUPPORTED_HARMONIES,
    load_noun_possessive_database,
)


REQUIRED_NOUN_FIELDS = {"noun_id", "lemma", "english_gloss", "harmony", "possessive_forms"}
REQUIRED_FORM_FIELDS = {"nominative", "case_stem", "accusative"}


@dataclass(frozen=True)
class NounPossessiveDatabaseValidationReport:
    path: Path
    schema_version: str = ""
    noun_count: int = 0
    null_value_count: int = 0
    missing_nouns: list[str] = field(default_factory=list)
    extra_nouns: list[str] = field(default_factory=list)
    duplicate_noun_ids: list[str] = field(default_factory=list)
    duplicate_noun_lemmas: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_noun_possessive_database(path: Path | str) -> NounPossessiveDatabaseValidationReport:
    db_path = Path(path)
    errors: list[str] = []
    warnings: list[str] = []
    null_value_count = 0

    if not db_path.exists():
        return NounPossessiveDatabaseValidationReport(
            path=db_path,
            errors=[f"Noun possessive database not found: {db_path}"],
        )

    try:
        data = json.loads(db_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return NounPossessiveDatabaseValidationReport(path=db_path, errors=[f"Invalid JSON: {exc}"])
    except OSError as exc:
        return NounPossessiveDatabaseValidationReport(path=db_path, errors=[f"Could not read file: {exc}"])

    if not isinstance(data, dict):
        return NounPossessiveDatabaseValidationReport(
            path=db_path,
            errors=["Noun possessive database root must be a JSON object."],
        )

    schema_version = str(data.get("schema_version", ""))
    if not schema_version:
        errors.append("schema_version is required.")

    selected_nouns = data.get("selected_nouns", [])
    if selected_nouns != EXPECTED_SELECTED_NOUNS:
        errors.append("selected_nouns does not exactly match the required selected-31 noun list.")

    if data.get("person_order") != PERSON_ORDER:
        errors.append("person_order does not exactly match the required person order.")
    if data.get("possessed_number_order") != POSSESSED_NUMBER_ORDER:
        errors.append("possessed_number_order does not exactly match the required possessed number order.")

    nouns_raw = data.get("nouns", [])
    if not isinstance(nouns_raw, list):
        errors.append("'nouns' must be a list.")
        nouns_raw = []
    noun_count = len(nouns_raw)
    if noun_count != len(EXPECTED_SELECTED_NOUNS):
        errors.append(f"Expected exactly {len(EXPECTED_SELECTED_NOUNS)} nouns, found {noun_count}.")

    noun_ids = [str(item.get("noun_id", "")) for item in nouns_raw if isinstance(item, dict)]
    noun_lemmas = [str(item.get("lemma", "")) for item in nouns_raw if isinstance(item, dict)]
    missing_nouns = [lemma for lemma in EXPECTED_SELECTED_NOUNS if lemma not in noun_lemmas]
    extra_nouns = [lemma for lemma in noun_lemmas if lemma not in EXPECTED_SELECTED_NOUNS]
    duplicate_noun_ids = sorted({noun_id for noun_id in noun_ids if noun_ids.count(noun_id) > 1})
    duplicate_noun_lemmas = sorted({lemma for lemma in noun_lemmas if noun_lemmas.count(lemma) > 1})
    if missing_nouns:
        errors.append(f"Missing selected nouns: {', '.join(missing_nouns)}")
    if extra_nouns:
        errors.append(f"Extra nouns are not allowed: {', '.join(extra_nouns)}")
    if duplicate_noun_ids:
        errors.append(f"Duplicate noun IDs: {', '.join(duplicate_noun_ids)}")
    if duplicate_noun_lemmas:
        errors.append(f"Duplicate noun lemmas: {', '.join(duplicate_noun_lemmas)}")

    for index, raw in enumerate(nouns_raw):
        if not isinstance(raw, dict):
            errors.append(f"nouns[{index}] must be an object.")
            continue
        label = str(raw.get("lemma") or f"nouns[{index}]")
        missing_fields = sorted(field for field in REQUIRED_NOUN_FIELDS if raw.get(field) in (None, ""))
        if missing_fields:
            errors.append(f"{label}: missing required fields {', '.join(missing_fields)}.")
        if raw.get("harmony") not in SUPPORTED_HARMONIES:
            errors.append(f"{label}: harmony must be one of {', '.join(sorted(SUPPORTED_HARMONIES))}.")
        forms = raw.get("possessive_forms")
        if not isinstance(forms, dict):
            errors.append(f"{label}: possessive_forms must be an object.")
            continue
        available = False
        for number in POSSESSED_NUMBER_ORDER:
            number_forms = forms.get(number)
            if not isinstance(number_forms, dict):
                errors.append(f"{label}: possessive_forms.{number} must be an object.")
                continue
            for person in PERSON_ORDER:
                person_form = number_forms.get(person)
                if not isinstance(person_form, dict):
                    errors.append(f"{label}: possessive_forms.{number}.{person} must be an object.")
                    continue
                missing_form_fields = sorted(field for field in REQUIRED_FORM_FIELDS if field not in person_form)
                if missing_form_fields:
                    errors.append(
                        f"{label}: possessive_forms.{number}.{person} missing "
                        f"{', '.join(missing_form_fields)}."
                    )
                for field in REQUIRED_FORM_FIELDS:
                    value = person_form.get(field)
                    if value is None:
                        null_value_count += 1
                        continue
                    if isinstance(value, str):
                        if value.strip():
                            available = True
                        else:
                            errors.append(f"{label}: possessive_forms.{number}.{person}.{field} is empty.")
                        continue
                    errors.append(f"{label}: possessive_forms.{number}.{person}.{field} must be a string or null.")
        if not available:
            errors.append(f"{label}: at least one verified possessive form is required.")

    try:
        database = load_noun_possessive_database(db_path)
    except Exception as exc:
        errors.append(f"Loader failed: {exc}")
        return _report(
            db_path,
            schema_version,
            noun_count,
            null_value_count,
            missing_nouns,
            extra_nouns,
            duplicate_noun_ids,
            duplicate_noun_lemmas,
            errors,
            warnings,
        )

    _validate_known_fixtures(database, errors)

    return _report(
        db_path,
        schema_version,
        noun_count,
        null_value_count,
        missing_nouns,
        extra_nouns,
        duplicate_noun_ids,
        duplicate_noun_lemmas,
        errors,
        warnings,
    )


def _validate_known_fixtures(database, errors: list[str]) -> None:
    fixtures = [
        ("ház", "1sg", "singular", "nominative", "házam"),
        ("ház", "1sg", "plural", "nominative", "házaim"),
        ("könyv", "1sg", "singular", "accusative", "könyvemet"),
        ("sör", "1sg", "singular", "nominative", "söröm"),
        ("sör", "1sg", "plural", "nominative", "söreim"),
        ("sör", "1sg", "singular", "instrumental", "sörömmel"),
    ]
    for noun_id, person, number, case_id, expected in fixtures:
        noun = database.get_noun(noun_id)
        actual = resolve_possessive_case_form(noun, person, number, case_id)
        if actual != expected:
            errors.append(
                f"Known fixture failed for {noun_id} {number} {person} {case_id}: "
                f"expected {expected}, found {actual or 'null'}."
            )


def _report(
    path: Path,
    schema_version: str,
    noun_count: int,
    null_value_count: int,
    missing_nouns: list[str],
    extra_nouns: list[str],
    duplicate_noun_ids: list[str],
    duplicate_noun_lemmas: list[str],
    errors: list[str],
    warnings: list[str],
) -> NounPossessiveDatabaseValidationReport:
    return NounPossessiveDatabaseValidationReport(
        path=path,
        schema_version=schema_version,
        noun_count=noun_count,
        null_value_count=null_value_count,
        missing_nouns=missing_nouns,
        extra_nouns=extra_nouns,
        duplicate_noun_ids=duplicate_noun_ids,
        duplicate_noun_lemmas=duplicate_noun_lemmas,
        errors=errors,
        warnings=warnings,
    )
