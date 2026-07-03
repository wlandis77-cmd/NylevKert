from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator

from app.identity import APP_SLUG


class Database:
    def __init__(self, path: Path | str = f"data/{APP_SLUG}.sqlite3") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._transaction_depth = 0
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.initialize()

    def initialize(self) -> None:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS units_progress (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                unit_id TEXT,
                unlocked INTEGER DEFAULT 0,
                completed INTEGER DEFAULT 0,
                best_score REAL DEFAULT 0,
                completed_at TEXT,
                UNIQUE(course_id, unit_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS lessons_progress (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                unit_id TEXT,
                lesson_id TEXT,
                grammar_done INTEGER DEFAULT 0,
                vocab_done INTEGER DEFAULT 0,
                reading_score REAL DEFAULT 0,
                listening_score REAL DEFAULT 0,
                writing_score REAL DEFAULT 0,
                speaking_score REAL DEFAULT 0,
                quiz_score REAL DEFAULT 0,
                completed INTEGER DEFAULT 0,
                completed_at TEXT,
                UNIQUE(course_id, unit_id, lesson_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS activity_attempts (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                unit_id TEXT,
                lesson_id TEXT,
                activity_type TEXT,
                prompt_id TEXT,
                user_answer TEXT,
                expected_answer TEXT,
                machine_transcript TEXT,
                target_text TEXT,
                speaking_mode TEXT,
                transcription_provider TEXT,
                transcription_model TEXT,
                context_used INTEGER DEFAULT 0,
                score REAL,
                passed INTEGER DEFAULT 0,
                affects_progression INTEGER DEFAULT 1,
                is_review_attempt INTEGER DEFAULT 0,
                feedback_json TEXT,
                created_at TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS activity_drafts (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                unit_id TEXT,
                lesson_id TEXT,
                activity_type TEXT,
                prompt_id TEXT,
                user_answer TEXT,
                updated_at TEXT,
                UNIQUE(course_id, unit_id, lesson_id, activity_type, prompt_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS vocab_items (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                unit_id TEXT,
                lesson_id TEXT,
                hungarian TEXT,
                english TEXT,
                part_of_speech TEXT,
                example_sentence TEXT,
                example_translation TEXT,
                lemma TEXT,
                display_form TEXT,
                english_gloss TEXT,
                functional_role TEXT,
                batch_id TEXT,
                UNIQUE(course_id, unit_id, lesson_id, hungarian)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS vocab_review (
                id INTEGER PRIMARY KEY,
                vocab_item_id INTEGER,
                ease_factor REAL DEFAULT 2.5,
                interval_days INTEGER DEFAULT 0,
                repetition_count INTEGER DEFAULT 0,
                due_at TEXT,
                last_reviewed_at TEXT,
                status TEXT DEFAULT 'new',
                UNIQUE(vocab_item_id),
                FOREIGN KEY(vocab_item_id) REFERENCES vocab_items(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS unit_tests (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                unit_id TEXT,
                score REAL,
                passed INTEGER,
                feedback_json TEXT,
                created_at TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS unit_vocab_study (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                unit_id TEXT,
                vocab_item_id INTEGER,
                flashcard_reviewed INTEGER DEFAULT 0,
                multiple_choice_passed INTEGER DEFAULT 0,
                writing_passed INTEGER DEFAULT 0,
                completed_for_unit INTEGER DEFAULT 0,
                queue_position INTEGER DEFAULT 0,
                attempts INTEGER DEFAULT 0,
                last_attempt_at TEXT,
                UNIQUE(course_id, unit_id, vocab_item_id),
                FOREIGN KEY(vocab_item_id) REFERENCES vocab_items(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS translation_tile_prompts (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                prompt_id TEXT,
                unit_id TEXT,
                unit_number INTEGER DEFAULT 0,
                cefr_level TEXT,
                exercise_type TEXT,
                source_language TEXT,
                target_language TEXT,
                english_prompt TEXT,
                target_grammar TEXT,
                required_vocabulary_hu TEXT,
                tile_set_id TEXT,
                difficulty TEXT,
                status TEXT,
                notes TEXT,
                imported_at TEXT,
                UNIQUE(course_id, prompt_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS translation_tile_answers (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                prompt_id TEXT,
                answer_id TEXT,
                accepted_answer_hu TEXT,
                tile_sequence_hu TEXT,
                is_primary INTEGER DEFAULT 0,
                notes TEXT,
                UNIQUE(course_id, prompt_id, answer_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS translation_tile_tiles (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                tile_set_id TEXT,
                tile_text_hu TEXT,
                tile_type TEXT,
                is_required INTEGER DEFAULT 0,
                sort_order INTEGER DEFAULT 0,
                notes TEXT
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_translation_tile_prompts_unit
            ON translation_tile_prompts(course_id, unit_id, unit_number, status)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_translation_tile_answers_prompt
            ON translation_tile_answers(course_id, prompt_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_translation_tile_tiles_set
            ON translation_tile_tiles(course_id, tile_set_id, sort_order)
            """,
            """
            CREATE TABLE IF NOT EXISTS srs_decks (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                description TEXT,
                created_at TEXT,
                updated_at TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS srs_deck_options (
                deck_id TEXT PRIMARY KEY,
                new_cards_per_day INTEGER DEFAULT 20,
                max_reviews_per_day INTEGER DEFAULT 100,
                learning_steps_minutes_json TEXT DEFAULT '[1, 10]',
                relearning_steps_minutes_json TEXT DEFAULT '[10]',
                learn_ahead_limit_minutes INTEGER DEFAULT 20,
                graduating_interval_days INTEGER DEFAULT 1,
                easy_interval_days INTEGER DEFAULT 4,
                retention_target REAL DEFAULT 0.85,
                max_interval_days INTEGER DEFAULT 36500,
                bury_related_new_cards INTEGER DEFAULT 0,
                bury_related_reviews INTEGER DEFAULT 0,
                updated_at TEXT,
                FOREIGN KEY(deck_id) REFERENCES srs_decks(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS srs_notes (
                id TEXT PRIMARY KEY,
                deck_id TEXT NOT NULL,
                source_type TEXT,
                source_unit_id TEXT,
                source_lesson_id TEXT,
                source_item_id TEXT,
                note_type TEXT,
                fields_json TEXT,
                tags_json TEXT,
                created_at TEXT,
                updated_at TEXT,
                FOREIGN KEY(deck_id) REFERENCES srs_decks(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS srs_cards (
                id TEXT PRIMARY KEY,
                note_id TEXT NOT NULL,
                deck_id TEXT NOT NULL,
                source_key TEXT NOT NULL UNIQUE,
                source_type TEXT,
                source_unit_id TEXT,
                source_lesson_id TEXT,
                source_item_id TEXT,
                card_type TEXT,
                front TEXT,
                back TEXT,
                front_language TEXT,
                back_language TEXT,
                accepted_answers_json TEXT DEFAULT '[]',
                example_hungarian TEXT,
                example_english TEXT,
                tags TEXT,
                queue_state TEXT DEFAULT 'new',
                due_at TEXT,
                interval_days INTEGER DEFAULT 0,
                ease_factor REAL DEFAULT 2.5,
                difficulty REAL,
                stability REAL,
                learning_step_index INTEGER DEFAULT 0,
                lapses INTEGER DEFAULT 0,
                reviews INTEGER DEFAULT 0,
                review_count INTEGER DEFAULT 0,
                correct_count INTEGER DEFAULT 0,
                incorrect_count INTEGER DEFAULT 0,
                last_reviewed_at TEXT,
                created_at TEXT,
                updated_at TEXT,
                is_suspended INTEGER DEFAULT 0,
                is_deleted INTEGER DEFAULT 0,
                FOREIGN KEY(note_id) REFERENCES srs_notes(id),
                FOREIGN KEY(deck_id) REFERENCES srs_decks(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS srs_review_log (
                id INTEGER PRIMARY KEY,
                card_id TEXT,
                deck_id TEXT,
                rating TEXT,
                previous_queue_state TEXT,
                next_queue_state TEXT,
                previous_due_at TEXT,
                next_due_at TEXT,
                previous_interval_days INTEGER,
                next_interval_days INTEGER,
                previous_ease_factor REAL,
                next_ease_factor REAL,
                typed_answer TEXT,
                answered_correctly INTEGER,
                reviewed_at TEXT,
                FOREIGN KEY(card_id) REFERENCES srs_cards(id),
                FOREIGN KEY(deck_id) REFERENCES srs_decks(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS srs_unit_exports (
                id INTEGER PRIMARY KEY,
                course_id TEXT,
                unit_id TEXT,
                exported_at TEXT,
                notes_created INTEGER DEFAULT 0,
                cards_created INTEGER DEFAULT 0,
                UNIQUE(course_id, unit_id)
            )
            """,
        ]
        with self._lock:
            for statement in statements:
                self.connection.execute(statement)
            self._ensure_columns(
                "activity_attempts",
                {
                    "passed": "INTEGER DEFAULT 0",
                    "affects_progression": "INTEGER DEFAULT 1",
                    "is_review_attempt": "INTEGER DEFAULT 0",
                    "machine_transcript": "TEXT",
                    "target_text": "TEXT",
                    "speaking_mode": "TEXT",
                    "transcription_provider": "TEXT",
                    "transcription_model": "TEXT",
                    "context_used": "INTEGER DEFAULT 0",
                },
            )
            self._ensure_columns(
                "vocab_items",
                {
                    "example_translation": "TEXT",
                    "lemma": "TEXT",
                    "display_form": "TEXT",
                    "english_gloss": "TEXT",
                    "functional_role": "TEXT",
                    "batch_id": "TEXT",
                },
            )
            self._ensure_columns(
                "srs_cards",
                {
                    "source_type": "TEXT",
                    "source_unit_id": "TEXT",
                    "source_lesson_id": "TEXT",
                    "source_item_id": "TEXT",
                    "front_language": "TEXT",
                    "back_language": "TEXT",
                    "accepted_answers_json": "TEXT DEFAULT '[]'",
                    "difficulty": "REAL",
                    "stability": "REAL",
                    "learning_step_index": "INTEGER DEFAULT 0",
                    "review_count": "INTEGER DEFAULT 0",
                    "correct_count": "INTEGER DEFAULT 0",
                    "incorrect_count": "INTEGER DEFAULT 0",
                    "is_suspended": "INTEGER DEFAULT 0",
                    "is_deleted": "INTEGER DEFAULT 0",
                },
            )
            self._ensure_columns(
                "srs_deck_options",
                {
                    "learn_ahead_limit_minutes": "INTEGER DEFAULT 20",
                },
            )
            self._ensure_columns(
                "srs_review_log",
                {
                    "typed_answer": "TEXT",
                    "answered_correctly": "INTEGER",
                },
            )
            self._ensure_indexes()
            self.connection.commit()

    def _ensure_columns(self, table: str, columns: dict[str, str]) -> None:
        existing = {
            str(row["name"])
            for row in self.connection.execute(f"PRAGMA table_info({table})").fetchall()
        }
        for column_name, definition in columns.items():
            if column_name not in existing:
                self.connection.execute(f"ALTER TABLE {table} ADD COLUMN {column_name} {definition}")

    def _ensure_indexes(self) -> None:
        index_statements = [
            """
            CREATE INDEX IF NOT EXISTS idx_activity_attempts_progress
            ON activity_attempts(course_id, unit_id, lesson_id, activity_type, affects_progression, prompt_id, passed)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_activity_attempts_translation_progress
            ON activity_attempts(course_id, lesson_id, activity_type, affects_progression, prompt_id, passed)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_unit_vocab_study_queue
            ON unit_vocab_study(course_id, unit_id, completed_for_unit, queue_position)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_srs_cards_due
            ON srs_cards(deck_id, is_deleted, is_suspended, queue_state, due_at)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_srs_cards_source_unit
            ON srs_cards(source_type, source_unit_id, is_deleted)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_srs_review_log_deck_reviewed
            ON srs_review_log(deck_id, reviewed_at)
            """,
        ]
        for statement in index_statements:
            self.connection.execute(statement)

    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            cursor = self.connection.execute(sql, tuple(params))
            if self._transaction_depth == 0:
                self.connection.commit()
            return cursor

    def executemany(self, sql: str, seq_of_params: Iterable[Iterable[Any]]) -> None:
        with self._lock:
            self.connection.executemany(sql, seq_of_params)
            if self._transaction_depth == 0:
                self.connection.commit()

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self.connection.execute(sql, tuple(params)).fetchone()

    def query_all(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self.connection.execute(sql, tuple(params)).fetchall())

    def close(self) -> None:
        with self._lock:
            self.connection.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            self._transaction_depth += 1
            try:
                yield
            except Exception:
                if self._transaction_depth == 1:
                    self.connection.rollback()
                raise
            else:
                if self._transaction_depth == 1:
                    self.connection.commit()
            finally:
                self._transaction_depth -= 1
