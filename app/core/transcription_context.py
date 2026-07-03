from __future__ import annotations

from dataclasses import dataclass, field


VALID_SPEAKING_MODES = {
    "read_aloud",
    "prompted_response",
    "prompted_translation",
    "free_response",
    "minimal_pair",
}


@dataclass(frozen=True)
class TranscriptionContext:
    language_code: str = "hu"
    language_name: str = "Hungarian"
    cefr_level: str | None = None
    unit_id: str | None = None
    lesson_id: str | None = None
    activity_id: str | None = None
    speaking_mode: str = "read_aloud"
    target_text: str | None = None
    accepted_answers: list[str] = field(default_factory=list)
    unit_vocabulary: list[str] = field(default_factory=list)
    lesson_vocabulary: list[str] = field(default_factory=list)
    grammar_focus: list[str] = field(default_factory=list)
    grammar_tags: list[str] = field(default_factory=list)
    vocab_tags: list[str] = field(default_factory=list)
    custom_transcription_hint: str | None = None
    max_prompt_terms: int = 80

    def has_hint_content(self) -> bool:
        return bool(
            self.target_text
            or self.accepted_answers
            or self.unit_vocabulary
            or self.lesson_vocabulary
            or self.grammar_focus
            or self.grammar_tags
            or self.vocab_tags
            or self.custom_transcription_hint
        )


def normalize_speaking_mode(value: str | None) -> str:
    mode = (value or "read_aloud").strip()
    return mode if mode in VALID_SPEAKING_MODES else "read_aloud"


def build_transcription_prompt(context: TranscriptionContext | None, max_chars: int = 700) -> str:
    if context is None:
        return ""

    language_name = context.language_name or context.language_code or "the target language"
    cefr = f"{context.cefr_level} " if context.cefr_level else ""
    parts = [
        f"This is {cefr}{language_name} speech practice.",
        f"Transcribe in {language_name}.",
    ]

    mode_label = context.speaking_mode.replace("_", " ")
    if mode_label:
        parts.append(f"Mode: {mode_label}.")

    expected = _dedupe([context.target_text or "", *context.accepted_answers])
    if expected:
        parts.append(f"Expected text may include: {' | '.join(expected[:3])}.")

    vocab = _dedupe(
        [
            *context.vocab_tags,
            *context.lesson_vocabulary,
            *context.unit_vocabulary,
        ]
    )[: max(0, context.max_prompt_terms)]
    if vocab:
        parts.append(f"Relevant vocabulary: {', '.join(vocab)}.")

    focus = _dedupe([*context.grammar_focus, *context.grammar_tags])[:8]
    if focus:
        parts.append(f"Focus: {', '.join(focus)}.")

    if context.custom_transcription_hint:
        parts.append(_clean_sentence(context.custom_transcription_hint))

    if (context.language_code or "").lower() == "hu" or "hungarian" in language_name.lower():
        parts.append("Preserve Hungarian accents when possible.")

    return _limit_prompt(parts, max_chars)


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = " ".join(str(value).split())
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def _clean_sentence(value: str) -> str:
    text = " ".join(str(value).split())
    if text and text[-1] not in ".!?":
        text += "."
    return text


def _limit_prompt(parts: list[str], max_chars: int) -> str:
    prompt = " ".join(part for part in parts if part).strip()
    if len(prompt) <= max_chars:
        return prompt
    safe = prompt[: max(0, max_chars - 1)].rsplit(" ", 1)[0].rstrip(" ,;:")
    if safe and safe[-1] not in ".!?":
        safe += "."
    return safe
