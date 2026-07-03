from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DictionaryEntry:
    id: int
    word: str
    lemma: str
    part_of_speech: str = ""
    short_definition: str = ""
    glosses_json: str = ""
    raw_tags_json: str = ""
    source_url: str | None = None


@dataclass(frozen=True)
class DictionaryLookupResult:
    surface_form: str
    lemma: str
    part_of_speech: str
    short_definition: str
    form_note: str
    source: str
    source_url: str | None
    confidence: str
