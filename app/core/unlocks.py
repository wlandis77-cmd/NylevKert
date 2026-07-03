from __future__ import annotations

from app.core.models import Course, Lesson, Thresholds, Unit


class UnlockService:
    def lesson_is_complete(self, lesson: Lesson, progress: dict[str, object]) -> bool:
        if "computed_completed" in progress:
            return bool(progress.get("computed_completed"))
        thresholds = lesson.thresholds
        checks: list[bool] = []
        if lesson.has_grammar_content():
            checks.append(bool(progress.get("grammar_done")))
        if lesson.vocabulary:
            checks.append(bool(progress.get("vocab_done")))
        if lesson.reading_items:
            checks.append(float(progress.get("reading_score") or 0) >= thresholds.reading)
        if lesson.listening_items:
            checks.append(float(progress.get("listening_score") or 0) >= thresholds.listening)
        if lesson.writing_prompts:
            checks.append(float(progress.get("writing_score") or 0) >= thresholds.writing)
        if lesson.speaking_prompts:
            checks.append(float(progress.get("speaking_score") or 0) >= thresholds.speaking)
        if lesson.quiz:
            checks.append(float(progress.get("quiz_score") or 0) >= thresholds.quiz)
        return bool(checks) and all(checks)

    def lesson_status(self, lesson: Lesson, progress: dict[str, object]) -> str:
        if self.lesson_is_complete(lesson, progress):
            return "completed"
        if self.lesson_needs_practice(lesson, progress):
            return "needs_practice"
        if int(progress.get("attempted_task_count") or 0) > 0:
            return "in_progress"
        if any(
            [
                progress.get("grammar_done"),
                progress.get("vocab_done"),
                progress.get("reading_score"),
                progress.get("listening_score"),
                progress.get("writing_score"),
                progress.get("speaking_score"),
                progress.get("quiz_score"),
            ]
        ):
            return "in_progress"
        return "ready"

    def lesson_needs_practice(self, lesson: Lesson, progress: dict[str, object]) -> bool:
        required = int(progress.get("required_task_count") or 0)
        attempted = int(progress.get("attempted_task_count") or 0)
        if required and attempted >= required and not self.lesson_is_complete(lesson, progress):
            return True
        scored_checks = [
            ("reading_score", lesson.thresholds.reading, bool(lesson.reading_items)),
            ("listening_score", lesson.thresholds.listening, bool(lesson.listening_items)),
            ("writing_score", lesson.thresholds.writing, bool(lesson.writing_prompts)),
            ("speaking_score", lesson.thresholds.speaking, bool(lesson.speaking_prompts)),
            ("quiz_score", lesson.thresholds.quiz, bool(lesson.quiz)),
        ]
        for column, threshold, applies in scored_checks:
            if not applies:
                continue
            value = float(progress.get(column) or 0)
            if 0 < value < threshold:
                return True
        return False

    def lesson_is_unlocked(
        self,
        unit: Unit,
        lesson: Lesson,
        lesson_progress: dict[str, dict[str, object]],
    ) -> bool:
        return unit.all_lessons_available and any(candidate.id == lesson.id for candidate in unit.lessons)

    def unit_test_is_unlocked(self, unit: Unit, lesson_progress: dict[str, dict[str, object]]) -> bool:
        if not unit.unit_test_locked_until_ready:
            return True
        required_lessons = unit.required_lessons_for_unit_test
        if not required_lessons:
            return True
        return all(
            self.lesson_is_complete(lesson, lesson_progress.get(lesson.id, {}))
            for lesson in required_lessons
        )

    def unit_is_unlocked(
        self,
        course: Course,
        unit: Unit,
        unit_progress: dict[str, dict[str, object]],
    ) -> bool:
        return any(candidate.id == unit.id for candidate in course.units)

    def progress_percent(self, lesson: Lesson, progress: dict[str, object]) -> float:
        required = int(progress.get("required_task_count") or 0)
        if required:
            completed = int(progress.get("completed_task_count") or 0)
            return min(100.0, completed / required * 100.0)
        checks: list[bool] = []
        if lesson.has_grammar_content():
            checks.append(bool(progress.get("grammar_done")))
        if lesson.vocabulary:
            checks.append(bool(progress.get("vocab_done")))
        if lesson.reading_items:
            checks.append(float(progress.get("reading_score") or 0) >= lesson.thresholds.reading)
        if lesson.listening_items:
            checks.append(float(progress.get("listening_score") or 0) >= lesson.thresholds.listening)
        if lesson.writing_prompts:
            checks.append(float(progress.get("writing_score") or 0) >= lesson.thresholds.writing)
        if lesson.speaking_prompts:
            checks.append(float(progress.get("speaking_score") or 0) >= lesson.thresholds.speaking)
        if lesson.quiz:
            checks.append(float(progress.get("quiz_score") or 0) >= lesson.thresholds.quiz)
        if not checks:
            return 0.0
        return sum(1 for check in checks if check) / len(checks) * 100.0


def default_thresholds() -> Thresholds:
    return Thresholds()
