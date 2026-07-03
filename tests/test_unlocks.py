from app.core.curriculum_loader import CurriculumLoader
from app.core.progress_service import ProgressService
from app.core.unlocks import UnlockService
from app.storage.database import Database
from progress_helpers import complete_lesson, record_unit_test_questions


def completed_unit_lesson_progress(unit):
    lessons = unit.lessons
    return {
        lessons[0].id: {"grammar_done": 1},
        lessons[1].id: {"vocab_done": 1},
        lessons[2].id: {"reading_score": 100},
        lessons[3].id: {"listening_score": 100},
        lessons[4].id: {"writing_score": 100},
        lessons[5].id: {"speaking_score": 100},
        lessons[6].id: {"quiz_score": 100},
    }


def test_lesson_completion_uses_only_available_activity_types():
    course = CurriculumLoader("curriculum").load("hungarian")
    grammar_lesson = course.units[0].lessons[0]
    vocab_lesson = course.units[0].lessons[1]

    assert UnlockService().lesson_is_complete(grammar_lesson, {"grammar_done": 1}) is True
    assert UnlockService().lesson_is_complete(grammar_lesson, {"grammar_done": 0}) is False
    assert UnlockService().lesson_is_complete(vocab_lesson, {"vocab_done": 1}) is True


def test_scored_lesson_requires_its_available_thresholds():
    course = CurriculumLoader("curriculum").load("hungarian")
    reading_lesson = course.units[0].lessons[2]

    assert UnlockService().lesson_is_complete(reading_lesson, {"reading_score": 70}) is True
    assert UnlockService().lesson_is_complete(reading_lesson, {"reading_score": 69}) is False


def test_lessons_one_through_seven_are_unlocked_with_the_unit():
    course = CurriculumLoader("curriculum").load("hungarian")
    unit = course.units[0]
    service = UnlockService()

    assert [service.lesson_is_unlocked(unit, lesson, {}) for lesson in unit.lessons] == [True] * 7


def test_unit_test_is_locked_until_all_required_lessons_are_complete():
    course = CurriculumLoader("curriculum").load("hungarian")
    unit = course.units[0]
    service = UnlockService()

    assert service.unit_test_is_unlocked(unit, {}) is False

    partial_progress = completed_unit_lesson_progress(unit)
    partial_progress[unit.lessons[6].id] = {"quiz_score": 79}
    assert service.unit_test_is_unlocked(unit, partial_progress) is False

    partial_progress[unit.lessons[6].id]["quiz_score"] = 100
    assert service.unit_test_is_unlocked(unit, partial_progress) is True


def test_passing_unit_test_uses_metadata_score_and_marks_unit_complete(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    progress = ProgressService(db, course)
    unit = course.units[0]

    assert unit.unit_test.passing_score == 90
    record_unit_test_questions(progress, unit)
    assert progress.save_unit_test_score(unit.id, 89) is False
    assert progress.get_unit_progress(unit.id)["completed"] == 0

    assert progress.save_unit_test_score(unit.id, 90) is True
    unit_progress = progress.get_unit_progress(unit.id)
    assert unit_progress["completed"] == 1
    assert unit_progress["best_score"] == 90


def test_all_playable_units_start_unlocked(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    progress = ProgressService(db, course)

    assert [progress.get_unit_progress(unit.id)["unlocked"] for unit in course.units] == [1] * len(course.units)


def test_units_remain_unlocked_even_when_earlier_unit_test_is_not_passed(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    progress = ProgressService(db, course)
    unit_1, unit_2 = course.units[:2]

    assert progress.get_unit_progress(unit_2.id)["unlocked"] == 1
    assert progress.save_unit_test_score(unit_1.id, 89) is False
    assert progress.get_unit_progress(unit_2.id)["unlocked"] == 1

    assert progress.save_unit_test_score(unit_1.id, 90) is True
    assert progress.get_unit_progress(unit_2.id)["unlocked"] == 1


def test_completing_lessons_one_through_seven_unlocks_unit_test_in_progress_service(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    progress = ProgressService(db, course)
    unit = course.units[0]
    lessons = unit.lessons

    assert progress.unit_test_unlocked(unit) is False

    for lesson in lessons[:6]:
        complete_lesson(progress, unit, lesson)
    assert progress.unit_test_unlocked(unit) is False

    complete_lesson(progress, unit, lessons[6])
    assert progress.unit_test_unlocked(unit) is True


def test_failed_unit_test_retake_does_not_undo_completion(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    progress = ProgressService(db, course)
    unit = course.units[0]

    record_unit_test_questions(progress, unit)
    assert progress.save_unit_test_score(unit.id, 95) is True
    assert progress.save_unit_test_score(unit.id, 10) is False

    unit_progress = progress.get_unit_progress(unit.id)
    assert unit_progress["completed"] == 1
    assert unit_progress["best_score"] == 95
