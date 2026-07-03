from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_NOUN_CASE_DATABASE_PATH = (
    ROOT
    / "data_static"
    / "hungarian"
    / "nouns"
    / "nyelvkert_selected_31_hungarian_noun_cases.json"
)

EXPECTED_SELECTED_NOUNS = [
    "ház",
    "nap",
    "város",
    "asztal",
    "bolt",
    "anya",
    "apa",
    "munka",
    "iskola",
    "autó",
    "ember",
    "gyerek",
    "kenyér",
    "szék",
    "hely",
    "zene",
    "mese",
    "lecke",
    "hétvége",
    "néni",
    "könyv",
    "föld",
    "üzlet",
    "tükör",
    "gyümölcs",
    "cipő",
    "idő",
    "eső",
    "szülő",
    "hűtő",
    "sör",
]

CASE_ORDER = [
    "nominative",
    "accusative",
    "dative",
    "instrumental",
    "causal_final",
    "translative",
    "terminative",
    "essive_formal",
    "essive_modal",
    "inessive",
    "superessive",
    "adessive",
    "illative",
    "sublative",
    "allative",
    "elative",
    "delative",
    "ablative",
]

CASE_DISPLAY_LABELS = {
    "nominative": "Nominative",
    "accusative": "Accusative",
    "dative": "Dative",
    "instrumental": "Instrumental",
    "causal_final": "Causal-final",
    "translative": "Translative",
    "terminative": "Terminative",
    "essive_formal": "Essive-formal",
    "essive_modal": "Essive-modal",
    "inessive": "Inessive",
    "superessive": "Superessive",
    "adessive": "Adessive",
    "illative": "Illative",
    "sublative": "Sublative",
    "allative": "Allative",
    "elative": "Elative",
    "delative": "Delative",
    "ablative": "Ablative",
}

NUMBER_LABELS = {
    "singular": "Singular",
    "plural": "Plural",
    "both": "Both",
}


@dataclass(frozen=True)
class NounCaseFormSlot:
    value: str
    accepted_variants: tuple[str, ...] = ()
    verification_note: str = ""

    @property
    def accepted_answers(self) -> tuple[str, ...]:
        return (self.value, *self.accepted_variants)


@dataclass(frozen=True)
class NounCaseEntry:
    noun_id: str
    lemma: str
    english_gloss: str
    forms: dict[str, Any]
    source_url: str = ""
    coverage_status: str = ""
    accepted_variants: dict[str, list[str]] | None = None


@dataclass(frozen=True)
class NounCaseDatabase:
    path: Path
    schema_version: str
    language: str
    database_name: str
    selected_nouns: tuple[str, ...]
    case_order: tuple[str, ...]
    case_display_labels: dict[str, str]
    number_labels: dict[str, str]
    nouns: tuple[NounCaseEntry, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "_by_id", {noun.noun_id: noun for noun in self.nouns})
        object.__setattr__(self, "_by_lemma", {noun.lemma: noun for noun in self.nouns})

    def list_nouns(self) -> list[NounCaseEntry]:
        return list(self.nouns)

    def get_noun(self, noun_id: str) -> NounCaseEntry:
        by_id: dict[str, NounCaseEntry] = getattr(self, "_by_id")
        by_lemma: dict[str, NounCaseEntry] = getattr(self, "_by_lemma")
        noun = by_id.get(noun_id) or by_lemma.get(noun_id)
        if noun is None:
            raise KeyError(f"Unknown noun: {noun_id}")
        return noun

    def get_slot(self, noun_id: str, number: str, case_id: str) -> NounCaseFormSlot | None:
        noun = self.get_noun(noun_id)
        number_forms = noun.forms.get(number)
        if not isinstance(number_forms, dict):
            return None
        variant_key = f"{number}.{case_id}"
        variants = tuple((noun.accepted_variants or {}).get(variant_key, []))
        return normalize_slot(number_forms.get(case_id), accepted_variants=variants)


def load_noun_case_database(path: Path | str = DEFAULT_NOUN_CASE_DATABASE_PATH) -> NounCaseDatabase:
    db_path = Path(path)
    data = json.loads(db_path.read_text(encoding="utf-8"))
    nouns = tuple(_parse_noun(item) for item in data.get("nouns", []))
    return NounCaseDatabase(
        path=db_path,
        schema_version=str(data.get("schema_version", "")),
        language=str(data.get("language", "")),
        database_name=str(data.get("database_name", "")),
        selected_nouns=tuple(str(item) for item in data.get("selected_nouns", [])),
        case_order=tuple(str(item) for item in data.get("case_order", CASE_ORDER)),
        case_display_labels={
            **CASE_DISPLAY_LABELS,
            **{str(key): str(value) for key, value in data.get("case_display_labels", {}).items()},
        },
        number_labels={
            **NUMBER_LABELS,
            **{str(key): str(value) for key, value in data.get("number_options", {}).items()},
        },
        nouns=nouns,
    )


def normalize_slot(raw: Any, accepted_variants: tuple[str, ...] = ()) -> NounCaseFormSlot | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        value = raw.strip()
        if not value:
            return None
        return NounCaseFormSlot(value=value, accepted_variants=accepted_variants)
    if isinstance(raw, dict):
        value = str(raw.get("value", "")).strip()
        if not value:
            return None
        variants = tuple(str(item) for item in raw.get("accepted_variants", []))
        return NounCaseFormSlot(
            value=value,
            accepted_variants=(*accepted_variants, *variants),
            verification_note=str(raw.get("verification_note", "") or raw.get("usage_note", "")),
        )
    return None


def _parse_noun(data: dict[str, Any]) -> NounCaseEntry:
    accepted_raw = data.get("accepted_variants", {})
    accepted_variants = {
        str(key): [str(item) for item in value]
        for key, value in accepted_raw.items()
        if isinstance(value, list)
    } if isinstance(accepted_raw, dict) else {}
    return NounCaseEntry(
        noun_id=str(data.get("noun_id", "")),
        lemma=str(data.get("lemma", "")),
        english_gloss=str(data.get("english_gloss", "")),
        source_url=str(data.get("source_url", "")),
        coverage_status=str(data.get("coverage_status", "")),
        forms=dict(data.get("forms", {})),
        accepted_variants=accepted_variants,
    )
