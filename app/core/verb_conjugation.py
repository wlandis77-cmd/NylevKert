from __future__ import annotations

import random
import re
from dataclasses import dataclass
from typing import Any

from app.core.verb_database import (
    DEFAULT_VERB_DATABASE_PATH,
    PERSON_DISPLAY_LABELS,
    PERSON_ORDER,
    VerbDatabase,
    VerbEntry,
    VerbFormSlot,
    load_verb_database as _load_database,
)


CONJUGATED_MODE = "conjugated"
DERIVED_MODE = "derived"

MOOD_LABELS = {
    "indicative": "Indicative",
    "conditional": "Conditional",
    "subjunctive_imperative": "Subjunctive / Imperative",
}
TENSE_LABELS = {
    "present": "Present",
    "past": "Past",
    "future": "Future",
}
OBJECT_LABELS = {
    "indefinite": "Indefinite",
    "definite": "Definite",
    "second_object": "2nd Obj (-lak/-lek)",
}
DERIVED_FORM_LABELS = {
    "standard_infinitive": "Standard infinitive",
    "inflected_infinitive": "Inflected infinitive",
    "verbal_noun": "Verbal noun",
    "present_participle": "Present participle",
    "past_participle": "Past participle",
    "future_participle": "Future participle",
    "gerund_adverbial_participle": "Gerund / adverbial participle",
}
DERIVED_PERSON_REQUIRED = {"inflected_infinitive"}

DISPLAY_PRONOUN_TO_PERSON = {
    "én": "1sg",
    "te": "2sg",
    "ő": "3sg",
    "ön": "3sg",
    "maga": "3sg",
    "ő / ön / maga": "3sg",
    "mi": "1pl",
    "ti": "2pl",
    "ők": "3pl",
    "önök": "3pl",
    "maguk": "3pl",
    "ők / önök / maguk": "3pl",
}


@dataclass(frozen=True)
class VerbPracticeSelection:
    verb_id: str
    mode: str = CONJUGATED_MODE
    mood: str | None = None
    tense: str | None = None
    object_relationship: str | None = None
    person: str | None = None
    form_type: str | None = None


@dataclass(frozen=True)
class VerbGradeResult:
    correct: bool
    correct_form: str
    accepted_answers: tuple[str, ...]
    verification_note: str = ""


class VerbConjugationEngine:
    def __init__(self, database: VerbDatabase | None = None) -> None:
        self.database = database or load_verb_database()

    def list_verbs(self) -> list[VerbEntry]:
        return self.database.list_verbs()

    def get_verb(self, verb_id: str) -> VerbEntry:
        return self.database.get_verb(verb_id)

    def get_supported_modes(self, verb_id: str) -> list[str]:
        modes: list[str] = []
        if self.get_valid_moods(verb_id):
            modes.append(CONJUGATED_MODE)
        if self.get_derived_form_types(verb_id):
            modes.append(DERIVED_MODE)
        return modes

    def get_valid_moods(self, verb_id: str) -> list[str]:
        return [mood for mood in MOOD_LABELS if self._mood_has_forms(verb_id, mood)]

    def get_valid_tenses(self, verb_id: str, mood: str) -> list[str]:
        return [tense for tense in TENSE_LABELS if self._tense_has_forms(verb_id, mood, tense)]

    def get_valid_object_relationships(self, verb_id: str, mood: str, tense: str) -> list[str]:
        return [
            relationship
            for relationship in OBJECT_LABELS
            if self._object_relationship_has_forms(verb_id, mood, tense, relationship)
        ]

    def get_valid_persons(
        self,
        verb_id: str,
        mode: str,
        mood: str | None = None,
        tense: str | None = None,
        object_relationship: str | None = None,
        form_type: str | None = None,
    ) -> list[str]:
        if mode == DERIVED_MODE:
            if not form_type or not requires_person_for_derived_form(form_type):
                return []
            return [
                person
                for person in PERSON_ORDER
                if self.get_correct_form(
                    VerbPracticeSelection(verb_id=verb_id, mode=DERIVED_MODE, form_type=form_type, person=person)
                )
            ]
        if not mood or not tense or not object_relationship:
            return []
        return [
            person
            for person in PERSON_ORDER
            if self.get_correct_form(
                VerbPracticeSelection(
                    verb_id=verb_id,
                    mode=CONJUGATED_MODE,
                    mood=mood,
                    tense=tense,
                    object_relationship=object_relationship,
                    person=person,
                )
            )
        ]

    def get_derived_form_types(self, verb_id: str) -> list[str]:
        return [form_type for form_type in DERIVED_FORM_LABELS if self._derived_form_has_slot(verb_id, form_type)]

    def get_correct_form(self, selection: VerbPracticeSelection) -> VerbFormSlot | None:
        if selection.mode == DERIVED_MODE:
            if not selection.form_type:
                return None
            path = ["derived_non_finite", selection.form_type]
            if requires_person_for_derived_form(selection.form_type):
                if not selection.person:
                    return None
                path.append(selection.person)
            return self.database.get_slot(selection.verb_id, path)

        if not (selection.mood and selection.tense and selection.object_relationship and selection.person):
            return None
        if selection.mood == "conditional" and selection.tense == "future":
            return None
        if selection.mood == "subjunctive_imperative" and selection.tense in {"past", "future"}:
            return None
        if selection.object_relationship == "second_object" and selection.person != "1sg":
            return None
        return self.database.get_slot(
            selection.verb_id,
            ["conjugated", selection.mood, selection.tense, selection.object_relationship, selection.person],
        )

    def is_selection_valid(self, selection: VerbPracticeSelection) -> bool:
        return self.get_correct_form(selection) is not None

    def grade_answer(self, user_answer: str, correct_form_or_slot: str | VerbFormSlot | None) -> VerbGradeResult:
        slot = correct_form_or_slot if isinstance(correct_form_or_slot, VerbFormSlot) else None
        if isinstance(correct_form_or_slot, str):
            slot = VerbFormSlot(correct_form_or_slot)
        if slot is None:
            return VerbGradeResult(False, "", ())
        normalized_answer = normalize_answer(user_answer)
        accepted = tuple(answer for answer in slot.accepted_answers if answer)
        correct = any(normalize_answer(answer) == normalized_answer for answer in accepted)
        return VerbGradeResult(
            correct=correct,
            correct_form=slot.value,
            accepted_answers=accepted,
            verification_note=slot.verification_note,
        )

    def random_selection(self, mode: str = CONJUGATED_MODE, verb_id: str | None = None) -> VerbPracticeSelection | None:
        candidates: list[VerbPracticeSelection] = []
        verbs = [self.get_verb(verb_id)] if verb_id else self.list_verbs()
        for verb in verbs:
            if mode == DERIVED_MODE:
                for form_type in self.get_derived_form_types(verb.verb_id):
                    if requires_person_for_derived_form(form_type):
                        for person in self.get_valid_persons(verb.verb_id, DERIVED_MODE, form_type=form_type):
                            candidates.append(
                                VerbPracticeSelection(
                                    verb_id=verb.verb_id,
                                    mode=DERIVED_MODE,
                                    form_type=form_type,
                                    person=person,
                                )
                            )
                    else:
                        candidates.append(
                            VerbPracticeSelection(verb_id=verb.verb_id, mode=DERIVED_MODE, form_type=form_type)
                        )
                continue
            for mood in self.get_valid_moods(verb.verb_id):
                for tense in self.get_valid_tenses(verb.verb_id, mood):
                    for relationship in self.get_valid_object_relationships(verb.verb_id, mood, tense):
                        for person in self.get_valid_persons(
                            verb.verb_id,
                            CONJUGATED_MODE,
                            mood=mood,
                            tense=tense,
                            object_relationship=relationship,
                        ):
                            candidates.append(
                                VerbPracticeSelection(
                                    verb_id=verb.verb_id,
                                    mode=CONJUGATED_MODE,
                                    mood=mood,
                                    tense=tense,
                                    object_relationship=relationship,
                                    person=person,
                                )
                            )
        return random.choice(candidates) if candidates else None

    def _mood_has_forms(self, verb_id: str, mood: str) -> bool:
        return any(self._tense_has_forms(verb_id, mood, tense) for tense in TENSE_LABELS)

    def _tense_has_forms(self, verb_id: str, mood: str, tense: str) -> bool:
        if mood == "conditional" and tense == "future":
            return False
        if mood == "subjunctive_imperative" and tense in {"past", "future"}:
            return False
        return any(self._object_relationship_has_forms(verb_id, mood, tense, relationship) for relationship in OBJECT_LABELS)

    def _object_relationship_has_forms(self, verb_id: str, mood: str, tense: str, relationship: str) -> bool:
        if relationship == "second_object":
            return self.get_correct_form(
                VerbPracticeSelection(
                    verb_id=verb_id,
                    mode=CONJUGATED_MODE,
                    mood=mood,
                    tense=tense,
                    object_relationship=relationship,
                    person="1sg",
                )
            ) is not None
        return any(
            self.get_correct_form(
                VerbPracticeSelection(
                    verb_id=verb_id,
                    mode=CONJUGATED_MODE,
                    mood=mood,
                    tense=tense,
                    object_relationship=relationship,
                    person=person,
                )
            )
            for person in PERSON_ORDER
        )

    def _derived_form_has_slot(self, verb_id: str, form_type: str) -> bool:
        if requires_person_for_derived_form(form_type):
            return any(
                self.get_correct_form(
                    VerbPracticeSelection(verb_id=verb_id, mode=DERIVED_MODE, form_type=form_type, person=person)
                )
                for person in PERSON_ORDER
            )
        return self.get_correct_form(
            VerbPracticeSelection(verb_id=verb_id, mode=DERIVED_MODE, form_type=form_type)
        ) is not None


def load_verb_database(path=DEFAULT_VERB_DATABASE_PATH) -> VerbDatabase:
    return _load_database(path)


def list_verbs() -> list[VerbEntry]:
    return VerbConjugationEngine().list_verbs()


def get_verb(verb_id: str) -> VerbEntry:
    return VerbConjugationEngine().get_verb(verb_id)


def get_supported_modes(verb_id: str) -> list[str]:
    return VerbConjugationEngine().get_supported_modes(verb_id)


def get_valid_moods(verb_id: str) -> list[str]:
    return VerbConjugationEngine().get_valid_moods(verb_id)


def get_valid_tenses(verb_id: str, mood: str) -> list[str]:
    return VerbConjugationEngine().get_valid_tenses(verb_id, mood)


def get_valid_object_relationships(verb_id: str, mood: str, tense: str) -> list[str]:
    return VerbConjugationEngine().get_valid_object_relationships(verb_id, mood, tense)


def get_valid_persons(
    verb_id: str,
    mode: str,
    mood: str | None = None,
    tense: str | None = None,
    object_relationship: str | None = None,
    form_type: str | None = None,
) -> list[str]:
    return VerbConjugationEngine().get_valid_persons(
        verb_id,
        mode,
        mood=mood,
        tense=tense,
        object_relationship=object_relationship,
        form_type=form_type,
    )


def get_derived_form_types(verb_id: str) -> list[str]:
    return VerbConjugationEngine().get_derived_form_types(verb_id)


def requires_person_for_derived_form(form_type: str) -> bool:
    return form_type in DERIVED_PERSON_REQUIRED


def map_display_pronoun_to_person(display_pronoun: str) -> str:
    normalized = normalize_answer(display_pronoun)
    return DISPLAY_PRONOUN_TO_PERSON.get(normalized, display_pronoun)


def get_correct_form(selection: VerbPracticeSelection) -> VerbFormSlot | None:
    return VerbConjugationEngine().get_correct_form(selection)


def is_selection_valid(selection: VerbPracticeSelection) -> bool:
    return VerbConjugationEngine().is_selection_valid(selection)


def normalize_answer(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip()).lower()


def grade_answer(user_answer: str, correct_form_or_slot: str | VerbFormSlot | None) -> VerbGradeResult:
    return VerbConjugationEngine().grade_answer(user_answer, correct_form_or_slot)


def person_label(person: str) -> str:
    return PERSON_DISPLAY_LABELS.get(person, person)


def option_label(kind: str, value: str) -> str:
    if kind == "mood":
        return MOOD_LABELS.get(value, value)
    if kind == "tense":
        return TENSE_LABELS.get(value, value)
    if kind == "object":
        return OBJECT_LABELS.get(value, value)
    if kind == "derived":
        return DERIVED_FORM_LABELS.get(value, value)
    if kind == "person":
        return person_label(value)
    return value
