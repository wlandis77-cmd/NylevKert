from app.core.noun_case_practice import (
    BOTH_MODE,
    NON_POSSESSIVE_MODE,
    POSSESSIVE_MODE,
    SINGULAR_MODE,
    NounCasePracticeEngine,
    NounCasePracticeSelection,
)
from app.core.noun_possessive_database import EXPECTED_SELECTED_NOUNS, PERSON_ORDER
from app.core.noun_possessive_database_validation import validate_noun_possessive_database


def test_noun_possessive_database_validation_passes():
    report = validate_noun_possessive_database(
        "data_static/hungarian/nouns/nyelvkert_selected_31_hungarian_noun_possessive_bases.json"
    )

    assert report.ok
    assert report.noun_count == len(EXPECTED_SELECTED_NOUNS)


def test_possessive_nominative_forms():
    engine = NounCasePracticeEngine()

    assert _possessive_value(engine, "ház", "nominative", "singular") == "házam"
    assert _possessive_value(engine, "ház", "nominative", "plural") == "házaim"
    assert _possessive_value(engine, "könyv", "nominative", "singular") == "könyvem"
    assert _possessive_value(engine, "sör", "nominative", "singular") == "söröm"
    assert _possessive_value(engine, "sör", "nominative", "plural") == "söreim"


def test_possessive_inessive_forms():
    engine = NounCasePracticeEngine()

    assert _possessive_value(engine, "ház", "inessive", "singular") == "házamban"
    assert _possessive_value(engine, "ház", "inessive", "plural") == "házaimban"
    assert _possessive_value(engine, "könyv", "inessive", "singular") == "könyvemben"
    assert _possessive_value(engine, "sör", "inessive", "singular") == "sörömben"
    assert _possessive_value(engine, "sör", "inessive", "plural") == "söreimben"


def test_possessive_instrumental_forms():
    engine = NounCasePracticeEngine()

    assert _possessive_value(engine, "ház", "instrumental", "singular") == "házammal"
    assert _possessive_value(engine, "ház", "instrumental", "plural") == "házaimmal"
    assert _possessive_value(engine, "könyv", "instrumental", "singular") == "könyvemmel"
    assert _possessive_value(engine, "sör", "instrumental", "singular") == "sörömmel"
    assert _possessive_value(engine, "sör", "instrumental", "plural") == "söreimmel"


def test_possessive_accusative_forms():
    engine = NounCasePracticeEngine()

    assert _possessive_value(engine, "ház", "accusative", "singular") == "házamat"
    assert _possessive_value(engine, "könyv", "accusative", "singular") == "könyvemet"
    assert _possessive_value(engine, "sör", "accusative", "singular") == "sörömet"


def test_person_selector_is_ignored_in_non_possessive_mode():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")
    slot = engine.get_correct_form(
        NounCasePracticeSelection(
            noun_id=noun.noun_id,
            case_id="inessive",
            number_mode=SINGULAR_MODE,
            possessive_mode=NON_POSSESSIVE_MODE,
            selected_persons=("1sg", "2sg"),
            active_person="2sg",
        )
    )

    assert slot.value == "házban"


def test_possessive_mode_requires_at_least_one_person():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")
    selection = NounCasePracticeSelection(
        noun_id=noun.noun_id,
        case_id="nominative",
        number_mode=SINGULAR_MODE,
        possessive_mode=POSSESSIVE_MODE,
        selected_persons=(),
    )

    assert engine.get_correct_form(selection) is None
    assert engine.random_selection(possessive_mode=POSSESSIVE_MODE, selected_persons=()) is None


def test_multiple_selected_persons_are_honored_by_random_selection():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("sör")

    selection = engine.random_selection(
        noun_id=noun.noun_id,
        case_id="nominative",
        number_mode=SINGULAR_MODE,
        possessive_mode=POSSESSIVE_MODE,
        selected_persons=("1sg", "2sg"),
    )

    assert selection is not None
    assert selection.active_person in {"1sg", "2sg"}


def test_both_mode_returns_two_possessive_forms():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("sör")

    slots = engine.get_correct_form(
        NounCasePracticeSelection(
            noun_id=noun.noun_id,
            case_id="inessive",
            number_mode=BOTH_MODE,
            possessive_mode=POSSESSIVE_MODE,
            selected_persons=("1sg",),
            active_person="1sg",
        )
    )

    assert isinstance(slots, tuple)
    assert slots[0].value == "sörömben"
    assert slots[1].value == "söreimben"


def test_every_selected_noun_resolves_possessive_case_forms():
    # Regression guard for the previous "too limited" build: every selected noun
    # must resolve possessive case forms, not only ház / könyv / sör.
    engine = NounCasePracticeEngine()

    assert _possessive_value(engine, "nap", "inessive", "singular") == "napomban"
    assert _possessive_value(engine, "város", "instrumental", "plural") == "városaimmal"
    assert _possessive_value(engine, "tükör", "inessive", "singular") == "tükrömben"
    assert _possessive_value(engine, "gyümölcs", "superessive", "singular") == "gyümölcsömön"
    assert _possessive_value(engine, "idő", "inessive", "singular", "3sg") == "idejében"


def test_essive_modal_possessive_forms_are_unavailable_and_not_practiced():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("ház")
    selection = NounCasePracticeSelection(
        noun_id=noun.noun_id,
        case_id="essive_modal",
        number_mode=SINGULAR_MODE,
        possessive_mode=POSSESSIVE_MODE,
        selected_persons=("1sg",),
        active_person="1sg",
    )

    assert engine.get_correct_form(selection) is None
    assert not engine.is_selection_valid(selection)
    assert "essive_modal" not in engine.get_valid_cases(
        possessive_mode=POSSESSIVE_MODE, selected_persons=("1sg",)
    )
    assert engine.random_selection(
        case_id="essive_modal", possessive_mode=POSSESSIVE_MODE, selected_persons=("1sg",)
    ) is None


def test_all_six_persons_produce_valid_cards_for_every_noun():
    engine = NounCasePracticeEngine()

    for noun in engine.list_nouns():
        for person in PERSON_ORDER:
            selection = engine.random_selection(
                noun_id=noun.noun_id,
                possessive_mode=POSSESSIVE_MODE,
                selected_persons=(person,),
            )
            assert selection is not None, (noun.lemma, person)
            assert selection.active_person == person
            assert engine.is_selection_valid(selection)


def test_both_mode_returns_two_valid_possessive_answers_for_every_noun():
    engine = NounCasePracticeEngine()

    for noun in engine.list_nouns():
        forms = engine.get_correct_form(
            NounCasePracticeSelection(
                noun_id=noun.noun_id,
                case_id="inessive",
                number_mode=BOTH_MODE,
                possessive_mode=POSSESSIVE_MODE,
                selected_persons=("3pl",),
                active_person="3pl",
            )
        )
        assert isinstance(forms, tuple)
        assert len(forms) == 2
        assert all(slot is not None and slot.value.strip() for slot in forms)


def test_possessive_grading_remains_accent_sensitive_and_whitespace_insensitive():
    engine = NounCasePracticeEngine()
    noun = engine.get_noun("sör")
    slot = engine.get_correct_form(
        NounCasePracticeSelection(
            noun_id=noun.noun_id,
            case_id="inessive",
            number_mode=SINGULAR_MODE,
            possessive_mode=POSSESSIVE_MODE,
            selected_persons=("1sg",),
            active_person="1sg",
        )
    )

    assert engine.grade_answer("soromben", slot).correct is False
    assert engine.grade_answer(" sörömben ", slot).correct is True


def _possessive_value(
    engine: NounCasePracticeEngine,
    noun_id: str,
    case_id: str,
    number_mode: str,
    person: str = "1sg",
) -> str:
    noun = engine.get_noun(noun_id)
    slot = engine.get_correct_form(
        NounCasePracticeSelection(
            noun_id=noun.noun_id,
            case_id=case_id,
            number_mode=number_mode,
            possessive_mode=POSSESSIVE_MODE,
            selected_persons=(person,),
            active_person=person,
        )
    )
    assert slot is not None
    return slot.value
