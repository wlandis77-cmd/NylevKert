from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.noun_case_database import (
    CASE_ORDER,
    EXPECTED_SELECTED_NOUNS,
    load_noun_case_database,
    normalize_slot,
)


REQUIRED_NOUN_FIELDS = {"noun_id", "lemma", "english_gloss", "forms"}


@dataclass(frozen=True)
class NounCaseDatabaseValidationReport:
    path: Path
    schema_version: str = ""
    noun_count: int = 0
    missing_nouns: list[str] = field(default_factory=list)
    extra_nouns: list[str] = field(default_factory=list)
    duplicate_noun_lemmas: list[str] = field(default_factory=list)
    null_unavailable_slot_count: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_noun_case_database(path: Path | str) -> NounCaseDatabaseValidationReport:
    db_path = Path(path)
    errors: list[str] = []
    warnings: list[str] = []
    null_unavailable_slot_count = 0

    if not db_path.exists():
        return NounCaseDatabaseValidationReport(path=db_path, errors=[f"Noun case database not found: {db_path}"])

    try:
        data = json.loads(db_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return NounCaseDatabaseValidationReport(path=db_path, errors=[f"Invalid JSON: {exc}"])
    except OSError as exc:
        return NounCaseDatabaseValidationReport(path=db_path, errors=[f"Could not read file: {exc}"])

    if not isinstance(data, dict):
        return NounCaseDatabaseValidationReport(path=db_path, errors=["Noun case database root must be a JSON object."])

    schema_version = str(data.get("schema_version", ""))
    if not schema_version:
        errors.append("schema_version is required.")

    selected_nouns = data.get("selected_nouns", [])
    if selected_nouns != EXPECTED_SELECTED_NOUNS:
        errors.append("selected_nouns does not exactly match the required noun list.")

    case_order = data.get("case_order", [])
    if case_order != CASE_ORDER:
        errors.append("case_order does not exactly match the required noun case order.")

    nouns_raw = data.get("nouns", [])
    if not isinstance(nouns_raw, list):
        errors.append("'nouns' must be a list.")
        nouns_raw = []
    noun_count = len(nouns_raw)
    expected_noun_count = len(EXPECTED_SELECTED_NOUNS)
    if noun_count != expected_noun_count:
        errors.append(f"Expected exactly {expected_noun_count} nouns, found {noun_count}.")

    noun_lemmas = [str(item.get("lemma", "")) for item in nouns_raw if isinstance(item, dict)]
    missing_nouns = [lemma for lemma in EXPECTED_SELECTED_NOUNS if lemma not in noun_lemmas]
    extra_nouns = [lemma for lemma in noun_lemmas if lemma not in EXPECTED_SELECTED_NOUNS]
    duplicate_noun_lemmas = sorted({lemma for lemma in noun_lemmas if noun_lemmas.count(lemma) > 1})
    if missing_nouns:
        errors.append(f"Missing selected nouns: {', '.join(missing_nouns)}")
    if extra_nouns:
        errors.append(f"Extra nouns are not allowed in the selected noun database: {', '.join(extra_nouns)}")
    if duplicate_noun_lemmas:
        errors.append(f"Duplicate noun lemmas: {', '.join(duplicate_noun_lemmas)}")

    for index, raw in enumerate(nouns_raw):
        if not isinstance(raw, dict):
            errors.append(f"nouns[{index}] must be an object.")
            continue
        label = str(raw.get("lemma") or f"nouns[{index}]")
        missing_fields = sorted(field for field in REQUIRED_NOUN_FIELDS if not raw.get(field))
        if missing_fields:
            errors.append(f"{label}: missing required fields {', '.join(missing_fields)}.")
        forms = raw.get("forms")
        if not isinstance(forms, dict):
            errors.append(f"{label}: forms must be an object.")
            continue
        for number in ("singular", "plural"):
            number_forms = forms.get(number)
            if not isinstance(number_forms, dict):
                errors.append(f"{label}: forms.{number} must be an object.")
                continue
            extra_cases = sorted(case_id for case_id in number_forms if case_id not in CASE_ORDER)
            if extra_cases:
                warnings.append(f"{label}: forms.{number} contains extra cases: {', '.join(extra_cases)}.")
            for case_id in CASE_ORDER:
                if case_id not in number_forms:
                    errors.append(f"{label}: forms.{number}.{case_id} is missing.")
                    null_unavailable_slot_count += 1
                    continue
                value = number_forms[case_id]
                if value is None:
                    null_unavailable_slot_count += 1
                    continue
                if isinstance(value, str):
                    if value == "\u2014":
                        errors.append(f"{label}: forms.{number}.{case_id} uses source dash; store unavailable forms as null.")
                    elif not value.strip():
                        errors.append(f"{label}: forms.{number}.{case_id} must not be an empty string.")
                    continue
                if isinstance(value, dict):
                    if normalize_slot(value) is None:
                        errors.append(f"{label}: forms.{number}.{case_id} has an invalid structured slot.")
                    continue
                errors.append(f"{label}: forms.{number}.{case_id} must be a string or null.")

    try:
        database = load_noun_case_database(db_path)
    except Exception as exc:
        errors.append(f"Loader failed: {exc}")
        return NounCaseDatabaseValidationReport(
            path=db_path,
            schema_version=schema_version,
            noun_count=noun_count,
            missing_nouns=missing_nouns,
            extra_nouns=extra_nouns,
            duplicate_noun_lemmas=duplicate_noun_lemmas,
            null_unavailable_slot_count=null_unavailable_slot_count,
            errors=errors,
            warnings=warnings,
        )

    for noun in database.nouns:
        if not _has_any_case_form(noun.forms):
            errors.append(f"{noun.lemma}: at least one verified case form is required.")

    return NounCaseDatabaseValidationReport(
        path=db_path,
        schema_version=schema_version,
        noun_count=noun_count,
        missing_nouns=missing_nouns,
        extra_nouns=extra_nouns,
        duplicate_noun_lemmas=duplicate_noun_lemmas,
        null_unavailable_slot_count=null_unavailable_slot_count,
        errors=errors,
        warnings=warnings,
    )


def _has_any_case_form(forms: Any) -> bool:
    if not isinstance(forms, dict):
        return False
    for number in ("singular", "plural"):
        number_forms = forms.get(number)
        if not isinstance(number_forms, dict):
            continue
        if any(normalize_slot(number_forms.get(case_id)) is not None for case_id in CASE_ORDER):
            return True
    return False
