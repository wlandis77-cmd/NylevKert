from __future__ import annotations

from app.ai.gemini_provider import DEFAULT_GEMINI_MODEL, GeminiProvider
from app.ai.groq_provider import DEFAULT_GROQ_FALLBACK_MODEL, DEFAULT_GROQ_MODEL, GroqProvider
from app.ai.openai_provider import OpenAIProvider
from app.ai.provider_base import (
    GrammarFeedback,
    VocabularyFeedback,
    WritingGradeRequest,
    WritingGradeResult,
)
from app.core.text_normalization import best_similarity, normalize_answer
from app.storage.settings_store import SettingsStore


class WritingGrader:
    def __init__(self, settings: SettingsStore) -> None:
        self.settings = settings

    def grade_writing(self, request: WritingGradeRequest) -> WritingGradeResult:
        provider_name = self.settings.get("ai_provider", "none").lower()
        provider = self._provider(provider_name)
        if provider and provider.is_configured():
            result = provider.grade_writing(request)
            if not result.error and result.summary_feedback:
                return result
        return self.fallback_grade(request)

    def fallback_grade(self, request: WritingGradeRequest) -> WritingGradeResult:
        if _is_ai_rubric_request(request):
            return WritingGradeResult(
                score=0,
                is_pass=False,
                corrected_answer="",
                literal_translation="",
                natural_translation="",
                summary_feedback="AI grading is required for this open-ended writing prompt. Configure an AI provider in Settings to grade this answer.",
                grammar_feedback=[],
                vocabulary_feedback=[],
                positive_notes=["This prompt uses AI-rubric grading and cannot be graded by exact local matching."],
                retry_recommendation="Configure an AI provider, then submit again.",
                provider="fallback",
            )
        score = best_similarity(request.user_answer, request.accepted_answers)
        normalized_user = normalize_answer(request.user_answer)
        accepted_norm = [normalize_answer(answer) for answer in request.accepted_answers]
        exact = normalized_user in accepted_norm
        if exact:
            score = 100.0
        is_pass = score >= 70.0
        closest = request.accepted_answers[0] if request.accepted_answers else ""
        grammar_feedback: list[GrammarFeedback] = []
        vocabulary_feedback: list[VocabularyFeedback] = []
        if not exact:
            grammar_feedback.append(
                GrammarFeedback(
                    issue="Answer differs from the accepted placeholder answer.",
                    user_fragment=request.user_answer,
                    correction=closest,
                    explanation="Fallback grading uses normalized similarity because no AI provider is configured.",
                    severity="major" if score < 70 else "minor",
                )
            )
        if not exact:
            for vocab in request.expected_vocabulary:
                if normalize_answer(vocab) and normalize_answer(vocab) not in normalized_user:
                    vocabulary_feedback.append(
                        VocabularyFeedback(
                            issue="Expected vocabulary may be missing.",
                            user_fragment="",
                            suggestion=vocab,
                            explanation="The fallback checker looks for lesson vocabulary literally after normalization.",
                        )
                    )
        return WritingGradeResult(
            score=round(score, 1),
            is_pass=is_pass,
            corrected_answer=closest if not exact else request.user_answer,
            literal_translation="",
            natural_translation="",
            summary_feedback=(
                "Matches the accepted placeholder answer."
                if exact
                else "Fallback grading compared your answer with the accepted placeholder answer."
            ),
            grammar_feedback=grammar_feedback,
            vocabulary_feedback=vocabulary_feedback,
            positive_notes=["This was graded locally; no writing was sent to an AI provider."],
            retry_recommendation="Try again using the current unit vocabulary and spelling focus.",
            provider="fallback",
        )

    def _provider(self, provider_name: str):
        if provider_name == "openai":
            return OpenAIProvider(
                api_key=self.settings.get_api_key("openai"),
                model=self.settings.get("openai_model", "gpt-4o-mini"),
                base_url=self.settings.get("openai_base_url", ""),
            )
        if provider_name == "gemini":
            return GeminiProvider(
                api_key=self.settings.get_api_key("gemini"),
                model=self.settings.get("gemini_model", DEFAULT_GEMINI_MODEL),
            )
        if provider_name == "groq":
            return GroqProvider(
                api_key=self.settings.get_api_key("groq"),
                model=self.settings.get("groq_model", DEFAULT_GROQ_MODEL),
                fallback_model=self.settings.get("groq_fallback_model", DEFAULT_GROQ_FALLBACK_MODEL),
            )
        return None


def _is_ai_rubric_request(request: WritingGradeRequest) -> bool:
    return request.grading_mode.casefold() == "ai_rubric" or request.prompt_type.casefold() in {"open_ended_ai_rubric", "open_ended_writing"}
