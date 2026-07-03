from __future__ import annotations

from app.core.models import Lesson, Question, Unit
from app.core.progress_service import ProgressService
from app.core.vocab_study import UnitVocabStudyService


def complete_questions(
    progress: ProgressService,
    unit: Unit,
    lesson: Lesson,
    activity_type: str,
    questions: list[Question],
    *,
    correct: bool = True,
) -> None:
    score = 100.0 if correct else 0.0
    for question in questions:
        progress.record_attempt(
            unit.id,
            lesson.id,
            activity_type,
            question.id,
            question.answer if correct else "wrong",
            question.answer,
            score,
            {"correct": correct},
            passed=correct,
        )
    progress.save_lesson_score(unit.id, lesson.id, activity_type, score)


def complete_lesson(progress: ProgressService, unit: Unit, lesson: Lesson) -> None:
    if lesson.has_grammar_content():
        progress.mark_section_done(unit.id, lesson.id, "grammar_done")
    if lesson.vocabulary:
        progress.mark_section_done(unit.id, lesson.id, "vocab_done")
    if lesson.reading_items:
        complete_questions(progress, unit, lesson, "reading", [question for item in lesson.reading_items for question in item.questions])
    if lesson.listening_items:
        complete_questions(progress, unit, lesson, "listening", [question for item in lesson.listening_items for question in item.questions])
    if lesson.writing_prompts:
        for prompt in lesson.writing_prompts:
            progress.record_attempt(
                unit.id,
                lesson.id,
                "writing",
                prompt.id,
                prompt.accepted_answers[0] if prompt.accepted_answers else "jó válasz",
                prompt.accepted_answers[0] if prompt.accepted_answers else "AI rubric",
                100,
                {"test": "completed prompt"},
                passed=True,
            )
        progress.save_lesson_score(unit.id, lesson.id, "writing", 100)
    if lesson.speaking_prompts:
        for prompt in lesson.speaking_prompts:
            progress.record_attempt(
                unit.id,
                lesson.id,
                "speaking",
                prompt.id,
                prompt.target_text,
                prompt.target_text,
                100,
                {"test": "completed prompt"},
                passed=True,
            )
        progress.save_lesson_score(unit.id, lesson.id, "speaking", 100)
    if lesson.quiz:
        complete_questions(progress, unit, lesson, "quiz", lesson.quiz)


def complete_unit_vocabulary_study(progress: ProgressService, unit: Unit) -> None:
    service = UnitVocabStudyService(progress.db, progress.course)
    service.initialize_unit_vocab_study(unit.id)
    while True:
        card = service.get_next_vocab_card(unit.id)
        if card is None:
            break
        vocab_item_id = int(card["vocab_item_id"])
        answer = str(card["hungarian"])
        service.mark_flashcard_reviewed(vocab_item_id)
        service.grade_vocab_multiple_choice(vocab_item_id, answer)
        service.grade_vocab_written_recall(vocab_item_id, answer)
    for lesson in unit.lessons:
        if lesson.vocabulary:
            progress.mark_section_done(unit.id, lesson.id, "vocab_done")


def complete_lessons_one_through_seven(progress: ProgressService, unit: Unit) -> None:
    for lesson in unit.lessons:
        complete_lesson(progress, unit, lesson)


def record_unit_test_questions(progress: ProgressService, unit: Unit, *, correct: bool = True) -> None:
    score = 100.0 if correct else 0.0
    for question in unit.unit_test.questions:
        progress.record_attempt(
            unit.id,
            unit.unit_test.id,
            "unit_test",
            question.id,
            question.answer if correct else "wrong",
            question.answer,
            score,
            {"correct": correct},
            passed=correct,
        )


def complete_unit_test(progress: ProgressService, unit: Unit, *, score: float | None = None) -> bool:
    record_unit_test_questions(progress, unit, correct=True)
    return progress.save_unit_test_score(unit.id, unit.unit_test.passing_score if score is None else score)
