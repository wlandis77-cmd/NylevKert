from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


LESSON_TYPES = {
    "grammar",
    "vocabulary",
    "reading",
    "listening",
    "writing",
    "speaking",
    "mixed_review",
    "unit_test",
}
AI_RUBRIC_PROMPT_TYPES = {"open_ended_ai_rubric", "open_ended_writing"}
RUBRIC_SECTION_LABELS = (
    "AI Grading Rubric",
    "Grammar Feedback Guidance",
    "Spelling Feedback Guidance",
)


class CurriculumValidationError(ValueError):
    """Raised when curriculum JSON is missing required structure."""


@dataclass(frozen=True)
class Thresholds:
    reading: float = 70.0
    listening: float = 70.0
    writing: float = 70.0
    speaking: float = 75.0
    quiz: float = 80.0
    unit_test: float = 90.0

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, base: "Thresholds | None" = None) -> "Thresholds":
        source = base or cls()
        if not data:
            return source
        return cls(
            reading=float(data.get("reading", source.reading)),
            listening=float(data.get("listening", source.listening)),
            writing=float(data.get("writing", source.writing)),
            speaking=float(data.get("speaking", source.speaking)),
            quiz=float(data.get("quiz", source.quiz)),
            unit_test=float(data.get("unit_test", source.unit_test)),
        )


@dataclass(frozen=True)
class GrammarExample:
    hungarian: str
    english: str
    note: str = ""


@dataclass(frozen=True)
class VocabularyItem:
    id: str
    hungarian: str
    english: str
    part_of_speech: str
    example_sentence: str
    example_translation: str = ""
    lemma: str = ""
    display_form: str = ""
    batch_id: str = ""
    english_gloss: str = ""
    functional_role: str = ""
    english_glosses: list[str] = field(default_factory=list)
    pronunciation: str = ""
    unit_id: str = ""
    lesson_id: str = ""
    tags: list[str] = field(default_factory=list)
    status: str = "placeholder"


@dataclass(frozen=True)
class Question:
    id: str
    type: str
    prompt: str
    answer: str
    choices: list[str] = field(default_factory=list)
    accepted_answers: list[str] = field(default_factory=list)
    points: float = 1.0
    explanation: str = ""
    skill: str = ""
    grammar_tags: list[str] = field(default_factory=list)
    vocab_tags: list[str] = field(default_factory=list)
    difficulty: int = 1

    @property
    def all_accepted_answers(self) -> list[str]:
        answers = [self.answer, *self.accepted_answers]
        return [answer for answer in answers if answer]


@dataclass(frozen=True)
class ReadingItem:
    id: str
    title: str
    passage: str
    vocabulary_refs: list[str]
    questions: list[Question]


@dataclass(frozen=True)
class ListeningItem:
    id: str
    title: str
    text: str
    questions: list[Question]
    tts_ready: bool = True
    audio_file: str = ""


@dataclass(frozen=True)
class WritingPrompt:
    id: str
    prompt: str
    accepted_answers: list[str]
    expected_grammar_focus: str
    expected_vocabulary: list[str]
    prompt_type: str = ""
    grading_mode: str = "exact_match"
    target_length: str = ""
    required_grammar: list[str] = field(default_factory=list)
    required_vocabulary: list[str] = field(default_factory=list)
    ai_grading_rubric: str = ""
    grammar_feedback_guidance: str = ""
    spelling_feedback_guidance: str = ""
    student_instruction: str = ""
    challenge_option: str = ""
    show_answer_before_attempt: bool = False
    cefr_level: str = "A1"
    pass_threshold: float | None = None
    prompt_en: str = ""
    production_language: str = "hu"
    expected_outputs: list[str] = field(default_factory=list)
    rubric_notes: str = ""
    vocabulary_focus: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SpeakingPrompt:
    id: str
    prompt: str
    target_text: str
    pass_threshold: float | None = None
    type: str = "speaking"
    speaking_mode: str = "read_aloud"
    accepted_answers: list[str] = field(default_factory=list)
    acceptable_variants: list[str] = field(default_factory=list)
    grammar_tags: list[str] = field(default_factory=list)
    vocab_tags: list[str] = field(default_factory=list)
    transcription_hint: str = ""
    passing_score: float | None = None
    pronunciation_focus: str = ""
    feedback_notes: str = ""


@dataclass(frozen=True)
class UnitTest:
    id: str
    title: str
    questions: list[Question]
    writing_prompts: list[WritingPrompt]
    speaking_prompts: list[SpeakingPrompt]
    lesson_number: int = 8
    lesson_type: str = "unit_test"
    summary: str = "Final unit assessment."
    passing_score: float = 90.0
    target_question_count: int = 25
    actual_question_count: int = 0
    difficulty_target: int = 8
    placeholder: bool = True
    status: str = "placeholder"

    @property
    def actual_questions_count(self) -> int:
        return self.actual_question_count or len(self.questions)


@dataclass(frozen=True)
class Lesson:
    id: str
    title: str
    grammar_explanation: str
    grammar_examples: list[GrammarExample]
    grammar_notes: list[str]
    mini_check: Question | None
    vocabulary: list[VocabularyItem]
    reading_items: list[ReadingItem]
    listening_items: list[ListeningItem]
    writing_prompts: list[WritingPrompt]
    speaking_prompts: list[SpeakingPrompt]
    quiz: list[Question]
    thresholds: Thresholds
    sequence_order: int = 1
    unit_id: str = ""
    lesson_number: int = 1
    lesson_type: str = ""
    summary: str = ""
    activities: list[dict[str, Any]] = field(default_factory=list)
    required_for_unit_test: bool = True
    affects_progression: bool = True
    placeholder: bool = True
    grammar_blocks: list[dict[str, Any]] = field(default_factory=list)
    vocabulary_refs: list[str] = field(default_factory=list)
    completion_requirements: dict[str, Any] = field(default_factory=dict)

    def has_grammar_content(self) -> bool:
        return bool(
            self.grammar_explanation.strip()
            or self.grammar_blocks
            or self.grammar_examples
            or self.grammar_notes
            or self.mini_check
        )

    def available_activity_types(self) -> list[str]:
        activity_types: list[str] = []
        if self.vocabulary:
            activity_types.append("vocabulary")
        if self.has_grammar_content():
            activity_types.append("grammar")
        if self.listening_items:
            activity_types.append("listening")
        if self.reading_items:
            activity_types.append("reading")
        if self.writing_prompts:
            activity_types.append("writing")
        if self.speaking_prompts:
            activity_types.append("speaking")
        if self.quiz:
            activity_types.append("quiz")
        return activity_types


@dataclass(frozen=True)
class Unit:
    id: str
    title: str
    description: str
    grammar_focus: list[str]
    vocabulary_theme: str
    lessons: list[Lesson]
    unit_test: UnitTest
    unlock_requirements: dict[str, Any] = field(default_factory=dict)
    unit_test_lesson_id: str = ""
    unit_test_unlock_requirements: dict[str, Any] = field(default_factory=dict)
    all_lessons_available: bool = True
    unit_test_locked_until_ready: bool = True
    number: int = 0
    unit_number: int = 0
    cefr_level: str = ""
    title_hu: str = ""
    title_en: str = ""
    grammar_concepts: list[str] = field(default_factory=list)
    grammar_outcome: str = ""
    outcome: str = ""
    vocabulary_frame: str = ""
    functional_vocabulary_frame: str = ""
    target_lemma_count: int = 0
    unit_vocabulary: list[VocabularyItem] = field(default_factory=list)
    review_rules: dict[str, Any] = field(default_factory=dict)
    status: str = "placeholder"
    placeholder: bool = True
    content_source: str = "placeholder"
    proper_name_examples: list[str] = field(default_factory=list)

    @property
    def required_lessons_for_unit_test(self) -> list[Lesson]:
        return [
            lesson
            for lesson in self.lessons
            if lesson.required_for_unit_test and lesson.affects_progression
        ]


@dataclass(frozen=True)
class Course:
    course_id: str
    language: str
    target_language: str
    schema_version: str
    version: str
    placeholder_content: bool
    thresholds: Thresholds
    units: list[Unit]

    def find_unit(self, unit_id: str) -> Unit | None:
        return next((unit for unit in self.units if unit.id == unit_id), None)

    def find_lesson(self, unit_id: str, lesson_id: str) -> Lesson | None:
        unit = self.find_unit(unit_id)
        if not unit:
            return None
        return next((lesson for lesson in unit.lessons if lesson.id == lesson_id), None)


def require_text(data: dict[str, Any], key: str, context: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CurriculumValidationError(f"{context} requires non-empty text field '{key}'.")
    return value


def parse_question(data: dict[str, Any], context: str) -> Question:
    return Question(
        id=require_text(data, "id", context),
        type=require_text(data, "type", context) if data.get("type") else require_text(data, "question_type", context),
        prompt=require_text(data, "prompt", context),
        answer=str(data.get("answer", data.get("correct_answer", ""))),
        choices=list(data.get("choices", [])),
        accepted_answers=list(data.get("accepted_answers", [])),
        points=float(data.get("points", 1.0)),
        explanation=str(data.get("explanation", "")),
        skill=str(data.get("skill", "")),
        grammar_tags=list(data.get("grammar_tags", [])),
        vocab_tags=list(data.get("vocab_tags", [])),
        difficulty=int(data.get("difficulty", 1)),
    )


def parse_writing_prompt(data: dict[str, Any], context: str) -> WritingPrompt:
    prompt_type = str(data.get("prompt_type") or "").strip()
    explicit_grading_mode = str(data.get("grading_mode") or "").strip()
    is_ai_rubric = _is_ai_rubric_writing(prompt_type, explicit_grading_mode)
    grading_mode = "ai_rubric" if is_ai_rubric else explicit_grading_mode or "exact_match"
    expected_outputs = _as_text_list(data.get("expected_outputs"))
    accepted_answers = _as_text_list(data.get("accepted_answers"))
    if not is_ai_rubric:
        if not accepted_answers:
            accepted_answers = list(expected_outputs)
        if not accepted_answers:
            answer = data.get("answer")
            if answer:
                accepted_answers.append(str(answer))
        if not accepted_answers:
            raise CurriculumValidationError(f"{context} requires accepted_answers.")
    required_grammar = _as_text_list(data.get("required_grammar")) or _as_text_list(data.get("expected_grammar_focus"))
    required_vocabulary = (
        _as_text_list(data.get("required_vocabulary"))
        or _as_text_list(data.get("expected_vocabulary"))
        or _as_text_list(data.get("vocabulary_focus"))
    )
    expected_grammar_focus = str(data.get("expected_grammar_focus") or "").strip()
    if is_ai_rubric and not expected_grammar_focus and required_grammar:
        expected_grammar_focus = "; ".join(required_grammar)
    expected_vocabulary = _as_text_list(data.get("expected_vocabulary")) or list(required_vocabulary)
    vocabulary_focus = _as_text_list(data.get("vocabulary_focus")) or list(expected_vocabulary)
    rubric_notes = str(data.get("rubric_notes") or "")
    ai_grading_rubric = str(data.get("ai_grading_rubric") or "").strip()
    grammar_feedback_guidance = str(data.get("grammar_feedback_guidance") or "").strip()
    spelling_feedback_guidance = str(data.get("spelling_feedback_guidance") or "").strip()
    if is_ai_rubric:
        ai_grading_rubric = ai_grading_rubric or _extract_rubric_section(rubric_notes, "AI Grading Rubric")
        grammar_feedback_guidance = grammar_feedback_guidance or _extract_rubric_section(rubric_notes, "Grammar Feedback Guidance")
        spelling_feedback_guidance = spelling_feedback_guidance or _extract_rubric_section(rubric_notes, "Spelling Feedback Guidance")
    return WritingPrompt(
        id=require_text(data, "id", context),
        prompt=require_text(data, "prompt", context) if data.get("prompt") else require_text(data, "prompt_en", context),
        accepted_answers=accepted_answers,
        expected_grammar_focus=expected_grammar_focus,
        expected_vocabulary=expected_vocabulary,
        prompt_type=prompt_type,
        grading_mode=grading_mode,
        target_length=str(data.get("target_length") or ""),
        required_grammar=required_grammar,
        required_vocabulary=required_vocabulary,
        ai_grading_rubric=ai_grading_rubric,
        grammar_feedback_guidance=grammar_feedback_guidance,
        spelling_feedback_guidance=spelling_feedback_guidance,
        student_instruction=str(data.get("student_instruction") or ""),
        challenge_option=str(data.get("challenge_option") or ""),
        show_answer_before_attempt=bool(data.get("show_answer_before_attempt", False)),
        cefr_level=str(data.get("cefr_level", "A1")),
        pass_threshold=float(data["pass_threshold"]) if data.get("pass_threshold") is not None else None,
        prompt_en=str(data.get("prompt_en") or data.get("prompt") or ""),
        production_language=str(data.get("production_language") or "hu"),
        expected_outputs=expected_outputs if is_ai_rubric else expected_outputs or list(accepted_answers),
        rubric_notes=rubric_notes,
        vocabulary_focus=vocabulary_focus,
    )


def _is_ai_rubric_writing(prompt_type: str, grading_mode: str) -> bool:
    return grading_mode.casefold() == "ai_rubric" or prompt_type.casefold() in AI_RUBRIC_PROMPT_TYPES


def _as_text_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()] if str(value).strip() else []


def _extract_rubric_section(rubric_notes: str, label: str) -> str:
    if not rubric_notes.strip():
        return ""
    labels = "|".join(re.escape(item) for item in RUBRIC_SECTION_LABELS)
    pattern = re.compile(rf"(?im)^\s*({labels})\s*:?\s*")
    matches = list(pattern.finditer(rubric_notes))
    for index, match in enumerate(matches):
        if match.group(1).casefold() != label.casefold():
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(rubric_notes)
        return rubric_notes[start:end].strip()
    inline = re.search(rf"(?is){re.escape(label)}\s*:\s*(.+)", rubric_notes)
    if inline:
        return inline.group(1).strip()
    return ""


def parse_speaking_prompt(data: dict[str, Any], context: str) -> SpeakingPrompt:
    pass_threshold = (
        float(data["pass_threshold"])
        if data.get("pass_threshold") is not None
        else float(data["passing_score"])
        if data.get("passing_score") is not None
        else None
    )
    accepted_answers = list(data.get("accepted_answers", []))
    acceptable_variants = list(data.get("acceptable_variants", []))
    return SpeakingPrompt(
        id=require_text(data, "id", context),
        prompt=str(data.get("prompt", data.get("prompt_en", "Read aloud"))),
        target_text=require_text(data, "target_text", context) if data.get("target_text") else require_text(data, "target_text_hu", context),
        pass_threshold=pass_threshold,
        type=str(data.get("type", "speaking")),
        speaking_mode=str(data.get("speaking_mode", "read_aloud")),
        accepted_answers=accepted_answers or acceptable_variants,
        acceptable_variants=acceptable_variants,
        grammar_tags=list(data.get("grammar_tags", [])),
        vocab_tags=list(data.get("vocab_tags", [])),
        transcription_hint=str(data.get("transcription_hint", "")),
        passing_score=float(data["passing_score"]) if data.get("passing_score") is not None else pass_threshold,
        pronunciation_focus=str(data.get("pronunciation_focus", "")),
        feedback_notes=str(data.get("feedback_notes", "")),
    )


def parse_course(data: dict[str, Any]) -> Course:
    if not isinstance(data, dict):
        raise CurriculumValidationError("Curriculum root must be a JSON object.")
    thresholds = Thresholds.from_dict(data.get("thresholds"))
    units_raw = data.get("units")
    if not isinstance(units_raw, list):
        raise CurriculumValidationError("Curriculum units must be a list.")
    units = [parse_unit(unit_data, thresholds, f"units[{index}]") for index, unit_data in enumerate(units_raw)]
    return Course(
        course_id=require_text(data, "course_id", "course"),
        language=require_text(data, "language", "course"),
        target_language=require_text(data, "target_language", "course"),
        schema_version=require_text(data, "schema_version", "course"),
        version=require_text(data, "version", "course"),
        placeholder_content=bool(data.get("placeholder_content", False)),
        thresholds=thresholds,
        units=units,
    )


def parse_unit(data: dict[str, Any], default_thresholds: Thresholds, context: str) -> Unit:
    lessons_raw = data.get("lessons")
    if not isinstance(lessons_raw, list) or not lessons_raw:
        raise CurriculumValidationError(f"{context} requires at least one lesson.")
    lessons = [
        parse_lesson(lesson_data, default_thresholds, f"{context}.lessons[{index}]", str(data.get("id", "")))
        for index, lesson_data in enumerate(lessons_raw)
    ]
    unit_test_raw = data.get("unit_test")
    if not isinstance(unit_test_raw, dict):
        raise CurriculumValidationError(f"{context} requires unit_test.")
    unit_test = parse_unit_test(unit_test_raw, default_thresholds, f"{context}.unit_test")
    return Unit(
        id=require_text(data, "id", context),
        title=require_text(data, "title", context),
        description=str(data.get("description", "")),
        grammar_focus=list(data.get("grammar_focus", [])),
        vocabulary_theme=str(data.get("vocabulary_theme", "")),
        lessons=lessons,
        unit_test=unit_test,
        unlock_requirements=dict(data.get("unlock_requirements", {})),
        unit_test_lesson_id=str(data.get("unit_test_lesson_id", unit_test.id)),
        unit_test_unlock_requirements=dict(data.get("unit_test_unlock_requirements", {})),
        all_lessons_available=bool(data.get("all_lessons_available", True)),
        unit_test_locked_until_ready=bool(data.get("unit_test_locked_until_ready", True)),
        number=int(data.get("number", data.get("unit_number", 0))),
        unit_number=int(data.get("unit_number", data.get("number", 0))),
        cefr_level=str(data.get("cefr_level", "")),
        title_hu=str(data.get("title_hu", data.get("title", ""))),
        title_en=str(data.get("title_en", "")),
        grammar_concepts=list(data.get("grammar_concepts", data.get("grammar_focus", []))),
        grammar_outcome=str(data.get("grammar_outcome", "")),
        outcome=str(data.get("outcome", data.get("grammar_outcome", ""))),
        vocabulary_frame=str(data.get("vocabulary_frame", data.get("vocabulary_theme", ""))),
        functional_vocabulary_frame=str(data.get("functional_vocabulary_frame", data.get("vocabulary_frame", data.get("vocabulary_theme", "")))),
        target_lemma_count=int(data.get("target_lemma_count", 0)),
        unit_vocabulary=[
            parse_vocab(item, f"{context}.unit_vocabulary")
            for item in data.get("unit_vocabulary", [])
        ],
        review_rules=dict(data.get("review_rules", {})),
        status=str(data.get("status", "placeholder")),
        placeholder=bool(data.get("placeholder", data.get("status", "placeholder") == "placeholder")),
        content_source=str(data.get("content_source", "placeholder")),
        proper_name_examples=list(data.get("proper_name_examples", [])),
    )


def parse_lesson(data: dict[str, Any], default_thresholds: Thresholds, context: str, unit_id: str = "") -> Lesson:
    thresholds = Thresholds.from_dict(data.get("thresholds"), default_thresholds)
    mini_check_raw = data.get("mini_check")
    mini_check = parse_question(mini_check_raw, f"{context}.mini_check") if isinstance(mini_check_raw, dict) else None
    lesson_number = int(data.get("lesson_number", data.get("sequence_order", 1)))
    lesson_type = str(data.get("lesson_type", "")).strip() or _infer_lesson_type(data, lesson_number)
    if lesson_type not in LESSON_TYPES:
        raise CurriculumValidationError(f"{context} has unsupported lesson_type '{lesson_type}'.")
    return Lesson(
        id=require_text(data, "id", context),
        title=require_text(data, "title", context),
        grammar_explanation=str(data.get("grammar_explanation", "")),
        grammar_examples=[parse_grammar_example(item) for item in data.get("grammar_examples", [])],
        grammar_notes=list(data.get("grammar_notes", [])),
        mini_check=mini_check,
        vocabulary=[parse_vocab(item, f"{context}.vocabulary") for item in data.get("vocabulary", [])],
        reading_items=[parse_reading(item, f"{context}.reading_items") for item in data.get("reading_items", [])],
        listening_items=[parse_listening(item, f"{context}.listening_items") for item in data.get("listening_items", [])],
        writing_prompts=[
            parse_writing_prompt(item, f"{context}.writing_prompts")
            for item in data.get("writing_prompts", [])
        ],
        speaking_prompts=[
            parse_speaking_prompt(item, f"{context}.speaking_prompts")
            for item in data.get("speaking_prompts", [])
        ],
        quiz=[parse_question(item, f"{context}.quiz") for item in data.get("quiz", [])],
        thresholds=thresholds,
        sequence_order=int(data.get("sequence_order", lesson_number)),
        unit_id=str(data.get("unit_id", unit_id)),
        lesson_number=lesson_number,
        lesson_type=lesson_type,
        summary=str(data.get("summary", "")),
        activities=list(data.get("activities", [])),
        required_for_unit_test=bool(data.get("required_for_unit_test", True)),
        affects_progression=bool(data.get("affects_progression", True)),
        placeholder=bool(data.get("placeholder", True)),
        grammar_blocks=list(data.get("grammar_blocks", [])),
        vocabulary_refs=list(data.get("vocabulary_refs", [])),
        completion_requirements=dict(data.get("completion_requirements", {})),
    )


def _infer_lesson_type(data: dict[str, Any], lesson_number: int) -> str:
    if lesson_number == 1 and (
        data.get("grammar_explanation")
        or data.get("grammar_blocks")
        or data.get("grammar_examples")
        or data.get("mini_check")
    ):
        return "grammar"
    if data.get("vocabulary"):
        return "vocabulary"
    if data.get("reading_items"):
        return "reading"
    if data.get("listening_items"):
        return "listening"
    if data.get("writing_prompts"):
        return "writing"
    if data.get("speaking_prompts"):
        return "speaking"
    if data.get("quiz"):
        return "mixed_review"
    return "mixed_review"


def parse_grammar_example(data: dict[str, Any]) -> GrammarExample:
    return GrammarExample(
        hungarian=require_text(data, "hungarian", "grammar example"),
        english=require_text(data, "english", "grammar example"),
        note=str(data.get("note", "")),
    )


def parse_vocab(data: dict[str, Any], context: str) -> VocabularyItem:
    return VocabularyItem(
        id=require_text(data, "id", context),
        hungarian=require_text(data, "hungarian", context) if data.get("hungarian") else require_text(data, "lemma", context),
        english=require_text(data, "english", context) if data.get("english") else require_text(data, "english_gloss", context),
        part_of_speech=str(data.get("part_of_speech", "")),
        example_sentence=str(data.get("example_sentence", data.get("example_hungarian", ""))),
        example_translation=str(data.get("example_translation", data.get("example_english", ""))),
        lemma=str(data.get("lemma", data.get("hungarian", ""))),
        display_form=str(data.get("display_form", data.get("hungarian", ""))),
        batch_id=str(data.get("batch_id", "")),
        english_gloss=str(data.get("english_gloss", data.get("english", ""))),
        functional_role=str(data.get("functional_role", "")),
        english_glosses=list(data.get("english_glosses", [data.get("english", "")] if data.get("english") else [])),
        pronunciation=str(data.get("pronunciation", "")),
        unit_id=str(data.get("unit_id", "")),
        lesson_id=str(data.get("lesson_id", "")),
        tags=list(data.get("tags", [])),
        status=str(data.get("status", "placeholder")),
    )


def parse_reading(data: dict[str, Any], context: str) -> ReadingItem:
    return ReadingItem(
        id=require_text(data, "id", context),
        title=require_text(data, "title", context),
        passage=require_text(data, "passage", context) if data.get("passage") else require_text(data, "text_hu", context),
        vocabulary_refs=list(data.get("vocabulary_refs", data.get("target_vocab_ids", []))),
        questions=[parse_question(item, f"{context}.questions") for item in data.get("questions", [])],
    )


def parse_listening(data: dict[str, Any], context: str) -> ListeningItem:
    return ListeningItem(
        id=require_text(data, "id", context),
        title=require_text(data, "title", context),
        text=require_text(data, "text", context) if data.get("text") else require_text(data, "script_hu", context),
        questions=[parse_question(item, f"{context}.questions") for item in data.get("questions", [])],
        tts_ready=bool(data.get("tts_ready", True)),
        audio_file=str(data.get("audio_file") or ""),
    )


def parse_unit_test(data: dict[str, Any], default_thresholds: Thresholds, context: str) -> UnitTest:
    return UnitTest(
        id=require_text(data, "id", context),
        title=require_text(data, "title", context),
        questions=[parse_question(item, f"{context}.questions") for item in data.get("questions", [])],
        writing_prompts=[
            parse_writing_prompt(item, f"{context}.writing_prompts")
            for item in data.get("writing_prompts", [])
        ],
        speaking_prompts=[
            parse_speaking_prompt(item, f"{context}.speaking_prompts")
            for item in data.get("speaking_prompts", [])
        ],
        lesson_number=int(data.get("lesson_number", 8)),
        lesson_type=str(data.get("lesson_type", "unit_test")),
        summary=str(data.get("summary", "Final unit assessment.")),
        passing_score=float(data.get("passing_score", default_thresholds.unit_test)),
        target_question_count=int(data.get("target_question_count", data.get("unit_test_target_question_count", 25))),
        actual_question_count=int(data.get("actual_question_count", data.get("actual_questions_count", 0)) or 0),
        difficulty_target=int(data.get("difficulty_target", 8)),
        placeholder=bool(data.get("placeholder", True)),
        status=str(data.get("status", "placeholder")),
    )
