from __future__ import annotations

import json

from app.ai.provider_base import WritingGradeRequest


GRADE_JSON_SCHEMA = {
    "score": "number from 0 to 100",
    "is_pass": "boolean",
    "corrected_answer": "string",
    "literal_translation": "string",
    "natural_translation": "string",
    "summary_feedback": "string",
    "grammar_feedback": [
        {
            "issue": "string",
            "user_fragment": "string",
            "correction": "string",
            "explanation": "string",
            "severity": "minor|major|critical"
        }
    ],
    "vocabulary_feedback": [
        {
            "issue": "string",
            "user_fragment": "string",
            "suggestion": "string",
            "explanation": "string"
        }
    ],
    "positive_notes": ["string"],
    "retry_recommendation": "string"
}


def build_writing_grading_prompt(request: WritingGradeRequest) -> str:
    if _is_ai_rubric_request(request):
        return f"""
You are a practical, fair, and encouraging Hungarian teacher grading an open-ended lesson writing task.
Grade against the prompt, the current lesson rubric, and the required target structure, not against one exact model sentence. Do not over-penalize grammar that has not been introduced yet unless it blocks meaning.
Explain Hungarian grammar clearly in English.

Return valid JSON only. Do not include Markdown.

Open-ended AI-rubric grading rules:
- Grade the learner's answer against the rubric.
- The answer does not need to match one exact model answer.
- Accept valid alternative wording and different word order when the sentence is grammatical, logical, and understandable.
- Do not demand advanced naturalness beyond the unit/task level.
- Award passing credit when the response is on topic, complete enough for the prompt and target length, understandable, grammatically correct for the required task, logically fits the context, and is spelled correctly including Hungarian accents where relevant.
- Be lenient about style and word choice when the meaning is clear and the prompt is satisfied.
- A score of 75 or higher should pass. If the answer is understandable, complete, grammatical for the task, logical, and spelled correctly, it should generally receive a passing score.
- The threshold for "on topic and complete" should be generous: a concise answer can pass if it satisfies the actual prompt.
- Be strict only about wrong or missing required grammar/target structure, misspelled Hungarian words, answers that do not satisfy the prompt, mostly English or non-Hungarian responses, nonsense, or responses that are not understandable.
- Fail if the response is mostly English, off-prompt, too short to satisfy the task, not understandable Hungarian, omits the required grammar or target structure, uses the required grammar or target structure incorrectly, or has misspelled words.
- Do not fail just because the learner chose a different valid sentence than expected.
- Always provide grammar feedback.
- Always provide spelling feedback. Put spelling-specific notes in vocabulary_feedback when the JSON schema has no separate spelling field.
- Feedback should be helpful and not discouraging.
- Provide a corrected or improved Hungarian version when useful, but do not treat that improvement as proof that the original must fail.

Target language: {request.target_language}
CEFR level: {request.cefr_level}
Unit number: {request.unit_number or "unspecified"}
Unit title: {request.unit_title or "unspecified"}
Lesson number: {request.lesson_number or "unspecified"}
Lesson title: {request.lesson_title or "unspecified"}
Prompt type: {request.prompt_type or "open_ended"}
Grading mode: ai_rubric
Prompt: {request.prompt}
Student instruction: {request.student_instruction}
Target length: {request.target_length}
Required grammar or target structure: {json.dumps(request.required_grammar, ensure_ascii=False)}
Required vocabulary: {json.dumps(request.required_vocabulary, ensure_ascii=False)}
Expected grammar focus: {request.expected_grammar_focus}
Expected vocabulary: {json.dumps(request.expected_vocabulary, ensure_ascii=False)}
Vocabulary focus: {json.dumps(request.vocabulary_focus or request.expected_vocabulary, ensure_ascii=False)}
AI grading rubric: {request.ai_grading_rubric}
Grammar feedback guidance: {request.grammar_feedback_guidance}
Spelling feedback guidance: {request.spelling_feedback_guidance}
Rubric notes: {request.rubric_notes}
Challenge option: {request.challenge_option}
User answer: {request.user_answer}

JSON schema:
{json.dumps(GRADE_JSON_SCHEMA, indent=2)}
""".strip()

    return f"""
You are a strict but encouraging Hungarian teacher grading a structured lesson writing task.
Grade only according to the current lesson expectations. Do not over-penalize grammar that has not been introduced yet unless it blocks meaning.
Explain Hungarian grammar clearly in English.

Look for issues when relevant, including vowel harmony, suffix choice, missing accusative -t, definite vs indefinite object problems, word order, accent marks where meaning or spelling matters, and unnatural phrasing.

Return valid JSON only. Do not include Markdown.

Target language: {request.target_language}
CEFR level: {request.cefr_level}
Unit number: {request.unit_number or "unspecified"}
Unit title: {request.unit_title or "unspecified"}
Lesson number: {request.lesson_number or "unspecified"}
Lesson title: {request.lesson_title or "unspecified"}
Prompt: {request.prompt}
Expected grammar focus: {request.expected_grammar_focus}
Expected vocabulary: {", ".join(request.expected_vocabulary)}
Vocabulary focus: {", ".join(request.vocabulary_focus or request.expected_vocabulary)}
Rubric notes: {request.rubric_notes}
Accepted answers: {json.dumps(request.accepted_answers, ensure_ascii=False)}
User answer: {request.user_answer}

JSON schema:
{json.dumps(GRADE_JSON_SCHEMA, indent=2)}
""".strip()


def _is_ai_rubric_request(request: WritingGradeRequest) -> bool:
    return request.grading_mode.casefold() == "ai_rubric" or request.prompt_type.casefold() in {"open_ended_ai_rubric", "open_ended_writing"}


def build_json_repair_prompt(raw_response: str) -> str:
    return f"""
Repair the following response into one valid JSON object matching the requested grading schema.
Return JSON only, with no Markdown or commentary.

Response to repair:
{raw_response}
""".strip()
