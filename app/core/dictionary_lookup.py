from __future__ import annotations

import logging
import re
import sqlite3
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from app.core.dictionary_models import DictionaryLookupResult


DEFAULT_KAIKKI_SQLITE_PATH = Path("data_static") / "hungarian" / "dictionary" / "kaikki_hungarian.sqlite"
DICTIONARY_SOURCE_NAME = "Kaikki Hungarian"
MISSING_DICTIONARY_MESSAGE = (
    "Dictionary database not found. Run tools/build_kaikki_hungarian_dictionary.py to build it."
)
PERF_LOGGER = logging.getLogger("nyelvkert.performance")

_HUNGARIAN_WORD_CHARS = "A-Za-zÁÉÍÓÖŐÚÜŰáéíóöőúüű"
_EDGE_PUNCTUATION_RE = re.compile(rf"^[^{_HUNGARIAN_WORD_CHARS}]+|[^{_HUNGARIAN_WORD_CHARS}]+$")
_POS_PRIORITY = {
    "noun": 0,
    "verb": 1,
    "adj": 2,
    "adjective": 2,
    "adv": 3,
    "adverb": 3,
    "pron": 4,
    "pronoun": 4,
    "num": 5,
    "numeral": 5,
    "proper_noun": 6,
    "suffix": 7,
    "other": 8,
}


def clean_hungarian_token(text: str) -> str:
    cleaned = str(text or "").strip()
    cleaned = cleaned.strip("\"'“”„’‘`´«»()[]{}<>")
    previous = None
    while cleaned != previous:
        previous = cleaned
        cleaned = _EDGE_PUNCTUATION_RE.sub("", cleaned).strip()
        cleaned = cleaned.strip("\"'“”„’‘`´«»()[]{}<>")
    return cleaned


def normalize_lookup_form(text: str) -> str:
    return clean_hungarian_token(text).casefold()


class HungarianDictionaryLookupService:
    def __init__(self, sqlite_path: str | Path = DEFAULT_KAIKKI_SQLITE_PATH) -> None:
        self.sqlite_path = Path(sqlite_path)
        self._connection: sqlite3.Connection | None = None
        self._available: bool | None = None
        self._lock = threading.RLock()
        self._cache: OrderedDict[str, DictionaryLookupResult] = OrderedDict()
        self._cache_limit = 512

    def close(self) -> None:
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None
            self._available = None
            self._cache.clear()

    def is_available(self) -> bool:
        with self._lock:
            if self._available is not None:
                return self._available
            if not self.sqlite_path.exists():
                self._available = False
                return False
            try:
                connection = self._connect()
                connection.execute("SELECT 1 FROM entries LIMIT 1").fetchone()
            except sqlite3.Error:
                self._available = False
            else:
                self._available = True
            return self._available

    def lookup(self, text: str) -> DictionaryLookupResult:
        surface_form = clean_hungarian_token(text)
        if not surface_form:
            return self._none_result(surface_form)
        cache_key = surface_form
        started = time.perf_counter()
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached is not None:
                self._cache.move_to_end(cache_key)
                PERF_LOGGER.info("Dictionary lookup cache hit for '%s' in %.3fs", surface_form, time.perf_counter() - started)
                return cached
            result = self._lookup_uncached(surface_form)
            self._cache[cache_key] = result
            self._cache.move_to_end(cache_key)
            while len(self._cache) > self._cache_limit:
                self._cache.popitem(last=False)
        PERF_LOGGER.info(
            "Dictionary lookup for '%s' returned %s in %.3fs",
            surface_form,
            result.confidence,
            time.perf_counter() - started,
        )
        return result

    def _lookup_uncached(self, surface_form: str) -> DictionaryLookupResult:
        if not self.is_available():
            return self._none_result(surface_form)
        lowercase = surface_form.casefold()
        lookup_steps = [
            lambda: self._lookup_entries("word", surface_form, "exact"),
            lambda: self._lookup_forms(surface_form),
            lambda: self._lookup_entries("word", lowercase, "exact"),
            lambda: self._lookup_forms(lowercase),
            lambda: self._lookup_entries("lemma", lowercase, "lemma"),
        ]
        for step in lookup_steps:
            result = step()
            if result.confidence != "none":
                return result
        return self._none_result(surface_form)

    def _connect(self) -> sqlite3.Connection:
        if self._connection is None:
            self._connection = sqlite3.connect(self.sqlite_path, check_same_thread=False)
            self._connection.row_factory = sqlite3.Row
        return self._connection

    def _lookup_entries(self, field: str, value: str, confidence: str) -> DictionaryLookupResult:
        if field not in {"word", "lemma"}:
            return self._none_result(value)
        try:
            rows = self._connect().execute(
                f"""
                SELECT id, word, lemma, pos, short_definition, glosses_json, raw_tags_json, source_url
                FROM entries
                WHERE {field} = ?
                LIMIT 30
                """,
                (value,),
            ).fetchall()
        except sqlite3.Error:
            self._available = False
            return self._none_result(value)
        row = self._best_entry(rows)
        if row is None:
            return self._none_result(value)
        return self._result_from_entry(row, surface_form=value, confidence=confidence)

    def _lookup_forms(self, value: str) -> DictionaryLookupResult:
        try:
            rows = self._connect().execute(
                """
                SELECT
                    f.surface_form AS surface_form,
                    f.lemma AS form_lemma,
                    f.pos AS form_pos,
                    f.form_tags_json AS form_tags_json,
                    f.form_note AS form_note,
                    e.id AS entry_id,
                    e.word AS entry_word,
                    e.lemma AS entry_lemma,
                    e.pos AS entry_pos,
                    e.short_definition AS short_definition,
                    e.glosses_json AS glosses_json,
                    e.raw_tags_json AS raw_tags_json,
                    e.source_url AS source_url
                FROM forms f
                LEFT JOIN entries e ON e.id = f.entry_id
                WHERE f.surface_form = ?
                LIMIT 40
                """,
                (value,),
            ).fetchall()
        except sqlite3.Error:
            self._available = False
            return self._none_result(value)
        row = self._best_form(rows)
        if row is None:
            return self._none_result(value)
        return self._result_from_form(row, surface_form=value)

    def _best_entry(self, rows: list[sqlite3.Row]) -> sqlite3.Row | None:
        useful = [row for row in rows if _useful_definition(row["short_definition"])]
        candidates = useful or rows
        if not candidates:
            return None
        return sorted(candidates, key=self._entry_rank)[0]

    def _best_form(self, rows: list[sqlite3.Row]) -> sqlite3.Row | None:
        if not rows:
            return None
        return sorted(rows, key=self._form_rank)[0]

    def _entry_rank(self, row: sqlite3.Row) -> tuple[int, int, int, int]:
        return (
            0 if _useful_definition(row["short_definition"]) else 1,
            _pos_rank(row["pos"]),
            len(str(row["short_definition"] or "")),
            int(row["id"] or 0),
        )

    def _form_rank(self, row: sqlite3.Row) -> tuple[int, int, int, int]:
        form_lemma = str(row["form_lemma"] or "").casefold()
        entry_word = str(row["entry_word"] or "").casefold()
        return (
            0 if form_lemma and entry_word == form_lemma else 1,
            0 if _useful_definition(row["short_definition"]) else 1,
            _pos_rank(row["entry_pos"] or row["form_pos"]),
            len(str(row["form_note"] or "")),
        )

    def _result_from_entry(self, row: sqlite3.Row, surface_form: str, confidence: str) -> DictionaryLookupResult:
        word = str(row["word"] or "")
        lemma = str(row["lemma"] or word)
        part_of_speech = str(row["pos"] or "")
        short_definition = str(row["short_definition"] or "")
        source_url = row["source_url"]
        form_note = ""

        if lemma.casefold() != word.casefold():
            lemma_row = self._find_lemma_entry(lemma)
            if lemma_row is not None:
                if _useful_definition(lemma_row["short_definition"]):
                    short_definition = str(lemma_row["short_definition"] or short_definition)
                if not part_of_speech:
                    part_of_speech = str(lemma_row["pos"] or "")
                source_url = source_url or lemma_row["source_url"]
            form_note = _form_note_from_definition(str(row["short_definition"] or ""), lemma)
            confidence = "form"

        return DictionaryLookupResult(
            surface_form=surface_form,
            lemma=lemma,
            part_of_speech=part_of_speech,
            short_definition=short_definition,
            form_note=form_note,
            source=DICTIONARY_SOURCE_NAME,
            source_url=str(source_url) if source_url else None,
            confidence=confidence,
        )

    def _result_from_form(self, row: sqlite3.Row, surface_form: str) -> DictionaryLookupResult:
        lemma = str(row["form_lemma"] or row["entry_lemma"] or row["entry_word"] or "")
        part_of_speech = str(row["entry_pos"] or row["form_pos"] or "")
        short_definition = str(row["short_definition"] or "")
        source_url = row["source_url"]
        if not _useful_definition(short_definition) and lemma:
            lemma_row = self._find_lemma_entry(lemma)
            if lemma_row is not None:
                short_definition = str(lemma_row["short_definition"] or "")
                part_of_speech = part_of_speech or str(lemma_row["pos"] or "")
                source_url = source_url or lemma_row["source_url"]
        return DictionaryLookupResult(
            surface_form=surface_form,
            lemma=lemma,
            part_of_speech=part_of_speech,
            short_definition=short_definition,
            form_note=str(row["form_note"] or ""),
            source=DICTIONARY_SOURCE_NAME,
            source_url=str(source_url) if source_url else None,
            confidence="form",
        )

    def _find_lemma_entry(self, lemma: str) -> sqlite3.Row | None:
        if not lemma:
            return None
        try:
            rows = self._connect().execute(
                """
                SELECT id, word, lemma, pos, short_definition, glosses_json, raw_tags_json, source_url
                FROM entries
                WHERE word = ? OR lemma = ?
                LIMIT 30
                """,
                (lemma, lemma),
            ).fetchall()
        except sqlite3.Error:
            return None
        if not rows:
            return None
        lemma_key = lemma.casefold()
        return sorted(
            rows,
            key=lambda row: (
                0 if str(row["word"] or "").casefold() == lemma_key else 1,
                *self._entry_rank(row),
            ),
        )[0]

    def _none_result(self, surface_form: str) -> DictionaryLookupResult:
        return DictionaryLookupResult(
            surface_form=surface_form,
            lemma="",
            part_of_speech="",
            short_definition="",
            form_note="",
            source=DICTIONARY_SOURCE_NAME,
            source_url=None,
            confidence="none",
        )


def _pos_rank(pos: Any) -> int:
    return _POS_PRIORITY.get(str(pos or "").casefold(), _POS_PRIORITY["other"])


def _useful_definition(definition: Any) -> bool:
    text = str(definition or "").strip()
    if not text:
        return False
    lowered = text.casefold()
    return not lowered.startswith(("plural of ", "alternative form of "))


def _form_note_from_definition(definition: str, lemma: str) -> str:
    text = definition.strip()
    if not text or not lemma:
        return text
    marker = f" of {lemma}"
    index = text.casefold().find(marker.casefold())
    if index > 0:
        return text[:index].strip()
    return text
