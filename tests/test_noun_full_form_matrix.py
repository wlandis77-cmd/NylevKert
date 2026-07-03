from app.core.noun_case_database import CASE_ORDER, EXPECTED_SELECTED_NOUNS
from app.core.noun_full_form_matrix import (
    NON_POSSESSIVE,
    NUMBER_VALUES,
    POSSESSIVE,
    build_full_form_matrix,
    load_full_form_matrix,
)
from app.core.noun_full_form_matrix_validation import (
    KNOWN_FIXTURES,
    validate_noun_full_form_matrix,
)
from app.core.noun_possessive_database import PERSON_ORDER, POSSESSED_NUMBER_ORDER

UNAVAILABLE_CASES = {"essive_modal"}
SUPPORTED_CASES = [case_id for case_id in CASE_ORDER if case_id not in UNAVAILABLE_CASES]


def _lemma_to_noun_id(matrix):
    mapping = {}
    for record in matrix.all_records():
        mapping.setdefault(record.lemma, record.noun_id)
    return mapping


def test_validation_passes_with_full_coverage():
    report = validate_noun_full_form_matrix()

    assert report.ok, report.errors
    assert report.noun_count == len(EXPECTED_SELECTED_NOUNS)
    assert report.missing_combination_count == 0
    assert report.duplicate_count == 0
    assert report.empty_answer_count == 0


def test_materialised_matrix_matches_fresh_build():
    materialised = {
        record.key: (record.answer, record.available)
        for record in load_full_form_matrix().all_records()
    }
    fresh = {
        record.key: (record.answer, record.available)
        for record in build_full_form_matrix().all_records()
    }

    assert materialised == fresh


def test_matrix_contains_all_31_nouns():
    matrix = build_full_form_matrix()

    lemmas = []
    for record in matrix.all_records():
        if record.lemma not in lemmas:
            lemmas.append(record.lemma)

    assert lemmas == EXPECTED_SELECTED_NOUNS
    assert len(matrix.list_noun_ids()) == 31


def test_every_non_possessive_supported_case_has_singular_and_plural():
    matrix = build_full_form_matrix()

    for noun_id in matrix.list_noun_ids():
        for case_id in SUPPORTED_CASES:
            for number in NUMBER_VALUES:
                record = matrix.get(noun_id, case_id, number, NON_POSSESSIVE, None)
                assert record is not None, (noun_id, case_id, number)
                assert record.available
                assert record.answer and record.answer.strip()


def test_every_possessive_supported_case_has_all_persons_and_numbers():
    matrix = build_full_form_matrix()

    for noun_id in matrix.list_noun_ids():
        for case_id in SUPPORTED_CASES:
            for number in POSSESSED_NUMBER_ORDER:
                for person in PERSON_ORDER:
                    record = matrix.get(noun_id, case_id, number, POSSESSIVE, person)
                    assert record is not None, (noun_id, case_id, number, person)
                    assert record.available
                    assert record.answer and record.answer.strip()


def test_no_available_record_has_null_or_empty_answer():
    matrix = build_full_form_matrix()

    for record in matrix.available_records():
        assert record.answer is not None
        assert record.answer.strip()


def test_unavailable_records_are_essive_modal_and_null():
    matrix = build_full_form_matrix()

    for record in matrix.all_records():
        if not record.available:
            assert record.case_id in UNAVAILABLE_CASES
            assert record.answer is None


def test_essive_modal_is_never_available():
    matrix = build_full_form_matrix()

    essive_modal = [r for r in matrix.all_records() if r.case_id == "essive_modal"]
    assert essive_modal  # rows still represented
    assert all(not record.available for record in essive_modal)


def test_known_fixture_forms_match():
    matrix = build_full_form_matrix()
    lemma_to_noun_id = _lemma_to_noun_id(matrix)

    for lemma, number, mode, person, case_id, expected in KNOWN_FIXTURES:
        record = matrix.get(lemma_to_noun_id[lemma], case_id, number, mode, person)
        assert record is not None, (lemma, case_id)
        assert record.answer == expected


def test_available_form_counts():
    matrix = build_full_form_matrix()
    available = matrix.available_records()

    non_possessive = sum(1 for r in available if r.possessive_mode == NON_POSSESSIVE)
    possessive = sum(1 for r in available if r.possessive_mode == POSSESSIVE)

    nouns = len(EXPECTED_SELECTED_NOUNS)
    supported = len(SUPPORTED_CASES)
    assert non_possessive == nouns * len(NUMBER_VALUES) * supported
    assert possessive == nouns * len(POSSESSED_NUMBER_ORDER) * len(PERSON_ORDER) * supported


def test_no_duplicate_rows():
    matrix = build_full_form_matrix()

    keys = [record.key for record in matrix.all_records()]
    assert len(keys) == len(set(keys))
