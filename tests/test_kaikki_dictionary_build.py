import json
import sqlite3
import zipfile

from app.core.dictionary_lookup import HungarianDictionaryLookupService
from tools.build_kaikki_hungarian_dictionary import build_dictionary


def test_build_dictionary_from_tiny_synthetic_jsonl_zip(tmp_path):
    source_zip = tmp_path / "kaikki_tiny.zip"
    sqlite_path = tmp_path / "dictionary.sqlite"
    metadata_path = tmp_path / "metadata.json"
    entries = [
        {
            "word": "ház",
            "pos": "noun",
            "senses": [{"glosses": ["house"]}],
            "forms": [{"form": "házban", "tags": ["inessive", "singular"]}],
        },
        {
            "word": "kérek",
            "pos": "verb",
            "senses": [{"glosses": ["I ask for; I request"]}],
        },
    ]
    with zipfile.ZipFile(source_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "tiny.jsonl",
            "\n".join(json.dumps(entry, ensure_ascii=False) for entry in entries) + "\n",
        )

    stats = build_dictionary(source_zip, sqlite_path, metadata_path, progress_interval=0)

    assert stats.entry_count == 2
    assert stats.form_count == 1
    assert sqlite_path.exists()
    assert metadata_path.exists()

    with sqlite3.connect(sqlite_path) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
        assert {"entries", "forms", "lookup_index"}.issubset(tables)
        assert connection.execute("SELECT lemma FROM entries WHERE word = ?", ("ház",)).fetchone()[0] == "ház"
        assert connection.execute("SELECT lemma FROM forms WHERE surface_form = ?", ("házban",)).fetchone()[0] == "ház"

    service = HungarianDictionaryLookupService(sqlite_path)
    assert service.lookup("ház").short_definition == "house"
    assert service.lookup("házban").lemma == "ház"
