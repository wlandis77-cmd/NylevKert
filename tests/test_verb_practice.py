from app.core.verb_conjugation import (
    CONJUGATED_MODE,
    DERIVED_MODE,
    VerbConjugationEngine,
    VerbPracticeSelection,
    map_display_pronoun_to_person,
)
from app.core.verb_database import EXPECTED_SELECTED_VERBS
from app.core.verb_database_validation import validate_verb_database


def test_verb_database_validation_passes():
    report = validate_verb_database("data_static/hungarian/verbs/nyelvkert_selected_30_hungarian_verbs.json")

    assert report.ok
    assert report.verb_count == 30


def test_engine_lists_selected_30_verbs():
    engine = VerbConjugationEngine()

    assert [verb.lemma for verb in engine.list_verbs()] == EXPECTED_SELECTED_VERBS


def test_latom_is_correct_but_latom_without_accent_is_not():
    engine = VerbConjugationEngine()
    verb = engine.get_verb("lát")
    slot = engine.get_correct_form(
        VerbPracticeSelection(
            verb_id=verb.verb_id,
            mode=CONJUGATED_MODE,
            mood="indicative",
            tense="present",
            object_relationship="definite",
            person="1sg",
        )
    )

    assert slot.value == "látom"
    assert engine.grade_answer(" látom ", slot).correct is True
    assert engine.grade_answer("latom", slot).correct is False


def test_intransitive_verb_disables_definite_and_second_object():
    engine = VerbConjugationEngine()
    verb = engine.get_verb("ül")

    assert engine.get_valid_object_relationships(verb.verb_id, "indicative", "present") == ["indefinite"]


def test_second_object_only_allows_first_person_singular():
    engine = VerbConjugationEngine()
    verb = engine.get_verb("lát")

    assert engine.get_valid_persons(
        verb.verb_id,
        CONJUGATED_MODE,
        mood="indicative",
        tense="present",
        object_relationship="second_object",
    ) == ["1sg"]


def test_derived_inflected_infinitive_requires_person():
    engine = VerbConjugationEngine()
    verb = engine.get_verb("lát")

    assert engine.get_valid_persons(verb.verb_id, DERIVED_MODE, form_type="inflected_infinitive") == [
        "1sg",
        "2sg",
        "3sg",
        "1pl",
        "2pl",
        "3pl",
    ]
    assert engine.get_correct_form(
        VerbPracticeSelection(
            verb_id=verb.verb_id,
            mode=DERIVED_MODE,
            form_type="inflected_infinitive",
            person="1sg",
        )
    ).value == "látnom"


def test_formal_pronouns_map_to_third_person():
    assert map_display_pronoun_to_person("Ön") == "3sg"
    assert map_display_pronoun_to_person("Maguk") == "3pl"
