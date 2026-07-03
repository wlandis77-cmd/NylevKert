from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.models import Course, LESSON_TYPES
from app.core.spine import CourseSpine, VALID_CEFR_LEVELS, VALID_SPINE_STATUSES, VALID_SPINE_UNIT_TYPES


@dataclass(frozen=True)
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_playable_course(course: Course) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    if not course.units:
        errors.append("Playable course must contain at least one unit.")
    for unit in course.units:
        if not unit.lessons:
            errors.append(f"{unit.id}: playable unit must contain at least one lesson.")
        if not unit.unit_test.questions:
            warnings.append(f"{unit.id}: unit test has no objective questions.")
        if unit.status == "draft_playable":
            _validate_draft_playable_unit(unit, errors)
        for lesson in unit.lessons:
            prefix = f"{unit.id}/{lesson.id}"
            list_fields: dict[str, Any] = {
                "grammar_examples": lesson.grammar_examples,
                "vocabulary": lesson.vocabulary,
                "reading_items": lesson.reading_items,
                "listening_items": lesson.listening_items,
                "writing_prompts": lesson.writing_prompts,
                "speaking_prompts": lesson.speaking_prompts,
                "quiz": lesson.quiz,
            }
            for field_name, value in list_fields.items():
                if not isinstance(value, list):
                    errors.append(f"{prefix}: {field_name} must be a list.")
            if lesson.lesson_type not in LESSON_TYPES:
                errors.append(f"{prefix}: unsupported lesson_type {lesson.lesson_type}.")
            if not lesson.available_activity_types():
                warnings.append(f"{prefix}: lesson has no activities.")
    return ValidationReport(errors=errors, warnings=warnings)


def _validate_draft_playable_unit(unit: Any, errors: list[str]) -> None:
    prefix = unit.id
    if len(unit.lessons) != 7 or unit.unit_test.lesson_number != 8:
        errors.append(f"{prefix}: draft playable units must contain 7 study lessons plus Lesson 8 Unit Test.")
    expected_types = ["grammar", "vocabulary", "reading", "listening", "writing", "speaking", "mixed_review"]
    actual_types = [lesson.lesson_type for lesson in unit.lessons]
    if actual_types != expected_types:
        errors.append(f"{prefix}: draft playable lesson types do not match the standard unit structure.")
    vocab_count = len(unit.lessons[1].vocabulary) if len(unit.lessons) > 1 else 0
    if unit.target_lemma_count and vocab_count != unit.target_lemma_count:
        errors.append(f"{prefix}: target_lemma_count is {unit.target_lemma_count}, but {vocab_count} target lemmas were imported.")
    if unit.unit_test.passing_score != 90:
        errors.append(f"{prefix}: unit test passing_score must be 90.")
    if unit.unit_test.difficulty_target != 8:
        errors.append(f"{prefix}: unit test difficulty_target must be 8.")
    if unit.placeholder:
        errors.append(f"{prefix}: draft playable units must not be marked placeholder.")
    if unit.content_source != "user_curated":
        errors.append(f"{prefix}: draft playable units should retain content_source user_curated.")


def validate_playable_course_data(data: dict[str, Any]) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    units = data.get("units", [])
    if not isinstance(units, list) or not units:
        errors.append("Playable course data must contain at least one unit.")
        return ValidationReport(errors=errors, warnings=warnings)
    for unit in units:
        lessons = unit.get("lessons", []) if isinstance(unit, dict) else []
        unit_id = unit.get("id", "unknown_unit") if isinstance(unit, dict) else "unknown_unit"
        if not isinstance(lessons, list) or not lessons:
            errors.append(f"{unit_id}: playable unit must contain at least one lesson.")
            continue
        for lesson in lessons:
            if not isinstance(lesson, dict):
                errors.append(f"{unit_id}: lesson entry must be an object.")
                continue
            lesson_id = lesson.get("id", "unknown_lesson")
            for field_name in ["vocabulary", "reading_items", "listening_items", "writing_prompts", "speaking_prompts", "quiz"]:
                value = lesson.get(field_name, [])
                if not isinstance(value, list):
                    errors.append(f"{unit_id}/{lesson_id}: {field_name} must be a list.")
            lesson_type = str(lesson.get("lesson_type", ""))
            if lesson_type and lesson_type not in LESSON_TYPES:
                errors.append(f"{unit_id}/{lesson_id}: unsupported lesson_type {lesson_type}.")
            has_activity = any(
                lesson.get(field_name)
                for field_name in [
                    "vocabulary",
                    "reading_items",
                    "listening_items",
                    "writing_prompts",
                    "speaking_prompts",
                    "quiz",
                ]
            ) or bool(
                lesson.get("grammar_explanation")
                or lesson.get("grammar_blocks")
                or lesson.get("grammar_examples")
                or lesson.get("mini_check")
            )
            if not has_activity:
                warnings.append(f"{unit_id}/{lesson_id}: lesson has no activities.")
    return ValidationReport(errors=errors, warnings=warnings)


EXPECTED_SPINE_UNITS = 168
EXPECTED_SPINE_TARGET_LEMMAS = 5000


def validate_course_spine(
    spine: CourseSpine,
    expected_units: int = EXPECTED_SPINE_UNITS,
    expected_lemmas: int = EXPECTED_SPINE_TARGET_LEMMAS,
) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    if len(spine.units) != expected_units:
        errors.append(f"Expected {expected_units} spine units, found {len(spine.units)}.")
    numbers = [unit.unit_number for unit in spine.units]
    if numbers != list(range(1, expected_units + 1)):
        errors.append(f"Spine unit numbers must be contiguous from 1 to {expected_units}.")
    total_lemmas = sum(unit.target_lemma_count for unit in spine.units)
    if total_lemmas != expected_lemmas:
        errors.append(f"Expected {expected_lemmas} target lemmas, found {total_lemmas}.")
    if spine.total_target_lemmas and spine.total_target_lemmas != expected_lemmas:
        errors.append(f"Spine metadata total_target_lemmas should be {expected_lemmas}, found {spine.total_target_lemmas}.")
    lesson_count = int(spine.normal_unit_structure.get("lesson_count", 0) or 0)
    if lesson_count and lesson_count != 8:
        warnings.append("Normal full unit structure should target 8 major sections including the unit test.")
    for unit in spine.units:
        prefix = f"unit {unit.unit_number}"
        if unit.cefr_level not in VALID_CEFR_LEVELS:
            errors.append(f"{prefix}: invalid CEFR level {unit.cefr_level}.")
        if unit.unit_type not in VALID_SPINE_UNIT_TYPES:
            errors.append(f"{prefix}: invalid unit_type {unit.unit_type}.")
        if not unit.spine_id:
            errors.append(f"{prefix}: spine_id is required.")
        if unit.status not in VALID_SPINE_STATUSES:
            errors.append(f"{prefix}: invalid status {unit.status}.")
        if not unit.grammar_concepts:
            errors.append(f"{prefix}: at least one grammar concept is required.")
        if not unit.grammar_outcome:
            errors.append(f"{prefix}: grammar_outcome is required.")
        if not unit.functional_vocabulary_frame:
            errors.append(f"{prefix}: functional_vocabulary_frame is required.")
        if unit.target_lemma_count <= 0:
            errors.append(f"{prefix}: target_lemma_count must be positive.")
        if unit.unit_test_target_question_count <= 0:
            errors.append(f"{prefix}: unit_test_target_question_count must be positive.")
        if unit.unit_test_passing_score <= 0:
            errors.append(f"{prefix}: unit_test_passing_score must be positive.")
        if unit.unit_test_target_question_count != 25:
            warnings.append(f"{prefix}: future target unit test count should be 25.")
        if unit.unit_test_passing_score != 90:
            warnings.append(f"{prefix}: future target passing score should be 90%.")
    return ValidationReport(errors=errors, warnings=warnings)
