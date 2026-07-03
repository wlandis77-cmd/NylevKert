from app.core.noun_case_database import CASE_ORDER, EXPECTED_SELECTED_NOUNS
from app.core.noun_case_database_validation import validate_noun_case_database
from app.core.noun_case_practice import (
    BOTH_MODE,
    NON_POSSESSIVE_MODE,
    POSSESSIVE_MODE,
    NounCasePracticeEngine,
    NounCasePracticeSelection,
    SINGULAR_MODE,
)
from app.core.noun_possessive_database import PERSON_ORDER


def test_noun_case_database_validation_passes():
    report = validate_noun_case_database(
        "data_static/hungarian/nouns/nyelvkert_selected_31_hungarian_noun_cases.json"
    )

    assert report.ok
    assert report.noun_count == len(EXPECTED_SELECTED_NOUNS)


def test_engine_lists_selected_nouns():
    engine = NounCasePracticeEngine()

    assert [noun.lemma for noun in engine.list_nouns()] == EXPECTED_SELECTED_NOUNS


def test_haz_inessive_forms():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")

    singular = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode="singular")
    )
    plural = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode="plural")
    )

    assert singular.value == "házban"
    assert plural.value == "házakban"


def test_haz_instrumental_forms():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")

    singular = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="instrumental", number_mode="singular")
    )
    plural = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="instrumental", number_mode="plural")
    )

    assert singular.value == "házzal"
    assert plural.value == "házakkal"


def test_anya_dative_forms():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("anya")

    singular = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="dative", number_mode="singular")
    )
    plural = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="dative", number_mode="plural")
    )

    assert singular.value == "anyának"
    assert plural.value == "anyáknak"


def test_konyv_inessive_forms():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("könyv")

    singular = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode="singular")
    )
    plural = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode="plural")
    )

    assert singular.value == "könyvben"
    assert plural.value == "könyvekben"


def test_gyumolcs_instrumental_singular():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("gyümölcs")
    slot = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="instrumental", number_mode="singular")
    )

    assert slot.value == "gyümölccsel"


def test_tukor_nominative_plural():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("tükör")
    slot = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="nominative", number_mode="plural")
    )

    assert slot.value == "tükrök"


def test_sor_beer_forms():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("sör")

    singular = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode="singular")
    )
    plural = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode="plural")
    )

    assert noun.english_gloss == "beer"
    assert singular.value == "sörben"
    assert plural.value == "sörökben"


def test_accent_sensitive_grading():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")
    slot = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode="singular")
    )

    assert engine.grade_answer("hazban", slot).correct is False


def test_whitespace_insensitive_grading():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")
    slot = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode="singular")
    )

    assert engine.grade_answer(" házban ", slot).correct is True


def test_essive_modal_is_unavailable_and_not_practiced():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")

    assert engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="essive_modal", number_mode=SINGULAR_MODE)
    ) is None
    assert "essive_modal" not in engine.get_valid_cases(number_mode=SINGULAR_MODE)
    assert engine.random_selection(case_id="essive_modal") is None


def test_both_mode_requires_singular_and_plural_forms():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")

    assert BOTH_MODE in engine.get_valid_number_modes(noun.noun_id, "inessive")
    assert engine.is_selection_valid(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode=BOTH_MODE)
    )
    assert BOTH_MODE not in engine.get_valid_number_modes(noun.noun_id, "essive_modal")
    assert not engine.is_selection_valid(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="essive_modal", number_mode=BOTH_MODE)
    )


def test_random_selection_returns_only_valid_selections():
    engine = NounCasePracticeEngine()

    for _ in range(50):
        selection = engine.random_selection()
        assert selection is not None
        assert engine.is_selection_valid(selection)


def test_every_noun_generates_a_valid_random_card():
    engine = NounCasePracticeEngine()

    for noun in engine.list_nouns():
        selection = engine.random_selection(noun_id=noun.noun_id)
        assert selection is not None, noun.lemma
        assert engine.is_selection_valid(selection)


def test_every_available_case_generates_a_valid_random_card():
    engine = NounCasePracticeEngine()
    valid_cases = engine.get_valid_cases()

    assert len(valid_cases) == len(CASE_ORDER) - 1  # essive_modal excluded
    assert "essive_modal" not in valid_cases
    for case_id in valid_cases:
        selection = engine.random_selection(case_id=case_id)
        assert selection is not None, case_id
        assert selection.case_id == case_id
        assert engine.is_selection_valid(selection)


def test_non_possessive_both_mode_returns_two_answers():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")

    forms = engine.get_correct_form(
        NounCasePracticeSelection(noun_id=noun.noun_id, case_id="inessive", number_mode=BOTH_MODE)
    )

    assert isinstance(forms, tuple)
    assert forms[0].value == "házban"
    assert forms[1].value == "házakban"


def test_no_generated_card_has_null_or_empty_answer():
    engine = NounCasePracticeEngine()

    for _ in range(100):
        for mode, persons in ((NON_POSSESSIVE_MODE, None), (POSSESSIVE_MODE, list(PERSON_ORDER))):
            selection = engine.random_selection(possessive_mode=mode, selected_persons=persons)
            assert selection is not None
            correct = engine.get_correct_form(selection)
            slots = correct if isinstance(correct, tuple) else (correct,)
            for slot in slots:
                assert slot is not None
                assert slot.value.strip()
