from dataclasses import replace

from app.core.curriculum_loader import CurriculumLoader
from app.core.learning_path import get_next_recommended_unit, unit_is_openable
from app.core.progress_service import ProgressService
from app.storage.database import Database
from progress_helpers import complete_unit_test


def test_next_recommended_unit_defaults_to_unit_one_without_progress():
    course = CurriculumLoader("curriculum").load("hungarian")

    assert get_next_recommended_unit(course, None) == course.units[0]


def test_next_recommended_unit_returns_in_progress_unlocked_unit(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    progress = ProgressService(Database(tmp_path / "progress.sqlite3"), course)
    unit = course.units[1]

    progress.mark_section_done(unit.id, unit.lessons[0].id, "grammar_done")

    assert get_next_recommended_unit(course, progress) == unit


def test_next_recommended_unit_returns_first_unlocked_incomplete_unit(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    progress = ProgressService(Database(tmp_path / "progress.sqlite3"), course)

    complete_unit_test(progress, course.units[0])

    assert get_next_recommended_unit(course, progress) == course.units[1]


def test_next_recommended_unit_reviews_latest_when_all_unlocked_units_complete(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    progress = ProgressService(Database(tmp_path / "progress.sqlite3"), course)

    for unit in course.units:
        complete_unit_test(progress, unit)

    assert get_next_recommended_unit(course, progress) == course.units[-1]


def test_next_recommended_unit_does_not_assume_only_two_units(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    first_two_units = course.units[:2]
    third_unit = replace(first_two_units[1], id="unit_999", unit_number=999, number=999)
    course = replace(course, units=[*first_two_units, third_unit])
    progress = ProgressService(Database(tmp_path / "progress.sqlite3"), course)

    for unit in course.units[:2]:
        complete_unit_test(progress, unit)

    assert get_next_recommended_unit(course, progress) == third_unit


def test_locked_unit_is_not_openable(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    progress = ProgressService(Database(tmp_path / "progress.sqlite3"), course)
    locked_unit = course.units[1]

    progress.db.execute(
        "UPDATE units_progress SET unlocked = 0 WHERE course_id = ? AND unit_id = ?",
        (course.course_id, locked_unit.id),
    )

    assert unit_is_openable(course, progress, locked_unit) is False
