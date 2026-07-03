from __future__ import annotations

import copy

from app.core.unit_packet_models import UnitPacketValidationOptions
from app.core.unit_packet_validation import load_spine_data, validate_unit_packet
from tests.unit_packet_helpers import ROOT, make_ai_rubric_writing_prompt, make_valid_packet


def test_valid_packet_skeleton_passes_validation():
    packet = make_valid_packet()

    report = validate_unit_packet(packet)

    assert report.ok, report.errors
    assert report.stats.unit_id == "unit_003"
    assert report.stats.unit_test_question_count == 25


def test_missing_required_unit_fields_fails_validation():
    packet = make_valid_packet()
    del packet["title"]

    report = validate_unit_packet(packet)

    assert not report.ok
    assert any("title" in error for error in report.errors)


def test_wrong_lesson_order_fails_validation():
    packet = make_valid_packet()
    packet["lessons"][0], packet["lessons"][1] = packet["lessons"][1], packet["lessons"][0]

    report = validate_unit_packet(packet)

    assert not report.ok
    assert any("ordered Lesson 1 through Lesson 7" in error for error in report.errors)


def test_unit_test_inside_lessons_array_fails_validation():
    packet = make_valid_packet()
    packet["lessons"][6] = copy.deepcopy(packet["unit_test"])

    report = validate_unit_packet(packet)

    assert not report.ok
    assert any("Unit Test must be stored separately" in error or "lesson_type" in error for error in report.errors)


def test_unit_test_missing_passing_score_90_fails_validation():
    packet = make_valid_packet()
    packet["unit_test"]["passing_score"] = 80

    report = validate_unit_packet(packet)

    assert not report.ok
    assert any("passing_score" in error for error in report.errors)


def test_writing_prompt_that_exposes_expected_answer_fails_validation():
    packet = make_valid_packet()
    packet["lessons"][4]["writing_prompts"][0]["prompt"] = "Write TEST_OUTPUT_001."

    report = validate_unit_packet(packet)

    assert not report.ok
    assert any("reveal expected answer" in error for error in report.errors)


def test_ai_rubric_writing_prompt_with_empty_answers_passes_validation():
    packet = make_valid_packet()
    packet["lessons"][4]["writing_prompts"][0] = make_ai_rubric_writing_prompt()

    report = validate_unit_packet(packet)

    assert report.ok, report.errors


def test_exact_match_writing_prompt_still_requires_answer_key():
    packet = make_valid_packet()
    prompt = packet["lessons"][4]["writing_prompts"][0]
    prompt["accepted_answers"] = []
    prompt["expected_outputs"] = []

    report = validate_unit_packet(packet)

    assert not report.ok
    assert any("accepted_answers or expected_outputs must exist" in error for error in report.errors)


def test_ai_rubric_writing_rejects_sample_response_fields():
    packet = make_valid_packet()
    prompt = make_ai_rubric_writing_prompt()
    prompt["sample_strong_responses"] = ["Do not include model answers."]
    packet["lessons"][4]["writing_prompts"][0] = prompt

    report = validate_unit_packet(packet)

    assert not report.ok
    assert any("sample_strong_responses" in error for error in report.errors)


def test_multiple_choice_question_with_fewer_than_four_choices_fails_validation():
    packet = make_valid_packet()
    packet["lessons"][6]["quiz"][0]["choices"] = ["a", "b", "c"]

    report = validate_unit_packet(packet)

    assert not report.ok
    assert any("exactly 4 choices" in error for error in report.errors)


def test_unit_vocabulary_count_mismatch_is_error_by_default():
    packet = make_valid_packet()
    packet["unit_vocabulary"] = packet["unit_vocabulary"][:-1]

    report = validate_unit_packet(packet)

    assert not report.ok
    assert any("target_lemma_count" in error for error in report.errors)


def test_unit_vocabulary_count_mismatch_can_be_allowed_as_warning():
    packet = make_valid_packet()
    packet["unit_vocabulary"] = packet["unit_vocabulary"][:-1]
    packet["lessons"][1]["vocabulary"] = packet["lessons"][1]["vocabulary"][:-1]

    report = validate_unit_packet(
        packet,
        options=UnitPacketValidationOptions(allow_count_mismatch=True),
    )

    assert report.ok, report.errors
    assert any("target_lemma_count" in warning for warning in report.warnings)


def test_spine_mismatch_creates_warning():
    packet = make_valid_packet()
    packet["cefr_level"] = "B1"
    spine_data = load_spine_data(ROOT / "curriculum" / "spines" / "hungarian_spine.json")

    report = validate_unit_packet(packet, spine_data=spine_data)

    assert report.ok, report.errors
    assert any("CEFR level" in warning for warning in report.warnings)


def test_strict_mode_turns_spine_mismatch_warning_into_failure():
    packet = make_valid_packet()
    packet["cefr_level"] = "B1"
    spine_data = load_spine_data(ROOT / "curriculum" / "spines" / "hungarian_spine.json")

    report = validate_unit_packet(
        packet,
        spine_data=spine_data,
        options=UnitPacketValidationOptions(strict=True),
    )

    assert not report.ok
    assert not report.errors
    assert any("CEFR level" in warning for warning in report.warnings)
