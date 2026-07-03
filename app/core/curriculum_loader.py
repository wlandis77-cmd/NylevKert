from __future__ import annotations

import copy
import json
import logging
import threading
import time
from pathlib import Path

from app.core.models import Course, CurriculumValidationError, parse_course
from app.core.translation_tiles import TranslationTileWorkbook, load_translation_tile_workbook


PERF_LOGGER = logging.getLogger("nyelvkert.performance")
_COURSE_CACHE: dict[tuple[Path, int, int], Course] = {}
_CACHE_LOCK = threading.RLock()


class CurriculumLoader:
    """Loads deterministic local curriculum JSON into typed domain objects."""

    def __init__(self, curriculum_dir: Path | str = "curriculum") -> None:
        self.curriculum_dir = Path(curriculum_dir)

    def load(self, course_slug: str = "hungarian") -> Course:
        path = self.curriculum_dir / f"{course_slug}.json"
        return self.load_path(path)

    def load_path(self, path: Path | str) -> Course:
        curriculum_path = Path(path)
        if not curriculum_path.exists():
            raise FileNotFoundError(f"Missing curriculum file: {curriculum_path}")
        stat = curriculum_path.stat()
        cache_key = (curriculum_path.resolve(), int(stat.st_mtime_ns), int(stat.st_size))
        with _CACHE_LOCK:
            cached = _COURSE_CACHE.get(cache_key)
            if cached is not None:
                PERF_LOGGER.info("Curriculum cache hit: %s", curriculum_path)
                return copy.deepcopy(cached)
        started = time.perf_counter()
        try:
            data = json.loads(curriculum_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise CurriculumValidationError(f"Invalid curriculum JSON: {exc}") from exc
        course = parse_course(data)
        elapsed = time.perf_counter() - started
        PERF_LOGGER.info(
            "Curriculum load parsed %s (%d units) in %.3fs",
            curriculum_path,
            len(course.units),
            elapsed,
        )
        with _CACHE_LOCK:
            stale_keys = [key for key in _COURSE_CACHE if key[0] == cache_key[0] and key != cache_key]
            for key in stale_keys:
                _COURSE_CACHE.pop(key, None)
            _COURSE_CACHE[cache_key] = course
        return copy.deepcopy(course)

    def load_translation_tiles(self, path: Path | str, *, ready_only: bool = True) -> TranslationTileWorkbook:
        return load_translation_tile_workbook(path, ready_only=ready_only)

    @staticmethod
    def clear_cache() -> None:
        with _CACHE_LOCK:
            _COURSE_CACHE.clear()


def curriculum_warnings(course: Course) -> list[str]:
    warnings: list[str] = []
    for unit in course.units:
        if not unit.lessons:
            warnings.append(f"{unit.id}: unit has no lessons.")
        if not (unit.unit_test.questions or unit.unit_test.writing_prompts or unit.unit_test.speaking_prompts):
            warnings.append(f"{unit.id}: unit test has no scorable content.")
        for lesson in unit.lessons:
            prefix = f"{unit.id}/{lesson.id}"
            if not lesson.available_activity_types():
                warnings.append(f"{prefix}: lesson has no activities.")
            if lesson.lesson_type == "grammar" and not lesson.has_grammar_content():
                warnings.append(f"{prefix}: grammar lesson has no grammar content.")
            if lesson.lesson_type == "vocabulary" and not lesson.vocabulary:
                warnings.append(f"{prefix}: vocabulary lesson has no vocabulary items.")
            if lesson.lesson_type == "reading" and not lesson.reading_items:
                warnings.append(f"{prefix}: reading lesson has no reading item.")
            if lesson.lesson_type == "listening" and not lesson.listening_items:
                warnings.append(f"{prefix}: listening lesson has no listening item.")
            if lesson.lesson_type == "writing" and not lesson.writing_prompts:
                warnings.append(f"{prefix}: writing lesson has no writing prompt.")
            if lesson.lesson_type == "speaking" and not lesson.speaking_prompts:
                warnings.append(f"{prefix}: speaking lesson has no speaking prompt.")
            if lesson.lesson_type == "mixed_review" and not lesson.quiz:
                warnings.append(f"{prefix}: mixed review lesson has no quiz questions.")
    return warnings
