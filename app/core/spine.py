from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.models import CurriculumValidationError


VALID_CEFR_LEVELS = {"A1", "A2", "B1", "B2"}
VALID_SPINE_STATUSES = {"planned", "placeholder", "draft", "draft_playable", "ready"}
VALID_SPINE_UNIT_TYPES = {"grammar", "mission"}


@dataclass(frozen=True)
class ContentCompleteness:
    vocabulary: bool = False
    grammar: bool = False
    reading: bool = False
    listening: bool = False
    writing: bool = False
    speaking: bool = False
    quiz: bool = False
    unit_test: bool = False


@dataclass(frozen=True)
class UnitSpine:
    course_id: str
    language: str
    cefr_level: str
    unit_number: int
    unit_id: str
    title: str
    unit_type: str
    spine_id: str
    learner_role: str
    grammar_concept_1: str
    grammar_concept_2: str
    grammar_concepts: list[str]
    grammar_outcome: str
    target_lemma_count: int
    functional_vocabulary_frame: str
    estimated_difficulty: int
    unit_test_target_question_count: int
    unit_test_passing_score: float
    unit_test_difficulty_target: int
    status: str
    content_completeness: ContentCompleteness
    notes: str = ""


@dataclass(frozen=True)
class CourseSpine:
    schema_version: str
    course_id: str
    language: str
    target_language: str
    description: str
    playable_curriculum: str
    levels: dict[str, dict[str, int]]
    total_units: int
    total_target_lemmas: int
    default_unit_test: dict[str, Any]
    normal_unit_structure: dict[str, Any]
    units: list[UnitSpine]

    def units_by_level(self) -> dict[str, list[UnitSpine]]:
        grouped: dict[str, list[UnitSpine]] = {level: [] for level in ["A1", "A2", "B1", "B2"]}
        for unit in self.units:
            grouped.setdefault(unit.cefr_level, []).append(unit)
        return grouped


@dataclass(frozen=True)
class GrammarConcept:
    id: str
    title: str
    explanation: str = ""
    examples: list[dict[str, str]] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Activity:
    id: str
    type: str
    prompt: str
    expected_answers: list[str] = field(default_factory=list)
    accepted_answers: list[str] = field(default_factory=list)
    choices: list[str] = field(default_factory=list)
    audio_text: str = ""
    rubric: dict[str, Any] = field(default_factory=dict)
    passing_score: float = 70.0
    skill_tags: list[str] = field(default_factory=list)
    grammar_tags: list[str] = field(default_factory=list)
    vocab_tags: list[str] = field(default_factory=list)
    difficulty: int = 1


@dataclass(frozen=True)
class VocabularyStudyState:
    vocab_item_id: int
    flashcard_reviewed: bool = False
    multiple_choice_passed: bool = False
    writing_passed: bool = False
    completed_for_unit: bool = False
    current_queue_position: int = 0
    attempts: int = 0
    last_attempt_at: str | None = None


@dataclass(frozen=True)
class Assessment:
    id: str
    type: str
    target_question_count: int = 25
    passing_score: float = 90.0
    difficulty_target: int = 8
    questions: list[Activity] = field(default_factory=list)
    writing_prompts: list[Activity] = field(default_factory=list)
    speaking_prompts: list[Activity] = field(default_factory=list)
    placeholder: bool = False

    @property
    def actual_questions_count(self) -> int:
        return len(self.questions)


@dataclass(frozen=True)
class Attempt:
    id: int | None
    activity_id: str
    attempt_type: str
    score: float
    passed: bool
    timestamp: str
    affects_progression: bool
    is_review_attempt: bool
    feedback_json: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ReviewEvent:
    id: int | None
    vocab_item_id: int
    quality_score: int
    timestamp: str
    feedback_json: dict[str, Any] = field(default_factory=dict)


class CourseSpineLoader:
    def __init__(self, spine_dir: Path | str = "curriculum/spines") -> None:
        self.spine_dir = Path(spine_dir)

    def load(self, course_slug: str = "hungarian") -> CourseSpine:
        return self.load_path(self.spine_dir / f"{course_slug}_spine.json")

    def load_path(self, path: Path | str) -> CourseSpine:
        spine_path = Path(path)
        if not spine_path.exists():
            raise FileNotFoundError(f"Missing course spine file: {spine_path}")
        data = json.loads(spine_path.read_text(encoding="utf-8-sig"))
        return parse_course_spine(data)


def parse_course_spine(data: dict[str, Any]) -> CourseSpine:
    units_raw = data.get("units")
    if not isinstance(units_raw, list):
        raise CurriculumValidationError("Course spine requires a units list.")
    return CourseSpine(
        schema_version=str(data.get("schema_version", "")),
        course_id=str(data.get("course_id", "")),
        language=str(data.get("language", "")),
        target_language=str(data.get("target_language", "")),
        description=str(data.get("description", "")),
        playable_curriculum=str(data.get("playable_curriculum", "")),
        levels=dict(data.get("levels", {})),
        total_units=int(data.get("total_units", len(units_raw))),
        total_target_lemmas=int(data.get("total_target_lemmas", 0)),
        default_unit_test=dict(data.get("default_unit_test", {})),
        normal_unit_structure=dict(data.get("normal_unit_structure", {})),
        units=[parse_unit_spine(item) for item in units_raw],
    )


def parse_unit_spine(data: dict[str, Any]) -> UnitSpine:
    completeness = dict(data.get("content_completeness", {}))
    grammar_concepts = list(data.get("grammar_concepts", []))
    concept_1 = str(data.get("grammar_concept_1", grammar_concepts[0] if grammar_concepts else ""))
    concept_2 = str(data.get("grammar_concept_2", grammar_concepts[1] if len(grammar_concepts) > 1 else ""))
    if not grammar_concepts:
        grammar_concepts = [concept for concept in [concept_1, concept_2] if concept]
    return UnitSpine(
        course_id=str(data.get("course_id", "")),
        language=str(data.get("language", "")),
        cefr_level=str(data.get("cefr_level", "")),
        unit_number=int(data.get("unit_number", 0)),
        unit_id=str(data.get("unit_id", "")),
        title=str(data.get("title", "")),
        unit_type=str(data.get("unit_type", "")),
        spine_id=str(data.get("spine_id", "")),
        learner_role=str(data.get("learner_role", "")),
        grammar_concept_1=concept_1,
        grammar_concept_2=concept_2,
        grammar_concepts=grammar_concepts,
        grammar_outcome=str(data.get("grammar_outcome", "")),
        target_lemma_count=int(data.get("target_lemma_count", 0)),
        functional_vocabulary_frame=str(data.get("functional_vocabulary_frame", "")),
        estimated_difficulty=int(data.get("estimated_difficulty", 0)),
        unit_test_target_question_count=int(data.get("unit_test_target_question_count", 25)),
        unit_test_passing_score=float(data.get("unit_test_passing_score", 90)),
        unit_test_difficulty_target=int(data.get("unit_test_difficulty_target", 8)),
        status=str(data.get("status", "planned")),
        content_completeness=ContentCompleteness(
            vocabulary=bool(completeness.get("vocabulary", False)),
            grammar=bool(completeness.get("grammar", False)),
            reading=bool(completeness.get("reading", False)),
            listening=bool(completeness.get("listening", False)),
            writing=bool(completeness.get("writing", False)),
            speaking=bool(completeness.get("speaking", False)),
            quiz=bool(completeness.get("quiz", False)),
            unit_test=bool(completeness.get("unit_test", False)),
        ),
        notes=str(data.get("notes", "")),
    )
