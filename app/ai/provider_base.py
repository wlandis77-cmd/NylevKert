from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class WritingGradeRequest:
    target_language: str
    user_answer: str
    prompt: str
    expected_grammar_focus: str
    expected_vocabulary: list[str]
    accepted_answers: list[str]
    cefr_level: str = "A1"
    unit_number: int = 0
    unit_title: str = ""
    lesson_number: int = 0
    lesson_title: str = ""
    vocabulary_focus: list[str] = field(default_factory=list)
    rubric_notes: str = ""
    grading_mode: str = "exact_match"
    prompt_type: str = ""
    target_length: str = ""
    required_grammar: list[str] = field(default_factory=list)
    required_vocabulary: list[str] = field(default_factory=list)
    ai_grading_rubric: str = ""
    grammar_feedback_guidance: str = ""
    spelling_feedback_guidance: str = ""
    student_instruction: str = ""
    challenge_option: str = ""


@dataclass(frozen=True)
class ChatTurn:
    role: str
    content: str


@dataclass(frozen=True)
class ChatResult:
    content: str
    provider: str
    model: str = ""
    error: str = ""

    @property
    def is_success(self) -> bool:
        return bool(self.content.strip()) and not self.error


@dataclass(frozen=True)
class GrammarFeedback:
    issue: str
    user_fragment: str
    correction: str
    explanation: str
    severity: str


@dataclass(frozen=True)
class VocabularyFeedback:
    issue: str
    user_fragment: str
    suggestion: str
    explanation: str


@dataclass(frozen=True)
class WritingGradeResult:
    score: float
    is_pass: bool
    corrected_answer: str
    literal_translation: str
    natural_translation: str
    summary_feedback: str
    grammar_feedback: list[GrammarFeedback] = field(default_factory=list)
    vocabulary_feedback: list[VocabularyFeedback] = field(default_factory=list)
    positive_notes: list[str] = field(default_factory=list)
    retry_recommendation: str = ""
    provider: str = "fallback"
    raw_response: str = ""
    error: str = ""

    def to_dict(self, include_raw: bool = False) -> dict[str, Any]:
        data = asdict(self)
        if not include_raw:
            data.pop("raw_response", None)
        return data


class AIProvider(Protocol):
    def is_configured(self) -> bool:
        ...

    def grade_writing(self, request: WritingGradeRequest) -> WritingGradeResult:
        ...

    def chat(self, messages: list[ChatTurn], system_prompt: str) -> ChatResult:
        ...


def grade_result_from_dict(data: dict[str, Any], provider: str, raw_response: str = "") -> WritingGradeResult:
    grammar = [
        GrammarFeedback(
            issue=str(item.get("issue", "")),
            user_fragment=str(item.get("user_fragment", "")),
            correction=str(item.get("correction", "")),
            explanation=str(item.get("explanation", "")),
            severity=str(item.get("severity", "minor")),
        )
        for item in data.get("grammar_feedback", [])
        if isinstance(item, dict)
    ]
    vocab = [
        VocabularyFeedback(
            issue=str(item.get("issue", "")),
            user_fragment=str(item.get("user_fragment", "")),
            suggestion=str(item.get("suggestion", "")),
            explanation=str(item.get("explanation", "")),
        )
        for item in data.get("vocabulary_feedback", [])
        if isinstance(item, dict)
    ]
    score = float(data.get("score", 0))
    return WritingGradeResult(
        score=score,
        is_pass=bool(data.get("is_pass", score >= 70)),
        corrected_answer=str(data.get("corrected_answer", "")),
        literal_translation=str(data.get("literal_translation", "")),
        natural_translation=str(data.get("natural_translation", "")),
        summary_feedback=str(data.get("summary_feedback", "")),
        grammar_feedback=grammar,
        vocabulary_feedback=vocab,
        positive_notes=[str(item) for item in data.get("positive_notes", [])],
        retry_recommendation=str(data.get("retry_recommendation", "")),
        provider=provider,
        raw_response=raw_response,
    )


def parse_grade_json(text: str, provider: str) -> WritingGradeResult:
    data = json.loads(_extract_json_object(text))
    if not isinstance(data, dict):
        raise ValueError("AI response was not a JSON object.")
    return grade_result_from_dict(data, provider=provider, raw_response=text)


def _extract_json_object(text: str) -> str:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        return cleaned[start : end + 1]
    return cleaned
