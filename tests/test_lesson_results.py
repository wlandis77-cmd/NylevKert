from app.core.lesson_results import build_quiz_result_summary, format_quiz_result_summary
from app.core.models import Question
from app.core.scoring import ScoringService


def sample_questions():
    return [
        Question(
            id="q1",
            type="multiple_choice",
            prompt="Which word means hello?",
            answer="szia",
            choices=["szia", "alma"],
            explanation="Szia is the greeting.",
        ),
        Question(
            id="q2",
            type="short_answer",
            prompt="Write the word for school.",
            answer="iskola",
            explanation="Iskola means school.",
        ),
    ]


def test_wrong_quiz_answers_include_prompt_user_answer_correct_answer_and_explanation():
    questions = sample_questions()
    answers = {"q1": "szia", "q2": "alma"}
    report = ScoringService().score_questions(questions, answers)

    summary = build_quiz_result_summary(questions, answers, report)
    wrong = summary.wrong_questions[0]

    assert wrong.prompt == "Write the word for school."
    assert wrong.learner_answer == "alma"
    assert wrong.correct_answer == "iskola"
    assert wrong.explanation == "Iskola means school."


def test_result_renderer_text_shows_score_wrong_details_and_correct_rows():
    questions = sample_questions()
    answers = {"q1": "szia", "q2": "alma"}
    report = ScoringService().score_questions(questions, answers)
    summary = build_quiz_result_summary(questions, answers, report)

    text = format_quiz_result_summary(summary)

    assert "Score: 1 / 2 (50%)" in text
    assert "Question 2: Not quite" in text
    assert "Your answer: alma" in text
    assert "Correct answer: iskola" in text
    assert "Explanation: Iskola means school." in text
    assert "Question 1: Correct" in text


def test_reading_listening_mini_quiz_and_unit_test_can_share_result_helper():
    questions = sample_questions()
    answers = {"q1": "alma", "q2": "iskola"}
    report = ScoringService().score_questions(questions, answers)

    for title in ["Reading Results", "Listening Results", "Mini Quiz Results", "Unit Test Results"]:
        summary = build_quiz_result_summary(questions, answers, report)
        text = format_quiz_result_summary(summary, title=title)
        assert title in text
        assert "Question 1: Not quite" in text
