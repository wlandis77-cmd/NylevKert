from __future__ import annotations

import random
import re
from dataclasses import dataclass

from app.core.noun_case_database import (
    CASE_DISPLAY_LABELS,
    CASE_ORDER,
    DEFAULT_NOUN_CASE_DATABASE_PATH,
    NUMBER_LABELS,
    NounCaseDatabase,
    NounCaseEntry,
    NounCaseFormSlot,
    load_noun_case_database as _load_database,
)
from app.core.noun_full_form_matrix import (
    NON_POSSESSIVE as MATRIX_NON_POSSESSIVE,
    POSSESSIVE as MATRIX_POSSESSIVE,
    NounFormRecord,
    NounFullFormMatrix,
    get_full_form_matrix,
)
from app.core.noun_possessive_database import (
    DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH,
    PERSON_LABELS,
    PERSON_ORDER,
    NounPossessiveDatabase,
    load_noun_possessive_database as _load_possessive_database,
)


SINGULAR_MODE = "singular"
PLURAL_MODE = "plural"
BOTH_MODE = "both"
NON_POSSESSIVE_MODE = MATRIX_NON_POSSESSIVE
POSSESSIVE_MODE = MATRIX_POSSESSIVE

CASE_LABELS = CASE_DISPLAY_LABELS
POSSESSIVE_MODE_LABELS = {
    NON_POSSESSIVE_MODE: "Not possessive",
    POSSESSIVE_MODE: "Possessive",
}


@dataclass(frozen=True)
class NounCasePracticeSelection:
    noun_id: str
    case_id: str
    number_mode: str = SINGULAR_MODE
    possessive_mode: str = NON_POSSESSIVE_MODE
    selected_persons: tuple[str, ...] = ()
    active_person: str | None = None


@dataclass(frozen=True)
class NounCaseGradeResult:
    correct: bool
    correct_form: str
    accepted_answers: tuple[str, ...]
    verification_note: str = ""


class NounCasePracticeEngine:
    """Data-driven noun form practice engine backed by the full form matrix.

    All correct answers come from :class:`NounFullFormMatrix`; the engine never
    resolves forms ad hoc.  A card is only ever offered when its matrix row is
    available (a non-null answer inside the user's selected filters).
    """

    def __init__(
        self,
        database: NounCaseDatabase | None = None,
        possessive_database: NounPossessiveDatabase | None = None,
        matrix: NounFullFormMatrix | None = None,
    ) -> None:
        self.database = database or load_noun_case_database()
        self.possessive_database = possessive_database or load_noun_possessive_database()
        if matrix is not None:
            self.matrix = matrix
        elif database is not None or possessive_database is not None:
            # Custom source data (e.g. fixtures): build the matrix from it.
            self.matrix = get_full_form_matrix(self.database, self.possessive_database)
        else:
            self.matrix = get_full_form_matrix()

    def list_nouns(self) -> list[NounCaseEntry]:
        return self.database.list_nouns()

    def get_noun(self, noun_id: str) -> NounCaseEntry:
        return self.database.get_noun(noun_id)

    def get_valid_cases(
        self,
        noun_id: str | None = None,
        number_mode: str | None = None,
        possessive_mode: str | None = None,
        selected_persons: list[str] | tuple[str, ...] | None = None,
    ) -> list[str]:
        nouns = [self.get_noun(noun_id)] if noun_id else self.list_nouns()
        mode = _normalize_possessive_mode(possessive_mode)
        return [
            case_id
            for case_id in CASE_ORDER
            if any(
                self._case_valid_for_noun(
                    noun.noun_id,
                    case_id,
                    number_mode,
                    mode,
                    selected_persons,
                )
                for noun in nouns
            )
        ]

    def get_valid_number_modes(
        self,
        noun_id: str,
        case_id: str,
        possessive_mode: str | None = None,
        selected_persons: list[str] | tuple[str, ...] | None = None,
    ) -> list[str]:
        if _normalize_possessive_mode(possessive_mode) == POSSESSIVE_MODE:
            persons = _normalize_persons(selected_persons)
            singular = any(
                self._possessive_slot(noun_id, SINGULAR_MODE, case_id, person) is not None
                for person in persons
            )
            plural = any(
                self._possessive_slot(noun_id, PLURAL_MODE, case_id, person) is not None
                for person in persons
            )
            both = any(
                self._possessive_slot(noun_id, SINGULAR_MODE, case_id, person) is not None
                and self._possessive_slot(noun_id, PLURAL_MODE, case_id, person) is not None
                for person in persons
            )
            modes: list[str] = []
            if singular:
                modes.append(SINGULAR_MODE)
            if plural:
                modes.append(PLURAL_MODE)
            if both:
                modes.append(BOTH_MODE)
            return modes

        singular = self._non_possessive_slot(noun_id, SINGULAR_MODE, case_id)
        plural = self._non_possessive_slot(noun_id, PLURAL_MODE, case_id)
        modes = []
        if singular is not None:
            modes.append(SINGULAR_MODE)
        if plural is not None:
            modes.append(PLURAL_MODE)
        if singular is not None and plural is not None:
            modes.append(BOTH_MODE)
        return modes

    def get_valid_persons(self, noun_id: str, case_id: str, number_mode: str) -> list[str]:
        return [
            person
            for person in PERSON_ORDER
            if self.is_selection_valid(
                NounCasePracticeSelection(
                    noun_id=noun_id,
                    case_id=case_id,
                    number_mode=number_mode,
                    possessive_mode=POSSESSIVE_MODE,
                    selected_persons=(person,),
                    active_person=person,
                )
            )
        ]

    def get_correct_form(
        self,
        selection: NounCasePracticeSelection,
    ) -> NounCaseFormSlot | tuple[NounCaseFormSlot, NounCaseFormSlot] | None:
        if selection.possessive_mode == POSSESSIVE_MODE:
            person = self._active_person(selection)
            if person is None:
                return None
            if selection.number_mode == BOTH_MODE:
                singular = self._possessive_slot(selection.noun_id, SINGULAR_MODE, selection.case_id, person)
                plural = self._possessive_slot(selection.noun_id, PLURAL_MODE, selection.case_id, person)
                if singular is None or plural is None:
                    return None
                return (singular, plural)
            if selection.number_mode not in {SINGULAR_MODE, PLURAL_MODE}:
                return None
            return self._possessive_slot(selection.noun_id, selection.number_mode, selection.case_id, person)

        if selection.number_mode == BOTH_MODE:
            return self._both_slots(selection.noun_id, selection.case_id)
        if selection.number_mode not in {SINGULAR_MODE, PLURAL_MODE}:
            return None
        return self._non_possessive_slot(selection.noun_id, selection.number_mode, selection.case_id)

    def get_correct_forms(self, selection: NounCasePracticeSelection) -> tuple[NounCaseFormSlot, ...] | None:
        if selection.number_mode == BOTH_MODE:
            correct = self.get_correct_form(selection)
            return correct if isinstance(correct, tuple) else None
        slot = self.get_correct_form(selection)
        if isinstance(slot, NounCaseFormSlot):
            return (slot,)
        return None

    def is_selection_valid(self, selection: NounCasePracticeSelection) -> bool:
        return self.get_correct_form(selection) is not None

    def grade_answer(
        self,
        user_answer: str,
        correct_form_or_slot: str | NounCaseFormSlot | None,
    ) -> NounCaseGradeResult:
        slot = correct_form_or_slot if isinstance(correct_form_or_slot, NounCaseFormSlot) else None
        if isinstance(correct_form_or_slot, str):
            slot = NounCaseFormSlot(correct_form_or_slot)
        if slot is None:
            return NounCaseGradeResult(False, "", ())
        normalized_answer = normalize_answer(user_answer)
        accepted = tuple(answer for answer in slot.accepted_answers if answer)
        correct = any(normalize_answer(answer) == normalized_answer for answer in accepted)
        return NounCaseGradeResult(
            correct=correct,
            correct_form=slot.value,
            accepted_answers=accepted,
            verification_note=slot.verification_note,
        )

    def grade_both_answers(
        self,
        singular_answer: str,
        plural_answer: str,
        singular_slot: NounCaseFormSlot | None,
        plural_slot: NounCaseFormSlot | None,
    ) -> tuple[NounCaseGradeResult, NounCaseGradeResult]:
        return (
            self.grade_answer(singular_answer, singular_slot),
            self.grade_answer(plural_answer, plural_slot),
        )

    def random_selection(
        self,
        case_id: str | None = None,
        number_mode: str | None = None,
        noun_id: str | None = None,
        possessive_mode: str | None = None,
        selected_persons: list[str] | tuple[str, ...] | None = None,
    ) -> NounCasePracticeSelection | None:
        candidates: list[NounCasePracticeSelection] = []
        nouns = [self.get_noun(noun_id)] if noun_id else self.list_nouns()
        cases = [case_id] if case_id else CASE_ORDER
        modes = [number_mode] if number_mode else [SINGULAR_MODE, PLURAL_MODE, BOTH_MODE]
        mode = _normalize_possessive_mode(possessive_mode)
        persons = _normalize_persons(selected_persons) if mode == POSSESSIVE_MODE else (None,)
        normalized_persons = _normalize_persons(selected_persons) if mode == POSSESSIVE_MODE else ()
        for noun in nouns:
            for current_case in cases:
                if current_case is None:
                    continue
                for current_mode in modes:
                    if current_mode is None:
                        continue
                    for person in persons:
                        selection = NounCasePracticeSelection(
                            noun_id=noun.noun_id,
                            case_id=current_case,
                            number_mode=current_mode,
                            possessive_mode=mode,
                            selected_persons=normalized_persons,
                            active_person=person,
                        )
                        if self.is_selection_valid(selection):
                            candidates.append(selection)
        return random.choice(candidates) if candidates else None

    def normalize_answer(self, text: str) -> str:
        return normalize_answer(text)

    def option_label(self, kind: str, value: str) -> str:
        return option_label(kind, value)

    def _case_valid_for_noun(
        self,
        noun_id: str,
        case_id: str,
        number_mode: str | None,
        possessive_mode: str,
        selected_persons: list[str] | tuple[str, ...] | None,
    ) -> bool:
        if number_mode:
            return self.is_selection_valid(
                NounCasePracticeSelection(
                    noun_id=noun_id,
                    case_id=case_id,
                    number_mode=number_mode,
                    possessive_mode=possessive_mode,
                    selected_persons=_normalize_persons(selected_persons) if possessive_mode == POSSESSIVE_MODE else (),
                )
            )
        return bool(self.get_valid_number_modes(noun_id, case_id, possessive_mode, selected_persons))

    def _both_slots(self, noun_id: str, case_id: str) -> tuple[NounCaseFormSlot, NounCaseFormSlot] | None:
        singular = self._non_possessive_slot(noun_id, SINGULAR_MODE, case_id)
        plural = self._non_possessive_slot(noun_id, PLURAL_MODE, case_id)
        if singular is None or plural is None:
            return None
        return (singular, plural)

    def _active_person(self, selection: NounCasePracticeSelection) -> str | None:
        persons = _normalize_persons(selection.selected_persons)
        if selection.active_person in persons:
            return selection.active_person
        return persons[0] if persons else None

    def _non_possessive_slot(
        self,
        noun_id: str,
        number: str,
        case_id: str,
    ) -> NounCaseFormSlot | None:
        record = self.matrix.get(noun_id, case_id, number, NON_POSSESSIVE_MODE, None)
        return _slot_from_record(record)

    def _possessive_slot(
        self,
        noun_id: str,
        possessed_number: str,
        case_id: str,
        person: str,
    ) -> NounCaseFormSlot | None:
        record = self.matrix.get(noun_id, case_id, possessed_number, POSSESSIVE_MODE, person)
        return _slot_from_record(record)


def _slot_from_record(record: NounFormRecord | None) -> NounCaseFormSlot | None:
    if record is None or not record.available or not record.answer:
        return None
    return NounCaseFormSlot(value=record.answer, accepted_variants=tuple(record.accepted_variants))


def load_noun_case_database(path=DEFAULT_NOUN_CASE_DATABASE_PATH) -> NounCaseDatabase:
    return _load_database(path)


def load_noun_possessive_database(path=DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH) -> NounPossessiveDatabase:
    return _load_possessive_database(path)


def list_nouns() -> list[NounCaseEntry]:
    return NounCasePracticeEngine().list_nouns()


def get_noun(noun_id: str) -> NounCaseEntry:
    return NounCasePracticeEngine().get_noun(noun_id)


def normalize_answer(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip()).lower()


def get_correct_form(
    selection: NounCasePracticeSelection,
) -> NounCaseFormSlot | tuple[NounCaseFormSlot, NounCaseFormSlot] | None:
    return NounCasePracticeEngine().get_correct_form(selection)


def is_selection_valid(selection: NounCasePracticeSelection) -> bool:
    return NounCasePracticeEngine().is_selection_valid(selection)


def grade_answer(user_answer: str, correct_form_or_slot: str | NounCaseFormSlot | None) -> NounCaseGradeResult:
    return NounCasePracticeEngine().grade_answer(user_answer, correct_form_or_slot)


def option_label(kind: str, value: str) -> str:
    if kind == "case":
        return CASE_LABELS.get(value, value)
    if kind == "number":
        return NUMBER_LABELS.get(value, value)
    if kind == "possessive":
        return POSSESSIVE_MODE_LABELS.get(value, value)
    if kind == "person":
        return PERSON_LABELS.get(value, value)
    return value


def _normalize_possessive_mode(mode: str | None) -> str:
    return POSSESSIVE_MODE if mode == POSSESSIVE_MODE else NON_POSSESSIVE_MODE


def _normalize_persons(persons: list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
    if not persons:
        return ()
    selected: list[str] = []
    for person in persons:
        if person in PERSON_ORDER and person not in selected:
            selected.append(person)
    return tuple(selected)
