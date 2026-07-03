from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from app.core.models import Course, Lesson, Question, Unit, VocabularyItem
from app.core.srs import SRSExportResult, ReviewState, SRSService
from app.core.translation_tiles import TRANSLATION_TILE_ACTIVITY_TYPE, TRANSLATION_TILE_LESSON_ID, TranslationTileGradeResult
from app.core.unlocks import UnlockService
from app.storage.database import Database


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


SCORED_ACTIVITY_COLUMNS = {
    "reading": "reading_score",
    "listening": "listening_score",
    "writing": "writing_score",
    "speaking": "speaking_score",
    "quiz": "quiz_score",
}

QUESTION_ACTIVITY_TYPES = {"reading", "listening", "quiz"}
PROMPT_ACTIVITY_TYPES = {"writing", "speaking"}
PERF_LOGGER = logging.getLogger("nyelvkert.performance")


def get_required_task_count(unit: Unit, lesson: Lesson) -> int:
    return len(_lesson_task_keys(unit, lesson))


def get_completed_task_count(progress: "ProgressService", unit_id: str, lesson_id: str) -> int:
    return progress.get_completed_task_count(unit_id, lesson_id)


def is_lesson_complete(unit: Unit, lesson: Lesson, progress: "ProgressService") -> bool:
    return progress.is_lesson_complete(unit, lesson)


def is_unit_test_unlocked(unit: Unit, progress: "ProgressService") -> bool:
    return progress.is_unit_test_unlocked(unit)


def is_unit_complete(unit: Unit, progress: "ProgressService") -> bool:
    return progress.is_unit_complete(unit)


def get_required_translation_tile_count(progress: "ProgressService", unit: Unit) -> int:
    return progress.get_required_translation_tile_count(unit)


def get_completed_translation_tile_count(progress: "ProgressService", unit: Unit) -> int:
    return progress.get_completed_translation_tile_count(unit)


def is_translation_tile_activity_complete(progress: "ProgressService", unit: Unit) -> bool:
    return progress.is_translation_tile_activity_complete(unit)


def record_translation_tile_attempt(
    progress: "ProgressService",
    unit_id: str,
    result: TranslationTileGradeResult,
) -> None:
    progress.record_translation_tile_attempt(unit_id, result)


def record_translation_tile_result(
    progress: "ProgressService",
    unit_id: str,
    result: TranslationTileGradeResult,
) -> None:
    progress.record_translation_tile_result(unit_id, result)


def _lesson_task_keys(unit: Unit, lesson: Lesson) -> list[tuple[str, str]]:
    keys: list[tuple[str, str]] = []
    if lesson.has_grammar_content():
        keys.append(("grammar", lesson.mini_check.id if lesson.mini_check else "read"))
    if lesson.vocabulary:
        keys.extend(("vocabulary", item.id or item.hungarian) for item in lesson.vocabulary)
    keys.extend(("reading", question.id) for question in _reading_questions(lesson))
    keys.extend(("listening", question.id) for question in _listening_questions(lesson))
    keys.extend(("writing", prompt.id) for prompt in lesson.writing_prompts)
    keys.extend(("speaking", prompt.id) for prompt in lesson.speaking_prompts)
    keys.extend(("quiz", question.id) for question in lesson.quiz)
    return keys


def _reading_questions(lesson: Lesson) -> list[Question]:
    return [question for item in lesson.reading_items for question in item.questions]


def _listening_questions(lesson: Lesson) -> list[Question]:
    return [question for item in lesson.listening_items for question in item.questions]


def _question_ids_for_activity(lesson: Lesson, activity_type: str) -> list[str]:
    if activity_type == "reading":
        return [question.id for question in _reading_questions(lesson)]
    if activity_type == "listening":
        return [question.id for question in _listening_questions(lesson)]
    if activity_type == "quiz":
        return [question.id for question in lesson.quiz]
    return []


def _prompt_ids_for_activity(lesson: Lesson, activity_type: str) -> list[str]:
    if activity_type == "writing":
        return [prompt.id for prompt in lesson.writing_prompts]
    if activity_type == "speaking":
        return [prompt.id for prompt in lesson.speaking_prompts]
    return []


def _threshold_for_activity(lesson: Lesson, activity_type: str) -> float:
    return {
        "reading": lesson.thresholds.reading,
        "listening": lesson.thresholds.listening,
        "writing": lesson.thresholds.writing,
        "speaking": lesson.thresholds.speaking,
        "quiz": lesson.thresholds.quiz,
    }[activity_type]


class ProgressService:
    def __init__(self, db: Database, course: Course) -> None:
        self.db = db
        self.course = course
        self.unlocks = UnlockService()
        self.srs = SRSService(db)
        self.last_srs_export_result: SRSExportResult | None = None
        self.ensure_course_rows()

    def ensure_course_rows(self) -> None:
        started = time.perf_counter()
        with self.db.transaction():
            for unit in self.course.units:
                self.db.execute(
                    """
                    INSERT OR IGNORE INTO units_progress (course_id, unit_id, unlocked, completed, best_score)
                    VALUES (?, ?, ?, 0, 0)
                    """,
                    (self.course.course_id, unit.id, 1),
                )
                for lesson in unit.lessons:
                    self.db.execute(
                        """
                        INSERT OR IGNORE INTO lessons_progress
                        (course_id, unit_id, lesson_id, grammar_done, vocab_done, completed)
                        VALUES (?, ?, ?, 0, 0, 0)
                        """,
                        (self.course.course_id, unit.id, lesson.id),
                    )
                    for item in lesson.vocabulary:
                        self._ensure_vocab_item(unit, lesson, item)
            self.refresh_unit_unlocks()
            self.export_completed_units_to_srs()
        PERF_LOGGER.info(
            "Progress course-row initialization for %s completed in %.3fs",
            self.course.course_id,
            time.perf_counter() - started,
        )

    def _ensure_vocab_item(self, unit: Unit, lesson: Lesson, item: VocabularyItem) -> int:
        self.db.execute(
            """
            INSERT OR IGNORE INTO vocab_items
            (course_id, unit_id, lesson_id, hungarian, english, part_of_speech, example_sentence,
             example_translation, lemma, display_form, english_gloss, functional_role, batch_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                self.course.course_id,
                unit.id,
                lesson.id,
                item.hungarian,
                item.english,
                item.part_of_speech,
                item.example_sentence,
                item.example_translation,
                item.lemma or item.hungarian,
                item.display_form or item.hungarian,
                item.english_gloss or item.english,
                item.functional_role,
                item.batch_id,
            ),
        )
        self.db.execute(
            """
            UPDATE vocab_items
            SET english = ?, part_of_speech = ?, example_sentence = ?, example_translation = ?,
                lemma = ?, display_form = ?, english_gloss = ?, functional_role = ?, batch_id = ?
            WHERE course_id = ? AND unit_id = ? AND lesson_id = ? AND hungarian = ?
            """,
            (
                item.english,
                item.part_of_speech,
                item.example_sentence,
                item.example_translation,
                item.lemma or item.hungarian,
                item.display_form or item.hungarian,
                item.english_gloss or item.english,
                item.functional_role,
                item.batch_id,
                self.course.course_id,
                unit.id,
                lesson.id,
                item.hungarian,
            ),
        )
        row = self.db.query_one(
            """
            SELECT id FROM vocab_items
            WHERE course_id = ? AND unit_id = ? AND lesson_id = ? AND hungarian = ?
            """,
            (self.course.course_id, unit.id, lesson.id, item.hungarian),
        )
        if row is None:
            raise RuntimeError("Failed to create vocabulary row.")
        return int(row["id"])

    def get_lesson_progress(self, unit_id: str, lesson_id: str) -> dict[str, Any]:
        row = self._raw_lesson_progress(unit_id, lesson_id)
        if not row:
            return {}
        progress = dict(row)
        unit = self.course.find_unit(unit_id)
        lesson = self.course.find_lesson(unit_id, lesson_id)
        if unit and lesson:
            self._decorate_lesson_progress(unit, lesson, progress)
        return progress

    def _raw_lesson_progress(self, unit_id: str, lesson_id: str) -> dict[str, Any]:
        row = self.db.query_one(
            """
            SELECT * FROM lessons_progress
            WHERE course_id = ? AND unit_id = ? AND lesson_id = ?
            """,
            (self.course.course_id, unit_id, lesson_id),
        )
        return dict(row) if row else {}

    def get_unit_progress(self, unit_id: str) -> dict[str, Any]:
        row = self._raw_unit_progress(unit_id)
        if not row:
            return {}
        progress = dict(row)
        unit = self.course.find_unit(unit_id)
        if unit:
            self._decorate_unit_progress(unit, progress)
        return progress

    def _raw_unit_progress(self, unit_id: str) -> dict[str, Any]:
        row = self.db.query_one(
            "SELECT * FROM units_progress WHERE course_id = ? AND unit_id = ?",
            (self.course.course_id, unit_id),
        )
        return dict(row) if row else {}

    def all_lesson_progress_for_unit(self, unit: Unit) -> dict[str, dict[str, Any]]:
        return {lesson.id: self.get_lesson_progress(unit.id, lesson.id) for lesson in unit.lessons}

    def all_unit_progress(self) -> dict[str, dict[str, Any]]:
        rows = self.db.query_all("SELECT * FROM units_progress WHERE course_id = ?", (self.course.course_id,))
        return {str(row["unit_id"]): dict(row) for row in rows}

    def mark_section_done(self, unit_id: str, lesson_id: str, section: str) -> None:
        if section not in {"grammar_done", "vocab_done"}:
            raise ValueError("section must be grammar_done or vocab_done")
        self.db.execute(
            f"""
            UPDATE lessons_progress
            SET {section} = 1
            WHERE course_id = ? AND unit_id = ? AND lesson_id = ?
            """,
            (self.course.course_id, unit_id, lesson_id),
        )
        self.refresh_lesson_completion(unit_id, lesson_id)

    def save_lesson_score(
        self,
        unit_id: str,
        lesson_id: str,
        activity_type: str,
        score: float,
        *,
        affects_progression: bool = True,
    ) -> None:
        score_column = SCORED_ACTIVITY_COLUMNS.get(activity_type)
        if not score_column:
            raise ValueError(f"Unsupported lesson score type: {activity_type}")
        if not affects_progression:
            return
        current = self._raw_lesson_progress(unit_id, lesson_id).get(score_column) or 0
        best = max(float(current), float(score))
        self.db.execute(
            f"""
            UPDATE lessons_progress
            SET {score_column} = ?
            WHERE course_id = ? AND unit_id = ? AND lesson_id = ?
            """,
            (best, self.course.course_id, unit_id, lesson_id),
        )
        self.refresh_lesson_completion(unit_id, lesson_id)

    def record_attempt(
        self,
        unit_id: str,
        lesson_id: str,
        activity_type: str,
        prompt_id: str,
        user_answer: str,
        expected_answer: str,
        score: float,
        feedback: dict[str, Any] | None = None,
        passed: bool | None = None,
        affects_progression: bool = True,
        is_review_attempt: bool = False,
        machine_transcript: str | None = None,
        target_text: str | None = None,
        speaking_mode: str | None = None,
        transcription_provider: str | None = None,
        transcription_model: str | None = None,
        context_used: bool = False,
    ) -> None:
        passed_value = float(score) >= 70.0 if passed is None else passed
        self.db.execute(
            """
            INSERT INTO activity_attempts
            (course_id, unit_id, lesson_id, activity_type, prompt_id, user_answer, expected_answer,
             machine_transcript, target_text, speaking_mode, transcription_provider, transcription_model,
             context_used, score, passed, affects_progression, is_review_attempt, feedback_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                self.course.course_id,
                unit_id,
                lesson_id,
                activity_type,
                prompt_id,
                user_answer,
                expected_answer,
                machine_transcript,
                target_text,
                speaking_mode,
                transcription_provider,
                transcription_model,
                1 if context_used else 0,
                float(score),
                1 if passed_value else 0,
                1 if affects_progression else 0,
                1 if is_review_attempt else 0,
                json.dumps(feedback or {}, ensure_ascii=False),
                utc_now_iso(),
            ),
        )
        if affects_progression:
            if activity_type == "unit_test":
                self.refresh_unit_completion(unit_id)
            else:
                self.refresh_lesson_completion(unit_id, lesson_id)

    def save_activity_draft(
        self,
        unit_id: str,
        lesson_id: str,
        activity_type: str,
        prompt_id: str,
        user_answer: str,
    ) -> None:
        self.db.execute(
            """
            INSERT INTO activity_drafts
            (course_id, unit_id, lesson_id, activity_type, prompt_id, user_answer, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(course_id, unit_id, lesson_id, activity_type, prompt_id)
            DO UPDATE SET user_answer = excluded.user_answer, updated_at = excluded.updated_at
            """,
            (
                self.course.course_id,
                unit_id,
                lesson_id,
                activity_type,
                prompt_id,
                user_answer,
                utc_now_iso(),
            ),
        )

    def get_activity_draft(
        self,
        unit_id: str,
        lesson_id: str,
        activity_type: str,
        prompt_id: str,
    ) -> str | None:
        draft = self.db.query_one(
            """
            SELECT user_answer
            FROM activity_drafts
            WHERE course_id = ?
              AND unit_id = ?
              AND lesson_id = ?
              AND activity_type = ?
              AND prompt_id = ?
            """,
            (self.course.course_id, unit_id, lesson_id, activity_type, prompt_id),
        )
        if draft is not None:
            return str(draft["user_answer"] or "")

        attempt = self.db.query_one(
            """
            SELECT user_answer
            FROM activity_attempts
            WHERE course_id = ?
              AND unit_id = ?
              AND lesson_id = ?
              AND activity_type = ?
              AND prompt_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (self.course.course_id, unit_id, lesson_id, activity_type, prompt_id),
        )
        if attempt is None:
            return None
        return str(attempt["user_answer"] or "")

    def refresh_lesson_completion(self, unit_id: str, lesson_id: str) -> bool:
        started = time.perf_counter()
        unit = self.course.find_unit(unit_id)
        lesson = self.course.find_lesson(unit_id, lesson_id)
        if not unit or not lesson:
            return False
        progress = self._raw_lesson_progress(unit_id, lesson_id)
        complete = self._lesson_is_complete(unit, lesson, progress)
        self.db.execute(
            """
            UPDATE lessons_progress
            SET completed = ?, completed_at = CASE WHEN ? = 1 THEN COALESCE(completed_at, ?) ELSE completed_at END
            WHERE course_id = ? AND unit_id = ? AND lesson_id = ?
            """,
            (1 if complete else 0, 1 if complete else 0, utc_now_iso(), self.course.course_id, unit_id, lesson_id),
        )
        self.refresh_unit_unlocks()
        PERF_LOGGER.info(
            "Progress lesson refresh for %s/%s completed in %.3fs",
            unit_id,
            lesson_id,
            time.perf_counter() - started,
        )
        return complete

    def save_unit_test_score(self, unit_id: str, score: float, feedback: dict[str, Any] | None = None) -> bool:
        unit = self.course.find_unit(unit_id)
        if not unit:
            raise ValueError(f"Unknown unit: {unit_id}")
        passed = float(score) >= unit.unit_test.passing_score
        self.db.execute(
            """
            INSERT INTO unit_tests (course_id, unit_id, score, passed, feedback_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                self.course.course_id,
                unit_id,
                float(score),
                1 if passed else 0,
                json.dumps(feedback or {}, ensure_ascii=False),
                utc_now_iso(),
            ),
        )
        current_progress = self._raw_unit_progress(unit_id)
        current_best = float(current_progress.get("best_score") or 0)
        best_score = max(current_best, float(score))
        completed = self._unit_is_complete(unit, best_score=best_score)
        self.db.execute(
            """
            UPDATE units_progress
            SET best_score = ?, completed = ?, completed_at = CASE WHEN ? = 1 THEN COALESCE(completed_at, ?) ELSE completed_at END
            WHERE course_id = ? AND unit_id = ?
            """,
            (
                best_score,
                1 if completed else 0,
                1 if completed else 0,
                utc_now_iso(),
                self.course.course_id,
                unit_id,
            ),
        )
        self.last_srs_export_result = None
        if completed:
            self.last_srs_export_result = self.export_unit_to_srs(unit_id)
        self.refresh_unit_unlocks()
        return passed

    def refresh_unit_completion(self, unit_id: str) -> bool:
        unit = self.course.find_unit(unit_id)
        if not unit:
            return False
        current_progress = self._raw_unit_progress(unit_id)
        best_score = float(current_progress.get("best_score") or 0)
        completed = self._unit_is_complete(unit, best_score=best_score)
        self.db.execute(
            """
            UPDATE units_progress
            SET completed = ?, completed_at = CASE WHEN ? = 1 THEN COALESCE(completed_at, ?) ELSE completed_at END
            WHERE course_id = ? AND unit_id = ?
            """,
            (1 if completed else 0, 1 if completed else 0, utc_now_iso(), self.course.course_id, unit_id),
        )
        self.refresh_unit_unlocks()
        return completed

    def refresh_unit_unlocks(self) -> None:
        started = time.perf_counter()
        progress = self.all_unit_progress()
        for unit in self.course.units:
            unlocked = self.unlocks.unit_is_unlocked(self.course, unit, progress)
            self.db.execute(
                """
                UPDATE units_progress
                SET unlocked = ?
                WHERE course_id = ? AND unit_id = ?
                """,
                (1 if unlocked else 0, self.course.course_id, unit.id),
            )
        PERF_LOGGER.info(
            "Progress unit unlock refresh for %s completed in %.3fs",
            self.course.course_id,
            time.perf_counter() - started,
        )

    def unit_test_unlocked(self, unit: Unit) -> bool:
        return self.unlocks.unit_test_is_unlocked(unit, self.all_lesson_progress_for_unit(unit))

    def is_unit_test_unlocked(self, unit: Unit) -> bool:
        return self.unit_test_unlocked(unit)

    def lesson_unlocked(self, unit: Unit, lesson: Lesson) -> bool:
        return self.unlocks.lesson_is_unlocked(unit, lesson, self.all_lesson_progress_for_unit(unit))

    def get_required_task_count(self, unit: Unit, lesson: Lesson) -> int:
        return get_required_task_count(unit, lesson)

    def get_completed_task_count(self, unit_id: str, lesson_id: str) -> int:
        unit = self.course.find_unit(unit_id)
        lesson = self.course.find_lesson(unit_id, lesson_id)
        if not unit or not lesson:
            return 0
        return self._count_lesson_completed_tasks(unit, lesson, self._raw_lesson_progress(unit_id, lesson_id))

    def get_required_translation_tile_count(self, unit: Unit) -> int:
        return len(self._translation_tile_prompt_ids_for_unit(unit))

    def get_attempted_translation_tile_count(self, unit: Unit) -> int:
        prompt_ids = self._translation_tile_prompt_ids_for_unit(unit)
        return self._count_attempted_prompt_ids(
            unit.id,
            TRANSLATION_TILE_LESSON_ID,
            TRANSLATION_TILE_ACTIVITY_TYPE,
            prompt_ids,
        )

    def get_completed_translation_tile_count(self, unit: Unit) -> int:
        prompt_ids = self._translation_tile_prompt_ids_for_unit(unit)
        return self._count_passed_prompt_ids(
            unit.id,
            TRANSLATION_TILE_LESSON_ID,
            TRANSLATION_TILE_ACTIVITY_TYPE,
            prompt_ids,
        )

    def get_attempted_translation_tile_prompt_ids(self, prompt_ids: list[str]) -> set[str]:
        return self._matching_translation_tile_prompt_ids(prompt_ids, passed_only=False)

    def get_completed_translation_tile_prompt_ids(self, prompt_ids: list[str]) -> set[str]:
        return self._matching_translation_tile_prompt_ids(prompt_ids, passed_only=True)

    def is_translation_tile_activity_complete(self, unit: Unit) -> bool:
        required = self.get_required_translation_tile_count(unit)
        if required <= 0:
            return False
        return self.get_attempted_translation_tile_count(unit) >= required

    def record_translation_tile_attempt(self, unit_id: str, result: TranslationTileGradeResult) -> None:
        self.record_translation_tile_result(unit_id, result)

    def record_translation_tile_result(self, unit_id: str, result: TranslationTileGradeResult) -> None:
        expected_sequence = (
            "|".join(result.accepted_sequences[0])
            if result.accepted_sequences
            else (result.accepted_answer_texts[0] if result.accepted_answer_texts else "")
        )
        self.record_attempt(
            unit_id,
            TRANSLATION_TILE_LESSON_ID,
            TRANSLATION_TILE_ACTIVITY_TYPE,
            result.prompt_id,
            "|".join(result.learner_sequence),
            expected_sequence,
            100.0 if result.is_correct else 0.0,
            result.to_dict(),
            passed=result.is_correct,
        )

    def is_lesson_complete(self, unit: Unit, lesson: Lesson) -> bool:
        return self._lesson_is_complete(unit, lesson, self._raw_lesson_progress(unit.id, lesson.id))

    def is_unit_complete(self, unit: Unit) -> bool:
        progress = self._raw_unit_progress(unit.id)
        return self._unit_is_complete(unit, best_score=float(progress.get("best_score") or 0))

    def get_due_vocab(self, limit: int = 20) -> list[dict[str, Any]]:
        cards = self.srs.search_cards(state="review", source="unit-generated", limit=limit)
        return cards

    def due_vocab_count(self) -> int:
        return int(self.srs.get_stats()["due_today"])

    def review_vocab(self, vocab_item_id: int, quality_score: int) -> ReviewState:
        row = self.db.query_one("SELECT * FROM vocab_review WHERE vocab_item_id = ?", (vocab_item_id,))
        if row is None:
            raise ValueError(f"Unknown vocab_item_id: {vocab_item_id}")
        state = ReviewState(
            ease_factor=float(row["ease_factor"] or 2.5),
            interval_days=int(row["interval_days"] or 0),
            repetition_count=int(row["repetition_count"] or 0),
            status=str(row["status"] or "new"),
        )
        new_state = self.srs.review(state, quality_score)
        self.db.execute(
            """
            UPDATE vocab_review
            SET ease_factor = ?, interval_days = ?, repetition_count = ?, due_at = ?,
                last_reviewed_at = ?, status = ?
            WHERE vocab_item_id = ?
            """,
            (
                new_state.ease_factor,
                new_state.interval_days,
                new_state.repetition_count,
                new_state.due_at.isoformat() if new_state.due_at else None,
                new_state.last_reviewed_at.isoformat() if new_state.last_reviewed_at else None,
                new_state.status,
                vocab_item_id,
            ),
        )
        return new_state

    def reset_progress(self) -> None:
        self.srs.reset_all_scheduling()
        for table in [
            "unit_tests",
            "activity_drafts",
            "activity_attempts",
            "unit_vocab_study",
            "vocab_review",
            "vocab_items",
            "lessons_progress",
            "units_progress",
        ]:
            self.db.execute(f"DELETE FROM {table}")
        self.ensure_course_rows()

    def export_unit_to_srs(self, unit_id: str) -> SRSExportResult:
        unit = self.course.find_unit(unit_id)
        if not unit:
            raise ValueError(f"Unknown unit: {unit_id}")
        if not self.unit_vocab_ready_for_srs(unit_id):
            return SRSExportResult(
                unit_id=unit_id,
                exported=False,
                message="Complete Lesson 2 vocabulary study before adding these cards to SRS.",
            )
        return self.srs.export_unit_vocabulary(unit, self.course.course_id)

    def unit_vocab_ready_for_srs(self, unit_id: str) -> bool:
        unit = self.course.find_unit(unit_id)
        if not unit:
            return False
        return self._unit_vocab_ready_for_srs(unit)

    def export_completed_units_to_srs(self) -> list[SRSExportResult]:
        results: list[SRSExportResult] = []
        for unit in self.course.units:
            if self.get_unit_progress(unit.id).get("completed") and self._unit_vocab_ready_for_srs(unit):
                results.append(self.srs.export_unit_vocabulary(unit, self.course.course_id))
        return results

    def _unit_vocab_ready_for_srs(self, unit: Unit) -> bool:
        vocab_lessons = [lesson for lesson in unit.lessons if lesson.vocabulary]
        if not vocab_lessons:
            return not bool(unit.unit_vocabulary)
        return all(
            self._lesson_is_complete(unit, lesson, self._raw_lesson_progress(unit.id, lesson.id))
            for lesson in vocab_lessons
        )

    def _decorate_lesson_progress(self, unit: Unit, lesson: Lesson, progress: dict[str, Any]) -> None:
        required = self.get_required_task_count(unit, lesson)
        completed_tasks = self._count_lesson_completed_tasks(unit, lesson, progress)
        attempted_tasks = self._count_lesson_attempted_tasks(unit, lesson, progress)
        complete = self._lesson_is_complete(unit, lesson, progress)
        progress["required_task_count"] = required
        progress["completed_task_count"] = completed_tasks
        progress["attempted_task_count"] = attempted_tasks
        progress["computed_completed"] = 1 if complete else 0
        progress["completed"] = 1 if complete else 0

    def _decorate_unit_progress(self, unit: Unit, progress: dict[str, Any]) -> None:
        required = self._unit_test_required_task_count(unit)
        completed_tasks = self._unit_test_completed_task_count(unit)
        best_score = float(progress.get("best_score") or 0)
        complete = self._unit_is_complete(unit, best_score=best_score)
        progress["unit_test_required_task_count"] = required
        progress["unit_test_completed_task_count"] = completed_tasks
        progress["computed_completed"] = 1 if complete else 0
        progress["completed"] = 1 if complete else 0

    def _lesson_is_complete(self, unit: Unit, lesson: Lesson, progress: dict[str, Any]) -> bool:
        checks: list[bool] = []
        if lesson.has_grammar_content():
            checks.append(bool(progress.get("grammar_done")))
        if lesson.vocabulary:
            checks.append(bool(progress.get("vocab_done")) or self._lesson_vocab_is_complete(unit, lesson))
        if lesson.reading_items:
            checks.append(self._question_activity_is_complete(unit.id, lesson, "reading"))
        if lesson.listening_items:
            checks.append(self._question_activity_is_complete(unit.id, lesson, "listening"))
        if lesson.writing_prompts:
            checks.append(self._prompt_activity_is_complete(unit.id, lesson, "writing"))
        if lesson.speaking_prompts:
            checks.append(self._prompt_activity_is_complete(unit.id, lesson, "speaking"))
        if lesson.quiz:
            checks.append(self._question_activity_is_complete(unit.id, lesson, "quiz"))
        return bool(checks) and all(checks)

    def _lesson_vocab_is_complete(self, unit: Unit, lesson: Lesson) -> bool:
        if not lesson.vocabulary:
            return False
        hungarian_values = [item.hungarian for item in lesson.vocabulary if item.hungarian]
        if not hungarian_values:
            return False
        placeholders = ",".join("?" for _ in hungarian_values)
        row = self.db.query_one(
            f"""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN uvs.completed_for_unit = 1 THEN 1 ELSE 0 END) AS completed
            FROM vocab_items vi
            LEFT JOIN unit_vocab_study uvs
              ON uvs.vocab_item_id = vi.id
             AND uvs.course_id = vi.course_id
             AND uvs.unit_id = vi.unit_id
            WHERE vi.course_id = ?
              AND vi.unit_id = ?
              AND vi.lesson_id = ?
              AND vi.hungarian IN ({placeholders})
            """,
            (self.course.course_id, unit.id, lesson.id, *hungarian_values),
        )
        if not row:
            return False
        total = int(row["total"] or 0)
        completed = int(row["completed"] or 0)
        return total > 0 and completed >= total

    def _question_activity_is_complete(self, unit_id: str, lesson: Lesson, activity_type: str) -> bool:
        question_ids = _question_ids_for_activity(lesson, activity_type)
        if not question_ids:
            return False
        if self._count_attempted_prompt_ids(unit_id, lesson.id, activity_type, question_ids) < len(question_ids):
            return False
        return self._best_average_score(unit_id, lesson.id, activity_type, question_ids) >= _threshold_for_activity(
            lesson,
            activity_type,
        )

    def _prompt_activity_is_complete(self, unit_id: str, lesson: Lesson, activity_type: str) -> bool:
        prompt_ids = _prompt_ids_for_activity(lesson, activity_type)
        if not prompt_ids:
            return False
        return self._count_passed_prompt_ids(unit_id, lesson.id, activity_type, prompt_ids) >= len(prompt_ids)

    def _count_lesson_completed_tasks(self, unit: Unit, lesson: Lesson, progress: dict[str, Any]) -> int:
        completed = 0
        if lesson.has_grammar_content() and progress.get("grammar_done"):
            completed += 1
        if lesson.vocabulary and (progress.get("vocab_done") or self._lesson_vocab_is_complete(unit, lesson)):
            completed += len(lesson.vocabulary)
        for activity_type in QUESTION_ACTIVITY_TYPES:
            question_ids = _question_ids_for_activity(lesson, activity_type)
            completed += self._count_attempted_prompt_ids(unit.id, lesson.id, activity_type, question_ids)
        for activity_type in PROMPT_ACTIVITY_TYPES:
            prompt_ids = _prompt_ids_for_activity(lesson, activity_type)
            completed += self._count_passed_prompt_ids(unit.id, lesson.id, activity_type, prompt_ids)
        return completed

    def _count_lesson_attempted_tasks(self, unit: Unit, lesson: Lesson, progress: dict[str, Any]) -> int:
        attempted = 0
        if lesson.has_grammar_content() and progress.get("grammar_done"):
            attempted += 1
        if lesson.vocabulary and (progress.get("vocab_done") or self._lesson_vocab_is_complete(unit, lesson)):
            attempted += len(lesson.vocabulary)
        for activity_type in QUESTION_ACTIVITY_TYPES:
            question_ids = _question_ids_for_activity(lesson, activity_type)
            attempted += self._count_attempted_prompt_ids(unit.id, lesson.id, activity_type, question_ids)
        for activity_type in PROMPT_ACTIVITY_TYPES:
            prompt_ids = _prompt_ids_for_activity(lesson, activity_type)
            attempted += self._count_attempted_prompt_ids(unit.id, lesson.id, activity_type, prompt_ids)
        return attempted

    def _count_attempted_prompt_ids(
        self,
        unit_id: str,
        lesson_id: str,
        activity_type: str,
        prompt_ids: list[str],
    ) -> int:
        return len(self._matching_prompt_ids(unit_id, lesson_id, activity_type, prompt_ids, passed_only=False))

    def _count_passed_prompt_ids(
        self,
        unit_id: str,
        lesson_id: str,
        activity_type: str,
        prompt_ids: list[str],
    ) -> int:
        return len(self._matching_prompt_ids(unit_id, lesson_id, activity_type, prompt_ids, passed_only=True))

    def _matching_prompt_ids(
        self,
        unit_id: str,
        lesson_id: str,
        activity_type: str,
        prompt_ids: list[str],
        *,
        passed_only: bool,
    ) -> set[str]:
        if not prompt_ids:
            return set()
        placeholders = ",".join("?" for _ in prompt_ids)
        passed_clause = "AND passed = 1" if passed_only else ""
        rows = self.db.query_all(
            f"""
            SELECT DISTINCT prompt_id
            FROM activity_attempts
            WHERE course_id = ?
              AND unit_id = ?
              AND lesson_id = ?
              AND activity_type = ?
              AND affects_progression = 1
              {passed_clause}
              AND prompt_id IN ({placeholders})
            """,
            (self.course.course_id, unit_id, lesson_id, activity_type, *prompt_ids),
        )
        return {str(row["prompt_id"]) for row in rows}

    def _translation_tile_prompt_ids_for_unit(self, unit: Unit) -> list[str]:
        unit_number = unit.unit_number or unit.number
        rows = self.db.query_all(
            """
            SELECT DISTINCT prompt_id
            FROM translation_tile_prompts
            WHERE course_id = ?
              AND status = 'ready'
              AND (unit_id = ? OR (? > 0 AND unit_number = ?))
            ORDER BY prompt_id
            """,
            (self.course.course_id, unit.id, unit_number, unit_number),
        )
        return [str(row["prompt_id"]) for row in rows]

    def _matching_translation_tile_prompt_ids(self, prompt_ids: list[str], *, passed_only: bool) -> set[str]:
        clean_prompt_ids = [prompt_id for prompt_id in dict.fromkeys(prompt_ids) if prompt_id]
        if not clean_prompt_ids:
            return set()
        placeholders = ",".join("?" for _ in clean_prompt_ids)
        passed_clause = "AND passed = 1" if passed_only else ""
        rows = self.db.query_all(
            f"""
            SELECT DISTINCT prompt_id
            FROM activity_attempts
            WHERE course_id = ?
              AND lesson_id = ?
              AND activity_type = ?
              AND affects_progression = 1
              {passed_clause}
              AND prompt_id IN ({placeholders})
            """,
            (self.course.course_id, TRANSLATION_TILE_LESSON_ID, TRANSLATION_TILE_ACTIVITY_TYPE, *clean_prompt_ids),
        )
        return {str(row["prompt_id"]) for row in rows}

    def _best_average_score(self, unit_id: str, lesson_id: str, activity_type: str, prompt_ids: list[str]) -> float:
        if not prompt_ids:
            return 0.0
        placeholders = ",".join("?" for _ in prompt_ids)
        rows = self.db.query_all(
            f"""
            SELECT prompt_id, MAX(score) AS best_score
            FROM activity_attempts
            WHERE course_id = ?
              AND unit_id = ?
              AND lesson_id = ?
              AND activity_type = ?
              AND affects_progression = 1
              AND prompt_id IN ({placeholders})
            GROUP BY prompt_id
            """,
            (self.course.course_id, unit_id, lesson_id, activity_type, *prompt_ids),
        )
        best_scores = {str(row["prompt_id"]): float(row["best_score"] or 0) for row in rows}
        if len(best_scores) < len(prompt_ids):
            return 0.0
        return sum(best_scores.get(prompt_id, 0.0) for prompt_id in prompt_ids) / len(prompt_ids)

    def _unit_test_required_task_count(self, unit: Unit) -> int:
        return len(unit.unit_test.questions)

    def _unit_test_completed_task_count(self, unit: Unit) -> int:
        question_ids = [question.id for question in unit.unit_test.questions]
        if not question_ids:
            return 0
        return self._count_attempted_prompt_ids(unit.id, unit.unit_test.id, "unit_test", question_ids)

    def _unit_test_is_complete(self, unit: Unit) -> bool:
        required = self._unit_test_required_task_count(unit)
        if required <= 0:
            return False
        return self._unit_test_completed_task_count(unit) >= required

    def _unit_is_complete(self, unit: Unit, *, best_score: float) -> bool:
        return self._unit_test_is_complete(unit) and best_score >= unit.unit_test.passing_score
