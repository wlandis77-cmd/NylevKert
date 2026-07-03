from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from app.core.models import Question
from app.core.text_normalization import best_similarity, normalize_answer, similarity_score


TRUE_VALUES = {"true", "t", "yes", "y", "1"}
FALSE_VALUES = {"false", "f", "no", "n", "0"}


@dataclass(frozen=True)
class QuestionScore:
    question_id: str
    correct: bool
    score: float
    max_score: float
    expected: str
    user_answer: str
    feedback: str = ""


@dataclass(frozen=True)
class ScoreReport:
    score: float
    earned_points: float
    total_points: float
    results: list[QuestionScore]

    @property
    def passed(self) -> bool:
        return self.score >= 80.0


class ScoringService:
    def score_question(self, question: Question, user_answer: str) -> QuestionScore:
        q_type = question.type.strip().lower()
        answer = user_answer or ""
        accepted = question.all_accepted_answers
        correct = False
        feedback = ""

        if q_type == "true_false":
            correct = self._score_true_false(accepted, answer)
        elif q_type in {"dictation", "translation", "short_answer"}:
            correct = best_similarity(answer, accepted) >= 92.0
            if not correct:
                feedback = f"Closest match: {best_similarity(answer, accepted):.0f}%"
        else:
            correct = any(normalize_answer(answer) == normalize_answer(expected) for expected in accepted)

        earned = question.points if correct else 0.0
        return QuestionScore(
            question_id=question.id,
            correct=correct,
            score=earned,
            max_score=question.points,
            expected=accepted[0] if accepted else question.answer,
            user_answer=answer,
            feedback=feedback or question.explanation,
        )

    def score_questions(self, questions: list[Question], answers: Mapping[str, str]) -> ScoreReport:
        results = [self.score_question(question, answers.get(question.id, "")) for question in questions]
        total = sum(result.max_score for result in results)
        earned = sum(result.score for result in results)
        percentage = (earned / total * 100.0) if total else 100.0
        return ScoreReport(score=percentage, earned_points=earned, total_points=total, results=results)

    def score_similarity(self, expected: str, actual: str) -> float:
        return similarity_score(expected, actual)

    def _score_true_false(self, accepted: list[str], user_answer: str) -> bool:
        normalized_answer = normalize_answer(user_answer)
        expected_values = {normalize_answer(value) for value in accepted}
        if expected_values & TRUE_VALUES:
            return normalized_answer in TRUE_VALUES
        if expected_values & FALSE_VALUES:
            return normalized_answer in FALSE_VALUES
        return normalized_answer in expected_values
