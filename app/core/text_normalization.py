from __future__ import annotations

import difflib
import re
import unicodedata


HUNGARIAN_ACCENT_HELPER = "á é í ó ö ő ú ü ű"


def normalize_hungarian_text(text: str) -> str:
    """Normalize Hungarian for comparison while preserving accented letters."""
    normalized = unicodedata.normalize("NFKC", text or "").casefold().strip()
    kept: list[str] = []
    for char in normalized:
        category = unicodedata.category(char)
        if category.startswith("L") or category.startswith("N") or char.isspace():
            kept.append(char)
        else:
            kept.append(" ")
    return re.sub(r"\s+", " ", "".join(kept)).strip()


def normalize_answer(text: str) -> str:
    return normalize_hungarian_text(text)


def similarity_score(left: str, right: str) -> float:
    left_norm = normalize_answer(left)
    right_norm = normalize_answer(right)
    if not left_norm and not right_norm:
        return 100.0
    if not left_norm or not right_norm:
        return 0.0
    try:
        from rapidfuzz import fuzz  # type: ignore

        return float(fuzz.ratio(left_norm, right_norm))
    except Exception:
        return difflib.SequenceMatcher(None, left_norm, right_norm).ratio() * 100.0


def best_similarity(candidate: str, accepted_answers: list[str]) -> float:
    if not accepted_answers:
        return 0.0
    return max(similarity_score(candidate, answer) for answer in accepted_answers)


def word_diff(expected: str, actual: str) -> list[dict[str, str]]:
    expected_words = normalize_answer(expected).split()
    actual_words = normalize_answer(actual).split()
    matcher = difflib.SequenceMatcher(None, expected_words, actual_words)
    diff: list[dict[str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for word in expected_words[i1:i2]:
                diff.append({"type": "match", "expected": word, "actual": word})
        elif tag == "delete":
            for word in expected_words[i1:i2]:
                diff.append({"type": "missing", "expected": word, "actual": ""})
        elif tag == "insert":
            for word in actual_words[j1:j2]:
                diff.append({"type": "extra", "expected": "", "actual": word})
        else:
            expected_chunk = " ".join(expected_words[i1:i2])
            actual_chunk = " ".join(actual_words[j1:j2])
            diff.append({"type": "changed", "expected": expected_chunk, "actual": actual_chunk})
    return diff


def missing_or_changed_words(expected: str, actual: str) -> list[str]:
    return [
        item["expected"]
        for item in word_diff(expected, actual)
        if item["type"] in {"missing", "changed"} and item["expected"]
    ]
