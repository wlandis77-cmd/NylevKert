from __future__ import annotations

import json
import re

from app.ai.prompts import build_json_repair_prompt, build_writing_grading_prompt
from app.ai.provider_base import ChatResult, ChatTurn, WritingGradeRequest, WritingGradeResult, parse_grade_json


DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
DEFAULT_GROQ_FALLBACK_MODEL = "llama-3.3-70b-versatile"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
AI_REQUEST_TIMEOUT_SECONDS = 20
CHAT_MAX_TOKENS = 700


class GroqProvider:
    def __init__(
        self,
        api_key: str = "",
        model: str = DEFAULT_GROQ_MODEL,
        fallback_model: str = DEFAULT_GROQ_FALLBACK_MODEL,
        base_url: str = GROQ_BASE_URL,
    ) -> None:
        self.api_key = api_key
        self.model = (model or "").strip() or DEFAULT_GROQ_MODEL
        self.fallback_model = (fallback_model or "").strip() or DEFAULT_GROQ_FALLBACK_MODEL
        self.base_url = (base_url or "").strip() or GROQ_BASE_URL
        self.last_model_used = ""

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
                summary_feedback="Groq grading is not configured.",
                provider="groq",
            )
        try:
            raw = self._complete_with_fallback(build_writing_grading_prompt(request), json_mode=True)
            try:
                return parse_grade_json(raw, provider="groq")
            except Exception:
                repaired = self._complete_with_fallback(
                    build_json_repair_prompt(raw),
                    json_mode=True,
                    preferred_model=self.last_model_used,
                )
                return parse_grade_json(repaired, provider="groq")
        except Exception as exc:
            return WritingGradeResult(
                score=0,
                is_pass=False,
                corrected_answer="",
                literal_translation="",
                natural_translation="",
                summary_feedback="Groq grading failed. Fallback grading can still be used.",
                provider="groq",
                error=sanitize_groq_error(exc, self.api_key),
            )

    def chat(self, messages: list[ChatTurn], system_prompt: str) -> ChatResult:
        if not self.is_configured():
            return ChatResult(
                content="",
                provider="groq",
                model=self.model,
                error="Groq API key is not configured.",
            )
        try:
            raw = self._chat_with_fallback(messages, system_prompt)
            return ChatResult(
                content=raw.strip(),
                provider="groq",
                model=self.last_model_used or self.model,
            )
        except Exception as exc:
            return ChatResult(
                content="",
                provider="groq",
                model=self.last_model_used or self.model,
                error=sanitize_groq_error(exc, self.api_key),
            )

    def test_connection(self) -> tuple[bool, str]:
        if not self.is_configured():
            return False, "Groq API key is not configured."
        try:
            raw = self._complete_with_fallback("Reply with exactly: OK", json_mode=False)
            used_model = self.last_model_used or self.model
            if "ok" in raw.lower():
                return True, f"Groq connection succeeded using model {used_model}."
            return False, f"Groq responded using model {used_model}, but the response was not recognized."
        except Exception as exc:
            return False, (
                f"Groq connection failed using model {self.model}. "
                f"{sanitize_groq_error(exc, self.api_key)} "
                "Check that your API key is valid and that the selected models are available."
            )

    def _complete_with_fallback(
        self,
        prompt: str,
        json_mode: bool,
        preferred_model: str = "",
    ) -> str:
        first_model = (preferred_model or "").strip() or self.model
        try:
            result = self._complete(prompt=prompt, model=first_model, json_mode=json_mode)
            self.last_model_used = first_model
            return result
        except Exception as exc:
            if not self._can_retry_with_fallback(exc, first_model):
                raise
            result = self._complete(prompt=prompt, model=self.fallback_model, json_mode=json_mode)
            self.last_model_used = self.fallback_model
            return result

    def _can_retry_with_fallback(self, exc: BaseException, attempted_model: str) -> bool:
        return (
            bool(self.fallback_model)
            and self.fallback_model != attempted_model
            and is_rate_limit_error(exc)
        )

    def _chat_with_fallback(
        self,
        messages: list[ChatTurn],
        system_prompt: str,
        preferred_model: str = "",
    ) -> str:
        first_model = (preferred_model or "").strip() or self.model
        try:
            result = self._chat_complete(messages=messages, model=first_model, system_prompt=system_prompt)
            self.last_model_used = first_model
            return result
        except Exception as exc:
            if not self._can_retry_with_fallback(exc, first_model):
                raise
            result = self._chat_complete(messages=messages, model=self.fallback_model, system_prompt=system_prompt)
            self.last_model_used = self.fallback_model
            return result

    def _chat_complete(self, messages: list[ChatTurn], model: str, system_prompt: str) -> str:
        from openai import OpenAI  # type: ignore

        client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=AI_REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
        )
        api_messages = [{"role": "system", "content": system_prompt}]
        api_messages.extend(
            {
                "role": turn.role if turn.role in {"user", "assistant"} else "user",
                "content": turn.content,
            }
            for turn in messages
            if turn.content.strip()
        )
        response = client.chat.completions.create(
            model=model,
            messages=api_messages,
            temperature=0.7,
            max_tokens=CHAT_MAX_TOKENS,
        )
        return response.choices[0].message.content or ""

    def _complete(self, prompt: str, model: str, json_mode: bool) -> str:
        from openai import OpenAI  # type: ignore

        client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=AI_REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
        )
        kwargs = {
            "model": model,
            "messages": [
                {"role": "system", "content": "Return valid JSON only." if json_mode else "Follow the user instruction exactly."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""


def is_rate_limit_error(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if str(status) == "429":
        return True
    message = str(exc).lower()
    return any(
        marker in message
        for marker in (
            "429",
            "rate limit",
            "rate_limit",
            "too many requests",
            "requests per minute",
            "tokens per minute",
        )
    )


def sanitize_groq_error(exc: BaseException, api_key: str = "") -> str:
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
                fields = [error.get("code"), error.get("message")]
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
