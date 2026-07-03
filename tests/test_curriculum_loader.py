import pytest

from app.core.curriculum_loader import CurriculumLoader
from app.core.models import CurriculumValidationError, parse_course, parse_writing_prompt
from tests.unit_packet_helpers import make_ai_rubric_writing_prompt, make_valid_packet


def load_units():
    return CurriculumLoader("curriculum").load("hungarian").units


def test_playable_units_load_as_draft_playable():
    course = CurriculumLoader("curriculum").load("hungarian")

    assert course.course_id == "hungarian"
    assert course.placeholder_content is False
    assert len(course.units) == 168
    assert all(unit.status == "draft_playable" for unit in course.units)
    assert all(unit.placeholder is False for unit in course.units)
    assert all(unit.content_source == "user_curated" for unit in course.units)


def test_units_use_standard_8_section_structure():
    for unit in load_units():
        assert len(unit.lessons) == 7
        assert [lesson.lesson_number for lesson in unit.lessons] == [1, 2, 3, 4, 5, 6, 7]
        assert [lesson.title for lesson in unit.lessons] == [
            "Grammar",
            "Vocab Sets",
            "Reading Practice",
            "Listening Practice",
            "Writing",
            "Speaking",
            "Mixed Review + Unit Test Prep",
        ]
        assert [lesson.lesson_type for lesson in unit.lessons] == [
            "grammar",
            "vocabulary",
            "reading",
            "listening",
            "writing",
            "speaking",
            "mixed_review",
        ]
        assert unit.unit_test.lesson_number == 8
        assert unit.unit_test.lesson_type == "unit_test"
        assert unit.unit_test.title == "Unit Test"


def test_first_playable_unit_has_30_target_lemmas():
    unit = load_units()[0]

    assert unit.target_lemma_count == 30
    assert len(unit.lessons[1].vocabulary) == 30
    assert not {"Anna", "Peter", "Zsofi", "Gyula", "Nyiri", "Kovacs"} & {
        item.lemma for item in unit.lessons[1].vocabulary
    }


def test_second_playable_unit_has_30_target_lemmas():
    unit = load_units()[1]

    assert unit.target_lemma_count == 30
    assert len(unit.lessons[1].vocabulary) == 30
    assert not {"Anna", "Peter", "Kovacs", "Budapest", "Magyarorszag", "Fo utca"} & {
        item.lemma for item in unit.lessons[1].vocabulary
    }


def test_first_playable_unit_has_4_reading_texts():
    assert len(load_units()[0].lessons[2].reading_items) == 4


def test_second_playable_unit_has_4_reading_texts():
    assert len(load_units()[1].lessons[2].reading_items) == 4


def test_first_playable_unit_has_4_listening_scripts():
    items = load_units()[0].lessons[3].listening_items
    assert len(items) == 4
    assert all(item.tts_ready for item in items)
    assert all(item.audio_file == "" for item in items)


def test_second_playable_unit_has_4_listening_scripts():
    items = load_units()[1].lessons[3].listening_items
    assert len(items) == 4
    assert all(item.tts_ready for item in items)
    assert all(item.audio_file == "" for item in items)


def test_first_playable_unit_has_app_compatible_writing_prompts():
    prompts = load_units()[0].lessons[4].writing_prompts
    assert prompts
    assert all(prompt.accepted_answers or prompt.grading_mode == "ai_rubric" for prompt in prompts)


def test_parse_course_loads_ai_rubric_writing_with_empty_answers():
    packet = make_valid_packet()
    packet["lessons"][4]["writing_prompts"][0] = make_ai_rubric_writing_prompt()
    course = parse_course(
        {
            "course_id": "test_course",
            "language": "Hungarian",
            "target_language": "hu",
            "schema_version": "test",
            "version": "test",
            "placeholder_content": False,
            "units": [packet],
        }
    )

    prompt = course.units[0].lessons[4].writing_prompts[0]

    assert prompt.grading_mode == "ai_rubric"
    assert prompt.accepted_answers == []
    assert prompt.expected_outputs == []


def test_parse_course_allows_empty_unit_list():
    course = parse_course(
        {
            "course_id": "test_course",
            "language": "Hungarian",
            "target_language": "hu",
            "schema_version": "test",
            "version": "test",
            "placeholder_content": False,
            "units": [],
        }
    )

    assert course.units == []


def test_parse_writing_prompt_defaults_ai_grading_from_prompt_type():
    prompt = parse_writing_prompt(make_ai_rubric_writing_prompt(), "test")

    assert prompt.grading_mode == "ai_rubric"
    assert prompt.production_language == "hu"
    assert prompt.show_answer_before_attempt is False


def test_parse_writing_prompt_extracts_rubric_guidance_from_notes():
    prompt = parse_writing_prompt(make_ai_rubric_writing_prompt(), "test")

    assert "answers the prompt" in prompt.ai_grading_rubric
    assert "required grammar" in prompt.grammar_feedback_guidance
    assert "misspelled Hungarian words" in prompt.spelling_feedback_guidance
    assert "AI Grading Rubric:" in prompt.rubric_notes


def test_parse_writing_prompt_exact_match_still_requires_answers():
    prompt = {
        "id": "exact_missing_answers",
        "prompt": "Write the requested form.",
        "production_language": "hu",
        "accepted_answers": [],
        "expected_outputs": [],
    }

    with pytest.raises(CurriculumValidationError):
        parse_writing_prompt(prompt, "test")


def test_second_playable_unit_has_writing_prompts():
    prompts = load_units()[1].lessons[4].writing_prompts

    assert prompts
    assert all(prompt.accepted_answers or prompt.grading_mode == "ai_rubric" for prompt in prompts)


def test_writing_prompts_do_not_show_expected_outputs_before_attempt():
    for unit in load_units():
        for prompt in unit.lessons[4].writing_prompts:
            visible = prompt.prompt.lower()
            assert "expected output" not in visible
            assert "possible output" not in visible
            assert "-> anna kov" not in visible


def test_first_playable_unit_has_app_compatible_speaking_prompts():
    prompts = load_units()[0].lessons[5].speaking_prompts
    assert prompts
    assert all(prompt.target_text for prompt in prompts)


def test_second_playable_unit_has_speaking_prompts():
    prompts = load_units()[1].lessons[5].speaking_prompts

    assert prompts
    assert all(prompt.target_text for prompt in prompts)


def test_first_playable_unit_mini_quiz_has_10_questions():
    assert len(load_units()[0].lessons[6].quiz) == 10


def test_second_playable_unit_mini_quiz_has_10_questions():
    assert len(load_units()[1].lessons[6].quiz) == 10


def test_first_playable_unit_unit_test_has_25_questions():
    unit_test = load_units()[0].unit_test
    assert len(unit_test.questions) == 25
    assert unit_test.actual_questions_count == 25


def test_second_playable_unit_unit_test_has_25_questions():
    unit_test = load_units()[1].unit_test
    assert len(unit_test.questions) == 25
    assert unit_test.actual_questions_count == 25


def test_unit_tests_use_90_passing_score():
    for unit in load_units():
        assert unit.unit_test.passing_score == 90
        assert unit.unit_test.difficulty_target == 8
        assert unit.unit_test.placeholder is False
        assert unit.unit_test.status == "draft_playable"


def test_playable_units_have_spine_alignment_metadata():
    units = load_units()

    for expected_number, unit in enumerate(units, start=1):
        assert unit.unit_number == expected_number
        assert unit.title_hu
        assert unit.title_en or unit.title
        assert unit.grammar_concepts
        assert unit.functional_vocabulary_frame
