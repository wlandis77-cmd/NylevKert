from __future__ import annotations

from typing import Any

from app.core.models import Course, Lesson, Unit, VocabularyItem
from app.core.transcription_context import TranscriptionContext, normalize_speaking_mode


def build_transcription_context(
    course: Course | None,
    unit: Unit | None,
    lesson: Lesson | None,
    activity: Any,
) -> TranscriptionContext:
    language_code = _text(course, "target_language") or "hu"
    language_name = _text(course, "language") or "Hungarian"
    target_text = _activity_text(activity, "target_text") or _activity_text(activity, "target_text_hu")
    accepted_answers = _dedupe(
        [
            *_activity_list(activity, "accepted_answers"),
            *_activity_list(activity, "acceptable_variants"),
            target_text or "",
        ]
    )
    grammar_tags = _dedupe(_activity_list(activity, "grammar_tags"))
    vocab_tags = _dedupe(_activity_list(activity, "vocab_tags"))

    lesson_vocabulary = _dedupe(_vocab_terms(getattr(lesson, "vocabulary", [])))
    all_unit_vocabulary = _dedupe(
        [
            *_vocab_terms(getattr(unit, "unit_vocabulary", [])),
            *_vocab_terms(_lesson_vocab_from_unit(unit)),
        ]
    )
    tagged_vocabulary = _matching_vocab_terms(unit, vocab_tags)
    if not tagged_vocabulary and vocab_tags:
        tagged_vocabulary = vocab_tags

    unit_vocabulary = _dedupe([*tagged_vocabulary, *all_unit_vocabulary])
    max_prompt_terms = int(_activity_value(activity, "max_prompt_terms") or 80)

    return TranscriptionContext(
        language_code=language_code,
        language_name=language_name,
        cefr_level=_text(unit, "cefr_level") or None,
        unit_id=_text(unit, "id") or None,
        lesson_id=_text(lesson, "id") or None,
        activity_id=_activity_text(activity, "id") or None,
        speaking_mode=normalize_speaking_mode(_activity_text(activity, "speaking_mode")),
        target_text=target_text or None,
        accepted_answers=accepted_answers,
        unit_vocabulary=unit_vocabulary[:max_prompt_terms],
        lesson_vocabulary=lesson_vocabulary[:max_prompt_terms],
        grammar_focus=_dedupe(
            [
                *_list_value(unit, "grammar_focus"),
                *_list_value(unit, "grammar_concepts"),
                *_list_value(lesson, "grammar_focus"),
            ]
        )[:12],
        grammar_tags=grammar_tags,
        vocab_tags=vocab_tags,
        custom_transcription_hint=_activity_text(activity, "transcription_hint") or None,
        max_prompt_terms=max_prompt_terms,
    )


def _text(obj: Any, name: str) -> str:
    value = getattr(obj, name, "") if obj is not None else ""
    return str(value).strip() if value is not None else ""


def _activity_value(activity: Any, name: str) -> Any:
    if isinstance(activity, dict):
        return activity.get(name)
    return getattr(activity, name, None)


def _activity_text(activity: Any, name: str) -> str:
    value = _activity_value(activity, name)
    return str(value).strip() if value is not None else ""


def _activity_list(activity: Any, name: str) -> list[str]:
    value = _activity_value(activity, name)
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, tuple):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    return [text] if text else []


def _list_value(obj: Any, name: str) -> list[str]:
    if obj is None:
        return []
    value = getattr(obj, name, [])
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _lesson_vocab_from_unit(unit: Unit | None) -> list[VocabularyItem]:
    if unit is None:
        return []
    items: list[VocabularyItem] = []
    for lesson in getattr(unit, "lessons", []):
        items.extend(getattr(lesson, "vocabulary", []))
    return items


def _vocab_terms(items: list[Any]) -> list[str]:
    terms: list[str] = []
    for item in items:
        for attr in ["display_form", "lemma", "hungarian"]:
            value = getattr(item, attr, "")
            if str(value).strip():
                terms.append(str(value).strip())
                break
    return terms


def _matching_vocab_terms(unit: Unit | None, tags: list[str]) -> list[str]:
    if unit is None or not tags:
        return []
    tag_keys = {tag.casefold() for tag in tags}
    matches: list[str] = []
    for item in [*getattr(unit, "unit_vocabulary", []), *_lesson_vocab_from_unit(unit)]:
        values = {
            str(getattr(item, "id", "")).casefold(),
            str(getattr(item, "hungarian", "")).casefold(),
            str(getattr(item, "lemma", "")).casefold(),
            str(getattr(item, "display_form", "")).casefold(),
            *(str(tag).casefold() for tag in getattr(item, "tags", [])),
        }
        if values & tag_keys:
            matches.extend(_vocab_terms([item]))
    return _dedupe(matches)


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
