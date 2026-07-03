from __future__ import annotations

import json
import re

from app.ai.prompts import build_json_repair_prompt, build_writing_grading_prompt
from app.ai.provider_base import ChatResult, ChatTurn, WritingGradeRequest, WritingGradeResult, parse_grade_json


AI_REQUEST_TIMEOUT_SECONDS = 20
CHAT_MAX_TOKENS = 700


class OpenAIProvider:
    def __init__(
        self,
        api_key: str = "",
        model: str = "gpt-4o-mini",
        base_url: str = "",
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url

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
                summary_feedback="OpenAI grading is not configured.",
                provider="openai",
            )
        try:
            raw = self._complete(build_writing_grading_prompt(request))
            try:
                result = parse_grade_json(raw, provider="openai")
                return result
            except Exception:
                repaired = self._complete(build_json_repair_prompt(raw))
                return parse_grade_json(repaired, provider="openai")
        except Exception as exc:
            return WritingGradeResult(
                score=0,
                is_pass=False,
                corrected_answer="",
                literal_translation="",
                natural_translation="",
                summary_feedback="AI grading failed. Fallback grading can still be used.",
                provider="openai",
                error=sanitize_openai_error(exc, self.api_key),
            )

    def chat(self, messages: list[ChatTurn], system_prompt: str) -> ChatResult:
        if not self.is_configured():
            return ChatResult(
                content="",
                provider="openai",
                model=self.model,
                error="OpenAI API key is not configured.",
            )
        try:
            raw = self._chat_complete(messages, system_prompt)
            return ChatResult(content=raw.strip(), provider="openai", model=self.model)
        except Exception as exc:
            return ChatResult(
                content="",
                provider="openai",
                model=self.model,
                error=sanitize_openai_error(exc, self.api_key),
            )

    def _chat_complete(self, messages: list[ChatTurn], system_prompt: str) -> str:
        from openai import OpenAI  # type: ignore

        kwargs = {"api_key": self.api_key}
        kwargs["timeout"] = AI_REQUEST_TIMEOUT_SECONDS
        kwargs["max_retries"] = 0
        if self.base_url:
            kwargs["base_url"] = self.base_url
        client = OpenAI(**kwargs)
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
            model=self.model,
            messages=api_messages,
            temperature=0.7,
            max_tokens=CHAT_MAX_TOKENS,
        )
        return response.choices[0].message.content or ""

    def _complete(self, prompt: str) -> str:
        from openai import OpenAI  # type: ignore

        kwargs = {"api_key": self.api_key}
        kwargs["timeout"] = AI_REQUEST_TIMEOUT_SECONDS
        kwargs["max_retries"] = 0
        if self.base_url:
            kwargs["base_url"] = self.base_url
        client = OpenAI(**kwargs)
        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "Return valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or ""


def sanitize_openai_error(exc: BaseException, api_key: str = "") -> str:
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
