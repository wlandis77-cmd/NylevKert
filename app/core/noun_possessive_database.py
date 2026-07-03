from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.noun_case_database import EXPECTED_SELECTED_NOUNS, ROOT


DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH = (
    ROOT
    / "data_static"
    / "hungarian"
    / "nouns"
    / "nyelvkert_selected_31_hungarian_noun_possessive_bases.json"
)

PERSON_ORDER = ["1sg", "2sg", "3sg", "1pl", "2pl", "3pl"]
PERSON_LABELS = {
    "1sg": "1sg / my",
    "2sg": "2sg / your",
    "3sg": "3sg / his/her/its",
    "1pl": "1pl / our",
    "2pl": "2pl / your plural",
    "3pl": "3pl / their",
}
POSSESSED_NUMBER_ORDER = ["singular", "plural"]
SUPPORTED_HARMONIES = {"back", "front", "front_rounded"}


@dataclass(frozen=True)
class NounPossessiveForm:
    nominative: str | None = None
    case_stem: str | None = None
    accusative: str | None = None

    def get_case_base(self, case_id: str) -> str | None:
        if case_id == "nominative":
            return self.nominative
        if case_id == "accusative":
            return self.accusative
        return self.case_stem


@dataclass(frozen=True)
class NounPossessiveEntry:
    noun_id: str
    lemma: str
    english_gloss: str
    harmony: str
    possessive_forms: dict[str, dict[str, NounPossessiveForm]]


@dataclass(frozen=True)
class NounPossessiveDatabase:
    path: Path
    schema_version: str
    language: str
    database_name: str
    selected_nouns: tuple[str, ...]
    person_order: tuple[str, ...]
    possessed_number_order: tuple[str, ...]
    nouns: tuple[NounPossessiveEntry, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "_by_id", {noun.noun_id: noun for noun in self.nouns})
        object.__setattr__(self, "_by_lemma", {noun.lemma: noun for noun in self.nouns})

    def list_nouns(self) -> list[NounPossessiveEntry]:
        return list(self.nouns)

    def get_noun(self, noun_id: str) -> NounPossessiveEntry:
        by_id: dict[str, NounPossessiveEntry] = getattr(self, "_by_id")
        by_lemma: dict[str, NounPossessiveEntry] = getattr(self, "_by_lemma")
        noun = by_id.get(noun_id) or by_lemma.get(noun_id)
        if noun is None:
            raise KeyError(f"Unknown possessive noun: {noun_id}")
        return noun

    def get_form(self, noun_id: str, possessed_number: str, person: str) -> NounPossessiveForm | None:
        noun = self.get_noun(noun_id)
        number_forms = noun.possessive_forms.get(possessed_number)
        if not isinstance(number_forms, dict):
            return None
        return number_forms.get(person)


def load_noun_possessive_database(
    path: Path | str = DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH,
) -> NounPossessiveDatabase:
    db_path = Path(path)
    data = json.loads(db_path.read_text(encoding="utf-8"))
    nouns = tuple(_parse_noun(item) for item in data.get("nouns", []))
    return NounPossessiveDatabase(
        path=db_path,
        schema_version=str(data.get("schema_version", "")),
        language=str(data.get("language", "")),
        database_name=str(data.get("database_name", "")),
        selected_nouns=tuple(str(item) for item in data.get("selected_nouns", [])),
        person_order=tuple(str(item) for item in data.get("person_order", PERSON_ORDER)),
        possessed_number_order=tuple(str(item) for item in data.get("possessed_number_order", POSSESSED_NUMBER_ORDER)),
        nouns=nouns,
    )


def normalize_possessive_form(raw: Any) -> NounPossessiveForm | None:
    if not isinstance(raw, dict):
        return None
    return NounPossessiveForm(
        nominative=_clean_value(raw.get("nominative")),
        case_stem=_clean_value(raw.get("case_stem")),
        accusative=_clean_value(raw.get("accusative")),
    )


def _parse_noun(data: dict[str, Any]) -> NounPossessiveEntry:
    raw_forms = data.get("possessive_forms", {})
    forms: dict[str, dict[str, NounPossessiveForm]] = {}
    if isinstance(raw_forms, dict):
        for number in POSSESSED_NUMBER_ORDER:
            forms[number] = {}
            number_forms = raw_forms.get(number, {})
            if not isinstance(number_forms, dict):
                continue
            for person in PERSON_ORDER:
                normalized = normalize_possessive_form(number_forms.get(person))
                if normalized is not None:
                    forms[number][person] = normalized
    return NounPossessiveEntry(
        noun_id=str(data.get("noun_id", "")),
        lemma=str(data.get("lemma", "")),
        english_gloss=str(data.get("english_gloss", "")),
        harmony=str(data.get("harmony", "")),
        possessive_forms=forms,
    )


def _clean_value(raw: Any) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    return value or None
