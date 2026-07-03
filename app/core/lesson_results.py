from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from app.core.models import Question
from app.core.scoring import ScoreReport


@dataclass(frozen=True)
class QuizQuestionResult:
    question_id: str
    question_number: int
    prompt: str
    learner_answer: str
    correct_answer: str
    explanation: str
    correct: bool
    feedback: str = ""


@dataclass(frozen=True)
class QuizResultSummary:
    score: float
    earned_points: float
    total_points: float
    questions: list[QuizQuestionResult]

    @property
    def wrong_questions(self) -> list[QuizQuestionResult]:
        return [question for question in self.questions if not question.correct]

    @property
    def correct_questions(self) -> list[QuizQuestionResult]:
        return [question for question in self.questions if question.correct]


def build_quiz_result_summary(
    questions: list[Question],
    answers: Mapping[str, str],
    report: ScoreReport,
) -> QuizResultSummary:
    questions_by_id = {question.id: question for question in questions}
    rows: list[QuizQuestionResult] = []
    for index, result in enumerate(report.results, start=1):
        question = questions_by_id.get(result.question_id)
        prompt = question.prompt if question else result.question_id
        explanation = question.explanation if question and question.explanation else result.feedback
        rows.append(
            QuizQuestionResult(
                question_id=result.question_id,
                question_number=index,
                prompt=prompt,
                learner_answer=answers.get(result.question_id, result.user_answer),
                correct_answer=result.expected,
                explanation=explanation,
                correct=result.correct,
                feedback=result.feedback,
            )
        )
    return QuizResultSummary(
        score=report.score,
        earned_points=report.earned_points,
        total_points=report.total_points,
        questions=rows,
    )


def format_quiz_result_summary(summary: QuizResultSummary, *, title: str = "Results") -> str:
    lines = [
        title,
        f"Score: {_format_number(summary.earned_points)} / {_format_number(summary.total_points)} ({summary.score:.0f}%)",
    ]
    wrong = summary.wrong_questions
    correct = summary.correct_questions
    if wrong:
        lines.append("")
        for question in wrong:
            lines.extend(
                [
                    f"Question {question.question_number}: Not quite",
                    f"Prompt: {question.prompt}",
                    f"Your answer: {question.learner_answer or '(blank)'}",
                    f"Correct answer: {question.correct_answer}",
                ]
            )
            if question.explanation:
                lines.append(f"Explanation: {question.explanation}")
            lines.append("")
    if correct:
        if not wrong:
            lines.append("")
        for question in correct:
            lines.append(f"Question {question.question_number}: Correct")
    return "\n".join(lines).rstrip()


def _format_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"
