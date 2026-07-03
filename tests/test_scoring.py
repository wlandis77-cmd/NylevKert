from app.core.models import Question
from app.core.scoring import ScoringService


def test_multiple_choice_scoring_exact():
    question = Question(
        id="q1",
        type="multiple_choice",
        prompt="What does szia mean?",
        choices=["hi", "student"],
        answer="hi",
    )

    result = ScoringService().score_question(question, "hi")

    assert result.correct is True
    assert result.score == 1


def test_dictation_scoring_uses_hungarian_normalization():
    question = Question(
        id="q1",
        type="dictation",
        prompt="Type it",
        answer="Szia, én tanuló vagyok.",
        accepted_answers=["Szia en tanulo vagyok"],
    )

    result = ScoringService().score_question(question, "Szia én tanuló vagyok")

    assert result.correct is True


def test_question_set_score_percentage():
    questions = [
        Question(id="q1", type="fill_blank", prompt="En ___", answer="vagyok"),
        Question(id="q2", type="true_false", prompt="En means I", answer="true"),
    ]

    report = ScoringService().score_questions(questions, {"q1": "vagyok", "q2": "false"})

    assert report.score == 50
    assert report.earned_points == 1
    assert report.total_points == 2
