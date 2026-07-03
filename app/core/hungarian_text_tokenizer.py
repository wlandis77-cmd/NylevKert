from __future__ import annotations

import re
from dataclasses import dataclass


HUNGARIAN_LETTERS = "A-Za-zÁÉÍÓÖŐÚÜŰáéíóöőúüű"
HUNGARIAN_WORD_RE = re.compile(rf"[{HUNGARIAN_LETTERS}]+(?:[-'][{HUNGARIAN_LETTERS}]+)*")


@dataclass(frozen=True)
class HungarianTextToken:
    text: str
    is_word: bool
    start_index: int
    end_index: int


def tokenize_hungarian_text(text: str) -> list[HungarianTextToken]:
    tokens: list[HungarianTextToken] = []
    position = 0
    for match in HUNGARIAN_WORD_RE.finditer(text):
        if match.start() > position:
            tokens.append(
                HungarianTextToken(
                    text=text[position : match.start()],
                    is_word=False,
                    start_index=position,
                    end_index=match.start(),
                )
            )
        tokens.append(
            HungarianTextToken(
                text=match.group(0),
                is_word=True,
                start_index=match.start(),
                end_index=match.end(),
            )
        )
        position = match.end()
    if position < len(text):
        tokens.append(
            HungarianTextToken(
                text=text[position:],
                is_word=False,
                start_index=position,
                end_index=len(text),
            )
        )
    return tokens
