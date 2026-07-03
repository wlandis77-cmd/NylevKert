from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Any, Iterable

from app.core.dictionary_models import DictionaryLookupResult
from app.core.models import Unit, VocabularyItem
from app.storage.database import Database


DEFAULT_DECK_ID = "hungarian-vocabulary"
DEFAULT_DECK_NAME = "Hungarian Vocabulary"
DEFAULT_DECK_DESCRIPTION = "Vocabulary cards unlocked from completed unit vocabulary study."
DEFAULT_LEARNING_STEPS_MINUTES = (1, 10)
DEFAULT_RELEARNING_STEPS_MINUTES = (10,)
DEFAULT_LEARN_AHEAD_LIMIT_MINUTES = 20

QUEUE_NEW = "new"
QUEUE_LEARNING = "learning"
QUEUE_REVIEW = "review"
QUEUE_RELEARNING = "relearning"
QUEUE_SUSPENDED = "suspended"

RATING_AGAIN = "Again"
RATING_HARD = "Hard"
RATING_GOOD = "Good"
RATINGS = {RATING_AGAIN, RATING_HARD, RATING_GOOD}
HUNGARIAN_ACCENT_RE = re.compile(
    r"[\u00c1\u00c9\u00cd\u00d3\u00d6\u0150\u00da\u00dc\u0170\u00e1\u00e9\u00ed\u00f3\u00f6\u0151\u00fa\u00fc\u0171]"
)
HUNGARIAN_DIGRAPHS = ("cs", "dzs", "gy", "ly", "ny", "sz", "ty", "zs")
ENGLISH_PROMPT_PREFIXES = ("to ", "a ", "an ", "the ")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().isoformat()


def srs_card_audio_text(card: dict[str, Any]) -> str:
    """Return the Hungarian side of an SRS card when it can be inferred."""
    front = str(card.get("front") or "").strip()
    back = str(card.get("back") or "").strip()
    front_language = str(card.get("front_language") or "").strip()
    back_language = str(card.get("back_language") or "").strip()
    if front and _is_hungarian_language(front_language):
        return front
    if back and _is_hungarian_language(back_language):
        return back
    if back and _looks_like_english_prompt(front):
        return back
    for text in (front, back):
        if text and _has_hungarian_audio_marker(text):
            return text
    return back or front


def _is_hungarian_language(language: str) -> bool:
    normalized = language.strip().casefold()
    return normalized in {"hungarian", "hu", "hu-hu"}


def _looks_like_english_prompt(text: str) -> bool:
    normalized = text.strip().casefold()
    return bool(normalized) and (
        normalized.startswith(ENGLISH_PROMPT_PREFIXES)
        or " / " in normalized
        or normalized.startswith("which ")
        or normalized.startswith("what ")
    )


def _has_hungarian_audio_marker(text: str) -> bool:
    normalized = text.casefold()
    return bool(HUNGARIAN_ACCENT_RE.search(text)) or any(digraph in normalized for digraph in HUNGARIAN_DIGRAPHS)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _day_start(now: datetime) -> str:
    return datetime.combine(now.date(), time.min, tzinfo=timezone.utc).isoformat()


@dataclass(frozen=True)
class ReviewState:
    ease_factor: float = 2.5
    interval_days: int = 0
    repetition_count: int = 0
    due_at: datetime | None = None
    last_reviewed_at: datetime | None = None
    status: str = QUEUE_NEW
    lapses: int = 0
    reviews: int = 0
    learning_step_index: int = 0
    correct_count: int = 0
    incorrect_count: int = 0
    review_count: int = 0

    @property
    def step_index(self) -> int:
        return self.learning_step_index


@dataclass(frozen=True)
class DeckOptions:
    deck_id: str = DEFAULT_DECK_ID
    new_cards_per_day: int = 20
    max_reviews_per_day: int = 100
    learning_steps_minutes: tuple[int, ...] = DEFAULT_LEARNING_STEPS_MINUTES
    relearning_steps_minutes: tuple[int, ...] = DEFAULT_RELEARNING_STEPS_MINUTES
    learn_ahead_limit_minutes: int = DEFAULT_LEARN_AHEAD_LIMIT_MINUTES
    graduating_interval_days: int = 1
    easy_interval_days: int = 4
    retention_target: float = 0.85
    max_interval_days: int = 36500
    bury_related_new_cards: bool = False
    bury_related_reviews: bool = False

    @classmethod
    def from_row(cls, row: Any) -> "DeckOptions":
        return cls(
            deck_id=str(row["deck_id"]),
            new_cards_per_day=max(0, int(row["new_cards_per_day"] or 20)),
            max_reviews_per_day=max(0, int(row["max_reviews_per_day"] or 100)),
            learning_steps_minutes=_coerce_steps(
                row["learning_steps_minutes_json"],
                default=DEFAULT_LEARNING_STEPS_MINUTES,
            ),
            relearning_steps_minutes=_coerce_steps(
                row["relearning_steps_minutes_json"],
                default=DEFAULT_RELEARNING_STEPS_MINUTES,
            ),
            learn_ahead_limit_minutes=max(
                0,
                int(_row_value(row, "learn_ahead_limit_minutes", DEFAULT_LEARN_AHEAD_LIMIT_MINUTES) or 0),
            ),
            graduating_interval_days=max(1, int(row["graduating_interval_days"] or 1)),
            easy_interval_days=max(1, int(row["easy_interval_days"] or 4)),
            retention_target=_clamp(float(row["retention_target"] or 0.85), 0.5, 0.99),
            max_interval_days=max(1, int(row["max_interval_days"] or 36500)),
            bury_related_new_cards=bool(row["bury_related_new_cards"]),
            bury_related_reviews=bool(row["bury_related_reviews"]),
        )

    def as_db_values(self) -> tuple[Any, ...]:
        return (
            self.deck_id,
            self.new_cards_per_day,
            self.max_reviews_per_day,
            json.dumps(list(self.learning_steps_minutes)),
            json.dumps(list(self.relearning_steps_minutes)),
            self.learn_ahead_limit_minutes,
            self.graduating_interval_days,
            self.easy_interval_days,
            self.retention_target,
            self.max_interval_days,
            1 if self.bury_related_new_cards else 0,
            1 if self.bury_related_reviews else 0,
            utc_now_iso(),
        )


@dataclass(frozen=True)
class SRSExportResult:
    unit_id: str
    exported: bool
    notes_created: int = 0
    cards_created: int = 0
    message: str = ""


@dataclass(frozen=True)
class BatchImportResult:
    created: int = 0
    skipped: int = 0
    errors: tuple[str, ...] = ()


def parse_card_batch(text: str) -> list[tuple[str, str]]:
    """Parse pasted batch text into (front, back) pairs.

    Cards are separated by commas or newlines; within a card the first ``-``
    separates the front (prompt) from the back (answer). Blank entries are
    skipped. Entries missing a ``-`` or either side are returned with an empty
    string for the missing part so callers can report them.
    """
    pairs: list[tuple[str, str]] = []
    # Newlines and commas both start a new card.
    raw_entries = re.split(r"[\n,]+", text or "")
    for raw in raw_entries:
        entry = raw.strip()
        if not entry:
            continue
        front, separator, back = entry.partition("-")
        if not separator:
            pairs.append((entry, ""))
            continue
        pairs.append((front.strip(), back.strip()))
    return pairs


class SRSService:
    """Anki-inspired SRS persistence and scheduling service.

    The service owns global SRS cards, logs, deck options, and unit vocabulary export.
    The old quality-score based ``review()`` method is kept for compatibility with
    earlier tests and callers; app review flows should use Again/Hard/Good ratings.
    """

    def __init__(self, db: Database | None = None) -> None:
        self.db = db
        if self.db is not None:
            self.ensure_default_deck()

    def ensure_default_deck(self) -> None:
        if self.db is None:
            return
        now = utc_now_iso()
        with self.db.transaction():
            self.db.execute(
                """
                INSERT OR IGNORE INTO srs_decks (id, name, description, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (DEFAULT_DECK_ID, DEFAULT_DECK_NAME, DEFAULT_DECK_DESCRIPTION, now, now),
            )
            self.db.execute(
                """
                INSERT OR IGNORE INTO srs_deck_options
                (deck_id, new_cards_per_day, max_reviews_per_day, learning_steps_minutes_json,
                 relearning_steps_minutes_json, learn_ahead_limit_minutes, graduating_interval_days, easy_interval_days,
                 retention_target, max_interval_days, bury_related_new_cards, bury_related_reviews, updated_at)
                VALUES (?, 20, 100, '[1, 10]', '[10]', 20, 1, 4, 0.85, 36500, 0, 0, ?)
                """,
                (DEFAULT_DECK_ID, now),
            )
            self._default_existing_srs_rows(now)

    def _default_existing_srs_rows(self, now: str) -> None:
        if self.db is None:
            return
        self.db.execute("UPDATE srs_cards SET queue_state = 'new' WHERE queue_state IS NULL OR TRIM(queue_state) = ''")
        self.db.execute("UPDATE srs_cards SET queue_state = 'review' WHERE queue_state = 'reviewing'")
        self.db.execute("UPDATE srs_cards SET learning_step_index = 0 WHERE learning_step_index IS NULL")
        self.db.execute("UPDATE srs_cards SET interval_days = 0 WHERE interval_days IS NULL")
        self.db.execute("UPDATE srs_cards SET ease_factor = 2.5 WHERE ease_factor IS NULL")
        self.db.execute("UPDATE srs_cards SET lapses = 0 WHERE lapses IS NULL")
        self.db.execute("UPDATE srs_cards SET reviews = 0 WHERE reviews IS NULL")
        self.db.execute("UPDATE srs_cards SET review_count = reviews WHERE review_count IS NULL OR review_count < reviews")
        self.db.execute("UPDATE srs_cards SET correct_count = 0 WHERE correct_count IS NULL")
        self.db.execute("UPDATE srs_cards SET incorrect_count = 0 WHERE incorrect_count IS NULL")
        self.db.execute("UPDATE srs_cards SET accepted_answers_json = '[]' WHERE accepted_answers_json IS NULL")
        self.db.execute("UPDATE srs_cards SET is_suspended = 0 WHERE is_suspended IS NULL")
        self.db.execute("UPDATE srs_cards SET is_deleted = 0 WHERE is_deleted IS NULL")
        self.db.execute(
            """
            UPDATE srs_cards
            SET due_at = ?
            WHERE (due_at IS NULL OR TRIM(due_at) = '')
              AND queue_state IN ('new', 'learning', 'relearning', 'review')
            """,
            (now,),
        )

    def review(
        self,
        state: ReviewState,
        quality_score: int | str,
        now: datetime | None = None,
        options: DeckOptions | None = None,
    ) -> ReviewState:
        if isinstance(quality_score, int):
            return self._review_quality_score_compat(state, quality_score, now)
        return self.schedule(state, quality_score, now=now, options=options)

    def schedule(
        self,
        state: ReviewState,
        rating: str,
        now: datetime | None = None,
        options: DeckOptions | None = None,
    ) -> ReviewState:
        rating = normalize_rating(rating)
        now = now or utc_now()
        options = options or DeckOptions()
        queue = _normalize_queue_state(state.status)
        ease = float(state.ease_factor or 2.5)
        interval = max(0, int(state.interval_days or 0))
        lapses = max(0, int(state.lapses or 0))
        reviews = max(0, int(state.reviews or 0), int(state.review_count or 0)) + 1
        step_index = max(0, int(state.learning_step_index or 0))
        correct_count = max(0, int(state.correct_count or 0))
        incorrect_count = max(0, int(state.incorrect_count or 0))

        if rating == RATING_AGAIN:
            ease = max(1.3, ease - 0.2)
            if queue == QUEUE_REVIEW:
                next_queue = QUEUE_RELEARNING
                steps = options.relearning_steps_minutes
                lapses += 1
            elif queue == QUEUE_RELEARNING:
                next_queue = QUEUE_RELEARNING
                steps = options.relearning_steps_minutes
                lapses += 1
            else:
                next_queue = QUEUE_LEARNING
                steps = options.learning_steps_minutes
            return _scheduled(
                state,
                queue=next_queue,
                due_at=now + timedelta(minutes=_first_step(steps, fallback=10)),
                interval_days=0,
                ease=ease,
                lapses=lapses,
                reviews=reviews,
                step_index=0,
                correct_count=correct_count,
                incorrect_count=incorrect_count + 1,
                reviewed_at=now,
            )

        if rating == RATING_HARD:
            ease = max(1.3, ease - 0.15)
            if queue == QUEUE_NEW:
                minutes = _first_step(options.learning_steps_minutes, fallback=10)
                return _scheduled(
                    state,
                    queue=QUEUE_LEARNING,
                    due_at=now + timedelta(minutes=minutes),
                    interval_days=0,
                    ease=ease,
                    reviews=reviews,
                    step_index=0,
                    correct_count=correct_count,
                    incorrect_count=incorrect_count,
                    reviewed_at=now,
                )
            if queue in {QUEUE_LEARNING, QUEUE_RELEARNING}:
                steps = options.relearning_steps_minutes if queue == QUEUE_RELEARNING else options.learning_steps_minutes
                minutes = _step_delay(steps, step_index, fallback=_first_step(steps, fallback=10))
                return _scheduled(
                    state,
                    queue=queue,
                    due_at=now + timedelta(minutes=minutes),
                    interval_days=0,
                    ease=ease,
                    lapses=lapses,
                    reviews=reviews,
                    step_index=step_index,
                    correct_count=correct_count,
                    incorrect_count=incorrect_count,
                    reviewed_at=now,
                )
            next_interval = min(options.max_interval_days, max(1, round(max(1, interval) * 1.2)))
            return _scheduled(
                state,
                queue=QUEUE_REVIEW,
                due_at=now + timedelta(days=next_interval),
                interval_days=next_interval,
                ease=ease,
                lapses=lapses,
                reviews=reviews,
                correct_count=correct_count,
                incorrect_count=incorrect_count,
                reviewed_at=now,
            )

        if queue == QUEUE_NEW:
            steps = options.learning_steps_minutes
            if steps:
                ease = min(3.0, ease + 0.02)
                return _scheduled(
                    state,
                    queue=QUEUE_LEARNING,
                    due_at=now + timedelta(minutes=_first_step(steps, fallback=10)),
                    interval_days=0,
                    ease=ease,
                    reviews=reviews,
                    step_index=0,
                    correct_count=correct_count,
                    incorrect_count=incorrect_count,
                    reviewed_at=now,
                )
            return _graduate(
                state,
                options=options,
                now=now,
                ease=min(3.0, ease + 0.05),
                reviews=reviews,
                lapses=lapses,
                correct_count=correct_count + 1,
                incorrect_count=incorrect_count,
            )

        if queue in {QUEUE_LEARNING, QUEUE_RELEARNING}:
            steps = options.relearning_steps_minutes if queue == QUEUE_RELEARNING else options.learning_steps_minutes
            next_step = step_index + 1
            if next_step < len(steps):
                ease = min(3.0, ease + 0.02)
                return _scheduled(
                    state,
                    queue=queue,
                    due_at=now + timedelta(minutes=_step_delay(steps, next_step, fallback=10)),
                    interval_days=0,
                    ease=ease,
                    lapses=lapses,
                    reviews=reviews,
                    step_index=next_step,
                    correct_count=correct_count,
                    incorrect_count=incorrect_count,
                    reviewed_at=now,
                )
            return _graduate(
                state,
                options=options,
                now=now,
                ease=min(3.0, ease + 0.05),
                reviews=reviews,
                lapses=lapses,
                correct_count=correct_count + 1,
                incorrect_count=incorrect_count,
            )

        ease = min(3.0, ease + 0.05)
        next_interval = min(options.max_interval_days, max(1, round(max(1, interval) * ease)))
        return _scheduled(
            state,
            queue=QUEUE_REVIEW,
            due_at=now + timedelta(days=next_interval),
            interval_days=next_interval,
            ease=ease,
            lapses=lapses,
            reviews=reviews,
            correct_count=correct_count + 1,
            incorrect_count=incorrect_count,
            reviewed_at=now,
        )

    def _review_quality_score_compat(self, state: ReviewState, quality_score: int, now: datetime | None = None) -> ReviewState:
        if quality_score < 0 or quality_score > 5:
            raise ValueError("quality_score must be in the range 0..5")
        now = now or utc_now()
        ease = max(1.3, state.ease_factor + (0.1 - (5 - quality_score) * (0.08 + (5 - quality_score) * 0.02)))

        if quality_score < 3:
            repetitions = 0
            interval = 1
            status = QUEUE_LEARNING
        else:
            repetitions = state.repetition_count + 1
            if repetitions == 1:
                interval = 1
            elif repetitions == 2:
                interval = 6
            else:
                interval = max(1, round(state.interval_days * ease))
            status = "reviewing"

        return ReviewState(
            ease_factor=round(ease, 2),
            interval_days=interval,
            repetition_count=repetitions,
            due_at=now + timedelta(days=interval),
            last_reviewed_at=now,
            status=status,
        )

    def get_decks(self) -> list[dict[str, Any]]:
        self._require_db()
        rows = self.db.query_all("SELECT * FROM srs_decks ORDER BY name")
        return [dict(row) for row in rows]

    def get_deck_options(self, deck_id: str = DEFAULT_DECK_ID) -> DeckOptions:
        self._require_db()
        self.ensure_default_deck()
        row = self.db.query_one("SELECT * FROM srs_deck_options WHERE deck_id = ?", (deck_id,))
        if row is None:
            now = utc_now_iso()
            self.db.execute(
                "INSERT OR IGNORE INTO srs_decks (id, name, description, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (deck_id, deck_id, "", now, now),
            )
            self.db.execute(
                """
                INSERT OR IGNORE INTO srs_deck_options
                (deck_id, new_cards_per_day, max_reviews_per_day, learning_steps_minutes_json,
                 relearning_steps_minutes_json, learn_ahead_limit_minutes, graduating_interval_days, easy_interval_days,
                 retention_target, max_interval_days, bury_related_new_cards, bury_related_reviews, updated_at)
                VALUES (?, 20, 100, '[1, 10]', '[10]', 20, 1, 4, 0.85, 36500, 0, 0, ?)
                """,
                (deck_id, now),
            )
            row = self.db.query_one("SELECT * FROM srs_deck_options WHERE deck_id = ?", (deck_id,))
        if row is None:
            raise RuntimeError("Could not create SRS deck options.")
        return DeckOptions.from_row(row)

    def update_deck_options(
        self,
        deck_id: str = DEFAULT_DECK_ID,
        *,
        new_cards_per_day: int | str | None = None,
        max_reviews_per_day: int | str | None = None,
        review_cards_per_day: int | str | None = None,
        retention_target: float | str | None = None,
        learning_steps_minutes: Iterable[int] | str | None = None,
        relearning_steps_minutes: Iterable[int] | str | None = None,
        learn_ahead_limit_minutes: int | str | None = None,
        graduating_interval_days: int | str | None = None,
        easy_interval_days: int | str | None = None,
        max_interval_days: int | str | None = None,
    ) -> DeckOptions:
        self._require_db()
        current = self.get_deck_options(deck_id)
        review_limit = max_reviews_per_day if max_reviews_per_day is not None else review_cards_per_day
        updated = DeckOptions(
            deck_id=deck_id,
            new_cards_per_day=_coerce_int(new_cards_per_day, current.new_cards_per_day, minimum=0),
            max_reviews_per_day=_coerce_int(review_limit, current.max_reviews_per_day, minimum=0),
            learning_steps_minutes=_coerce_steps(learning_steps_minutes, current.learning_steps_minutes),
            relearning_steps_minutes=_coerce_steps(relearning_steps_minutes, current.relearning_steps_minutes),
            learn_ahead_limit_minutes=_coerce_int(
                learn_ahead_limit_minutes,
                current.learn_ahead_limit_minutes,
                minimum=0,
            ),
            graduating_interval_days=_coerce_int(
                graduating_interval_days,
                current.graduating_interval_days,
                minimum=1,
            ),
            easy_interval_days=_coerce_int(easy_interval_days, current.easy_interval_days, minimum=1),
            retention_target=_clamp(_coerce_float(retention_target, current.retention_target), 0.5, 0.99),
            max_interval_days=_coerce_int(max_interval_days, current.max_interval_days, minimum=1),
            bury_related_new_cards=current.bury_related_new_cards,
            bury_related_reviews=current.bury_related_reviews,
        )
        self.db.execute(
            """
            INSERT INTO srs_deck_options
            (deck_id, new_cards_per_day, max_reviews_per_day, learning_steps_minutes_json,
             relearning_steps_minutes_json, learn_ahead_limit_minutes, graduating_interval_days, easy_interval_days,
             retention_target, max_interval_days, bury_related_new_cards, bury_related_reviews, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(deck_id) DO UPDATE SET
                new_cards_per_day = excluded.new_cards_per_day,
                max_reviews_per_day = excluded.max_reviews_per_day,
                learning_steps_minutes_json = excluded.learning_steps_minutes_json,
                relearning_steps_minutes_json = excluded.relearning_steps_minutes_json,
                learn_ahead_limit_minutes = excluded.learn_ahead_limit_minutes,
                graduating_interval_days = excluded.graduating_interval_days,
                easy_interval_days = excluded.easy_interval_days,
                retention_target = excluded.retention_target,
                max_interval_days = excluded.max_interval_days,
                bury_related_new_cards = excluded.bury_related_new_cards,
                bury_related_reviews = excluded.bury_related_reviews,
                updated_at = excluded.updated_at
            """,
            updated.as_db_values(),
        )
        return updated

    def export_unit_vocabulary(self, unit: Unit, course_id: str, deck_id: str = DEFAULT_DECK_ID) -> SRSExportResult:
        self._require_db()
        self.ensure_default_deck()
        items = _unit_vocab_items(unit)
        if not items:
            result = SRSExportResult(unit.id, True, message="This unit has no target vocabulary to add.")
            self._record_unit_export(course_id, unit.id, 0, 0)
            return result

        note_count = 0
        card_count = 0
        now = utc_now_iso()
        for item, lesson_id in items:
            note_id = f"{unit.id}:vocab:{item.id}"
            tags = sorted({*item.tags, "vocabulary", f"unit:{unit.id}"})
            fields = {
                "hungarian": item.display_form or item.hungarian,
                "english": item.english_gloss or item.english,
                "lemma": item.lemma or item.hungarian,
                "part_of_speech": item.part_of_speech,
                "example_hungarian": item.example_sentence,
                "example_english": item.example_translation,
            }
            cursor = self.db.execute(
                """
                INSERT OR IGNORE INTO srs_notes
                (id, deck_id, source_type, source_unit_id, source_lesson_id, source_item_id,
                 note_type, fields_json, tags_json, created_at, updated_at)
                VALUES (?, ?, 'unit_vocab', ?, ?, ?, 'vocabulary', ?, ?, ?, ?)
                """,
                (
                    note_id,
                    deck_id,
                    unit.id,
                    lesson_id,
                    item.id,
                    json.dumps(fields, ensure_ascii=False),
                    json.dumps(tags, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            note_count += max(0, cursor.rowcount)
            card_count += self._insert_vocab_card(unit, item, lesson_id, note_id, deck_id, "recognition", tags, now)
            card_count += self._insert_vocab_card(unit, item, lesson_id, note_id, deck_id, "production", tags, now)

        self._record_unit_export(course_id, unit.id, note_count, card_count)
        return SRSExportResult(
            unit_id=unit.id,
            exported=True,
            notes_created=note_count,
            cards_created=card_count,
            message=f"Added {card_count} new review cards.",
        )

    def _insert_vocab_card(
        self,
        unit: Unit,
        item: VocabularyItem,
        lesson_id: str,
        note_id: str,
        deck_id: str,
        card_type: str,
        tags: list[str],
        now: str,
    ) -> int:
        source_key = f"{unit.id}:vocab:{item.id}:{card_type}"
        hungarian = item.display_form or item.hungarian
        english = item.english_gloss or item.english
        if card_type == "recognition":
            front, back = hungarian, english
            front_language, back_language = "Hungarian", "English"
        else:
            front, back = english, hungarian
            front_language, back_language = "English", "Hungarian"
        cursor = self.db.execute(
            """
            INSERT OR IGNORE INTO srs_cards
            (id, note_id, deck_id, source_key, source_type, source_unit_id, source_lesson_id,
             source_item_id, card_type, front, back, front_language, back_language,
             accepted_answers_json, example_hungarian, example_english,
             tags, queue_state, due_at, interval_days, ease_factor, difficulty, stability,
             learning_step_index, lapses, reviews, review_count, correct_count, incorrect_count,
             created_at, updated_at, is_suspended, is_deleted)
            VALUES (?, ?, ?, ?, 'unit_vocab', ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?, ?, 'new', ?, 0, 2.5, NULL, NULL, 0, 0, 0, 0, 0, 0, ?, ?, 0, 0)
            """,
            (
                source_key,
                note_id,
                deck_id,
                source_key,
                unit.id,
                lesson_id,
                item.id,
                card_type,
                front,
                back,
                front_language,
                back_language,
                item.example_sentence,
                item.example_translation,
                json.dumps(tags, ensure_ascii=False),
                now,
                now,
                now,
            ),
        )
        return max(0, cursor.rowcount)

    def _record_unit_export(self, course_id: str, unit_id: str, notes_created: int, cards_created: int) -> None:
        self.db.execute(
            """
            INSERT INTO srs_unit_exports (course_id, unit_id, exported_at, notes_created, cards_created)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(course_id, unit_id) DO UPDATE SET
                exported_at = excluded.exported_at,
                notes_created = srs_unit_exports.notes_created + excluded.notes_created,
                cards_created = srs_unit_exports.cards_created + excluded.cards_created
            """,
            (course_id, unit_id, utc_now_iso(), notes_created, cards_created),
        )

    def add_manual_card(
        self,
        *,
        deck_id: str = DEFAULT_DECK_ID,
        front: str,
        back: str,
        tags: str | Iterable[str] = (),
        example_hungarian: str = "",
        example_english: str = "",
        accepted_answers: str | Iterable[str] = (),
        front_language: str = "",
        back_language: str = "",
    ) -> dict[str, Any]:
        self._require_db()
        self.ensure_default_deck()
        front = front.strip()
        back = back.strip()
        if not front or not back:
            raise ValueError("Manual SRS cards require both front and back text.")
        note_id = f"manual:{uuid.uuid4().hex}"
        card_id = f"{note_id}:card"
        tag_list = _tags_to_list(tags)
        now = utc_now_iso()
        fields = {
            "front": front,
            "back": back,
            "example_hungarian": example_hungarian.strip(),
            "example_english": example_english.strip(),
            "accepted_answers": _accepted_answers_to_list(accepted_answers),
            "front_language": front_language.strip(),
            "back_language": back_language.strip(),
        }
        self.db.execute(
            """
            INSERT INTO srs_notes
            (id, deck_id, source_type, note_type, fields_json, tags_json, created_at, updated_at)
            VALUES (?, ?, 'manual', 'manual', ?, ?, ?, ?)
            """,
            (note_id, deck_id, json.dumps(fields, ensure_ascii=False), json.dumps(tag_list, ensure_ascii=False), now, now),
        )
        self.db.execute(
            """
            INSERT INTO srs_cards
            (id, note_id, deck_id, source_key, source_type, card_type, front, back,
             front_language, back_language, accepted_answers_json, example_hungarian, example_english,
             tags, queue_state, due_at, interval_days, ease_factor, learning_step_index, lapses,
             reviews, review_count, correct_count, incorrect_count, created_at, updated_at,
             is_suspended, is_deleted)
            VALUES (?, ?, ?, ?, 'manual', 'manual', ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?, 0, 2.5, 0, 0, 0, 0, 0, 0, ?, ?, 0, 0)
            """,
            (
                card_id,
                note_id,
                deck_id,
                card_id,
                front,
                back,
                front_language.strip(),
                back_language.strip(),
                json.dumps(_accepted_answers_to_list(accepted_answers), ensure_ascii=False),
                example_hungarian.strip(),
                example_english.strip(),
                json.dumps(tag_list, ensure_ascii=False),
                now,
                now,
                now,
            ),
        )
        return self.get_card(card_id)

    def import_manual_card_batch(
        self,
        text: str,
        *,
        deck_id: str = DEFAULT_DECK_ID,
        front_language: str = "",
        back_language: str = "",
        tags: str | Iterable[str] = (),
    ) -> BatchImportResult:
        """Create manual cards from pasted batch text.

        Uses ``parse_card_batch`` so cards are split on commas/newlines and the
        first ``-`` separates front from back. Rows missing a front or back are
        skipped and reported instead of raising.
        """
        self._require_db()
        self.ensure_default_deck()
        created = 0
        skipped = 0
        errors: list[str] = []
        for line_number, (front, back) in enumerate(parse_card_batch(text), start=1):
            if not front or not back:
                skipped += 1
                if len(errors) < 8:
                    errors.append(f"Card {line_number}: needs 'front - back'.")
                continue
            try:
                self.add_manual_card(
                    deck_id=deck_id,
                    front=front,
                    back=back,
                    tags=tags,
                    front_language=front_language,
                    back_language=back_language,
                )
                created += 1
            except ValueError as exc:
                skipped += 1
                if len(errors) < 8:
                    errors.append(f"Card {line_number}: {exc}")
        return BatchImportResult(created=created, skipped=skipped, errors=tuple(errors))

    def add_dictionary_lookup_card(
        self,
        result: DictionaryLookupResult,
        *,
        deck_id: str = DEFAULT_DECK_ID,
    ) -> tuple[dict[str, Any], bool]:
        self._require_db()
        self.ensure_default_deck()
        front = (result.surface_form or result.lemma).strip()
        back = result.short_definition.strip()
        if not front or not back:
            raise ValueError("Dictionary SRS cards require a word and a definition.")

        source_id = _dictionary_source_id(front, result.lemma)
        note_id = f"dictionary:{source_id}"
        card_id = f"{note_id}:card"
        source_key = f"{note_id}:recognition"
        existing = self.db.query_one("SELECT id, is_deleted FROM srs_cards WHERE source_key = ?", (source_key,))
        if existing is not None:
            if bool(existing["is_deleted"]):
                now = utc_now_iso()
                self.db.execute(
                    """
                    UPDATE srs_cards
                    SET is_deleted = 0, is_suspended = 0, queue_state = 'new', due_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (now, now, existing["id"]),
                )
                return self.get_card(str(existing["id"])), True
            return self.get_card(str(existing["id"])), False

        now = utc_now_iso()
        lemma = result.lemma.strip()
        tags = ["dictionary", "vocabulary"]
        if lemma:
            tags.append(f"lemma:{lemma}")
        if result.part_of_speech.strip():
            tags.append(f"pos:{result.part_of_speech.strip()}")
        context = _dictionary_context(result)
        fields = {
            "front": front,
            "back": back,
            "lemma": lemma,
            "part_of_speech": result.part_of_speech.strip(),
            "form_note": result.form_note.strip(),
            "source": result.source.strip(),
            "source_url": result.source_url or "",
        }
        self.db.execute(
            """
            INSERT INTO srs_notes
            (id, deck_id, source_type, source_item_id, note_type, fields_json, tags_json, created_at, updated_at)
            VALUES (?, ?, 'dictionary_lookup', ?, 'dictionary', ?, ?, ?, ?)
            """,
            (
                note_id,
                deck_id,
                front,
                json.dumps(fields, ensure_ascii=False),
                json.dumps(tags, ensure_ascii=False),
                now,
                now,
            ),
        )
        self.db.execute(
            """
            INSERT INTO srs_cards
            (id, note_id, deck_id, source_key, source_type, source_item_id, card_type,
             front, back, front_language, back_language, accepted_answers_json,
             example_hungarian, example_english, tags, queue_state, due_at, interval_days,
             ease_factor, learning_step_index, lapses, reviews, review_count, correct_count,
             incorrect_count, created_at, updated_at, is_suspended, is_deleted)
            VALUES (?, ?, ?, ?, 'dictionary_lookup', ?, 'dictionary', ?, ?, 'Hungarian', 'English',
                    '[]', ?, '', ?, 'new', ?, 0, 2.5, 0, 0, 0, 0, 0, 0, ?, ?, 0, 0)
            """,
            (
                card_id,
                note_id,
                deck_id,
                source_key,
                front,
                front,
                back,
                context,
                json.dumps(tags, ensure_ascii=False),
                now,
                now,
                now,
            ),
        )
        return self.get_card(card_id), True

    def get_card(self, card_id: str) -> dict[str, Any]:
        self._require_db()
        row = self.db.query_one(
            """
            SELECT c.*, d.name AS deck_name
            FROM srs_cards c
            JOIN srs_decks d ON d.id = c.deck_id
            WHERE c.id = ?
            """,
            (card_id,),
        )
        if row is None:
            raise ValueError(f"Unknown SRS card: {card_id}")
        return dict(row)

    def get_next_card(self, deck_id: str = DEFAULT_DECK_ID, now: datetime | None = None) -> dict[str, Any] | None:
        return StudySessionQueueManager(self, deck_id=deck_id).get_next_card(now=now)

    def create_study_session(self, deck_id: str = DEFAULT_DECK_ID) -> "StudySessionQueueManager":
        return StudySessionQueueManager(self, deck_id=deck_id)

    def get_session_stats(
        self,
        deck_id: str = DEFAULT_DECK_ID,
        now: datetime | None = None,
        completed_this_session: int = 0,
    ) -> dict[str, Any]:
        return StudySessionQueueManager(
            self,
            deck_id=deck_id,
            completed_this_session=completed_this_session,
        ).get_stats(now=now)

    def answer_card(
        self,
        card_id: str,
        rating: str,
        now: datetime | None = None,
        *,
        typed_answer: str | None = None,
        answered_correctly: bool | None = None,
    ) -> ReviewState:
        self._require_db()
        rating = normalize_rating(rating)
        review_was_recalled = (
            rating_counts_as_correct(rating)
            if answered_correctly is None
            else bool(answered_correctly)
        )
        now = now or utc_now()
        row = self.db.query_one("SELECT * FROM srs_cards WHERE id = ? AND is_deleted = 0", (card_id,))
        if row is None:
            raise ValueError(f"Unknown SRS card: {card_id}")
        if int(row["is_suspended"] or 0):
            raise ValueError("Suspended SRS cards cannot be reviewed.")

        previous = dict(row)
        state = ReviewState(
            ease_factor=float(row["ease_factor"] or 2.5),
            interval_days=int(row["interval_days"] or 0),
            repetition_count=int(row["reviews"] or 0),
            due_at=_parse_iso(row["due_at"]),
            last_reviewed_at=_parse_iso(row["last_reviewed_at"]),
            status=str(row["queue_state"] or QUEUE_NEW),
            lapses=int(row["lapses"] or 0),
            reviews=int(row["reviews"] or 0),
            learning_step_index=int(row["learning_step_index"] or 0),
            correct_count=int(row["correct_count"] or 0),
            incorrect_count=int(row["incorrect_count"] or 0),
            review_count=max(int(row["review_count"] or 0), int(row["reviews"] or 0)),
        )
        new_state = self.schedule(state, rating, now=now, options=self.get_deck_options(str(row["deck_id"])))
        self.db.execute(
            """
            UPDATE srs_cards
            SET queue_state = ?, due_at = ?, interval_days = ?, ease_factor = ?,
                learning_step_index = ?, lapses = ?, reviews = ?, review_count = ?,
                correct_count = ?, incorrect_count = ?, last_reviewed_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                _normalize_queue_state(new_state.status),
                _iso(new_state.due_at),
                new_state.interval_days,
                new_state.ease_factor,
                new_state.learning_step_index,
                new_state.lapses,
                new_state.reviews,
                new_state.review_count,
                new_state.correct_count,
                new_state.incorrect_count,
                _iso(new_state.last_reviewed_at),
                now.isoformat(),
                card_id,
            ),
        )
        self.db.execute(
            """
            INSERT INTO srs_review_log
            (card_id, deck_id, rating, previous_queue_state, next_queue_state, previous_due_at,
             next_due_at, previous_interval_days, next_interval_days, previous_ease_factor,
             next_ease_factor, typed_answer, answered_correctly, reviewed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                card_id,
                row["deck_id"],
                rating,
                previous["queue_state"],
                _normalize_queue_state(new_state.status),
                previous["due_at"],
                _iso(new_state.due_at),
                int(previous["interval_days"] or 0),
                new_state.interval_days,
                float(previous["ease_factor"] or 2.5),
                new_state.ease_factor,
                typed_answer,
                1 if review_was_recalled else 0,
                now.isoformat(),
            ),
        )
        return new_state

    def search_cards(
        self,
        *,
        search: str = "",
        deck_id: str | None = None,
        state: str | None = None,
        source: str | None = None,
        unit_number: str | int | None = None,
        include_deleted: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self._require_db()
        clauses = ["1 = 1"]
        params: list[Any] = []
        if not include_deleted:
            clauses.append("c.is_deleted = 0")
        if deck_id and deck_id != "All":
            clauses.append("c.deck_id = ?")
            params.append(deck_id)
        if search.strip():
            text = f"%{search.strip()}%"
            clauses.append("(c.front LIKE ? OR c.back LIKE ? OR c.tags LIKE ? OR c.source_key LIKE ? OR d.name LIKE ?)")
            params.extend([text, text, text, text, text])
        if state and state != "all":
            state = state.lower()
            if state == QUEUE_SUSPENDED:
                clauses.append("(c.is_suspended = 1 OR c.queue_state = 'suspended')")
            else:
                clauses.append("c.queue_state = ? AND c.is_suspended = 0")
                params.append(state)
        if source and source != "all":
            if source == "unit-generated":
                clauses.append("c.source_type LIKE 'unit%'")
            elif source == "manual":
                clauses.append("c.source_type = 'manual'")
        if unit_number not in (None, ""):
            unit_text = str(unit_number).strip()
            try:
                unit_id = f"unit_{int(unit_text):03d}"
            except ValueError:
                unit_id = unit_text
            clauses.append("c.source_unit_id = ?")
            params.append(unit_id)
        params.append(max(1, int(limit)))
        rows = self.db.query_all(
            f"""
            SELECT c.*, d.name AS deck_name
            FROM srs_cards c
            JOIN srs_decks d ON d.id = c.deck_id
            WHERE {' AND '.join(clauses)}
            ORDER BY c.updated_at DESC, c.created_at DESC
            LIMIT ?
            """,
            params,
        )
        return [dict(row) for row in rows]

    def suspend_card(self, card_id: str, suspended: bool = True) -> None:
        self._require_db()
        self.db.execute(
            """
            UPDATE srs_cards
            SET is_suspended = ?, queue_state = CASE
                WHEN ? = 1 THEN 'suspended'
                WHEN interval_days > 0 THEN 'review'
                ELSE 'new'
            END,
            updated_at = ?
            WHERE id = ?
            """,
            (1 if suspended else 0, 1 if suspended else 0, utc_now_iso(), card_id),
        )

    def soft_delete_card(self, card_id: str) -> None:
        self._require_db()
        self.db.execute("UPDATE srs_cards SET is_deleted = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), card_id))

    def update_card_text(self, card_id: str, front: str, back: str) -> None:
        self.update_card_fields(card_id, front=front, back=back)

    def update_card_fields(
        self,
        card_id: str,
        *,
        front: str,
        back: str,
        tags: str | Iterable[str] | None = None,
        example_hungarian: str | None = None,
        example_english: str | None = None,
        accepted_answers: str | Iterable[str] | None = None,
        front_language: str | None = None,
        back_language: str | None = None,
    ) -> None:
        self._require_db()
        front = front.strip()
        back = back.strip()
        if not front or not back:
            raise ValueError("Cards require both front and back text.")
        row = self.db.query_one("SELECT * FROM srs_cards WHERE id = ? AND is_deleted = 0", (card_id,))
        if row is None:
            raise ValueError(f"Unknown SRS card: {card_id}")
        tag_list = _tags_to_list(tags) if tags is not None else _load_json_list(row["tags"])
        example_hungarian = str(example_hungarian if example_hungarian is not None else row["example_hungarian"] or "").strip()
        example_english = str(example_english if example_english is not None else row["example_english"] or "").strip()
        accepted_answer_list = (
            _accepted_answers_to_list(accepted_answers)
            if accepted_answers is not None
            else _load_json_list(_row_value(row, "accepted_answers_json", "[]"))
        )
        front_language = str(front_language if front_language is not None else _row_value(row, "front_language", "") or "").strip()
        back_language = str(back_language if back_language is not None else _row_value(row, "back_language", "") or "").strip()
        now = utc_now_iso()
        self.db.execute(
            """
            UPDATE srs_cards
            SET front = ?, back = ?, front_language = ?, back_language = ?,
                accepted_answers_json = ?, example_hungarian = ?, example_english = ?,
                tags = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                front,
                back,
                front_language,
                back_language,
                json.dumps(accepted_answer_list, ensure_ascii=False),
                example_hungarian,
                example_english,
                json.dumps(tag_list, ensure_ascii=False),
                now,
                card_id,
            ),
        )
        self._sync_note_fields_after_card_edit(
            str(row["note_id"]),
            front=front,
            back=back,
            tags=tag_list,
            example_hungarian=example_hungarian,
            example_english=example_english,
            accepted_answers=accepted_answer_list,
            front_language=front_language,
            back_language=back_language,
            updated_at=now,
        )

    def _sync_note_fields_after_card_edit(
        self,
        note_id: str,
        *,
        front: str,
        back: str,
        tags: list[str],
        example_hungarian: str,
        example_english: str,
        accepted_answers: list[str],
        front_language: str,
        back_language: str,
        updated_at: str,
    ) -> None:
        row = self.db.query_one("SELECT * FROM srs_notes WHERE id = ?", (note_id,))
        if row is None:
            return
        fields = _load_json_object(row["fields_json"])
        if str(row["note_type"] or "") == "manual":
            fields.update(
                {
                    "front": front,
                    "back": back,
                    "example_hungarian": example_hungarian,
                    "example_english": example_english,
                    "accepted_answers": accepted_answers,
                    "front_language": front_language,
                    "back_language": back_language,
                }
            )
        else:
            fields["example_hungarian"] = example_hungarian
            fields["example_english"] = example_english
            fields["accepted_answers"] = accepted_answers
            fields["front_language"] = front_language
            fields["back_language"] = back_language
        self.db.execute(
            "UPDATE srs_notes SET fields_json = ?, tags_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(fields, ensure_ascii=False), json.dumps(tags, ensure_ascii=False), updated_at, note_id),
        )

    def reset_card_scheduling(self, card_id: str) -> None:
        self._require_db()
        self.db.execute(
            """
            UPDATE srs_cards
            SET queue_state = 'new', due_at = ?, interval_days = 0, ease_factor = 2.5,
                difficulty = NULL, stability = NULL, learning_step_index = 0, lapses = 0,
                reviews = 0, review_count = 0, correct_count = 0, incorrect_count = 0,
                last_reviewed_at = NULL, is_suspended = 0, updated_at = ?
            WHERE id = ?
            """,
            (utc_now_iso(), utc_now_iso(), card_id),
        )

    def soft_delete_unit_cards(self, unit_ids: Iterable[str]) -> int:
        self._require_db()
        count = 0
        for unit_id in unit_ids:
            cursor = self.db.execute(
                """
                UPDATE srs_cards
                SET is_deleted = 1, updated_at = ?
                WHERE source_type LIKE 'unit%' AND source_unit_id = ? AND is_deleted = 0
                """,
                (utc_now_iso(), unit_id),
            )
            count += max(0, cursor.rowcount)
        return count

    def count_active_cards(self) -> int:
        self._require_db()
        row = self.db.query_one("SELECT COUNT(*) AS count FROM srs_cards WHERE is_deleted = 0")
        return int(row["count"] or 0) if row else 0

    def soft_delete_all_cards(self) -> int:
        """Soft-delete every SRS card regardless of source (unit-generated or manual)."""
        self._require_db()
        cursor = self.db.execute(
            "UPDATE srs_cards SET is_deleted = 1, updated_at = ? WHERE is_deleted = 0",
            (utc_now_iso(),),
        )
        return max(0, cursor.rowcount)

    def reset_all_scheduling(self) -> None:
        self._require_db()
        now = utc_now_iso()
        self.db.execute("DELETE FROM srs_review_log")
        self.db.execute("DELETE FROM srs_unit_exports")
        self.db.execute(
            """
            UPDATE srs_cards
            SET queue_state = 'new', due_at = ?, interval_days = 0, ease_factor = 2.5,
                difficulty = NULL, stability = NULL, learning_step_index = 0, lapses = 0,
                reviews = 0, review_count = 0, correct_count = 0, incorrect_count = 0,
                last_reviewed_at = NULL, is_suspended = 0, updated_at = ?
            WHERE is_deleted = 0
            """,
            (now, now),
        )

    def get_stats(self, deck_id: str = DEFAULT_DECK_ID, now: datetime | None = None) -> dict[str, Any]:
        self._require_db()
        now = now or utc_now()
        now_text = now.isoformat()
        options = self.get_deck_options(deck_id)
        deck_clause = "deck_id = ?"
        params = (deck_id,)

        def count(where: str, extra: tuple[Any, ...] = ()) -> int:
            row = self.db.query_one(
                f"SELECT COUNT(*) AS count FROM srs_cards WHERE {deck_clause} AND is_deleted = 0 AND {where}",
                (*params, *extra),
            )
            return int(row["count"] or 0) if row else 0

        active = "is_suspended = 0"
        learning = count(f"{active} AND queue_state = 'learning'")
        relearning = count(f"{active} AND queue_state = 'relearning'")
        learning_total = learning + relearning
        learning_due = count(
            f"{active} AND queue_state IN ('learning', 'relearning') AND (due_at IS NULL OR due_at <= ?)",
            (now_text,),
        )
        learning_waiting = count(
            f"{active} AND queue_state IN ('learning', 'relearning') AND due_at > ?",
            (now_text,),
        )
        review = count(f"{active} AND queue_state = 'review'")
        due_today = count(f"{active} AND queue_state IN ('learning', 'relearning', 'review') AND (due_at IS NULL OR due_at <= ?)", (now_text,))
        new_total = count(f"{active} AND queue_state = 'new'")
        new_available = min(new_total, max(0, options.new_cards_per_day - self._new_cards_started_today(deck_id, now)))
        suspended = count("(is_suspended = 1 OR queue_state = 'suspended')")
        mature = count(f"{active} AND queue_state = 'review' AND interval_days >= 21")
        total = count("1 = 1")
        lapse_row = self.db.query_one(
            "SELECT COALESCE(SUM(lapses), 0) AS count FROM srs_cards WHERE deck_id = ? AND is_deleted = 0",
            (deck_id,),
        )
        lapses = int(lapse_row["count"] or 0) if lapse_row else 0
        retention = self._retention(deck_id)
        reviews_today = self._log_count_since(deck_id, _day_start(now))
        cards_studied_today = self._cards_studied_since(deck_id, _day_start(now))
        cards_graduated_today = self._cards_graduated_since(deck_id, _day_start(now))
        reviews_last_7_days = self._log_count_since(deck_id, (now - timedelta(days=7)).isoformat())
        unit_cards = count("source_type LIKE 'unit%'")
        manual_cards = count("source_type = 'manual'")
        next_due = self.db.query_one(
            """
            SELECT MIN(due_at) AS next_due
            FROM srs_cards
            WHERE deck_id = ? AND is_deleted = 0 AND is_suspended = 0
              AND queue_state IN ('learning', 'relearning', 'review')
              AND due_at > ?
            """,
            (deck_id, now_text),
        )
        return {
            "due_today": due_today,
            "new_cards": new_total,
            "new_available_today": new_available,
            "learning_cards": learning_total,
            "learning_due": learning_due,
            "learning_waiting": learning_waiting,
            "relearning_cards": relearning,
            "review_cards": review,
            "mature_cards": mature,
            "suspended_cards": suspended,
            "total_cards": total,
            "lapses": lapses,
            "retention": retention,
            "reviews_today": reviews_today,
            "cards_studied_today": cards_studied_today,
            "cards_graduated_today": cards_graduated_today,
            "reviews_last_7_days": reviews_last_7_days,
            "cards_added_from_completed_units": unit_cards,
            "cards_added_manually": manual_cards,
            "next_due_at": next_due["next_due"] if next_due else None,
        }

    def _retention(self, deck_id: str) -> float:
        row = self.db.query_one(
            """
            SELECT
                SUM(CASE WHEN rating IN ('Hard', 'Good') THEN 1 ELSE 0 END) AS remembered,
                COUNT(*) AS total
            FROM srs_review_log
            WHERE deck_id = ? AND rating IN ('Again', 'Hard', 'Good')
            """,
            (deck_id,),
        )
        if not row or not row["total"]:
            return 0.0
        return float(row["remembered"] or 0) / float(row["total"])

    def _new_cards_started_today(self, deck_id: str, now: datetime) -> int:
        row = self.db.query_one(
            """
            SELECT COUNT(DISTINCT card_id) AS count
            FROM srs_review_log
            WHERE deck_id = ? AND previous_queue_state = 'new' AND reviewed_at >= ?
            """,
            (deck_id, _day_start(now)),
        )
        return int(row["count"] or 0) if row else 0

    def _reviews_today(self, deck_id: str, now: datetime) -> int:
        row = self.db.query_one(
            """
            SELECT COUNT(*) AS count
            FROM srs_review_log
            WHERE deck_id = ? AND previous_queue_state = 'review' AND reviewed_at >= ?
            """,
            (deck_id, _day_start(now)),
        )
        return int(row["count"] or 0) if row else 0

    def _log_count_since(self, deck_id: str, since_iso: str) -> int:
        row = self.db.query_one(
            "SELECT COUNT(*) AS count FROM srs_review_log WHERE deck_id = ? AND reviewed_at >= ?",
            (deck_id, since_iso),
        )
        return int(row["count"] or 0) if row else 0

    def _cards_studied_since(self, deck_id: str, since_iso: str) -> int:
        row = self.db.query_one(
            "SELECT COUNT(DISTINCT card_id) AS count FROM srs_review_log WHERE deck_id = ? AND reviewed_at >= ?",
            (deck_id, since_iso),
        )
        return int(row["count"] or 0) if row else 0

    def _cards_graduated_since(self, deck_id: str, since_iso: str) -> int:
        row = self.db.query_one(
            """
            SELECT COUNT(*) AS count
            FROM srs_review_log
            WHERE deck_id = ? AND reviewed_at >= ?
              AND next_queue_state = 'review'
              AND previous_queue_state IN ('new', 'learning', 'relearning')
            """,
            (deck_id, since_iso),
        )
        return int(row["count"] or 0) if row else 0

    def _require_db(self) -> None:
        if self.db is None:
            raise RuntimeError("This SRSService method requires a Database.")


@dataclass(frozen=True)
class AnswerCheckResult:
    user_answer: str
    is_correct: bool
    accepted_answers: tuple[str, ...]
    matched_answer: str = ""


class StudySessionQueueManager:
    """Session-level queue manager for standalone SRS review."""

    def __init__(
        self,
        service: SRSService,
        deck_id: str = DEFAULT_DECK_ID,
        *,
        completed_this_session: int = 0,
    ) -> None:
        self.service = service
        self.deck_id = deck_id
        self.completed_this_session = max(0, int(completed_this_session))
        self.learning_queue: list[dict[str, Any]] = []
        self.review_queue: list[dict[str, Any]] = []
        self.new_queue: list[dict[str, Any]] = []

    def refresh(self, now: datetime | None = None) -> None:
        self.service._require_db()
        now = now or utc_now()
        options = self.service.get_deck_options(self.deck_id)
        review_limit = max(0, options.max_reviews_per_day - self.service._reviews_today(self.deck_id, now))
        new_limit = max(0, options.new_cards_per_day - self.service._new_cards_started_today(self.deck_id, now))
        self.learning_queue = self._cards_for_states(
            (QUEUE_LEARNING, QUEUE_RELEARNING),
            now=now,
            due="due",
            limit=100,
        )
        self.review_queue = self._cards_for_states((QUEUE_REVIEW,), now=now, due="due", limit=review_limit)
        self.new_queue = self._cards_for_states((QUEUE_NEW,), now=now, due="due", limit=new_limit, new_order=True)

    def get_next_card(self, now: datetime | None = None) -> dict[str, Any] | None:
        now = now or utc_now()
        self.refresh(now)
        if self.learning_queue:
            return self.learning_queue[0]
        if self.review_queue:
            return self.review_queue[0]
        if self.new_queue:
            return self.new_queue[0]

        options = self.service.get_deck_options(self.deck_id)
        if options.learn_ahead_limit_minutes <= 0:
            return None
        waiting = self._cards_for_states(
            (QUEUE_LEARNING, QUEUE_RELEARNING),
            now=now,
            due="waiting",
            limit=1,
            due_before=now + timedelta(minutes=options.learn_ahead_limit_minutes),
        )
        return waiting[0] if waiting else None

    def answer_card(
        self,
        card_id: str,
        rating: str,
        now: datetime | None = None,
        *,
        typed_answer: str | None = None,
        answered_correctly: bool | None = None,
    ) -> ReviewState:
        state = self.service.answer_card(
            card_id,
            rating,
            now=now,
            typed_answer=typed_answer,
            answered_correctly=answered_correctly,
        )
        self.completed_this_session += 1
        return state

    def check_answer(self, card: dict[str, Any], user_answer: str) -> AnswerCheckResult:
        return check_srs_answer(card, user_answer)

    def get_stats(self, now: datetime | None = None) -> dict[str, Any]:
        now = now or utc_now()
        self.refresh(now)
        options = self.service.get_deck_options(self.deck_id)
        new_limit = max(0, options.new_cards_per_day - self.service._new_cards_started_today(self.deck_id, now))
        review_limit = max(0, options.max_reviews_per_day - self.service._reviews_today(self.deck_id, now))
        learning_due = self._count_states((QUEUE_LEARNING, QUEUE_RELEARNING), now=now, due="due")
        learning_waiting = self._count_states((QUEUE_LEARNING, QUEUE_RELEARNING), now=now, due="waiting")
        review_due = self._count_states((QUEUE_REVIEW,), now=now, due="due")
        new_due = self._count_states((QUEUE_NEW,), now=now, due="due")
        learn_ahead = 0
        if options.learn_ahead_limit_minutes > 0:
            learn_ahead = self._count_states(
                (QUEUE_LEARNING, QUEUE_RELEARNING),
                now=now,
                due="waiting",
                due_before=now + timedelta(minutes=options.learn_ahead_limit_minutes),
            )
        return {
            "new_remaining": min(new_due, new_limit),
            "review_remaining": min(review_due, review_limit),
            "learning_due": learning_due,
            "learning_waiting": learning_waiting,
            "learn_ahead_available": learn_ahead,
            "completed_this_session": self.completed_this_session,
        }

    def _cards_for_states(
        self,
        states: tuple[str, ...],
        *,
        now: datetime,
        due: str,
        limit: int,
        due_before: datetime | None = None,
        new_order: bool = False,
    ) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        clauses = [
            "c.deck_id = ?",
            "c.is_deleted = 0",
            "c.is_suspended = 0",
            f"c.queue_state IN ({', '.join('?' for _ in states)})",
        ]
        params: list[Any] = [self.deck_id, *states]
        if due == "due":
            clauses.append("(c.due_at IS NULL OR c.due_at <= ?)")
            params.append(now.isoformat())
        elif due == "waiting":
            clauses.append("c.due_at > ?")
            params.append(now.isoformat())
            if due_before is not None:
                clauses.append("c.due_at <= ?")
                params.append(due_before.isoformat())
        order_by = "c.created_at ASC" if new_order else "COALESCE(c.due_at, c.created_at) ASC, c.created_at ASC"
        params.append(max(1, int(limit)))
        rows = self.service.db.query_all(
            f"""
            SELECT c.*, d.name AS deck_name
            FROM srs_cards c
            JOIN srs_decks d ON d.id = c.deck_id
            WHERE {' AND '.join(clauses)}
            ORDER BY {order_by}
            LIMIT ?
            """,
            params,
        )
        return [dict(row) for row in rows]

    def _count_states(
        self,
        states: tuple[str, ...],
        *,
        now: datetime,
        due: str,
        due_before: datetime | None = None,
    ) -> int:
        clauses = [
            "deck_id = ?",
            "is_deleted = 0",
            "is_suspended = 0",
            f"queue_state IN ({', '.join('?' for _ in states)})",
        ]
        params: list[Any] = [self.deck_id, *states]
        if due == "due":
            clauses.append("(due_at IS NULL OR due_at <= ?)")
            params.append(now.isoformat())
        elif due == "waiting":
            clauses.append("due_at > ?")
            params.append(now.isoformat())
            if due_before is not None:
                clauses.append("due_at <= ?")
                params.append(due_before.isoformat())
        row = self.service.db.query_one(
            f"SELECT COUNT(*) AS count FROM srs_cards WHERE {' AND '.join(clauses)}",
            params,
        )
        return int(row["count"] or 0) if row else 0


def check_srs_answer(card: dict[str, Any], user_answer: str) -> AnswerCheckResult:
    accepted = accepted_answers_for_card(card)
    normalized = _normalize_exact_answer(user_answer)
    matched = ""
    for answer in accepted:
        if normalized == _normalize_exact_answer(answer):
            matched = answer
            break
    return AnswerCheckResult(
        user_answer=user_answer,
        is_correct=bool(matched),
        accepted_answers=tuple(accepted),
        matched_answer=matched,
    )


def accepted_answers_for_card(card: dict[str, Any]) -> list[str]:
    answers: list[str] = []
    back = str(card.get("back") or "")
    if back:
        answers.append(back)
    answers.extend(_accepted_answers_to_list(card.get("accepted_answers_json") or card.get("accepted_answers") or ()))
    return _dedupe_text(answers)


def normalize_rating(rating: str) -> str:
    normalized = str(rating).strip().lower()
    lookup = {"again": RATING_AGAIN, "hard": RATING_HARD, "good": RATING_GOOD}
    if normalized not in lookup:
        raise ValueError("rating must be Again, Hard, or Good")
    return lookup[normalized]


def rating_counts_as_correct(rating: str) -> bool:
    return normalize_rating(rating) in {RATING_HARD, RATING_GOOD}


def _normalize_queue_state(value: str) -> str:
    value = str(value or QUEUE_NEW).strip().lower()
    if value == "reviewing":
        return QUEUE_REVIEW
    if value in {QUEUE_NEW, QUEUE_LEARNING, QUEUE_REVIEW, QUEUE_RELEARNING, QUEUE_SUSPENDED, "buried"}:
        return value
    return QUEUE_NEW


def _scheduled(
    state: ReviewState,
    *,
    queue: str,
    due_at: datetime,
    interval_days: int | None = None,
    ease: float | None = None,
    lapses: int | None = None,
    reviews: int | None = None,
    step_index: int | None = None,
    correct_count: int | None = None,
    incorrect_count: int | None = None,
    reviewed_at: datetime | None = None,
) -> ReviewState:
    review_count = int(reviews if reviews is not None else max(state.review_count, state.reviews))
    return ReviewState(
        ease_factor=round(float(ease if ease is not None else state.ease_factor), 2),
        interval_days=max(0, int(interval_days if interval_days is not None else state.interval_days)),
        repetition_count=review_count,
        due_at=due_at,
        last_reviewed_at=reviewed_at or utc_now(),
        status=queue,
        lapses=int(lapses if lapses is not None else state.lapses),
        reviews=review_count,
        learning_step_index=int(step_index if step_index is not None else state.learning_step_index),
        correct_count=int(correct_count if correct_count is not None else state.correct_count),
        incorrect_count=int(incorrect_count if incorrect_count is not None else state.incorrect_count),
        review_count=review_count,
    )


def _graduate(
    state: ReviewState,
    *,
    options: DeckOptions,
    now: datetime,
    ease: float,
    reviews: int,
    lapses: int,
    correct_count: int,
    incorrect_count: int,
) -> ReviewState:
    interval = min(max(1, options.graduating_interval_days), options.max_interval_days)
    return _scheduled(
        state,
        queue=QUEUE_REVIEW,
        due_at=now + timedelta(days=interval),
        interval_days=interval,
        ease=ease,
        lapses=lapses,
        reviews=reviews,
        step_index=0,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        reviewed_at=now,
    )


def _unit_vocab_items(unit: Unit) -> list[tuple[VocabularyItem, str]]:
    by_id: dict[str, tuple[VocabularyItem, str]] = {}
    for lesson in unit.lessons:
        for item in lesson.vocabulary:
            by_id[item.id] = (item, lesson.id)

    source_items = unit.unit_vocabulary or [item for lesson in unit.lessons for item in lesson.vocabulary]
    result: list[tuple[VocabularyItem, str]] = []
    seen: set[str] = set()
    for item in source_items:
        item_key = item.id or item.hungarian
        if item_key in seen:
            continue
        seen.add(item_key)
        lesson_item, lesson_id = by_id.get(item.id, (item, item.lesson_id or ""))
        result.append((lesson_item if lesson_item.id == item.id else item, lesson_id))
    return result


def _coerce_steps(value: Iterable[int] | str | None, default: Iterable[int] = (10,)) -> tuple[int, ...]:
    raw: Any = value
    if raw is None or raw == "":
        raw = list(default)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            raw = parsed
        except json.JSONDecodeError:
            raw = [part.strip() for part in raw.replace(";", ",").split(",") if part.strip()]
    try:
        steps = tuple(max(1, int(part)) for part in raw)
    except (TypeError, ValueError):
        steps = tuple(max(1, int(part)) for part in default)
    return steps or tuple(max(1, int(part)) for part in default)


def _first_step(steps: Iterable[int], fallback: int) -> int:
    values = list(steps)
    return int(values[0]) if values else fallback


def _step_delay(steps: Iterable[int], index: int, fallback: int) -> int:
    values = list(steps)
    if not values:
        return fallback
    return int(values[min(max(0, index), len(values) - 1)])


def _coerce_int(value: int | str | None, default: int, minimum: int = 0) -> int:
    if value in (None, ""):
        return max(minimum, int(default))
    try:
        return max(minimum, int(value))
    except (TypeError, ValueError):
        return max(minimum, int(default))


def _coerce_float(value: float | str | None, default: float) -> float:
    if value in (None, ""):
        return float(default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _row_value(row: Any, key: str, default: Any = None) -> Any:
    try:
        if hasattr(row, "keys") and key not in row.keys():
            return default
        value = row[key]
    except (KeyError, IndexError, TypeError):
        return default
    return default if value is None else value


def _normalize_exact_answer(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "").casefold().strip()
    return re.sub(r"\s+", " ", normalized)


def _accepted_answers_to_list(value: str | Iterable[str] | Any) -> list[str]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = raw
        if isinstance(parsed, list):
            return _accepted_answers_to_list(parsed)
        return [part.strip() for part in str(parsed).split(";") if part.strip()]
    try:
        answers: list[str] = []
        for item in value:
            if isinstance(item, str) and ";" in item:
                answers.extend(part.strip() for part in item.split(";") if part.strip())
            elif str(item).strip():
                answers.append(str(item).strip())
        return _dedupe_text(answers)
    except TypeError:
        text = str(value).strip()
        return [text] if text else []


def _dedupe_text(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value).strip()
        if not text:
            continue
        key = _normalize_exact_answer(text)
        if key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def _dictionary_source_id(front: str, lemma: str) -> str:
    normalized = f"{_normalize_exact_answer(front)}|{_normalize_exact_answer(lemma or front)}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _dictionary_context(result: DictionaryLookupResult) -> str:
    parts: list[str] = []
    if result.lemma.strip() and result.lemma.strip() != result.surface_form.strip():
        parts.append(f"lemma: {result.lemma.strip()}")
    if result.form_note.strip():
        parts.append(f"form: {result.form_note.strip()}")
    if result.part_of_speech.strip():
        parts.append(f"part of speech: {result.part_of_speech.strip()}")
    return "; ".join(parts)


def _tags_to_list(tags: str | Iterable[str]) -> list[str]:
    if isinstance(tags, str):
        return [part.strip() for part in tags.replace(";", ",").split(",") if part.strip()]
    return [str(tag).strip() for tag in tags if str(tag).strip()]


def _load_json_list(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return _tags_to_list(value)
    if isinstance(data, list):
        return [str(item).strip() for item in data if str(item).strip()]
    return []


def _load_json_object(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}
