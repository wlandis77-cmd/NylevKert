from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_VERB_DATABASE_PATH = (
    ROOT / "data_static" / "hungarian" / "verbs" / "nyelvkert_selected_30_hungarian_verbs.json"
)

EXPECTED_SELECTED_VERBS = [
    "iszik",
    "alszik",
    "tud",
    "akar",
    "csinál",
    "ad",
    "hoz",
    "mond",
    "olvas",
    "lát",
    "megy",
    "eszik",
    "vesz",
    "tesz",
    "kell",
    "beszél",
    "kér",
    "ért",
    "szeret",
    "néz",
    "jön",
    "főz",
    "süt",
    "ül",
    "örül",
    "működik",
    "költözik",
    "küld",
    "tűnik",
    "köszön",
]

PERSON_ORDER = ["1sg", "2sg", "3sg", "1pl", "2pl", "3pl"]
PERSON_DISPLAY_LABELS = {
    "1sg": "én",
    "2sg": "te",
    "3sg": "ő / Ön / Maga",
    "1pl": "mi",
    "2pl": "ti",
    "3pl": "ők / Önök / Maguk",
}


@dataclass(frozen=True)
class VerbFormSlot:
    value: str
    accepted_variants: tuple[str, ...] = ()
    register: str = "common"
    verification_note: str = ""

    @property
    def accepted_answers(self) -> tuple[str, ...]:
        return (self.value, *self.accepted_variants)


@dataclass(frozen=True)
class VerbEntry:
    verb_id: str
    lemma: str
    infinitive: str
    english_gloss: str
    transitivity: str
    forms: dict[str, Any]
    object_relations_supported: tuple[str, ...] = ()
    accepted_variants: dict[str, list[str]] | None = None
    usage_notes: str = ""
    irregularity_notes: str = ""


@dataclass(frozen=True)
class VerbDatabase:
    path: Path
    schema_version: str
    language: str
    database_name: str
    selected_verbs: tuple[str, ...]
    person_order: tuple[str, ...]
    person_display_labels: dict[str, str]
    verbs: tuple[VerbEntry, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "_by_id", {verb.verb_id: verb for verb in self.verbs})
        object.__setattr__(self, "_by_lemma", {verb.lemma: verb for verb in self.verbs})

    def list_verbs(self) -> list[VerbEntry]:
        return list(self.verbs)

    def get_verb(self, verb_id: str) -> VerbEntry:
        by_id: dict[str, VerbEntry] = getattr(self, "_by_id")
        by_lemma: dict[str, VerbEntry] = getattr(self, "_by_lemma")
        verb = by_id.get(verb_id) or by_lemma.get(verb_id)
        if verb is None:
            raise KeyError(f"Unknown verb: {verb_id}")
        return verb

    def get_slot(self, verb_id: str, path_parts: list[str]) -> VerbFormSlot | None:
        verb = self.get_verb(verb_id)
        current: Any = verb.forms
        for part in path_parts:
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
        variant_key = ".".join(path_parts)
        variants = tuple((verb.accepted_variants or {}).get(variant_key, []))
        return normalize_slot(current, accepted_variants=variants)


def load_verb_database(path: Path | str = DEFAULT_VERB_DATABASE_PATH) -> VerbDatabase:
    db_path = Path(path)
    data = json.loads(db_path.read_text(encoding="utf-8"))
    verbs = tuple(_parse_verb(item) for item in data.get("verbs", []))
    return VerbDatabase(
        path=db_path,
        schema_version=str(data.get("schema_version", "")),
        language=str(data.get("language", "")),
        database_name=str(data.get("database_name", "")),
        selected_verbs=tuple(str(item) for item in data.get("selected_verbs", [])),
        person_order=tuple(str(item) for item in data.get("person_order", PERSON_ORDER)),
        person_display_labels={
            **PERSON_DISPLAY_LABELS,
            **{str(key): str(value) for key, value in data.get("person_display_labels", {}).items()},
        },
        verbs=verbs,
    )


def normalize_slot(raw: Any, accepted_variants: tuple[str, ...] = ()) -> VerbFormSlot | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        value = raw.strip()
        if not value:
            return None
        return VerbFormSlot(value=value, accepted_variants=accepted_variants)
    if isinstance(raw, dict):
        value = str(raw.get("value", "")).strip()
        if not value:
            return None
        variants = tuple(str(item) for item in raw.get("accepted_variants", []))
        return VerbFormSlot(
            value=value,
            accepted_variants=(*accepted_variants, *variants),
            register=str(raw.get("register", "common") or "common"),
            verification_note=str(raw.get("verification_note", "") or raw.get("usage_note", "")),
        )
    return None


def _parse_verb(data: dict[str, Any]) -> VerbEntry:
    accepted_raw = data.get("accepted_variants", {})
    accepted_variants = {
        str(key): [str(item) for item in value]
        for key, value in accepted_raw.items()
        if isinstance(value, list)
    } if isinstance(accepted_raw, dict) else {}
    return VerbEntry(
        verb_id=str(data.get("verb_id", "")),
        lemma=str(data.get("lemma", "")),
        infinitive=str(data.get("infinitive", "")),
        english_gloss=str(data.get("english_gloss", "")),
        transitivity=str(data.get("transitivity", "")),
        object_relations_supported=tuple(str(item) for item in data.get("object_relations_supported", [])),
        forms=dict(data.get("forms", {})),
        accepted_variants=accepted_variants,
        usage_notes=str(data.get("usage_notes", "")),
        irregularity_notes=str(data.get("irregularity_notes", "")),
    )
