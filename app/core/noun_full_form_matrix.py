"""Full noun form matrix: the single data-driven table the practice engine reads.

The matrix flattens every supported practice card into one record per
``(noun, case, number, possessive_mode, person)`` combination:

    {
        "noun_id": "hu_haz",
        "lemma": "ház",
        "english_gloss": "house",
        "case_id": "inessive",
        "number": "singular",
        "possessive_mode": "possessive",
        "person": "1sg",
        "answer": "házamban",
        "available": true
    }

Non-possessive rows carry ``person: null`` and pull their answer from the
verified plain noun-case database.  Possessive rows pull their answer from the
possessive base database via the deterministic case resolver.  Genuinely
unavailable forms (today only ``essive_modal``) are still represented, but with
``answer: null`` / ``available: false`` and are never offered as practice cards.

The matrix can be built in memory from the two source databases
(:func:`build_full_form_matrix`) or loaded from the materialised JSON artifact
produced by ``tools/build_noun_full_form_matrix.py``
(:func:`load_full_form_matrix`).  :func:`get_full_form_matrix` prefers the
committed artifact and falls back to building, so the engine always has a
matrix to read.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from app.core.noun_case_database import (
    CASE_ORDER,
    DEFAULT_NOUN_CASE_DATABASE_PATH,
    ROOT,
    NounCaseDatabase,
    load_noun_case_database,
)
from app.core.noun_possessive_case_resolver import resolve_possessive_case_form
from app.core.noun_possessive_database import (
    DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH,
    PERSON_ORDER,
    POSSESSED_NUMBER_ORDER,
    NounPossessiveDatabase,
    load_noun_possessive_database,
)

DEFAULT_NOUN_FULL_FORM_MATRIX_PATH = (
    ROOT
    / "data_static"
    / "hungarian"
    / "nouns"
    / "nyelvkert_selected_31_hungarian_noun_full_form_matrix.json"
)

SCHEMA_VERSION = "1.0.0"
LANGUAGE = "hu"
DATABASE_NAME = "NyelvKert Selected 31 Hungarian Noun Full Form Matrix"

SINGULAR = "singular"
PLURAL = "plural"
NUMBER_VALUES = (SINGULAR, PLURAL)

NON_POSSESSIVE = "non_possessive"
POSSESSIVE = "possessive"


@dataclass(frozen=True)
class NounFormRecord:
    noun_id: str
    lemma: str
    english_gloss: str
    case_id: str
    number: str
    possessive_mode: str
    person: str | None
    answer: str | None
    available: bool
    accepted_variants: tuple[str, ...] = ()

    @property
    def key(self) -> tuple[str, str, str, str, str | None]:
        return (self.noun_id, self.case_id, self.number, self.possessive_mode, self.person)

    @property
    def accepted_answers(self) -> tuple[str, ...]:
        if not self.answer:
            return ()
        return (self.answer, *self.accepted_variants)

    def to_dict(self) -> dict[str, Any]:
        record: dict[str, Any] = {
            "noun_id": self.noun_id,
            "lemma": self.lemma,
            "english_gloss": self.english_gloss,
            "case_id": self.case_id,
            "number": self.number,
            "possessive_mode": self.possessive_mode,
            "person": self.person,
            "answer": self.answer,
            "available": self.available,
        }
        if self.accepted_variants:
            record["accepted_variants"] = list(self.accepted_variants)
        return record


@dataclass(frozen=True)
class NounFullFormMatrix:
    schema_version: str
    language: str
    database_name: str
    case_order: tuple[str, ...]
    person_order: tuple[str, ...]
    selected_nouns: tuple[str, ...]
    records: tuple[NounFormRecord, ...]

    def __post_init__(self) -> None:
        index: dict[tuple[str, str, str, str, str | None], NounFormRecord] = {}
        noun_ids: list[str] = []
        seen_ids: set[str] = set()
        for record in self.records:
            index[record.key] = record
            if record.noun_id not in seen_ids:
                seen_ids.add(record.noun_id)
                noun_ids.append(record.noun_id)
        object.__setattr__(self, "_index", index)
        object.__setattr__(self, "_noun_ids", tuple(noun_ids))

    def list_noun_ids(self) -> list[str]:
        return list(getattr(self, "_noun_ids"))

    def all_records(self) -> list[NounFormRecord]:
        return list(self.records)

    def available_records(self) -> list[NounFormRecord]:
        return [record for record in self.records if record.available]

    def get(
        self,
        noun_id: str,
        case_id: str,
        number: str,
        possessive_mode: str,
        person: str | None,
    ) -> NounFormRecord | None:
        index: dict[tuple[str, str, str, str, str | None], NounFormRecord] = getattr(self, "_index")
        return index.get((noun_id, case_id, number, possessive_mode, person))

    def get_available(
        self,
        noun_id: str,
        case_id: str,
        number: str,
        possessive_mode: str,
        person: str | None,
    ) -> NounFormRecord | None:
        record = self.get(noun_id, case_id, number, possessive_mode, person)
        if record is not None and record.available:
            return record
        return None


def build_records(
    case_database: NounCaseDatabase,
    possessive_database: NounPossessiveDatabase,
) -> list[NounFormRecord]:
    """Materialise every form record from the two verified source databases."""
    records: list[NounFormRecord] = []
    for noun in case_database.list_nouns():
        lemma = noun.lemma
        gloss = noun.english_gloss

        for number in NUMBER_VALUES:
            for case_id in CASE_ORDER:
                slot = case_database.get_slot(noun.noun_id, number, case_id)
                answer = slot.value if slot is not None else None
                variants = slot.accepted_variants if slot is not None else ()
                records.append(
                    NounFormRecord(
                        noun_id=noun.noun_id,
                        lemma=lemma,
                        english_gloss=gloss,
                        case_id=case_id,
                        number=number,
                        possessive_mode=NON_POSSESSIVE,
                        person=None,
                        answer=answer,
                        available=answer is not None,
                        accepted_variants=tuple(variants),
                    )
                )

        try:
            possessive_noun = possessive_database.get_noun(noun.noun_id)
        except KeyError:
            possessive_noun = None

        for number in POSSESSED_NUMBER_ORDER:
            for person in PERSON_ORDER:
                for case_id in CASE_ORDER:
                    answer = (
                        resolve_possessive_case_form(possessive_noun, person, number, case_id)
                        if possessive_noun is not None
                        else None
                    )
                    records.append(
                        NounFormRecord(
                            noun_id=noun.noun_id,
                            lemma=lemma,
                            english_gloss=gloss,
                            case_id=case_id,
                            number=number,
                            possessive_mode=POSSESSIVE,
                            person=person,
                            answer=answer,
                            available=answer is not None,
                        )
                    )
    return records


def build_full_form_matrix(
    case_database: NounCaseDatabase | None = None,
    possessive_database: NounPossessiveDatabase | None = None,
) -> NounFullFormMatrix:
    case_db = case_database or load_noun_case_database()
    possessive_db = possessive_database or load_noun_possessive_database()
    records = build_records(case_db, possessive_db)
    return NounFullFormMatrix(
        schema_version=SCHEMA_VERSION,
        language=LANGUAGE,
        database_name=DATABASE_NAME,
        case_order=tuple(CASE_ORDER),
        person_order=tuple(PERSON_ORDER),
        selected_nouns=tuple(noun.lemma for noun in case_db.list_nouns()),
        records=tuple(records),
    )


def matrix_to_payload(matrix: NounFullFormMatrix) -> dict[str, Any]:
    available = [record for record in matrix.records if record.available]
    return {
        "schema_version": matrix.schema_version,
        "language": matrix.language,
        "database_name": matrix.database_name,
        "generated_from": [
            DEFAULT_NOUN_CASE_DATABASE_PATH.name,
            DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH.name,
        ],
        "case_order": list(matrix.case_order),
        "person_order": list(matrix.person_order),
        "selected_nouns": list(matrix.selected_nouns),
        "counts": {
            "total_records": len(matrix.records),
            "available_records": len(available),
            "unavailable_records": len(matrix.records) - len(available),
            "non_possessive_available": sum(
                1 for record in available if record.possessive_mode == NON_POSSESSIVE
            ),
            "possessive_available": sum(
                1 for record in available if record.possessive_mode == POSSESSIVE
            ),
        },
        "records": [record.to_dict() for record in matrix.records],
    }


def _record_from_dict(data: dict[str, Any]) -> NounFormRecord:
    answer = data.get("answer")
    variants = tuple(str(item) for item in data.get("accepted_variants", []) or [])
    return NounFormRecord(
        noun_id=str(data.get("noun_id", "")),
        lemma=str(data.get("lemma", "")),
        english_gloss=str(data.get("english_gloss", "")),
        case_id=str(data.get("case_id", "")),
        number=str(data.get("number", "")),
        possessive_mode=str(data.get("possessive_mode", "")),
        person=data.get("person") if data.get("person") is not None else None,
        answer=str(answer) if isinstance(answer, str) else None,
        available=bool(data.get("available", False)),
        accepted_variants=variants,
    )


def matrix_from_payload(payload: dict[str, Any]) -> NounFullFormMatrix:
    records = tuple(_record_from_dict(item) for item in payload.get("records", []))
    return NounFullFormMatrix(
        schema_version=str(payload.get("schema_version", SCHEMA_VERSION)),
        language=str(payload.get("language", LANGUAGE)),
        database_name=str(payload.get("database_name", DATABASE_NAME)),
        case_order=tuple(str(item) for item in payload.get("case_order", CASE_ORDER)),
        person_order=tuple(str(item) for item in payload.get("person_order", PERSON_ORDER)),
        selected_nouns=tuple(str(item) for item in payload.get("selected_nouns", [])),
        records=records,
    )


def load_full_form_matrix(
    path: Path | str = DEFAULT_NOUN_FULL_FORM_MATRIX_PATH,
) -> NounFullFormMatrix:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return matrix_from_payload(payload)


def get_full_form_matrix(
    case_database: NounCaseDatabase | None = None,
    possessive_database: NounPossessiveDatabase | None = None,
    *,
    path: Path | str = DEFAULT_NOUN_FULL_FORM_MATRIX_PATH,
) -> NounFullFormMatrix:
    """Load the committed matrix artifact, falling back to an in-memory build.

    When explicit source databases are supplied (e.g. test fixtures) the matrix
    is always built from them so it reflects exactly that data.  Otherwise the
    materialised JSON is preferred and a build is used only if it is absent.
    """
    if case_database is not None or possessive_database is not None:
        return build_full_form_matrix(case_database, possessive_database)
    matrix_path = Path(path)
    if matrix_path.exists():
        try:
            return load_full_form_matrix(matrix_path)
        except (json.JSONDecodeError, OSError):
            pass
    return build_full_form_matrix()


def iter_supported_combinations() -> Iterable[tuple[str, str, str | None]]:
    """Yield ``(possessive_mode, number, person)`` practice dimensions."""
    for number in NUMBER_VALUES:
        yield (NON_POSSESSIVE, number, None)
    for number in POSSESSED_NUMBER_ORDER:
        for person in PERSON_ORDER:
            yield (POSSESSIVE, number, person)
