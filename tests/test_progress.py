from app.core.curriculum_loader import CurriculumLoader
from app.core.progress_service import ProgressService
from app.storage.database import Database
from progress_helpers import (
    complete_lesson,
    complete_lessons_one_through_seven,
    complete_questions,
    record_unit_test_questions,
)


def make_progress(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    progress = ProgressService(Database(tmp_path / "progress.sqlite3"), course)
    return course, progress


def lesson_with(unit, attribute: str):
    return next(lesson for lesson in unit.lessons if getattr(lesson, attribute))


def reading_questions(lesson):
    return [question for item in lesson.reading_items for question in item.questions]


def listening_questions(lesson):
    return [question for item in lesson.listening_items for question in item.questions]


def test_reading_lesson_is_not_complete_after_one_correct_answer(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]
    lesson = lesson_with(unit, "reading_items")
    first = reading_questions(lesson)[0]

    progress.record_attempt(unit.id, lesson.id, "reading", first.id, first.answer, first.answer, 100, passed=True)
    progress.save_lesson_score(unit.id, lesson.id, "reading", 100)

    data = progress.get_lesson_progress(unit.id, lesson.id)
    assert data["completed"] == 0
    assert data["completed_task_count"] == 1
    assert data["required_task_count"] > 1


def test_reading_lesson_completes_only_after_all_reading_questions_attempted(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]
    lesson = lesson_with(unit, "reading_items")

    complete_questions(progress, unit, lesson, "reading", reading_questions(lesson))

    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 1


def test_listening_lesson_completes_only_after_all_listening_questions_attempted(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]
    lesson = lesson_with(unit, "listening_items")

    first = listening_questions(lesson)[0]
    progress.record_attempt(unit.id, lesson.id, "listening", first.id, first.answer, first.answer, 100, passed=True)
    progress.save_lesson_score(unit.id, lesson.id, "listening", 100)
    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 0

    complete_questions(progress, unit, lesson, "listening", listening_questions(lesson))
    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 1


def test_mini_quiz_completes_only_after_all_questions_attempted(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]
    lesson = lesson_with(unit, "quiz")

    first = lesson.quiz[0]
    progress.record_attempt(unit.id, lesson.id, "quiz", first.id, first.answer, first.answer, 100, passed=True)
    progress.save_lesson_score(unit.id, lesson.id, "quiz", 100)
    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 0

    complete_questions(progress, unit, lesson, "quiz", lesson.quiz)
    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 1


def test_unit_test_completes_only_after_all_questions_attempted(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]
    first = unit.unit_test.questions[0]

    progress.record_attempt(unit.id, unit.unit_test.id, "unit_test", first.id, first.answer, first.answer, 100, passed=True)
    assert progress.save_unit_test_score(unit.id, unit.unit_test.passing_score) is True
    assert progress.get_unit_progress(unit.id)["completed"] == 0

    record_unit_test_questions(progress, unit)
    assert progress.get_unit_progress(unit.id)["completed"] == 1


def test_unit_test_unlock_requires_lessons_one_through_seven_complete(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]

    assert progress.unit_test_unlocked(unit) is False
    for lesson in unit.lessons[:-1]:
        complete_lesson(progress, unit, lesson)
    assert progress.unit_test_unlocked(unit) is False

    complete_lesson(progress, unit, unit.lessons[-1])
    assert progress.unit_test_unlocked(unit) is True


def test_unit_complete_requires_passing_completed_unit_test(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]

    complete_lessons_one_through_seven(progress, unit)
    record_unit_test_questions(progress, unit)
    assert progress.save_unit_test_score(unit.id, unit.unit_test.passing_score - 1) is False
    assert progress.get_unit_progress(unit.id)["completed"] == 0

    assert progress.save_unit_test_score(unit.id, unit.unit_test.passing_score) is True
    assert progress.get_unit_progress(unit.id)["completed"] == 1


def test_writing_lesson_completes_only_after_all_prompts_are_passed(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]
    lesson = lesson_with(unit, "writing_prompts")

    first = lesson.writing_prompts[0]
    progress.record_attempt(unit.id, lesson.id, "writing", first.id, "jó válasz", "expected", 100, passed=True)
    progress.save_lesson_score(unit.id, lesson.id, "writing", 100)
    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 0

    complete_lesson(progress, unit, lesson)
    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 1


def test_speaking_lesson_completes_only_after_all_prompts_are_passed(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]
    lesson = lesson_with(unit, "speaking_prompts")

    first = lesson.speaking_prompts[0]
    progress.record_attempt(unit.id, lesson.id, "speaking", first.id, first.target_text, first.target_text, 100, passed=True)
    progress.save_lesson_score(unit.id, lesson.id, "speaking", 100)
    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 0

    complete_lesson(progress, unit, lesson)
    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 1


def test_activity_drafts_persist_without_counting_as_attempts(tmp_path):
    db_path = tmp_path / "progress.sqlite3"
    course = CurriculumLoader("curriculum").load("hungarian")
    progress = ProgressService(Database(db_path), course)
    unit = course.units[0]
    lesson = lesson_with(unit, "reading_items")
    first = reading_questions(lesson)[0]

    progress.save_activity_draft(unit.id, lesson.id, "reading", first.id, "draft answer")

    lesson_progress = progress.get_lesson_progress(unit.id, lesson.id)
    assert lesson_progress["attempted_task_count"] == 0
    assert lesson_progress["completed"] == 0

    progress.db.close()
    restored = ProgressService(Database(db_path), course)
    assert restored.get_activity_draft(unit.id, lesson.id, "reading", first.id) == "draft answer"


def test_latest_attempt_restores_when_no_draft_exists(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]
    lesson = lesson_with(unit, "reading_items")
    first = reading_questions(lesson)[0]

    progress.record_attempt(unit.id, lesson.id, "reading", first.id, "submitted answer", first.answer, 0, passed=False)

    assert progress.get_activity_draft(unit.id, lesson.id, "reading", first.id) == "submitted answer"

    progress.save_activity_draft(unit.id, lesson.id, "reading", first.id, "")
    assert progress.get_activity_draft(unit.id, lesson.id, "reading", first.id) == ""


def test_reset_progress_clears_activity_drafts(tmp_path):
    course, progress = make_progress(tmp_path)
    unit = course.units[0]
    lesson = lesson_with(unit, "reading_items")
    first = reading_questions(lesson)[0]

    progress.save_activity_draft(unit.id, lesson.id, "reading", first.id, "draft answer")
    progress.reset_progress()

    assert progress.get_activity_draft(unit.id, lesson.id, "reading", first.id) is None
