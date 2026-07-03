from types import SimpleNamespace

from app.ai.chat import AIChatService
from app.ai.gemini_provider import (
    AI_REQUEST_TIMEOUT_MS as GEMINI_TIMEOUT_MS,
    CHAT_MAX_OUTPUT_TOKENS,
    GeminiProvider,
    sanitize_gemini_error,
)
from app.ai.grading import WritingGrader
from app.ai.groq_provider import (
    AI_REQUEST_TIMEOUT_SECONDS as GROQ_TIMEOUT_SECONDS,
    CHAT_MAX_TOKENS as GROQ_CHAT_MAX_TOKENS,
    DEFAULT_GROQ_FALLBACK_MODEL,
    DEFAULT_GROQ_MODEL,
    GroqProvider,
    sanitize_groq_error,
)
from app.ai.openai_provider import (
    AI_REQUEST_TIMEOUT_SECONDS as OPENAI_TIMEOUT_SECONDS,
    CHAT_MAX_TOKENS as OPENAI_CHAT_MAX_TOKENS,
    OpenAIProvider,
    sanitize_openai_error,
)
from app.ai.prompts import build_writing_grading_prompt
from app.ai.provider_base import ChatResult, ChatTurn, WritingGradeRequest
from app.core.curriculum_loader import CurriculumLoader
from app.storage.database import Database
from app.storage.settings_store import SettingsStore


def test_gemini_key_not_required_for_loading_curriculum(tmp_path, monkeypatch):
    monkeypatch.setattr(SettingsStore, "_check_keyring", lambda self: False)
    course = CurriculumLoader("curriculum").load("hungarian")
    settings = SettingsStore(Database(tmp_path / "progress.sqlite3"), tmp_path / "local_secrets.json")

    assert len(course.units) == 168
    assert all(unit.status == "draft_playable" for unit in course.units)
    assert settings.get_api_key("gemini") == ""


def test_fallback_grading_still_works_without_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr(SettingsStore, "_check_keyring", lambda self: False)
    db = Database(tmp_path / "progress.sqlite3")
    settings = SettingsStore(db, tmp_path / "local_secrets.json")
    settings.set("ai_provider", "gemini")
    grader = WritingGrader(settings)

    result = grader.grade_writing(
        WritingGradeRequest(
            target_language="Hungarian",
            user_answer="szia",
            prompt="Write the Hungarian greeting: szia.",
            expected_grammar_focus="Hungarian alphabet",
            expected_vocabulary=["szia"],
            accepted_answers=["szia"],
            unit_number=1,
            unit_title="Első magyar szavak: betűk, nevek, jelek",
            lesson_number=5,
            lesson_title="Writing",
            vocabulary_focus=["szia"],
            rubric_notes="No AI key should be required.",
        )
    )

    assert result.provider == "fallback"
    assert result.score == 100
    assert result.is_pass is True


def test_ai_rubric_fallback_requires_ai_provider(tmp_path, monkeypatch):
    monkeypatch.setattr(SettingsStore, "_check_keyring", lambda self: False)
    db = Database(tmp_path / "progress.sqlite3")
    settings = SettingsStore(db, tmp_path / "local_secrets.json")
    settings.set("ai_provider", "none")
    grader = WritingGrader(settings)

    result = grader.grade_writing(
        WritingGradeRequest(
            target_language="Hungarian",
            user_answer="Az iskolaban vagyok.",
            prompt="Write where you are.",
            expected_grammar_focus="-ban/-ben",
            expected_vocabulary=["iskola"],
            accepted_answers=[],
            grading_mode="ai_rubric",
            prompt_type="open_ended_ai_rubric",
            required_grammar=["-ban/-ben"],
            required_vocabulary=["iskola"],
            ai_grading_rubric="Grade against the rubric.",
            grammar_feedback_guidance="Always provide grammar feedback.",
            spelling_feedback_guidance="Always provide spelling feedback.",
        )
    )

    assert result.provider == "fallback"
    assert result.score == 0
    assert result.is_pass is False
    assert "AI grading is required" in result.summary_feedback
    assert result.positive_notes == ["This prompt uses AI-rubric grading and cannot be graded by exact local matching."]


def test_ai_rubric_prompt_uses_rubric_not_accepted_answers():
    prompt = build_writing_grading_prompt(
        WritingGradeRequest(
            target_language="Hungarian",
            user_answer="Az iskolaban vagyok.",
            prompt="Write where you are.",
            expected_grammar_focus="-ban/-ben",
            expected_vocabulary=["iskola"],
            accepted_answers=[],
            grading_mode="ai_rubric",
            prompt_type="open_ended_ai_rubric",
            target_length="2-3 sentences",
            required_grammar=["-ban/-ben"],
            required_vocabulary=["iskola"],
            ai_grading_rubric="Pass only if the answer is understandable Hungarian.",
            grammar_feedback_guidance="Always explain grammar issues.",
            spelling_feedback_guidance="Always flag spelling and accents.",
            rubric_notes="AI Grading Rubric: Pass only if understandable.",
        )
    )

    assert "Accepted answers:" not in prompt
    assert "Grade the learner's answer against the rubric." in prompt
    assert "The answer does not need to match one exact model answer." in prompt
    assert "Accept valid alternative wording" in prompt
    assert "A score of 75 or higher should pass" in prompt
    assert "Always provide grammar feedback." in prompt
    assert "Always provide spelling feedback." in prompt
    assert "mostly English" in prompt
    assert "off-prompt" in prompt
    assert "misspelled words" in prompt


def test_gemini_not_configured_returns_clear_connection_result():
    ok, message = GeminiProvider(api_key="").test_connection()

    assert ok is False
    assert "not configured" in message.lower()


def test_gemini_error_sanitizer_removes_api_key():
    secret = "AIza-secret-test-key"
    exc = RuntimeError(f"Client error for key={secret}: API key not valid")

    message = sanitize_gemini_error(exc, secret)

    assert secret not in message
    assert "[redacted" in message
    assert "API key not valid" in message


def test_groq_falls_back_to_70b_model_when_primary_is_rate_limited(monkeypatch):
    calls = []

    def fake_complete(self, prompt: str, model: str, json_mode: bool) -> str:
        calls.append(model)
        if model == DEFAULT_GROQ_MODEL:
            raise RuntimeError("429 rate limit exceeded")
        return """
        {
          "score": 88,
          "is_pass": true,
          "corrected_answer": "szia",
          "literal_translation": "hello",
          "natural_translation": "hello",
          "summary_feedback": "Good answer.",
          "grammar_feedback": [],
          "vocabulary_feedback": [],
          "positive_notes": ["The greeting is correct."],
          "retry_recommendation": ""
        }
        """

    monkeypatch.setattr(GroqProvider, "_complete", fake_complete)
    provider = GroqProvider(api_key="gsk-test")

    result = provider.grade_writing(
        WritingGradeRequest(
            target_language="Hungarian",
            user_answer="szia",
            prompt="Write the Hungarian greeting: szia.",
            expected_grammar_focus="Hungarian alphabet",
            expected_vocabulary=["szia"],
            accepted_answers=["szia"],
        )
    )

    assert result.provider == "groq"
    assert result.score == 88
    assert result.is_pass is True
    assert calls == [DEFAULT_GROQ_MODEL, DEFAULT_GROQ_FALLBACK_MODEL]


def test_groq_error_sanitizer_removes_api_key():
    secret = "gsk_secret_test_key"
    exc = RuntimeError(f"Client error for authorization: Bearer {secret}: rate limit")

    message = sanitize_groq_error(exc, secret)

    assert secret not in message
    assert "[redacted" in message
    assert "rate limit" in message


def test_ai_chat_reports_missing_provider_key(tmp_path, monkeypatch):
    monkeypatch.setattr(SettingsStore, "_check_keyring", lambda self: False)
    settings = SettingsStore(Database(tmp_path / "progress.sqlite3"), tmp_path / "local_secrets.json")
    settings.set("ai_provider", "groq")
    service = AIChatService(settings)

    result = service.send([ChatTurn(role="user", content="Szia")])

    assert result.provider == "groq"
    assert result.content == ""
    assert "API key is not configured" in result.error


def test_ai_chat_service_passes_task_mode_prompt(tmp_path, monkeypatch):
    monkeypatch.setattr(SettingsStore, "_check_keyring", lambda self: False)
    settings = SettingsStore(Database(tmp_path / "progress.sqlite3"), tmp_path / "local_secrets.json")
    settings.set("ai_provider", "groq")
    settings.set_api_key("groq", "gsk-test-key")
    captured = {}

    def fake_chat(self, messages, system_prompt):
        captured["messages"] = messages
        captured["system_prompt"] = system_prompt
        return ChatResult(content="Try this task.", provider="groq", model="test-model")

    monkeypatch.setattr(GroqProvider, "chat", fake_chat)
    service = AIChatService(settings)

    result = service.send([ChatTurn(role="user", content="Practice accusative.")], mode="Task")

    assert result.content == "Try this task."
    assert captured["messages"] == [ChatTurn(role="user", content="Practice accusative.")]
    assert "Current mode: Task." in captured["system_prompt"]
    assert "one concise Hungarian practice task" in captured["system_prompt"]
    assert "outside the unit progression" in captured["system_prompt"]


def test_groq_chat_falls_back_to_70b_model_when_primary_is_rate_limited(monkeypatch):
    calls = []

    def fake_chat_complete(self, messages, model, system_prompt):
        calls.append(model)
        if model == DEFAULT_GROQ_MODEL:
            raise RuntimeError("429 rate limit exceeded")
        return "Szia! Mit szeretnel gyakorolni?"

    monkeypatch.setattr(GroqProvider, "_chat_complete", fake_chat_complete)
    provider = GroqProvider(api_key="gsk-test")

    result = provider.chat([ChatTurn(role="user", content="Szia")], "System prompt")

    assert result.provider == "groq"
    assert result.content.startswith("Szia")
    assert result.model == DEFAULT_GROQ_FALLBACK_MODEL
    assert calls == [DEFAULT_GROQ_MODEL, DEFAULT_GROQ_FALLBACK_MODEL]


def test_openai_error_sanitizer_removes_api_key():
    secret = "sk-secret-test-key"
    exc = RuntimeError(f"Client error for authorization: Bearer {secret}: invalid key")

    message = sanitize_openai_error(exc, secret)

    assert secret not in message
    assert "[redacted" in message
    assert "invalid key" in message


def test_groq_chat_uses_bounded_request_timeout(monkeypatch):
    import openai

    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured["request_kwargs"] = kwargs
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Szia!"))])

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured["client_kwargs"] = kwargs
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)

    result = GroqProvider(api_key="gsk-test").chat([ChatTurn(role="user", content="Szia")], "System prompt")

    assert result.content == "Szia!"
    assert captured["client_kwargs"]["timeout"] == GROQ_TIMEOUT_SECONDS
    assert captured["client_kwargs"]["max_retries"] == 0
    assert captured["request_kwargs"]["max_tokens"] == GROQ_CHAT_MAX_TOKENS


def test_openai_chat_uses_bounded_request_timeout(monkeypatch):
    import openai

    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured["request_kwargs"] = kwargs
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Szia!"))])

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured["client_kwargs"] = kwargs
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)

    result = OpenAIProvider(api_key="sk-test").chat([ChatTurn(role="user", content="Szia")], "System prompt")

    assert result.content == "Szia!"
    assert captured["client_kwargs"]["timeout"] == OPENAI_TIMEOUT_SECONDS
    assert captured["client_kwargs"]["max_retries"] == 0
    assert captured["request_kwargs"]["max_tokens"] == OPENAI_CHAT_MAX_TOKENS


def test_gemini_chat_uses_bounded_request_timeout(monkeypatch):
    from google import genai

    captured = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            captured["request_kwargs"] = kwargs
            return SimpleNamespace(text="Szia!")

    class FakeClient:
        def __init__(self, **kwargs):
            captured["client_kwargs"] = kwargs
            self.models = FakeModels()

    monkeypatch.setattr(genai, "Client", FakeClient)

    result = GeminiProvider(api_key="gemini-test").chat([ChatTurn(role="user", content="Szia")], "System prompt")

    assert result.content == "Szia!"
    assert captured["client_kwargs"]["http_options"].timeout == GEMINI_TIMEOUT_MS
    assert captured["client_kwargs"]["http_options"].retry_options.attempts == 0
    assert captured["request_kwargs"]["config"].max_output_tokens == CHAT_MAX_OUTPUT_TOKENS
