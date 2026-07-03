from app.core.curriculum_loader import CurriculumLoader
from app.core.progress_service import ProgressService
from app.storage.database import Database
from progress_helpers import complete_lessons_one_through_seven


def test_review_attempt_does_not_lower_best_score_or_completion(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    progress = ProgressService(db, course)
    unit = course.units[0]
    lesson = unit.lessons[2]
    complete_lessons_one_through_seven(progress, unit)

    assert progress.get_lesson_progress(unit.id, lesson.id)["completed"] == 1
    assert progress.unit_test_unlocked(unit) is True

    progress.save_lesson_score(unit.id, lesson.id, "reading", 0, affects_progression=False)
    progress.record_attempt(
        unit.id,
        lesson.id,
        "reading",
        "review_reading",
        "wrong",
        "right",
        0,
        {"mode": "free_review"},
        passed=False,
        affects_progression=False,
        is_review_attempt=True,
    )

    lesson_progress = progress.get_lesson_progress(unit.id, lesson.id)
    assert lesson_progress["completed"] == 1
    assert lesson_progress["reading_score"] == 100
    assert progress.unit_test_unlocked(unit) is True

    attempt = db.query_one(
        """
        SELECT affects_progression, is_review_attempt, passed, score
        FROM activity_attempts
        WHERE prompt_id = ?
        """,
        ("review_reading",),
    )
    assert attempt is not None
    assert attempt["affects_progression"] == 0
    assert attempt["is_review_attempt"] == 1
    assert attempt["passed"] == 0
    assert attempt["score"] == 0
