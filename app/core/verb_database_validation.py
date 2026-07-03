from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.verb_database import EXPECTED_SELECTED_VERBS, PERSON_ORDER, load_verb_database, normalize_slot


REQUIRED_VERB_FIELDS = {"verb_id", "lemma", "infinitive", "english_gloss", "transitivity", "forms"}


@dataclass(frozen=True)
class VerbDatabaseValidationReport:
    path: Path
    schema_version: str = ""
    verb_count: int = 0
    missing_verbs: list[str] = field(default_factory=list)
    extra_verbs: list[str] = field(default_factory=list)
    invalid_branches: list[str] = field(default_factory=list)
    invalid_second_object_entries: list[str] = field(default_factory=list)
    intransitive_definite_entries: list[str] = field(default_factory=list)
    null_or_missing_form_count: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_verb_database(path: Path | str) -> VerbDatabaseValidationReport:
    db_path = Path(path)
    errors: list[str] = []
    warnings: list[str] = []
    invalid_branches: list[str] = []
    invalid_second_object_entries: list[str] = []
    intransitive_definite_entries: list[str] = []
    null_or_missing_form_count = 0

    if not db_path.exists():
        return VerbDatabaseValidationReport(path=db_path, errors=[f"Verb database not found: {db_path}"])

    try:
        data = json.loads(db_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return VerbDatabaseValidationReport(path=db_path, errors=[f"Invalid JSON: {exc}"])
    except OSError as exc:
        return VerbDatabaseValidationReport(path=db_path, errors=[f"Could not read file: {exc}"])

    if not isinstance(data, dict):
        return VerbDatabaseValidationReport(path=db_path, errors=["Verb database root must be a JSON object."])

    schema_version = str(data.get("schema_version", ""))
    verbs_raw = data.get("verbs", [])
    if not isinstance(verbs_raw, list):
        errors.append("'verbs' must be a list.")
        verbs_raw = []
    verb_count = len(verbs_raw)
    if verb_count != 30:
        errors.append(f"Expected exactly 30 verbs, found {verb_count}.")

    selected_verbs = data.get("selected_verbs", [])
    if selected_verbs != EXPECTED_SELECTED_VERBS:
        errors.append("selected_verbs does not exactly match the required selected-30 verb list.")

    verb_lemmas = [str(item.get("lemma", "")) for item in verbs_raw if isinstance(item, dict)]
    missing_verbs = [lemma for lemma in EXPECTED_SELECTED_VERBS if lemma not in verb_lemmas]
    extra_verbs = [lemma for lemma in verb_lemmas if lemma not in EXPECTED_SELECTED_VERBS]
    if missing_verbs:
        errors.append(f"Missing selected verbs: {', '.join(missing_verbs)}")
    if extra_verbs:
        errors.append(f"Extra verbs are not allowed in the selected-30 database: {', '.join(extra_verbs)}")

    try:
        database = load_verb_database(db_path)
    except Exception as exc:
        errors.append(f"Loader failed: {exc}")
        return VerbDatabaseValidationReport(
            path=db_path,
            schema_version=schema_version,
            verb_count=verb_count,
            missing_verbs=missing_verbs,
            extra_verbs=extra_verbs,
            errors=errors,
            warnings=warnings,
        )

    for index, raw in enumerate(verbs_raw):
        if not isinstance(raw, dict):
            errors.append(f"verbs[{index}] must be an object.")
            continue
        missing_fields = sorted(field for field in REQUIRED_VERB_FIELDS if not raw.get(field))
        if missing_fields:
            errors.append(f"{raw.get('lemma', f'verbs[{index}]')}: missing required fields {', '.join(missing_fields)}.")

    for verb in database.verbs:
        forms = verb.forms
        conjugated = forms.get("conjugated")
        if not isinstance(conjugated, dict):
            errors.append(f"{verb.lemma}: forms.conjugated must be an object.")
            continue

        conditional_future = _branch(conjugated, ["conditional", "future"])
        if _has_any_form(conditional_future):
            invalid_branches.append(f"{verb.lemma}: conditional future")

        subjunctive = conjugated.get("subjunctive_imperative", {})
        if _has_any_form(_branch(subjunctive, ["past"])):
            invalid_branches.append(f"{verb.lemma}: subjunctive/imperative past")
        if _has_any_form(_branch(subjunctive, ["future"])):
            invalid_branches.append(f"{verb.lemma}: subjunctive/imperative future")

        for mood, mood_data in conjugated.items():
            if not isinstance(mood_data, dict):
                continue
            for tense, tense_data in mood_data.items():
                if not isinstance(tense_data, dict):
                    continue
                definite = tense_data.get("definite")
                second_object = tense_data.get("second_object")
                if verb.transitivity == "intransitive" and _has_any_form(definite):
                    intransitive_definite_entries.append(f"{verb.lemma}: {mood}.{tense}.definite")
                if verb.transitivity == "intransitive" and _has_any_form(second_object):
                    intransitive_definite_entries.append(f"{verb.lemma}: {mood}.{tense}.second_object")
                if isinstance(second_object, dict):
                    for person, value in second_object.items():
                        if person != "1sg" and normalize_slot(value) is not None:
                            invalid_second_object_entries.append(
                                f"{verb.lemma}: {mood}.{tense}.second_object.{person}"
                            )
                null_or_missing_form_count += _count_unavailable_slots(tense_data)

        derived = forms.get("derived_non_finite")
        if isinstance(derived, dict):
            null_or_missing_form_count += _count_unavailable_slots(derived)
        else:
            errors.append(f"{verb.lemma}: forms.derived_non_finite must be an object.")

    if invalid_branches:
        errors.extend(f"Invalid enabled branch: {item}" for item in invalid_branches)
    if invalid_second_object_entries:
        errors.extend(f"Invalid second-object non-1sg form: {item}" for item in invalid_second_object_entries)
    if intransitive_definite_entries:
        errors.extend(f"Intransitive verb exposes object conjugation: {item}" for item in intransitive_definite_entries)

    labels = data.get("person_display_labels", {})
    if not isinstance(labels, dict):
        errors.append("person_display_labels must be an object.")
    elif any(person not in labels for person in PERSON_ORDER):
        errors.append("person_display_labels must contain all six internal persons.")

    return VerbDatabaseValidationReport(
        path=db_path,
        schema_version=schema_version,
        verb_count=verb_count,
        missing_verbs=missing_verbs,
        extra_verbs=extra_verbs,
        invalid_branches=invalid_branches,
        invalid_second_object_entries=invalid_second_object_entries,
        intransitive_definite_entries=intransitive_definite_entries,
        null_or_missing_form_count=null_or_missing_form_count,
        errors=errors,
        warnings=warnings,
    )


def _branch(data: Any, keys: list[str]) -> Any:
    current = data
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
    return current


def _has_any_form(value: Any) -> bool:
    if normalize_slot(value) is not None:
        return True
    if isinstance(value, dict):
        return any(_has_any_form(child) for child in value.values())
    if isinstance(value, list):
        return any(_has_any_form(child) for child in value)
    return False


def _count_unavailable_slots(value: Any) -> int:
    if isinstance(value, dict):
        if any(key in value for key in {"value", "accepted_variants", "register", "verification_note"}):
            return 0 if normalize_slot(value) else 1
        return sum(_count_unavailable_slots(child) for child in value.values())
    return 0 if normalize_slot(value) else 1
