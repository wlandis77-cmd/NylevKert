import json
import zipfile

import pytest

from app.core.dictionary_lookup import (
    HungarianDictionaryLookupService,
    clean_hungarian_token,
    normalize_lookup_form,
)
from tools.build_kaikki_hungarian_dictionary import build_dictionary


@pytest.fixture()
def dictionary_db(tmp_path):
    source_zip = tmp_path / "kaikki_tiny.zip"
    sqlite_path = tmp_path / "kaikki.sqlite"
    metadata_path = tmp_path / "metadata.json"
    entries = [
        {
            "word": "ház",
            "pos": "noun",
            "senses": [{"glosses": ["house (a building used as a home)"]}],
            "forms": [{"form": "házban", "tags": ["inessive", "singular"]}],
        },
        {
            "word": "jegy",
            "pos": "noun",
            "senses": [{"glosses": ["ticket"]}],
            "forms": [{"form": "jegyet", "tags": ["accusative", "singular"]}],
        },
        {
            "word": "kérek",
            "pos": "verb",
            "senses": [{"glosses": ["I ask for; I request"]}],
        },
    ]
    with zipfile.ZipFile(source_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "kaikki.org-dictionary-Hungarian.jsonl",
            "\n".join(json.dumps(entry, ensure_ascii=False) for entry in entries) + "\n",
        )
    build_dictionary(source_zip, sqlite_path, metadata_path, progress_interval=0)
    return sqlite_path


def test_clean_hungarian_token_removes_punctuation_but_preserves_accents():
    assert clean_hungarian_token(" „házban,” ") == "házban"
    assert clean_hungarian_token("(árvíztűrő)") == "árvíztűrő"


def test_normalize_lookup_form_preserves_hungarian_accents():
    assert normalize_lookup_form("ÁRVÍZTŰRŐ") == "árvíztűrő"


def test_lookup_missing_database_does_not_crash(tmp_path):
    service = HungarianDictionaryLookupService(tmp_path / "missing.sqlite")

    result = service.lookup("ház")

    assert result.surface_form == "ház"
    assert result.confidence == "none"


def test_lookup_exact_word_works(dictionary_db):
    service = HungarianDictionaryLookupService(dictionary_db)

    result = service.lookup("ház")

    assert result.confidence == "exact"
    assert result.lemma == "ház"
    assert result.part_of_speech == "noun"
    assert "house" in result.short_definition


def test_lookup_form_maps_surface_form_to_lemma(dictionary_db):
    service = HungarianDictionaryLookupService(dictionary_db)

    result = service.lookup("jegyet")

    assert result.confidence == "form"
    assert result.lemma == "jegy"
    assert result.short_definition == "ticket"
    assert "accusative" in result.form_note


def test_hazban_style_lookup_returns_lemma_haz(dictionary_db):
    service = HungarianDictionaryLookupService(dictionary_db)

    result = service.lookup("házban")

    assert result.confidence == "form"
    assert result.lemma == "ház"
    assert "house" in result.short_definition
    assert "inessive" in result.form_note


def test_unknown_word_returns_none_confidence(dictionary_db):
    service = HungarianDictionaryLookupService(dictionary_db)

    result = service.lookup("xyz")

    assert result.confidence == "none"
    assert result.lemma == ""
    assert result.short_definition == ""
