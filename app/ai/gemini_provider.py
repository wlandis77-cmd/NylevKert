from __future__ import annotations

import json
import re

from app.ai.prompts import build_json_repair_prompt, build_writing_grading_prompt
from app.ai.provider_base import ChatResult, ChatTurn, WritingGradeRequest, WritingGradeResult, parse_grade_json


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
AI_REQUEST_TIMEOUT_SECONDS = 20
AI_REQUEST_TIMEOUT_MS = AI_REQUEST_TIMEOUT_SECONDS * 1000
CHAT_MAX_OUTPUT_TOKENS = 700

RETIRED_GEMINI_MODELS = {
    "gemini-1.5-flash",
    "gemini-1.5-pro",
    "gemini-pro",
    "gemini-1.5-flash-latest",
    "gemini-1.5-pro-latest",
}


def normalize_gemini_model(model: str = "") -> str:
    """Return a usable Gemini model name, migrating retired defaults."""
    candidate = (model or "").strip()
    if not candidate or candidate in RETIRED_GEMINI_MODELS:
        return DEFAULT_GEMINI_MODEL
    return candidate


class GeminiProvider:
    def __init__(self, api_key: str = "", model: str = DEFAULT_GEMINI_MODEL) -> None:
        self.api_key = api_key
        self.model = normalize_gemini_model(model)

    def is_configured(self) -> bool:
        return bool(self.api_key.strip())

    def grade_writing(self, request: WritingGradeRequest) -> WritingGradeResult:
        if not self.is_configured():
            return WritingGradeResult(
                score=0,
                is_pass=False,
                corrected_answer="",
                literal_translation="",
                natural_translation="",
                summary_feedback="Gemini grading is not configured.",
                provider="gemini",
            )
        try:
            raw = self._complete(build_writing_grading_prompt(request))
            try:
                return parse_grade_json(raw, provider="gemini")
            except Exception:
                repaired = self._complete(build_json_repair_prompt(raw))
                return parse_grade_json(repaired, provider="gemini")
        except Exception as exc:
            sanitized = sanitize_gemini_error(exc, self.api_key)
            return WritingGradeResult(
                score=0,
                is_pass=False,
                corrected_answer="",
                literal_translation="",
                natural_translation="",
                summary_feedback="Gemini grading failed. Fallback grading can still be used.",
                provider="gemini",
                error=sanitized,
            )

    def chat(self, messages: list[ChatTurn], system_prompt: str) -> ChatResult:
        if not self.is_configured():
            return ChatResult(
                content="",
                provider="gemini",
                model=self.model,
                error="Gemini API key is not configured.",
        )
        try:
            raw = self._complete(_build_chat_prompt(messages, system_prompt), max_output_tokens=CHAT_MAX_OUTPUT_TOKENS)
            return ChatResult(content=raw.strip(), provider="gemini", model=self.model)
        except Exception as exc:
            return ChatResult(
                content="",
                provider="gemini",
                model=self.model,
                error=sanitize_gemini_error(exc, self.api_key),
            )

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "Gemini API key is not configured."
        try:
            raw = self._complete("Reply with exactly: OK")
            if "ok" in raw.lower():
                return True, f"Gemini connection succeeded using model {self.model}."
            return False, f"Gemini responded using model {self.model}, but the response was not recognized."
        except Exception as exc:
            return False, (
                f"Gemini connection failed using model {self.model}. "
                f"{sanitize_gemini_error(exc, self.api_key)} "
                "Check that your API key is valid and that the selected model is available."
            )

    def _complete(self, prompt: str, max_output_tokens: int | None = None) -> str:
        """Send a prompt to Gemini and return plain text.

        Do not pass response_mime_type here. Some current Gemini endpoints reject
        the older generation_config.responseMimeType field. Writing prompts still
        request JSON in the prompt itself, and parsing/repair happens above.
        """
        from google import genai  # type: ignore

        http_options = {"api_version": "v1", "timeout": AI_REQUEST_TIMEOUT_MS, "retry_options": {"attempts": 0}}
        generation_config = None
        try:
            from google.genai import types  # type: ignore

            http_options = types.HttpOptions(
                api_version="v1",
                timeout=AI_REQUEST_TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(attempts=0),
            )
            if max_output_tokens is not None:
                generation_config = types.GenerateContentConfig(max_output_tokens=max_output_tokens)
        except Exception:
            # Older/newer SDK variants can still accept the plain dict form.
            if max_output_tokens is not None:
                generation_config = {"max_output_tokens": max_output_tokens}
            pass

        client = genai.Client(api_key=self.api_key, http_options=http_options)
        kwargs = {"model": self.model, "contents": prompt}
        if generation_config is not None:
            kwargs["config"] = generation_config
        response = client.models.generate_content(**kwargs)
        return getattr(response, "text", "") or ""


def sanitize_gemini_error(exc: BaseException, api_key: str = "") -> str:
    """Return a short provider error that is useful but never secret-bearing."""
    pieces: list[str] = []
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status:
        pieces.append(f"HTTP/status {status}.")
    message = _extract_provider_message(exc)
    if not message:
        message = f"{exc.__class__.__name__}: {exc}"
    message = _redact_secret(str(message), api_key)
    message = re.sub(r"\s+", " ", message).strip()
    if message:
        pieces.append(message[:600])
    return " ".join(pieces) or exc.__class__.__name__


def _extract_provider_message(exc: BaseException) -> str:
    for attr in ("message", "details"):
        value = getattr(exc, attr, None)
        if value:
            return str(value)
    response = getattr(exc, "response", None)
    if response is not None:
        for attr in ("text", "content"):
            value = getattr(response, attr, None)
            if value:
                return _message_from_jsonish(value)
    return _message_from_jsonish(str(exc))


def _message_from_jsonish(value: object) -> str:
    text = value.decode("utf-8", errors="replace") if isinstance(value, bytes) else str(value)
    start = text.find("{")
    if start >= 0:
        try:
            payload = json.loads(text[start:])
            error = payload.get("error", payload) if isinstance(payload, dict) else payload
            if isinstance(error, dict):
                fields = [error.get("status"), error.get("message")]
                return ": ".join(str(field) for field in fields if field)
        except Exception:
            pass
    return text


def _redact_secret(text: str, api_key: str = "") -> str:
    redacted = text
    if api_key:
        redacted = redacted.replace(api_key, "[redacted-api-key]")
    redacted = re.sub(r"(api[_ -]?key=)[^&\s]+", r"\1[redacted]", redacted, flags=re.I)
    redacted = re.sub(r"(key=)[^&\s]+", r"\1[redacted]", redacted, flags=re.I)
    redacted = re.sub(r"(authorization:\s*bearer\s+)[^\s]+", r"\1[redacted]", redacted, flags=re.I)
    return redacted


def _build_chat_prompt(messages: list[ChatTurn], system_prompt: str) -> str:
    lines = [
        system_prompt.strip(),
        "",
        "Conversation so far:",
    ]
    for turn in messages:
        content = turn.content.strip()
        if not content:
            continue
        speaker = "Learner" if turn.role == "user" else "Tutor"
        lines.append(f"{speaker}: {content}")
    lines.extend(["", "Tutor:"])
    return "\n".join(lines).strip()
