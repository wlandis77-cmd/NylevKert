from __future__ import annotations

import random
from typing import Any

from app.core.models import Course
from app.core.progress_service import utc_now_iso
from app.core.text_normalization import normalize_answer
from app.storage.database import Database


class UnitVocabStudyService:
    """Tracks the in-unit vocabulary workflow.

    This is intentionally separate from global SRS review. Unit vocabulary study
    answers the question "has this word been learned enough to complete the
    current unit?" while SRS answers "when should this word be reviewed again?"
    """

    def __init__(self, db: Database, course: Course) -> None:
        self.db = db
        self.course = course

    def initialize_unit_vocab_study(self, unit_id: str) -> int:
        rows = self.db.query_all(
            """
            SELECT id FROM vocab_items
            WHERE course_id = ? AND unit_id = ?
            ORDER BY id ASC
            """,
            (self.course.course_id, unit_id),
        )
        existing_max = self._max_queue_position(unit_id)
        inserted = 0
        for offset, row in enumerate(rows, start=1):
            cursor = self.db.execute(
                """
                INSERT OR IGNORE INTO unit_vocab_study
                (course_id, unit_id, vocab_item_id, queue_position)
                VALUES (?, ?, ?, ?)
                """,
                (self.course.course_id, unit_id, int(row["id"]), existing_max + offset),
            )
            inserted += cursor.rowcount
        return inserted

    def get_next_vocab_card(self, unit_id: str) -> dict[str, Any] | None:
        if self._study_row_count(unit_id) == 0:
            self.initialize_unit_vocab_study(unit_id)
        row = self.db.query_one(
            """
            SELECT uvs.*, vi.hungarian, vi.english, vi.part_of_speech, vi.example_sentence,
                   vi.example_translation, vi.lemma, vi.display_form, vi.english_gloss,
                   vi.functional_role, vi.batch_id
            FROM unit_vocab_study uvs
            JOIN vocab_items vi ON vi.id = uvs.vocab_item_id
            WHERE uvs.course_id = ? AND uvs.unit_id = ? AND uvs.completed_for_unit = 0
            ORDER BY uvs.queue_position ASC, uvs.id ASC
            LIMIT 1
            """,
            (self.course.course_id, unit_id),
        )
        return dict(row) if row else None

    def get_next_vocab_cards(
        self,
        unit_id: str,
        limit: int = 5,
        *,
        step: str = "unreviewed",
        exclude_vocab_item_ids: set[int] | None = None,
    ) -> list[dict[str, Any]]:
        if self._study_row_count(unit_id) == 0:
            self.initialize_unit_vocab_study(unit_id)
        if limit <= 0:
            return []
        step_filters = {
            "unreviewed": "uvs.completed_for_unit = 0 AND uvs.flashcard_reviewed = 0",
            "choice": "uvs.completed_for_unit = 0 AND uvs.flashcard_reviewed = 1 AND uvs.multiple_choice_passed = 0",
            "writing": (
                "uvs.completed_for_unit = 0 AND uvs.flashcard_reviewed = 1 "
                "AND uvs.multiple_choice_passed = 1 AND uvs.writing_passed = 0"
            ),
            "incomplete": "uvs.completed_for_unit = 0",
        }
        if step not in step_filters:
            raise ValueError(f"Unsupported vocab study step: {step}")
        excluded = sorted(exclude_vocab_item_ids or set())
        exclude_clause = ""
        params: list[Any] = [self.course.course_id, unit_id]
        if excluded:
            placeholders = ", ".join("?" for _ in excluded)
            exclude_clause = f"AND uvs.vocab_item_id NOT IN ({placeholders})"
            params.extend(excluded)
        params.append(limit)
        rows = self.db.query_all(
            f"""
            SELECT uvs.*, vi.hungarian, vi.english, vi.part_of_speech, vi.example_sentence,
                   vi.example_translation, vi.lemma, vi.display_form, vi.english_gloss,
                   vi.functional_role, vi.batch_id
            FROM unit_vocab_study uvs
            JOIN vocab_items vi ON vi.id = uvs.vocab_item_id
            WHERE uvs.course_id = ? AND uvs.unit_id = ? AND {step_filters[step]}
                  {exclude_clause}
            ORDER BY uvs.queue_position ASC, uvs.id ASC
            LIMIT ?
            """,
            params,
        )
        return [dict(row) for row in rows]

    def multiple_choice_options(self, unit_id: str, vocab_item_id: int, count: int = 4) -> list[str]:
        item = self._vocab_item(vocab_item_id)
        if not item:
            raise ValueError(f"Unknown vocab_item_id: {vocab_item_id}")
        correct = str(item["hungarian"])
        rows = self.db.query_all(
            """
            SELECT hungarian FROM vocab_items
            WHERE course_id = ? AND unit_id = ? AND id != ? AND hungarian IS NOT NULL AND hungarian != ''
            ORDER BY id ASC
            """,
            (self.course.course_id, unit_id, vocab_item_id),
        )
        distractors = [str(row["hungarian"]) for row in rows if str(row["hungarian"]) != correct]
        unique_distractors = list(dict.fromkeys(distractors))
        random.shuffle(unique_distractors)
        options = [correct, *unique_distractors[: max(0, count - 1)]]
        random.shuffle(options)
        return options

    def reset_unit_vocab_study(self, unit_id: str) -> None:
        self.db.execute(
            "DELETE FROM unit_vocab_study WHERE course_id = ? AND unit_id = ?",
            (self.course.course_id, unit_id),
        )
        self.initialize_unit_vocab_study(unit_id)

    def mark_flashcard_reviewed(self, vocab_item_id: int) -> bool:
        self._update_step(vocab_item_id, "flashcard_reviewed", True)
        return self._after_step(vocab_item_id)

    def grade_vocab_multiple_choice(self, vocab_item_id: int, selected_answer: str) -> bool:
        item = self._vocab_item(vocab_item_id)
        if not item:
            raise ValueError(f"Unknown vocab_item_id: {vocab_item_id}")
        correct = normalize_answer(selected_answer) == normalize_answer(str(item["hungarian"]))
        if correct:
            self._update_step(vocab_item_id, "multiple_choice_passed", True)
        else:
            self._increment_attempt(vocab_item_id)
            self.move_card_to_back_if_incomplete(vocab_item_id)
        if correct:
            self._after_step(vocab_item_id)
        return correct

    def grade_vocab_written_recall(self, vocab_item_id: int, typed_answer: str) -> bool:
        item = self._vocab_item(vocab_item_id)
        if not item:
            raise ValueError(f"Unknown vocab_item_id: {vocab_item_id}")
        correct = normalize_answer(typed_answer) == normalize_answer(str(item["hungarian"]))
        if correct:
            self._update_step(vocab_item_id, "writing_passed", True)
            self._after_step(vocab_item_id)
        else:
            self._increment_attempt(vocab_item_id)
            self.move_card_to_back_if_incomplete(vocab_item_id)
        return correct

    def move_card_to_back_if_incomplete(self, vocab_item_id: int) -> None:
        row = self._study_row(vocab_item_id)
        if not row or row["completed_for_unit"]:
            return
        max_position = self._max_queue_position(str(row["unit_id"]))
        self.db.execute(
            """
            UPDATE unit_vocab_study
            SET queue_position = ?
            WHERE course_id = ? AND vocab_item_id = ?
            """,
            (max_position + 1, self.course.course_id, vocab_item_id),
        )

    def mark_vocab_complete_if_all_steps_done(self, vocab_item_id: int) -> bool:
        row = self._study_row(vocab_item_id)
        if not row:
            raise ValueError(f"Unknown vocab_item_id: {vocab_item_id}")
        complete = bool(row["flashcard_reviewed"]) and bool(row["multiple_choice_passed"]) and bool(row["writing_passed"])
        if complete:
            self.db.execute(
                """
                UPDATE unit_vocab_study
                SET completed_for_unit = 1
                WHERE course_id = ? AND vocab_item_id = ?
                """,
                (self.course.course_id, vocab_item_id),
            )
        return complete

    def get_unit_vocab_completion_percent(self, unit_id: str) -> float:
        if self._study_row_count(unit_id) == 0:
            self.initialize_unit_vocab_study(unit_id)
        row = self.db.query_one(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN completed_for_unit = 1 THEN 1 ELSE 0 END) AS completed
            FROM unit_vocab_study
            WHERE course_id = ? AND unit_id = ?
            """,
            (self.course.course_id, unit_id),
        )
        total = int(row["total"] or 0) if row else 0
        if total == 0:
            return 0.0
        completed = int(row["completed"] or 0)
        return completed / total * 100.0

    def get_unit_vocab_counts(self, unit_id: str) -> dict[str, int]:
        if self._study_row_count(unit_id) == 0:
            self.initialize_unit_vocab_study(unit_id)
        row = self.db.query_one(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN completed_for_unit = 1 THEN 1 ELSE 0 END) AS completed
            FROM unit_vocab_study
            WHERE course_id = ? AND unit_id = ?
            """,
            (self.course.course_id, unit_id),
        )
        total = int(row["total"] or 0) if row else 0
        completed = int(row["completed"] or 0) if row else 0
        return {"total": total, "completed": completed, "remaining": max(0, total - completed)}

    def is_unit_vocab_complete(self, unit_id: str) -> bool:
        if self._study_row_count(unit_id) == 0:
            self.initialize_unit_vocab_study(unit_id)
        row = self.db.query_one(
            """
            SELECT COUNT(*) AS remaining
            FROM unit_vocab_study
            WHERE course_id = ? AND unit_id = ? AND completed_for_unit = 0
            """,
            (self.course.course_id, unit_id),
        )
        return bool(row) and int(row["remaining"] or 0) == 0 and self._study_row_count(unit_id) > 0

    def _after_step(self, vocab_item_id: int) -> bool:
        self._increment_attempt(vocab_item_id)
        complete = self.mark_vocab_complete_if_all_steps_done(vocab_item_id)
        if not complete:
            self.move_card_to_back_if_incomplete(vocab_item_id)
        return complete

    def _update_step(self, vocab_item_id: int, column: str, value: bool) -> None:
        if column not in {"flashcard_reviewed", "multiple_choice_passed", "writing_passed"}:
            raise ValueError(f"Unsupported vocab study step: {column}")
        self.db.execute(
            f"""
            UPDATE unit_vocab_study
            SET {column} = ?
            WHERE course_id = ? AND vocab_item_id = ?
            """,
            (1 if value else 0, self.course.course_id, vocab_item_id),
        )

    def _increment_attempt(self, vocab_item_id: int) -> None:
        self.db.execute(
            """
            UPDATE unit_vocab_study
            SET attempts = attempts + 1, last_attempt_at = ?
            WHERE course_id = ? AND vocab_item_id = ?
            """,
            (utc_now_iso(), self.course.course_id, vocab_item_id),
        )

    def _study_row(self, vocab_item_id: int) -> dict[str, Any] | None:
        row = self.db.query_one(
            """
            SELECT * FROM unit_vocab_study
            WHERE course_id = ? AND vocab_item_id = ?
            """,
            (self.course.course_id, vocab_item_id),
        )
        return dict(row) if row else None

    def _vocab_item(self, vocab_item_id: int) -> dict[str, Any] | None:
        row = self.db.query_one(
            "SELECT * FROM vocab_items WHERE course_id = ? AND id = ?",
            (self.course.course_id, vocab_item_id),
        )
        return dict(row) if row else None

    def _study_row_count(self, unit_id: str) -> int:
        row = self.db.query_one(
            "SELECT COUNT(*) AS count FROM unit_vocab_study WHERE course_id = ? AND unit_id = ?",
            (self.course.course_id, unit_id),
        )
        return int(row["count"] or 0) if row else 0

    def _max_queue_position(self, unit_id: str) -> int:
        row = self.db.query_one(
            "SELECT MAX(queue_position) AS max_position FROM unit_vocab_study WHERE course_id = ? AND unit_id = ?",
            (self.course.course_id, unit_id),
        )
        return int(row["max_position"] or 0) if row else 0
