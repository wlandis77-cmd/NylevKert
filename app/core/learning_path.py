from __future__ import annotations

from typing import Any

from app.core.models import Course, Unit


def unit_is_openable(course: Course, progress: Any, unit: Unit) -> bool:
    """Return whether a playable unit can be opened for study."""
    try:
        unit_progress = progress.get_unit_progress(unit.id)
    except Exception:
        return unit in course.units
    if not unit_progress:
        return unit in course.units
    return bool(unit_progress.get("unlocked", True))


def get_next_recommended_unit(course: Course, progress: Any) -> Unit | None:
    """Pick the safest next unit without assuming a fixed number of units."""
    if not course.units:
        return None

    try:
        unlocked_units = [
            unit
            for unit in course.units
            if unit_is_openable(course, progress, unit)
        ]
    except Exception:
        return course.units[0]

    if not unlocked_units:
        return course.units[0]

    in_progress_units = [
        unit
        for unit in unlocked_units
        if not _unit_completed(progress, unit) and _unit_has_started(progress, unit)
    ]
    if in_progress_units:
        return in_progress_units[0]

    incomplete_units = [
        unit
        for unit in unlocked_units
        if not _unit_completed(progress, unit)
    ]
    if incomplete_units:
        return incomplete_units[0]

    return unlocked_units[-1]


def _unit_completed(progress: Any, unit: Unit) -> bool:
    try:
        return bool(progress.get_unit_progress(unit.id).get("completed"))
    except Exception:
        return False


def _unit_has_started(progress: Any, unit: Unit) -> bool:
    try:
        unit_progress = progress.get_unit_progress(unit.id)
    except Exception:
        unit_progress = {}
    if unit_progress.get("best_score") or unit_progress.get("completed"):
        return True

    for lesson in unit.lessons:
        try:
            lesson_progress = progress.get_lesson_progress(unit.id, lesson.id)
        except Exception:
            continue
        if any(
            lesson_progress.get(key)
            for key in (
                "grammar_done",
                "vocab_done",
                "reading_score",
                "listening_score",
                "writing_score",
                "speaking_score",
                "quiz_score",
                "completed",
            )
        ):
            return True
    return False
