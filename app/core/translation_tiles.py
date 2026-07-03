from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from app.core.models import Unit
from app.storage.database import Database


TRANSLATION_TILE_ACTIVITY_TYPE = "translation_tiles"
TRANSLATION_TILE_LESSON_ID = "__translation_tiles__"

WORKBOOK_PROMPTS_SHEET = "Prompts"
WORKBOOK_ACCEPTED_ANSWERS_SHEET = "Accepted Answers"
WORKBOOK_TILE_BANK_SHEET = "Tile Bank"

PROMPT_COLUMNS = {
    "prompt_id",
    "unit_id",
    "unit_number",
    "cefr_level",
    "exercise_type",
    "source_language",
    "target_language",
    "english_prompt",
    "target_grammar",
    "required_vocabulary_hu",
    "tile_set_id",
    "difficulty",
    "status",
    "notes",
}
ANSWER_COLUMNS = {
    "prompt_id",
    "answer_id",
    "accepted_answer_hu",
    "tile_sequence_hu",
    "is_primary",
    "notes",
}
TILE_COLUMNS = {
    "tile_set_id",
    "tile_text_hu",
    "tile_type",
    "is_required",
    "sort_order",
    "notes",
}
ALLOWED_TILE_TYPES = {"target", "distractor", "optional"}

_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


class TranslationTileWorkbookError(ValueError):
    def __init__(self, errors: Iterable[str]) -> None:
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


@dataclass(frozen=True)
class TranslationTileAnswer:
    prompt_id: str
    answer_id: str
    accepted_answer_hu: str
    tile_sequence_hu: list[str]
    is_primary: bool = False
    notes: str = ""

    @property
    def tile_sequence_text(self) -> str:
        return "|".join(self.tile_sequence_hu)


@dataclass(frozen=True)
class TranslationTile:
    tile_set_id: str
    tile_text_hu: str
    tile_type: str
    is_required: bool
    sort_order: int = 0
    notes: str = ""


@dataclass(frozen=True)
class TranslationTilePrompt:
    prompt_id: str
    unit_id: str
    unit_number: int
    cefr_level: str
    difficulty: str
    english_prompt: str
    target_grammar: str
    required_vocabulary_hu: str
    tile_set_id: str
    status: str
    notes: str
    exercise_type: str = "sentence_builder"
    source_language: str = "en"
    target_language: str = "hu"
    accepted_answers: list[TranslationTileAnswer] = field(default_factory=list)
    tile_bank: list[TranslationTile] = field(default_factory=list)

    @property
    def required_tiles(self) -> list[TranslationTile]:
        return [tile for tile in self.tile_bank if tile.is_required]


@dataclass(frozen=True)
class TranslationTileWorkbook:
    prompts: list[TranslationTilePrompt]
    skipped_prompt_count: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def prompt_count(self) -> int:
        return len(self.prompts)

    @property
    def answer_count(self) -> int:
        return sum(len(prompt.accepted_answers) for prompt in self.prompts)

    @property
    def tile_count(self) -> int:
        return sum(len(prompt.tile_bank) for prompt in self.prompts)

    @property
    def unit_count(self) -> int:
        keys = {
            prompt.unit_id or f"unit_number:{prompt.unit_number}"
            for prompt in self.prompts
        }
        return len(keys)


@dataclass(frozen=True)
class TranslationTileGradeResult:
    is_correct: bool
    prompt_id: str
    learner_sequence: list[str]
    accepted_sequences: list[list[str]]
    learner_answer_text: str
    accepted_answer_texts: list[str]
    missing_required_tiles: list[str]
    extra_tiles: list[str]
    feedback_message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_correct": self.is_correct,
            "prompt_id": self.prompt_id,
            "learner_sequence": self.learner_sequence,
            "accepted_sequences": self.accepted_sequences,
            "learner_answer_text": self.learner_answer_text,
            "accepted_answer_texts": self.accepted_answer_texts,
            "missing_required_tiles": self.missing_required_tiles,
            "extra_tiles": self.extra_tiles,
            "feedback_message": self.feedback_message,
        }


@dataclass(frozen=True)
class TranslationTileImportReport:
    ok: bool
    message: str
    prompt_count: int = 0
    answer_count: int = 0
    tile_count: int = 0
    unit_count: int = 0
    skipped_prompt_count: int = 0
    imported: bool = False
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def normalize_tile_sequence(value: str | Sequence[str]) -> list[str]:
    if isinstance(value, str):
        parts = value.split("|") if "|" in value else [value]
    else:
        parts = [str(item) for item in value]
    return [re.sub(r"\s+", " ", part.strip()) for part in parts if part and part.strip()]


def join_tiles_as_answer_text(tiles: Sequence[str]) -> str:
    text = " ".join(tile.strip() for tile in tiles if tile and tile.strip())
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_answer_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip())


def grade_translation_tile_prompt(
    prompt: TranslationTilePrompt,
    selected_tiles: Sequence[str],
) -> TranslationTileGradeResult:
    learner_sequence = normalize_tile_sequence(selected_tiles)
    accepted_sequences = [
        normalize_tile_sequence(answer.tile_sequence_hu)
        for answer in prompt.accepted_answers
        if answer.tile_sequence_hu
    ]
    learner_answer_text = join_tiles_as_answer_text(learner_sequence)
    accepted_answer_texts = [
        normalize_answer_text(answer.accepted_answer_hu)
        for answer in prompt.accepted_answers
        if normalize_answer_text(answer.accepted_answer_hu)
    ]

    required_counts = Counter(tile.tile_text_hu for tile in prompt.required_tiles)
    learner_counts = Counter(learner_sequence)
    missing_required_tiles = _counter_difference(required_counts, learner_counts)

    accepted_union_counts: Counter[str] = Counter()
    for accepted in accepted_sequences:
        counts = Counter(accepted)
        for tile_text, count in counts.items():
            accepted_union_counts[tile_text] = max(accepted_union_counts[tile_text], count)
    extra_tiles = _counter_difference(learner_counts, accepted_union_counts)
    distractor_texts = {
        tile.tile_text_hu
        for tile in prompt.tile_bank
        if tile.tile_type == "distractor"
    }
    for tile_text in learner_sequence:
        if tile_text in distractor_texts and tile_text not in extra_tiles:
            extra_tiles.append(tile_text)

    sequence_match = any(learner_sequence == accepted for accepted in accepted_sequences)
    answer_text_match = bool(accepted_answer_texts) and any(
        normalize_answer_text(learner_answer_text) == accepted
        for accepted in accepted_answer_texts
    )
    is_correct = (sequence_match or answer_text_match) and not missing_required_tiles and not extra_tiles

    if is_correct:
        feedback = "Correct."
    elif missing_required_tiles:
        feedback = "Not quite. Some required tiles are missing."
    elif extra_tiles:
        feedback = "Not quite. Remove the extra or distractor tile."
    else:
        feedback = "Not quite. Check the tile order."

    return TranslationTileGradeResult(
        is_correct=is_correct,
        prompt_id=prompt.prompt_id,
        learner_sequence=learner_sequence,
        accepted_sequences=accepted_sequences,
        learner_answer_text=learner_answer_text,
        accepted_answer_texts=accepted_answer_texts,
        missing_required_tiles=missing_required_tiles,
        extra_tiles=extra_tiles,
        feedback_message=feedback,
    )


def grade_translation_text_prompt(
    prompt: TranslationTilePrompt,
    learner_text: str,
) -> TranslationTileGradeResult:
    accepted_sequences = [
        normalize_tile_sequence(answer.tile_sequence_hu)
        for answer in prompt.accepted_answers
        if answer.tile_sequence_hu
    ]
    accepted_answer_texts = [
        normalize_answer_text(answer.accepted_answer_hu)
        for answer in prompt.accepted_answers
        if normalize_answer_text(answer.accepted_answer_hu)
    ]
    for sequence in accepted_sequences:
        sequence_text = normalize_answer_text(join_tiles_as_answer_text(sequence))
        if sequence_text and sequence_text not in accepted_answer_texts:
            accepted_answer_texts.append(sequence_text)

    learner_answer_text = normalize_answer_text(learner_text)
    is_correct = bool(learner_answer_text) and learner_answer_text in accepted_answer_texts
    feedback = "Correct." if is_correct else "Not quite. Check the Hungarian sentence."

    return TranslationTileGradeResult(
        is_correct=is_correct,
        prompt_id=prompt.prompt_id,
        learner_sequence=[learner_answer_text] if learner_answer_text else [],
        accepted_sequences=accepted_sequences,
        learner_answer_text=learner_answer_text,
        accepted_answer_texts=accepted_answer_texts,
        missing_required_tiles=[],
        extra_tiles=[],
        feedback_message=feedback,
    )


def load_translation_tile_workbook(path: Path | str, *, ready_only: bool = True) -> TranslationTileWorkbook:
    workbook_path = Path(path)
    if not workbook_path.exists():
        raise FileNotFoundError(f"Missing translation tile workbook: {workbook_path}")
    rows_by_sheet = _read_xlsx_sheets(
        workbook_path,
        [WORKBOOK_PROMPTS_SHEET, WORKBOOK_ACCEPTED_ANSWERS_SHEET, WORKBOOK_TILE_BANK_SHEET],
    )
    prompt_rows = _rows_to_dicts(rows_by_sheet[WORKBOOK_PROMPTS_SHEET], WORKBOOK_PROMPTS_SHEET, PROMPT_COLUMNS)
    answer_rows = _rows_to_dicts(rows_by_sheet[WORKBOOK_ACCEPTED_ANSWERS_SHEET], WORKBOOK_ACCEPTED_ANSWERS_SHEET, ANSWER_COLUMNS)
    tile_rows = _rows_to_dicts(rows_by_sheet[WORKBOOK_TILE_BANK_SHEET], WORKBOOK_TILE_BANK_SHEET, TILE_COLUMNS)
    return _parse_translation_tile_rows(prompt_rows, answer_rows, tile_rows, ready_only=ready_only)


class TranslationTileService:
    def __init__(self, db: Database, course_id: str) -> None:
        self.db = db
        self.course_id = course_id

    def validate_workbook(self, path: Path | str, *, ready_only: bool = True) -> TranslationTileImportReport:
        try:
            workbook = load_translation_tile_workbook(path, ready_only=ready_only)
        except TranslationTileWorkbookError as exc:
            return TranslationTileImportReport(
                ok=False,
                message="Translation tile workbook has validation errors.",
                errors=exc.errors,
            )
        except Exception as exc:
            return TranslationTileImportReport(
                ok=False,
                message="Translation tile workbook could not be read.",
                errors=[str(exc)],
            )
        return _report_from_workbook(
            workbook,
            imported=False,
            message=(
                f"Validated {workbook.prompt_count} ready translation tile prompts "
                f"across {workbook.unit_count} units."
            ),
        )

    def import_workbook(
        self,
        path: Path | str,
        *,
        ready_only: bool = True,
        dry_run: bool = False,
    ) -> TranslationTileImportReport:
        validation = self.validate_workbook(path, ready_only=ready_only)
        if not validation.ok:
            return validation
        workbook = load_translation_tile_workbook(path, ready_only=ready_only)
        if dry_run:
            return _report_from_workbook(
                workbook,
                imported=False,
                message=(
                    f"Dry run passed for {workbook.prompt_count} translation tile prompts. "
                    "No data was changed."
                ),
            )
        self._upsert_workbook(workbook)
        return _report_from_workbook(
            workbook,
            imported=True,
            message=f"Imported {workbook.prompt_count} translation tile prompts.",
        )

    def list_ready_prompts(self) -> list[TranslationTilePrompt]:
        rows = self.db.query_all(
            """
            SELECT *
            FROM translation_tile_prompts
            WHERE course_id = ?
              AND status = 'ready'
            ORDER BY unit_number, unit_id, prompt_id
            """,
            (self.course_id,),
        )
        return [self._load_prompt_from_row(row) for row in rows]

    def list_prompts_for_unit(self, unit: Unit) -> list[TranslationTilePrompt]:
        unit_number = unit.unit_number or unit.number
        rows = self.db.query_all(
            """
            SELECT *
            FROM translation_tile_prompts
            WHERE course_id = ?
              AND status = 'ready'
              AND (unit_id = ? OR (? > 0 AND unit_number = ?))
            ORDER BY unit_number, prompt_id
            """,
            (self.course_id, unit.id, unit_number, unit_number),
        )
        return [self._load_prompt_from_row(row) for row in rows]

    def get_prompt(self, prompt_id: str) -> TranslationTilePrompt | None:
        row = self.db.query_one(
            """
            SELECT *
            FROM translation_tile_prompts
            WHERE course_id = ? AND prompt_id = ?
            """,
            (self.course_id, prompt_id),
        )
        if row is None:
            return None
        return self._load_prompt_from_row(row)

    def get_unit_summary(self, unit: Unit) -> dict[str, Any]:
        unit_number = unit.unit_number or unit.number
        rows = self.db.query_all(
            """
            SELECT cefr_level, difficulty
            FROM translation_tile_prompts
            WHERE course_id = ?
              AND status = 'ready'
              AND (unit_id = ? OR (? > 0 AND unit_number = ?))
            ORDER BY prompt_id
            """,
            (self.course_id, unit.id, unit_number, unit_number),
        )
        levels = sorted({str(row["cefr_level"] or "") for row in rows if str(row["cefr_level"] or "")})
        difficulties = sorted({str(row["difficulty"] or "") for row in rows if str(row["difficulty"] or "")})
        return {
            "prompt_count": len(rows),
            "cefr_levels": levels,
            "difficulties": difficulties,
        }

    def _upsert_workbook(self, workbook: TranslationTileWorkbook) -> None:
        if not workbook.prompts:
            return
        prompt_ids = [prompt.prompt_id for prompt in workbook.prompts]
        tile_set_ids = sorted({prompt.tile_set_id for prompt in workbook.prompts})
        self._delete_where_in("translation_tile_answers", "prompt_id", prompt_ids)
        self._delete_where_in("translation_tile_tiles", "tile_set_id", tile_set_ids)

        self.db.executemany(
            """
            INSERT INTO translation_tile_prompts
            (course_id, prompt_id, unit_id, unit_number, cefr_level, exercise_type,
             source_language, target_language, english_prompt, target_grammar,
             required_vocabulary_hu, tile_set_id, difficulty, status, notes, imported_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(course_id, prompt_id)
            DO UPDATE SET
                unit_id = excluded.unit_id,
                unit_number = excluded.unit_number,
                cefr_level = excluded.cefr_level,
                exercise_type = excluded.exercise_type,
                source_language = excluded.source_language,
                target_language = excluded.target_language,
                english_prompt = excluded.english_prompt,
                target_grammar = excluded.target_grammar,
                required_vocabulary_hu = excluded.required_vocabulary_hu,
                tile_set_id = excluded.tile_set_id,
                difficulty = excluded.difficulty,
                status = excluded.status,
                notes = excluded.notes,
                imported_at = excluded.imported_at
            """,
            (
                (
                    self.course_id,
                    prompt.prompt_id,
                    prompt.unit_id,
                    prompt.unit_number,
                    prompt.cefr_level,
                    prompt.exercise_type,
                    prompt.source_language,
                    prompt.target_language,
                    prompt.english_prompt,
                    prompt.target_grammar,
                    prompt.required_vocabulary_hu,
                    prompt.tile_set_id,
                    prompt.difficulty,
                    prompt.status,
                    prompt.notes,
                )
                for prompt in workbook.prompts
            ),
        )
        self.db.executemany(
            """
            INSERT INTO translation_tile_answers
            (course_id, prompt_id, answer_id, accepted_answer_hu, tile_sequence_hu, is_primary, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                (
                    self.course_id,
                    prompt.prompt_id,
                    answer.answer_id,
                    answer.accepted_answer_hu,
                    answer.tile_sequence_text,
                    1 if answer.is_primary else 0,
                    answer.notes,
                )
                for prompt in workbook.prompts
                for answer in prompt.accepted_answers
            ),
        )
        self.db.executemany(
            """
            INSERT INTO translation_tile_tiles
            (course_id, tile_set_id, tile_text_hu, tile_type, is_required, sort_order, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                (
                    self.course_id,
                    prompt.tile_set_id,
                    tile.tile_text_hu,
                    tile.tile_type,
                    1 if tile.is_required else 0,
                    tile.sort_order,
                    tile.notes,
                )
                for prompt in workbook.prompts
                for tile in prompt.tile_bank
            ),
        )

    def _delete_where_in(self, table: str, column: str, values: Sequence[str]) -> None:
        if not values:
            return
        placeholders = ",".join("?" for _ in values)
        self.db.execute(
            f"DELETE FROM {table} WHERE course_id = ? AND {column} IN ({placeholders})",
            (self.course_id, *values),
        )

    def _load_prompt_from_row(self, row: Any) -> TranslationTilePrompt:
        prompt_id = str(row["prompt_id"])
        tile_set_id = str(row["tile_set_id"])
        answer_rows = self.db.query_all(
            """
            SELECT *
            FROM translation_tile_answers
            WHERE course_id = ? AND prompt_id = ?
            ORDER BY is_primary DESC, answer_id
            """,
            (self.course_id, prompt_id),
        )
        tile_rows = self.db.query_all(
            """
            SELECT *
            FROM translation_tile_tiles
            WHERE course_id = ? AND tile_set_id = ?
            ORDER BY sort_order, id
            """,
            (self.course_id, tile_set_id),
        )
        return TranslationTilePrompt(
            prompt_id=prompt_id,
            unit_id=str(row["unit_id"] or ""),
            unit_number=int(row["unit_number"] or 0),
            cefr_level=str(row["cefr_level"] or ""),
            difficulty=str(row["difficulty"] or ""),
            english_prompt=str(row["english_prompt"] or ""),
            target_grammar=str(row["target_grammar"] or ""),
            required_vocabulary_hu=str(row["required_vocabulary_hu"] or ""),
            tile_set_id=tile_set_id,
            status=str(row["status"] or ""),
            notes=str(row["notes"] or ""),
            exercise_type=str(row["exercise_type"] or "sentence_builder"),
            source_language=str(row["source_language"] or "en"),
            target_language=str(row["target_language"] or "hu"),
            accepted_answers=[
                TranslationTileAnswer(
                    prompt_id=prompt_id,
                    answer_id=str(answer["answer_id"] or ""),
                    accepted_answer_hu=str(answer["accepted_answer_hu"] or ""),
                    tile_sequence_hu=normalize_tile_sequence(str(answer["tile_sequence_hu"] or "")),
                    is_primary=bool(answer["is_primary"]),
                    notes=str(answer["notes"] or ""),
                )
                for answer in answer_rows
            ],
            tile_bank=[
                TranslationTile(
                    tile_set_id=tile_set_id,
                    tile_text_hu=str(tile["tile_text_hu"] or ""),
                    tile_type=str(tile["tile_type"] or "target"),
                    is_required=bool(tile["is_required"]),
                    sort_order=int(tile["sort_order"] or 0),
                    notes=str(tile["notes"] or ""),
                )
                for tile in tile_rows
            ],
        )


def _parse_translation_tile_rows(
    prompt_rows: list[dict[str, str]],
    answer_rows: list[dict[str, str]],
    tile_rows: list[dict[str, str]],
    *,
    ready_only: bool,
) -> TranslationTileWorkbook:
    errors: list[str] = []
    warnings: list[str] = []
    skipped = 0

    answers_by_prompt: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in answer_rows:
        prompt_id = _clean(row.get("prompt_id"))
        if prompt_id:
            answers_by_prompt[prompt_id].append(row)

    tiles_by_set: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in tile_rows:
        tile_set_id = _clean(row.get("tile_set_id"))
        if tile_set_id:
            tiles_by_set[tile_set_id].append(row)

    prompts: list[TranslationTilePrompt] = []
    for row_number, row in enumerate(prompt_rows, start=2):
        status = _clean(row.get("status"))
        if ready_only and status.casefold() != "ready":
            skipped += 1
            continue

        prefix = f"{WORKBOOK_PROMPTS_SHEET} row {row_number}"
        prompt_id = _clean(row.get("prompt_id"))
        english_prompt = _clean(row.get("english_prompt"))
        tile_set_id = _clean(row.get("tile_set_id"))
        source_language = _clean(row.get("source_language")).casefold()
        target_language = _clean(row.get("target_language")).casefold()
        exercise_type = _clean(row.get("exercise_type")).casefold()

        _require(prompt_id, f"{prefix}: prompt_id is required.", errors)
        _require(english_prompt, f"{prefix}: english_prompt is required.", errors)
        _require(tile_set_id, f"{prefix}: tile_set_id is required.", errors)
        if source_language != "en":
            errors.append(f"{prefix}: source_language must be en.")
        if target_language != "hu":
            errors.append(f"{prefix}: target_language must be hu.")
        if exercise_type != "sentence_builder":
            errors.append(f"{prefix}: exercise_type must be sentence_builder.")
        if not prompt_id or not tile_set_id:
            continue

        answer_models = _parse_answers_for_prompt(
            prompt_id,
            english_prompt,
            answers_by_prompt.get(prompt_id, []),
            errors,
        )
        tile_models = _parse_tiles_for_set(tile_set_id, tiles_by_set.get(tile_set_id, []), errors)
        if not answer_models:
            errors.append(f"{prefix}: at least one accepted answer is required for {prompt_id}.")
        if not tile_models:
            errors.append(f"{prefix}: tile bank rows are required for {tile_set_id}.")
        if answer_models and tile_models:
            _validate_answer_tiles(prefix, answer_models, tile_models, errors)
            _warn_if_guessable_tile_bank(prefix, answer_models, tile_models, warnings)

        prompts.append(
            TranslationTilePrompt(
                prompt_id=prompt_id,
                unit_id=_clean(row.get("unit_id")),
                unit_number=_parse_int(row.get("unit_number")),
                cefr_level=_clean(row.get("cefr_level")),
                difficulty=_clean(row.get("difficulty")),
                english_prompt=english_prompt,
                target_grammar=_clean(row.get("target_grammar")),
                required_vocabulary_hu=_clean(row.get("required_vocabulary_hu")),
                tile_set_id=tile_set_id,
                status=status,
                notes=_clean(row.get("notes")),
                exercise_type=exercise_type,
                source_language=source_language,
                target_language=target_language,
                accepted_answers=answer_models,
                tile_bank=tile_models,
            )
        )

    if errors:
        raise TranslationTileWorkbookError(errors)
    if skipped:
        warnings.append(f"Skipped {skipped} prompt rows because status was not ready.")
    return TranslationTileWorkbook(prompts=prompts, skipped_prompt_count=skipped, warnings=warnings)


def _parse_answers_for_prompt(
    prompt_id: str,
    english_prompt: str,
    rows: list[dict[str, str]],
    errors: list[str],
) -> list[TranslationTileAnswer]:
    answers: list[TranslationTileAnswer] = []
    for index, row in enumerate(rows, start=1):
        sequence = normalize_tile_sequence(_clean(row.get("tile_sequence_hu")))
        accepted = _clean(row.get("accepted_answer_hu"))
        if not sequence:
            errors.append(f"{WORKBOOK_ACCEPTED_ANSWERS_SHEET}/{prompt_id}: tile_sequence_hu is required.")
            continue
        if normalize_answer_text(accepted).casefold() == normalize_answer_text(english_prompt).casefold():
            errors.append(f"{WORKBOOK_ACCEPTED_ANSWERS_SHEET}/{prompt_id}: accepted_answer_hu cannot be the English prompt.")
        if normalize_answer_text("|".join(sequence)).casefold() == normalize_answer_text(english_prompt).casefold():
            errors.append(f"{WORKBOOK_ACCEPTED_ANSWERS_SHEET}/{prompt_id}: tile_sequence_hu cannot be the English prompt.")
        answers.append(
            TranslationTileAnswer(
                prompt_id=prompt_id,
                answer_id=_clean(row.get("answer_id")) or f"answer_{index:03d}",
                accepted_answer_hu=accepted,
                tile_sequence_hu=sequence,
                is_primary=_parse_bool(row.get("is_primary")),
                notes=_clean(row.get("notes")),
            )
        )
    return answers


def _parse_tiles_for_set(
    tile_set_id: str,
    rows: list[dict[str, str]],
    errors: list[str],
) -> list[TranslationTile]:
    tiles: list[TranslationTile] = []
    for row_number, row in enumerate(rows, start=2):
        tile_text = _clean(row.get("tile_text_hu"))
        tile_type = (_clean(row.get("tile_type")) or "target").casefold()
        if not tile_text:
            errors.append(f"{WORKBOOK_TILE_BANK_SHEET}/{tile_set_id} row {row_number}: tile_text_hu is required.")
            continue
        if tile_type not in ALLOWED_TILE_TYPES:
            errors.append(f"{WORKBOOK_TILE_BANK_SHEET}/{tile_set_id} row {row_number}: unsupported tile_type '{tile_type}'.")
        tiles.append(
            TranslationTile(
                tile_set_id=tile_set_id,
                tile_text_hu=tile_text,
                tile_type=tile_type,
                is_required=_parse_bool(row.get("is_required")),
                sort_order=_parse_int(row.get("sort_order")),
                notes=_clean(row.get("notes")),
            )
        )
    return sorted(tiles, key=lambda tile: (tile.sort_order, tile.tile_text_hu))


def _validate_answer_tiles(
    prefix: str,
    answers: list[TranslationTileAnswer],
    tiles: list[TranslationTile],
    errors: list[str],
) -> None:
    tile_counts = Counter(tile.tile_text_hu for tile in tiles)
    required_targets = [
        tile for tile in tiles if tile.is_required and tile.tile_type == "target"
    ]
    required_counts = Counter(tile.tile_text_hu for tile in required_targets)
    if not required_targets:
        errors.append(f"{prefix}: tile bank must include at least one required target tile.")
    for answer in answers:
        answer_counts = Counter(answer.tile_sequence_hu)
        missing = _counter_difference(answer_counts, tile_counts)
        if missing:
            errors.append(
                f"{prefix}: tile_sequence_hu for {answer.answer_id} references tiles not in the tile bank: "
                f"{', '.join(missing)}."
            )
        missing_required = _counter_difference(required_counts, answer_counts)
        if missing_required:
            errors.append(
                f"{prefix}: tile_sequence_hu for {answer.answer_id} omits required target tiles: "
                f"{', '.join(missing_required)}."
            )


def _warn_if_guessable_tile_bank(
    prefix: str,
    answers: list[TranslationTileAnswer],
    tiles: list[TranslationTile],
    warnings: list[str],
) -> None:
    longest_answer = max((len(answer.tile_sequence_hu) for answer in answers), default=0)
    flexible_tile_count = sum(1 for tile in tiles if tile.tile_type in {"distractor", "optional"})
    minimum_tiles = max(6, longest_answer + 2)
    if len(tiles) < minimum_tiles:
        warnings.append(
            f"{prefix}: tile bank has {len(tiles)} tiles. Add distractor or optional tiles so guessing is harder."
        )
    elif flexible_tile_count < 2:
        warnings.append(
            f"{prefix}: tile bank has fewer than two distractor or optional tiles. Add extras so guessing is harder."
        )


def _read_xlsx_sheets(path: Path, sheet_names: Sequence[str]) -> dict[str, list[list[str]]]:
    with ZipFile(path) as archive:
        workbook_xml = ET.fromstring(archive.read("xl/workbook.xml"))
        rels_xml = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        rels = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in rels_xml.findall(f"{{{_NS_PACKAGE_REL}}}Relationship")
        }
        sheet_paths: dict[str, str] = {}
        sheets_el = workbook_xml.find(f"{{{_NS_MAIN}}}sheets")
        if sheets_el is None:
            raise TranslationTileWorkbookError(["Workbook has no sheets."])
        for sheet in sheets_el.findall(f"{{{_NS_MAIN}}}sheet"):
            name = sheet.attrib.get("name", "")
            rel_id = sheet.attrib.get(f"{{{_NS_REL}}}id", "")
            target = rels.get(rel_id, "")
            if name in sheet_names and target:
                sheet_paths[name] = _normalize_workbook_target(target)

        missing = [name for name in sheet_names if name not in sheet_paths]
        if missing:
            raise TranslationTileWorkbookError([f"Workbook is missing sheet: {name}" for name in missing])

        shared_strings = _read_shared_strings(archive)
        return {
            sheet_name: _read_sheet_rows(archive, sheet_paths[sheet_name], shared_strings)
            for sheet_name in sheet_names
        }


def _read_shared_strings(archive: ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    return [
        "".join(text.text or "" for text in item.iter(f"{{{_NS_MAIN}}}t"))
        for item in root.findall(f"{{{_NS_MAIN}}}si")
    ]


def _read_sheet_rows(archive: ZipFile, sheet_path: str, shared_strings: list[str]) -> list[list[str]]:
    root = ET.fromstring(archive.read(sheet_path))
    rows: list[list[str]] = []
    for row in root.findall(f".//{{{_NS_MAIN}}}sheetData/{{{_NS_MAIN}}}row"):
        values: list[str] = []
        for cell in row.findall(f"{{{_NS_MAIN}}}c"):
            column_index = _cell_column_index(cell.attrib.get("r", ""))
            while len(values) <= column_index:
                values.append("")
            values[column_index] = _cell_value(cell, shared_strings)
        if any(value.strip() for value in values):
            rows.append(values)
    return rows


def _cell_value(cell: ET.Element, shared_strings: list[str]) -> str:
    cell_type = cell.attrib.get("t", "")
    value_el = cell.find(f"{{{_NS_MAIN}}}v")
    if cell_type == "s" and value_el is not None:
        try:
            return shared_strings[int(value_el.text or "0")]
        except (IndexError, ValueError):
            return ""
    if cell_type == "inlineStr":
        return "".join(text.text or "" for text in cell.iter(f"{{{_NS_MAIN}}}t"))
    if value_el is not None:
        return value_el.text or ""
    return ""


def _rows_to_dicts(
    rows: list[list[str]],
    sheet_name: str,
    required_columns: set[str],
) -> list[dict[str, str]]:
    if not rows:
        raise TranslationTileWorkbookError([f"{sheet_name}: sheet is empty."])
    headers = [_clean(header) for header in rows[0]]
    missing = sorted(required_columns - set(headers))
    if missing:
        raise TranslationTileWorkbookError([f"{sheet_name}: missing required column {column}." for column in missing])
    records: list[dict[str, str]] = []
    for row in rows[1:]:
        record: dict[str, str] = {}
        for index, header in enumerate(headers):
            if not header:
                continue
            record[header] = _clean(row[index]) if index < len(row) else ""
        if any(record.values()):
            records.append(record)
    return records


def _cell_column_index(cell_ref: str) -> int:
    letters = "".join(char for char in cell_ref if char.isalpha())
    index = 0
    for char in letters.upper():
        index = index * 26 + (ord(char) - 64)
    return max(index - 1, 0)


def _normalize_workbook_target(target: str) -> str:
    target = target.replace("\\", "/")
    if target.startswith("/"):
        return target.lstrip("/")
    if target.startswith("xl/"):
        return target
    return f"xl/{target.lstrip('/')}"


def _report_from_workbook(
    workbook: TranslationTileWorkbook,
    *,
    imported: bool,
    message: str,
) -> TranslationTileImportReport:
    return TranslationTileImportReport(
        ok=True,
        message=message,
        prompt_count=workbook.prompt_count,
        answer_count=workbook.answer_count,
        tile_count=workbook.tile_count,
        unit_count=workbook.unit_count,
        skipped_prompt_count=workbook.skipped_prompt_count,
        imported=imported,
        warnings=list(workbook.warnings),
    )


def _counter_difference(left: Counter[str], right: Counter[str]) -> list[str]:
    missing: list[str] = []
    for key, count in left.items():
        delta = count - right.get(key, 0)
        if delta > 0:
            missing.extend([key] * delta)
    return missing


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _require(value: str, message: str, errors: list[str]) -> None:
    if not value:
        errors.append(message)


def _parse_bool(value: Any) -> bool:
    text = _clean(value).casefold()
    return text in {"1", "1.0", "true", "yes", "y", "ready"}


def _parse_int(value: Any) -> int:
    text = _clean(value)
    if not text:
        return 0
    try:
        return int(float(text))
    except ValueError:
        return 0
