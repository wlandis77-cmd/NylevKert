from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.ai.gemini_provider import DEFAULT_GEMINI_MODEL, GeminiProvider
from app.ai.groq_provider import DEFAULT_GROQ_FALLBACK_MODEL, DEFAULT_GROQ_MODEL, GroqProvider
from app.ai.openai_provider import OpenAIProvider
from app.ai.provider_base import ChatResult, ChatTurn
from app.storage.settings_store import SettingsStore


MAX_CHAT_TURNS = 18
MAX_TURN_CHARS = 4000

PROVIDER_LABELS = {
    "groq": "Groq",
    "openai": "OpenAI",
    "gemini": "Gemini",
    "none": "None",
}

MODE_INSTRUCTIONS = {
    "Chat": "Continue a natural practice conversation. Ask one clear follow-up question at a time.",
    "Task": "If the learner has not supplied a task yet, give one concise Hungarian practice task and wait for their answer.",
    "Correction": "Prioritize correcting the learner's Hungarian after they attempt an answer, with one short explanation.",
}

DEFAULT_SYSTEM_PROMPT = """
You are NyelvKert's AI chat partner for Hungarian practice outside the unit progression.
Help the learner chat, request a task, or practice something specific.
Use Hungarian when the learner is practicing Hungarian, and add brief English support when it helps learning.
Keep responses concise, friendly, and practical.
Correct Hungarian gently, including accent marks when they matter.
Do not claim to update NyelvKert progress, unlock lessons, edit curriculum, access local files, or save study results.
Do not ask for API keys, secrets, payment details, or sensitive personal information.
""".strip()


@dataclass(frozen=True)
class PreparedChatRequest:
    provider_name: str
    provider_label: str
    provider_model: str
    messages: list[ChatTurn]
    system_prompt: str
    provider: Any = None
    error: str = ""


class AIChatService:
    def __init__(self, settings: SettingsStore) -> None:
        self.settings = settings

    def send(self, messages: list[ChatTurn], mode: str = "Chat") -> ChatResult:
        return self.send_prepared(self.prepare_send(messages, mode))

    def prepare_send(self, messages: list[ChatTurn], mode: str = "Chat") -> PreparedChatRequest:
        provider_name = self.selected_provider_name()
        provider = self._provider(provider_name)
        provider_label = self.provider_label(provider_name)
        provider_model = self.provider_model(provider_name)
        trimmed_messages = self._trim_messages(messages)
        system_prompt = self._system_prompt(mode)
        if provider is None:
            return PreparedChatRequest(
                provider_name=provider_name or "none",
                provider_label=provider_label,
                provider_model=provider_model,
                messages=trimmed_messages,
                system_prompt=system_prompt,
                error="Choose Groq, OpenAI, or Gemini in Settings to use AI Chat.",
            )
        if not provider.is_configured():
            return PreparedChatRequest(
                provider_name=provider_name,
                provider_label=provider_label,
                provider_model=provider_model,
                messages=trimmed_messages,
                system_prompt=system_prompt,
                provider=provider,
                error=f"{provider_label} API key is not configured. Add one in Settings to use AI Chat.",
            )
        return PreparedChatRequest(
            provider_name=provider_name,
            provider_label=provider_label,
            provider_model=provider_model,
            messages=trimmed_messages,
            system_prompt=system_prompt,
            provider=provider,
        )

    def send_prepared(self, request: PreparedChatRequest) -> ChatResult:
        if request.error:
            return ChatResult(
                content="",
                provider=request.provider_name,
                model=request.provider_model,
                error=request.error,
            )
        if request.provider is None:
            return ChatResult(
                content="",
                provider=request.provider_name,
                model=request.provider_model,
                error="AI Chat is not configured.",
            )
        result = request.provider.chat(request.messages, request.system_prompt)
        if not result.content.strip() and not result.error:
            return ChatResult(
                content="",
                provider=result.provider,
                model=result.model,
                error=f"{request.provider_label} did not return a response.",
            )
        return result

    def selected_provider_name(self) -> str:
        return self.settings.get("ai_provider", "none").strip().lower() or "none"

    def provider_label(self, provider_name: str | None = None) -> str:
        key = (provider_name or self.selected_provider_name()).strip().lower()
        return PROVIDER_LABELS.get(key, key.title() if key else "None")

    def provider_model(self, provider_name: str | None = None) -> str:
        key = (provider_name or self.selected_provider_name()).strip().lower()
        if key == "groq":
            return self.settings.get("groq_model", DEFAULT_GROQ_MODEL)
        if key == "openai":
            return self.settings.get("openai_model", "gpt-4o-mini")
        if key == "gemini":
            return self.settings.get("gemini_model", DEFAULT_GEMINI_MODEL)
        return ""

    def is_configured(self, provider_name: str | None = None) -> bool:
        key = (provider_name or self.selected_provider_name()).strip().lower()
        return key in {"groq", "openai", "gemini"} and bool(self.settings.get_api_key(key))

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

    def _system_prompt(self, mode: str) -> str:
        normalized = mode.strip().title()
        mode_instruction = MODE_INSTRUCTIONS.get(normalized, MODE_INSTRUCTIONS["Chat"])
        return f"{DEFAULT_SYSTEM_PROMPT}\n\nCurrent mode: {normalized}.\n{mode_instruction}"

    def _trim_messages(self, messages: list[ChatTurn]) -> list[ChatTurn]:
        cleaned: list[ChatTurn] = []
        for turn in messages:
            role = turn.role if turn.role in {"user", "assistant"} else "user"
            content = turn.content.strip()
            if content:
                cleaned.append(ChatTurn(role=role, content=content[:MAX_TURN_CHARS]))
        return cleaned[-MAX_CHAT_TURNS:]
