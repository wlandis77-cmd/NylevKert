from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from app.core.spine import VALID_CEFR_LEVELS
from app.core.unit_packet_models import (
    UnitPacketLoadResult,
    UnitPacketStats,
    UnitPacketValidationOptions,
    UnitPacketValidationReport,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCHEMA_PATH = ROOT / "curriculum" / "schemas" / "nyelvkert_unit_packet.schema.json"
IMPORT_BLOCK_MARKER = "NYELVKERT_IMPORT_JSON"
EXPECTED_LESSON_TYPES = {
    1: "grammar",
    2: "vocabulary",
    3: "reading",
    4: "listening",
    5: "writing",
    6: "speaking",
    7: "mixed_review",
}
QUESTION_TYPES = {
    "multiple_choice",
    "true_false",
    "short_answer",
    "fill_blank",
    "matching",
    "error_correction",
    "guided_production",
    "mini_writing",
}
ANSWER_REVEAL_MARKERS = (
    "expected answer",
    "expected output",
    "possible answer",
    "possible output",
    "accepted answer",
    "accepted output",
    "correct answer",
    "correct output",
    "model answer",
    "model response",
)
AI_RUBRIC_PROMPT_TYPES = {"open_ended_ai_rubric", "open_ended_writing"}
AI_RUBRIC_SECTION_LABELS = (
    "AI Grading Rubric",
    "Grammar Feedback Guidance",
    "Spelling Feedback Guidance",
)
SAMPLE_RESPONSE_FIELDS = {
    "sample_strong_responses",
    "sample_acceptable_responses",
    "sample_weak_responses",
}


class UnitPacketExtractionError(ValueError):
    """Raised when a packet file does not contain parseable unit JSON."""


def load_unit_packet_file(path: Path | str) -> UnitPacketLoadResult:
    packet_path = Path(path)
    if not packet_path.exists():
        raise UnitPacketExtractionError(f"File does not exist: {packet_path}")
    if packet_path.suffix.lower() not in {".json", ".md", ".txt"}:
        raise UnitPacketExtractionError("Unsupported file type. Choose a .md, .txt, or .json unit packet.")
    text = packet_path.read_text(encoding="utf-8-sig")
    if not text.strip():
        raise UnitPacketExtractionError("The selected unit packet file is empty.")
    return load_unit_packet_text(text)


def load_unit_packet_text(text: str) -> UnitPacketLoadResult:
    stripped = text.strip()
    if stripped.startswith("{"):
        try:
            packet = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise UnitPacketExtractionError(f"Invalid JSON packet: {exc}") from exc
        if not isinstance(packet, dict):
            raise UnitPacketExtractionError("Unit packet JSON must be one object.")
        return UnitPacketLoadResult(packet=packet, extracted_from_block=False)

    marker_index = stripped.find(IMPORT_BLOCK_MARKER)
    if marker_index == -1:
        raise UnitPacketExtractionError(f"Could not find a {IMPORT_BLOCK_MARKER} block.")
    object_start = stripped.find("{", marker_index)
    if object_start == -1:
        raise UnitPacketExtractionError(f"{IMPORT_BLOCK_MARKER} block does not contain a JSON object.")
    json_text = _extract_balanced_json_object(stripped, object_start)
    try:
        packet = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise UnitPacketExtractionError(f"Invalid JSON inside {IMPORT_BLOCK_MARKER}: {exc}") from exc
    if not isinstance(packet, dict):
        raise UnitPacketExtractionError("Unit packet JSON must be one object.")
    return UnitPacketLoadResult(packet=packet, extracted_from_block=True)


def validate_unit_packet_file(
    path: Path | str,
    *,
    spine_data: dict[str, Any] | None = None,
    schema_path: Path | str = DEFAULT_SCHEMA_PATH,
    options: UnitPacketValidationOptions | None = None,
) -> UnitPacketValidationReport:
    load_result = load_unit_packet_file(path)
    return validate_unit_packet(
        load_result.packet,
        spine_data=spine_data,
        schema_path=schema_path,
        options=options,
    )


def validate_unit_packet(
    packet: dict[str, Any],
    *,
    spine_data: dict[str, Any] | None = None,
    schema_path: Path | str = DEFAULT_SCHEMA_PATH,
    options: UnitPacketValidationOptions | None = None,
) -> UnitPacketValidationReport:
    options = options or UnitPacketValidationOptions()
    errors = validate_unit_packet_schema(packet, schema_path=schema_path)
    warnings: list[str] = []
    stats = collect_unit_packet_stats(packet)
    if isinstance(packet, dict):
        _validate_unit_semantics(packet, errors, warnings, options)
        if spine_data is not None:
            _validate_spine_alignment(packet, spine_data, errors, warnings)
    return UnitPacketValidationReport(errors=errors, warnings=warnings, stats=stats, strict=options.strict)


def validate_unit_packet_schema(
    packet: dict[str, Any],
    *,
    schema_path: Path | str = DEFAULT_SCHEMA_PATH,
) -> list[str]:
    schema = json.loads(Path(schema_path).read_text(encoding="utf-8"))
    try:
        import jsonschema  # type: ignore
    except Exception:
        return _fallback_schema_errors(packet, schema)

    validator = jsonschema.Draft202012Validator(schema)
    return [
        f"schema {'.'.join(str(part) for part in error.absolute_path) or '$'}: {error.message}"
        for error in sorted(validator.iter_errors(packet), key=lambda item: list(item.absolute_path))
    ]


def load_spine_data(path: Path | str) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def collect_unit_packet_stats(packet: dict[str, Any]) -> UnitPacketStats:
    lessons = packet.get("lessons", []) if isinstance(packet, dict) else []
    lesson_3 = _lesson_by_number(packet, 3)
    lesson_4 = _lesson_by_number(packet, 4)
    lesson_5 = _lesson_by_number(packet, 5)
    lesson_6 = _lesson_by_number(packet, 6)
    lesson_7 = _lesson_by_number(packet, 7)
    unit_test = packet.get("unit_test", {}) if isinstance(packet, dict) else {}
    return UnitPacketStats(
        unit_id=str(packet.get("id", "")) if isinstance(packet, dict) else "",
        unit_number=_as_int(packet.get("unit_number", 0)) if isinstance(packet, dict) else 0,
        title=str(packet.get("title", "")) if isinstance(packet, dict) else "",
        title_hu=str(packet.get("title_hu", packet.get("title", ""))) if isinstance(packet, dict) else "",
        title_en=str(packet.get("title_en", "")) if isinstance(packet, dict) else "",
        cefr_level=str(packet.get("cefr_level", "")) if isinstance(packet, dict) else "",
        status=str(packet.get("status", "")) if isinstance(packet, dict) else "",
        target_lemma_count=_as_int(packet.get("target_lemma_count", 0)) if isinstance(packet, dict) else 0,
        actual_target_lemma_count=len(packet.get("unit_vocabulary", [])) if isinstance(packet.get("unit_vocabulary"), list) else 0,
        reading_count=len(lesson_3.get("reading_items", [])) if isinstance(lesson_3, dict) else 0,
        listening_count=len(lesson_4.get("listening_items", [])) if isinstance(lesson_4, dict) else 0,
        writing_prompt_count=len(lesson_5.get("writing_prompts", [])) if isinstance(lesson_5, dict) else 0,
        speaking_prompt_count=len(lesson_6.get("speaking_prompts", [])) if isinstance(lesson_6, dict) else 0,
        mini_quiz_count=len(lesson_7.get("quiz", [])) if isinstance(lesson_7, dict) else 0,
        unit_test_question_count=len(unit_test.get("questions", [])) if isinstance(unit_test.get("questions"), list) else 0,
    )


def _validate_unit_semantics(
    packet: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    unit_id = str(packet.get("id", ""))
    unit_number = _as_int(packet.get("unit_number", 0))
    number = _as_int(packet.get("number", 0))
    expected_id = f"unit_{unit_number:03d}" if unit_number else ""

    if unit_id != expected_id:
        errors.append(f"Unit id must match unit number convention {expected_id}; found {unit_id or '<missing>'}.")
    if unit_number != number:
        errors.append(f"{unit_id or 'unit'}: unit_number and number must agree.")
    if packet.get("cefr_level") not in VALID_CEFR_LEVELS:
        errors.append(f"{unit_id or 'unit'}: cefr_level must be one of {sorted(VALID_CEFR_LEVELS)}.")
    if packet.get("status") != "draft_playable":
        errors.append(f"{unit_id or 'unit'}: status must be draft_playable.")
    if packet.get("placeholder") is not False:
        errors.append(f"{unit_id or 'unit'}: placeholder must be false.")
    if packet.get("content_source") != "user_curated":
        errors.append(f"{unit_id or 'unit'}: content_source must be user_curated.")
    if _as_int(packet.get("target_lemma_count", 0)) <= 0:
        errors.append(f"{unit_id or 'unit'}: target_lemma_count must be positive.")
    if packet.get("all_lessons_available") is not True:
        errors.append(f"{unit_id or 'unit'}: all_lessons_available must be true.")
    if packet.get("unit_test_locked_until_ready") is not True:
        errors.append(f"{unit_id or 'unit'}: unit_test_locked_until_ready must be true.")

    unit_test = packet.get("unit_test")
    if isinstance(unit_test, dict) and packet.get("unit_test_lesson_id") != unit_test.get("id"):
        errors.append(f"{unit_id or 'unit'}: unit_test_lesson_id must match unit_test.id.")

    _validate_lessons(packet, errors, warnings, options)
    _validate_vocabulary(packet, errors, warnings, options)
    _validate_reading(packet, errors, warnings, options)
    _validate_listening(packet, errors, warnings, options)
    _validate_writing(packet, errors, warnings, options)
    _validate_speaking(packet, errors, warnings, options)
    _validate_mixed_review(packet, errors, warnings, options)
    _validate_unit_test(packet, errors, warnings, options)


def _validate_lessons(
    packet: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    unit_id = str(packet.get("id", ""))
    lessons = packet.get("lessons", [])
    if not isinstance(lessons, list):
        errors.append(f"{unit_id or 'unit'}: lessons must be a list.")
        return
    if len(lessons) != 7:
        message = f"{unit_id or 'unit'}: packet must contain exactly 7 study lessons plus a separate unit_test."
        _error_or_warning(errors, warnings, message, options.allow_draft_incomplete)
    lesson_numbers = [_as_int(lesson.get("lesson_number", 0)) for lesson in lessons if isinstance(lesson, dict)]
    if not options.allow_draft_incomplete and lesson_numbers != list(range(1, 8)):
        errors.append(f"{unit_id or 'unit'}: lessons must be ordered Lesson 1 through Lesson 7.")

    for index, lesson in enumerate(lessons):
        if not isinstance(lesson, dict):
            errors.append(f"{unit_id or 'unit'}: lessons[{index}] must be an object.")
            continue
        lesson_id = str(lesson.get("id", f"lessons[{index}]"))
        lesson_number = _as_int(lesson.get("lesson_number", 0))
        lesson_type = str(lesson.get("lesson_type", ""))
        expected_type = EXPECTED_LESSON_TYPES.get(lesson_number)
        if lesson_number == 8 or lesson_type == "unit_test":
            errors.append(f"{unit_id}/{lesson_id}: Unit Test must be stored separately as unit_test, not in lessons.")
        if expected_type and lesson_type != expected_type:
            errors.append(f"{unit_id}/{lesson_id}: Lesson {lesson_number} must have lesson_type {expected_type}.")
        if lesson_number and _as_int(lesson.get("sequence_order", 0)) != lesson_number:
            errors.append(f"{unit_id}/{lesson_id}: sequence_order must match lesson_number.")
        if lesson.get("unit_id") != unit_id:
            errors.append(f"{unit_id}/{lesson_id}: unit_id must match {unit_id}.")
        if lesson.get("available_when_unit_unlocked") is not True:
            errors.append(f"{unit_id}/{lesson_id}: available_when_unit_unlocked must be true.")
        if lesson.get("placeholder") is not False:
            errors.append(f"{unit_id}/{lesson_id}: placeholder must be false for imported playable content.")
        if lesson.get("required_for_unit_test") is True and lesson.get("affects_progression") is not True:
            errors.append(f"{unit_id}/{lesson_id}: required lessons must affect progression.")


def _validate_vocabulary(
    packet: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    unit_id = str(packet.get("id", ""))
    target_count = _as_int(packet.get("target_lemma_count", 0))
    unit_vocab = packet.get("unit_vocabulary", [])
    lesson_2 = _lesson_by_number(packet, 2)
    lesson_vocab = lesson_2.get("vocabulary", []) if isinstance(lesson_2, dict) else []
    if not isinstance(unit_vocab, list):
        errors.append(f"{unit_id or 'unit'}: unit_vocabulary must be a list.")
        return
    if len(unit_vocab) != target_count:
        message = f"{unit_id or 'unit'}: target_lemma_count is {target_count}, but unit_vocabulary has {len(unit_vocab)} items."
        _error_or_warning(errors, warnings, message, options.allow_count_mismatch)
    if isinstance(lesson_vocab, list):
        if Counter(_lemma_key(item) for item in unit_vocab) != Counter(_lemma_key(item) for item in lesson_vocab):
            errors.append(f"{unit_id or 'unit'}: Lesson 2 vocabulary must contain the same target lemmas as unit_vocabulary.")
    else:
        errors.append(f"{unit_id or 'unit'}: Lesson 2 vocabulary must be a list.")

    proper_names = {_normalize_text(name) for name in packet.get("proper_name_examples", []) if str(name).strip()}
    seen_lemmas: set[str] = set()
    for index, item in enumerate(unit_vocab):
        context = f"{unit_id or 'unit'}.unit_vocabulary[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{context}: vocabulary item must be an object.")
            continue
        lemma = _lemma_key(item)
        if not lemma:
            errors.append(f"{context}: lemma is required.")
        elif lemma in seen_lemmas:
            errors.append(f"{context}: duplicate target lemma {item.get('lemma')}.")
        seen_lemmas.add(lemma)
        if lemma and lemma in proper_names:
            errors.append(f"{context}: proper name {item.get('lemma')} must not be counted as a target lemma.")
        if not _nonempty_text(item.get("part_of_speech")):
            errors.append(f"{context}: part_of_speech is required.")
        if not (_nonempty_text(item.get("english")) or _nonempty_text(item.get("english_gloss"))):
            errors.append(f"{context}: english or english_gloss is required.")
        if not _nonempty_text(item.get("batch_id")):
            errors.append(f"{context}: batch_id is required.")


def _validate_reading(
    packet: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    lesson = _lesson_by_number(packet, 3)
    if not isinstance(lesson, dict):
        return
    items = lesson.get("reading_items", [])
    if not isinstance(items, list):
        errors.append(f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_3')}: reading_items must be a list.")
        return
    if len(items) != 4:
        _error_or_warning(errors, warnings, f"{packet.get('id', 'unit')}: Lesson 3 should contain 4 reading_items.", options.allow_draft_incomplete)
    for index, item in enumerate(items):
        context = f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_3')}.reading_items[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{context}: reading item must be an object.")
            continue
        if not _nonempty_text(item.get("text_hu")):
            errors.append(f"{context}: text_hu is required.")
        questions = item.get("questions", [])
        if not questions:
            errors.append(f"{context}: questions are required.")
        _validate_questions(questions, f"{context}.questions", errors)


def _validate_listening(
    packet: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    lesson = _lesson_by_number(packet, 4)
    if not isinstance(lesson, dict):
        return
    items = lesson.get("listening_items", [])
    if not isinstance(items, list):
        errors.append(f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_4')}: listening_items must be a list.")
        return
    if len(items) != 4:
        _error_or_warning(errors, warnings, f"{packet.get('id', 'unit')}: Lesson 4 should contain 4 listening_items.", options.allow_draft_incomplete)
    for index, item in enumerate(items):
        context = f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_4')}.listening_items[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{context}: listening item must be an object.")
            continue
        if not _nonempty_text(item.get("script_hu")):
            errors.append(f"{context}: script_hu is required.")
        if item.get("tts_ready") is not True:
            errors.append(f"{context}: tts_ready must be true.")
        questions = item.get("questions", [])
        if not questions:
            errors.append(f"{context}: questions are required.")
        _validate_questions(questions, f"{context}.questions", errors)


def _validate_writing(
    packet: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    lesson = _lesson_by_number(packet, 5)
    if isinstance(lesson, dict):
        prompts = lesson.get("writing_prompts", [])
        if not isinstance(prompts, list):
            errors.append(f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_5')}: writing_prompts must be a list.")
            prompts = []
        if len(prompts) < 5:
            _error_or_warning(errors, warnings, f"{packet.get('id', 'unit')}: Lesson 5 should contain at least 5 writing_prompts.", options.allow_draft_incomplete)
        _validate_writing_prompts(prompts, f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_5')}.writing_prompts", errors)

    unit_test = packet.get("unit_test", {})
    if isinstance(unit_test, dict):
        prompts = unit_test.get("writing_prompts", [])
        if isinstance(prompts, list):
            _validate_writing_prompts(prompts, f"{packet.get('id', 'unit')}.unit_test.writing_prompts", errors)


def _validate_speaking(
    packet: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    lesson = _lesson_by_number(packet, 6)
    if isinstance(lesson, dict):
        prompts = lesson.get("speaking_prompts", [])
        if not isinstance(prompts, list):
            errors.append(f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_6')}: speaking_prompts must be a list.")
            prompts = []
        if len(prompts) < 4:
            _error_or_warning(errors, warnings, f"{packet.get('id', 'unit')}: Lesson 6 should contain at least 4 speaking_prompts.", options.allow_draft_incomplete)
        _validate_speaking_prompts(prompts, f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_6')}.speaking_prompts", errors, options)

    unit_test = packet.get("unit_test", {})
    if isinstance(unit_test, dict):
        prompts = unit_test.get("speaking_prompts", [])
        if isinstance(prompts, list):
            _validate_speaking_prompts(prompts, f"{packet.get('id', 'unit')}.unit_test.speaking_prompts", errors, options)


def _validate_mixed_review(
    packet: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    lesson = _lesson_by_number(packet, 7)
    if not isinstance(lesson, dict):
        return
    questions = lesson.get("quiz", [])
    if not isinstance(questions, list):
        errors.append(f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_7')}: quiz must be a list.")
        return
    if len(questions) != 10:
        _error_or_warning(errors, warnings, f"{packet.get('id', 'unit')}: Lesson 7 should contain 10 quiz questions.", options.allow_draft_incomplete)
    _validate_questions(questions, f"{packet.get('id', 'unit')}/{lesson.get('id', 'lesson_7')}.quiz", errors)


def _validate_unit_test(
    packet: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    unit_id = str(packet.get("id", "unit"))
    unit_test = packet.get("unit_test")
    if not isinstance(unit_test, dict):
        errors.append(f"{unit_id}: unit_test must be an object.")
        return
    if _as_int(unit_test.get("lesson_number", 0)) != 8:
        errors.append(f"{unit_id}.unit_test: lesson_number must be 8.")
    if unit_test.get("lesson_type") != "unit_test":
        errors.append(f"{unit_id}.unit_test: lesson_type must be unit_test.")
    if float(unit_test.get("passing_score", 0) or 0) != 90:
        errors.append(f"{unit_id}.unit_test: passing_score must be 90.")
    if _as_int(unit_test.get("target_question_count", 0)) != 25:
        errors.append(f"{unit_id}.unit_test: target_question_count must be 25.")
    if _as_int(unit_test.get("difficulty_target", 0)) != 8:
        errors.append(f"{unit_id}.unit_test: difficulty_target must be 8.")
    questions = unit_test.get("questions", [])
    if not isinstance(questions, list):
        errors.append(f"{unit_id}.unit_test: questions must be a list.")
        questions = []
    actual = _as_int(unit_test.get("actual_question_count", 0))
    if actual != len(questions):
        errors.append(f"{unit_id}.unit_test: actual_question_count must match len(questions).")
    if len(questions) != 25:
        _error_or_warning(errors, warnings, f"{unit_id}.unit_test: full draft unit tests should contain 25 questions.", options.allow_draft_incomplete)
    _validate_questions(questions, f"{unit_id}.unit_test.questions", errors)


def _validate_writing_prompts(prompts: list[Any], context: str, errors: list[str]) -> None:
    for index, prompt in enumerate(prompts):
        item_context = f"{context}[{index}]"
        if not isinstance(prompt, dict):
            errors.append(f"{item_context}: writing prompt must be an object.")
            continue
        is_ai_rubric = _is_ai_rubric_writing(prompt)
        for field in SAMPLE_RESPONSE_FIELDS:
            if field in prompt:
                errors.append(f"{item_context}: {field} is not allowed for writing prompts.")
        if prompt.get("production_language") != "hu":
            errors.append(f"{item_context}: production_language must be hu.")
        if prompt.get("show_answer_before_attempt", False) is not False:
            errors.append(f"{item_context}: show_answer_before_attempt must be false.")
        if is_ai_rubric:
            if not (_nonempty_text(prompt.get("prompt")) or _nonempty_text(prompt.get("prompt_en"))):
                errors.append(f"{item_context}: prompt or prompt_en is required for AI-rubric writing.")
            if "required_grammar" in prompt and not isinstance(prompt.get("required_grammar"), list):
                errors.append(f"{item_context}: required_grammar must be a list when present.")
            if "required_vocabulary" in prompt and not isinstance(prompt.get("required_vocabulary"), list):
                errors.append(f"{item_context}: required_vocabulary must be a list when present.")
            if not (_nonempty_text(prompt.get("ai_grading_rubric")) or _rubric_notes_has_section(prompt, "AI Grading Rubric")):
                errors.append(f"{item_context}: AI-rubric writing requires ai_grading_rubric or an AI Grading Rubric section in rubric_notes.")
            if not (_nonempty_text(prompt.get("grammar_feedback_guidance")) or _rubric_notes_has_section(prompt, "Grammar Feedback Guidance")):
                errors.append(f"{item_context}: AI-rubric writing requires grammar_feedback_guidance or a Grammar Feedback Guidance section in rubric_notes.")
            if not (_nonempty_text(prompt.get("spelling_feedback_guidance")) or _rubric_notes_has_section(prompt, "Spelling Feedback Guidance")):
                errors.append(f"{item_context}: AI-rubric writing requires spelling_feedback_guidance or a Spelling Feedback Guidance section in rubric_notes.")
        answers = [
            str(answer)
            for answer in [*_list_value(prompt.get("accepted_answers")), *_list_value(prompt.get("expected_outputs"))]
            if _nonempty_text(answer)
        ]
        if not is_ai_rubric and not answers:
            errors.append(f"{item_context}: accepted_answers or expected_outputs must exist.")
        visible_text = "\n".join(
            str(prompt.get(field, ""))
            for field in ["prompt", "prompt_en", "student_instruction"]
            if prompt.get(field)
        )
        normalized_visible = _normalize_text(visible_text)
        for marker in ANSWER_REVEAL_MARKERS:
            if marker in normalized_visible:
                errors.append(f"{item_context}: learner-visible prompt text must not include answer labels such as '{marker}'.")
                break
        if "->" in visible_text:
            errors.append(f"{item_context}: learner-visible prompt text must not reveal outputs with arrows.")
        for answer in answers:
            normalized_answer = _normalize_text(answer)
            if len(normalized_answer) >= 3 and normalized_answer in normalized_visible:
                errors.append(f"{item_context}: learner-visible prompt text appears to reveal expected answer '{answer}'.")
                break


def _is_ai_rubric_writing(prompt: dict[str, Any]) -> bool:
    grading_mode = str(prompt.get("grading_mode", "")).strip().casefold()
    prompt_type = str(prompt.get("prompt_type", "")).strip().casefold()
    return grading_mode == "ai_rubric" or prompt_type in AI_RUBRIC_PROMPT_TYPES


def _rubric_notes_has_section(prompt: dict[str, Any], label: str) -> bool:
    rubric_notes = str(prompt.get("rubric_notes", ""))
    return bool(re.search(rf"(?im)^\s*{re.escape(label)}\s*:?", rubric_notes))


def _list_value(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _validate_speaking_prompts(
    prompts: list[Any],
    context: str,
    errors: list[str],
    options: UnitPacketValidationOptions,
) -> None:
    for index, prompt in enumerate(prompts):
        item_context = f"{context}[{index}]"
        if not isinstance(prompt, dict):
            errors.append(f"{item_context}: speaking prompt must be an object.")
            continue
        if not (_nonempty_text(prompt.get("target_text_hu")) or _nonempty_text(prompt.get("target_text"))):
            errors.append(f"{item_context}: target_text_hu or target_text is required.")
        if prompt.get("raw_audio_upload_allowed", False) is True and not options.allow_raw_audio_upload:
            errors.append(f"{item_context}: raw_audio_upload_allowed must be false unless explicitly allowed.")


def _validate_questions(questions: Any, context: str, errors: list[str]) -> None:
    if not isinstance(questions, list):
        errors.append(f"{context}: questions must be a list.")
        return
    for index, question in enumerate(questions):
        item_context = f"{context}[{index}]"
        if not isinstance(question, dict):
            errors.append(f"{item_context}: question must be an object.")
            continue
        qtype = str(question.get("question_type") or question.get("type") or "")
        if question.get("question_type") and question.get("type") and question.get("question_type") != question.get("type"):
            errors.append(f"{item_context}: question_type and type must agree.")
        if not qtype:
            errors.append(f"{item_context}: question_type or type is required.")
        elif qtype not in QUESTION_TYPES:
            errors.append(f"{item_context}: unsupported question type {qtype}.")
        if qtype == "multiple_choice":
            choices = question.get("choices", [])
            if not isinstance(choices, list) or len(choices) != 4:
                errors.append(f"{item_context}: multiple_choice questions must have exactly 4 choices.")
        if not _has_answer_key(question):
            errors.append(f"{item_context}: every question must have correct_answer, answer, or accepted_answers.")


def _validate_spine_alignment(
    packet: dict[str, Any],
    spine_data: dict[str, Any],
    errors: list[str],
    warnings: list[str],
) -> None:
    unit_number = _as_int(packet.get("unit_number", 0))
    unit_id = str(packet.get("id", "unit"))
    units = spine_data.get("units", [])
    if not isinstance(units, list):
        errors.append("Spine alignment: spine data must contain a units list.")
        return
    spine_unit = next((unit for unit in units if _as_int(unit.get("unit_number", 0)) == unit_number), None)
    if not isinstance(spine_unit, dict):
        errors.append(f"Spine alignment: unit number {unit_number} does not exist in the spine.")
        return
    if packet.get("cefr_level") != spine_unit.get("cefr_level"):
        warnings.append(
            f"{unit_id}: CEFR level {packet.get('cefr_level')} does not match spine level {spine_unit.get('cefr_level')}."
        )

    packet_concepts = {_normalize_text(item) for item in packet.get("grammar_concepts", []) if _nonempty_text(item)}
    spine_concepts = {_normalize_text(item) for item in spine_unit.get("grammar_concepts", []) if _nonempty_text(item)}
    if packet_concepts and spine_concepts and not _metadata_sets_compatible(packet_concepts, spine_concepts):
        warnings.append(f"{unit_id}: grammar_concepts do not appear compatible with the spine metadata.")

    packet_frame = _normalize_text(packet.get("functional_vocabulary_frame", ""))
    spine_frame = _normalize_text(spine_unit.get("functional_vocabulary_frame", ""))
    if packet_frame and spine_frame and packet_frame not in spine_frame and spine_frame not in packet_frame:
        warnings.append(f"{unit_id}: functional_vocabulary_frame does not appear compatible with the spine metadata.")


def _lesson_by_number(packet: dict[str, Any], lesson_number: int) -> dict[str, Any] | None:
    lessons = packet.get("lessons", []) if isinstance(packet, dict) else []
    if not isinstance(lessons, list):
        return None
    return next(
        (
            lesson
            for lesson in lessons
            if isinstance(lesson, dict) and _as_int(lesson.get("lesson_number", 0)) == lesson_number
        ),
        None,
    )


def _has_answer_key(question: dict[str, Any]) -> bool:
    return (
        _has_value(question.get("correct_answer"))
        or _has_value(question.get("answer"))
        or _has_value(question.get("accepted_answers"))
    )


def _has_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _lemma_key(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    return _normalize_text(item.get("lemma") or item.get("hungarian") or item.get("display_form") or "")


def _normalize_text(value: Any) -> str:
    text = str(value or "").casefold().strip()
    text = re.sub(r"[-/]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .,:;!?\"'`")


def _metadata_sets_compatible(left: set[str], right: set[str]) -> bool:
    if left <= right or right <= left or bool(left & right):
        return True
    left_text = _normalize_text(" ".join(sorted(left)))
    right_text = _normalize_text(" ".join(sorted(right)))
    if left_text and right_text and (left_text in right_text or right_text in left_text):
        return True
    left_tokens = set(left_text.split())
    right_tokens = set(right_text.split())
    if not left_tokens or not right_tokens:
        return False
    shared = left_tokens & right_tokens
    return len(shared) / min(len(left_tokens), len(right_tokens)) >= 0.55


def _as_int(value: Any) -> int:
    try:
        if isinstance(value, bool):
            return int(value)
        return int(value)
    except (TypeError, ValueError):
        return 0


def _error_or_warning(errors: list[str], warnings: list[str], message: str, as_warning: bool) -> None:
    if as_warning:
        warnings.append(message)
    else:
        errors.append(message)


def _extract_balanced_json_object(text: str, start: int) -> str:
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    raise UnitPacketExtractionError("Could not find the end of the JSON object.")


def _fallback_schema_errors(packet: Any, schema: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    _validate_schema_node(packet, schema, schema, "$", errors)
    return errors


def _validate_schema_node(
    value: Any,
    schema: dict[str, Any],
    root_schema: dict[str, Any],
    path: str,
    errors: list[str],
) -> None:
    if "$ref" in schema:
        schema = _resolve_ref(str(schema["$ref"]), root_schema)

    if "const" in schema and value != schema["const"]:
        errors.append(f"schema {path}: expected {schema['const']!r}.")
        return
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"schema {path}: expected one of {schema['enum']!r}.")
        return

    expected_type = schema.get("type")
    if expected_type is not None:
        if isinstance(expected_type, list) and value is None and "null" in expected_type:
            return
        expected_types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_matches_json_type(value, item) for item in expected_types):
            errors.append(f"schema {path}: expected type {expected_type!r}.")
            return

    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                errors.append(f"schema {path}: missing required property {key!r}.")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            allowed = set(properties)
            for key in value:
                if key not in allowed:
                    errors.append(f"schema {path}: unexpected property {key!r}.")
        for key, child_schema in properties.items():
            if key in value:
                _validate_schema_node(value[key], child_schema, root_schema, f"{path}.{key}", errors)

    if isinstance(value, list):
        min_items = schema.get("minItems")
        max_items = schema.get("maxItems")
        if min_items is not None and len(value) < int(min_items):
            errors.append(f"schema {path}: expected at least {min_items} items.")
        if max_items is not None and len(value) > int(max_items):
            errors.append(f"schema {path}: expected at most {max_items} items.")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                _validate_schema_node(item, item_schema, root_schema, f"{path}[{index}]", errors)

    minimum = schema.get("minimum")
    maximum = schema.get("maximum")
    if minimum is not None and isinstance(value, (int, float)) and not isinstance(value, bool) and value < minimum:
        errors.append(f"schema {path}: expected minimum {minimum}.")
    if maximum is not None and isinstance(value, (int, float)) and not isinstance(value, bool) and value > maximum:
        errors.append(f"schema {path}: expected maximum {maximum}.")


def _resolve_ref(ref: str, root_schema: dict[str, Any]) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"Unsupported schema ref: {ref}")
    current: Any = root_schema
    for part in ref[2:].split("/"):
        current = current[part]
    if not isinstance(current, dict):
        raise ValueError(f"Schema ref does not resolve to an object: {ref}")
    return current


def _matches_json_type(value: Any, expected_type: str) -> bool:
    if expected_type == "null":
        return value is None
    if expected_type == "object":
        return isinstance(value, dict)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return True
