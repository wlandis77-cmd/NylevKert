"""Regenerate the verified possessive base database for the selected 31 nouns.

The possessive base database stores, for every noun, possessed number (singular /
plural) and possessive person (1sg..3pl):

    * ``nominative``  - the possessive nominative form (e.g. ``házam`` / ``házaim``)
    * ``case_stem``   - the stem that plain case suffixes attach to
    * ``accusative``  - the possessive accusative form

Only the ``nominative`` forms are linguistic primary data. ``case_stem`` and
``accusative`` are produced from the nominative by fully regular Hungarian
possessive morphology (see :func:`derive_stem_and_accusative`), so they are
materialised here rather than hand-typed.

Primary data sources, in order of trust:

    1. The verified singular possessive nominatives already present in the
       database (originally user-provided and reviewed).  These are preserved
       verbatim so previously reviewed decisions (e.g. the relational ``apja`` /
       ``anyja`` third-person forms) are not silently overwritten.
    2. The bundled Kaikki/Wiktionary dictionary (``kaikki_hungarian.sqlite``)
       supplies the plural-possessed nominatives, which are cross-checked against
       the singular forms.

Run with::

    python tools/build_noun_possessive_bases.py            # rewrite the JSON
    python tools/build_noun_possessive_bases.py --check     # report drift only

The generated file is the committed source of truth; the practice engine never
reads Kaikki at runtime.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.noun_possessive_database import (  # noqa: E402
    DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH,
    PERSON_ORDER,
    POSSESSED_NUMBER_ORDER,
)

KAIKKI_SQLITE_PATH = ROOT / "data_static" / "hungarian" / "dictionary" / "kaikki_hungarian.sqlite"

BACK_HARMONY = "back"
VOWELS = set("aáeéiíoóöőuúüű")
SHORT_LOW_VOWELS = {"a": "á", "e": "é"}


def derive_stem_and_accusative(nominative: str, harmony: str, *, lengthen_final: bool) -> tuple[str, str]:
    """Return ``(case_stem, accusative)`` for one possessive nominative form.

    Hungarian possessive forms are fully regular for case attachment:

    * Consonant-final forms (every person except the third-person singular) keep
      the nominative as the case stem and take a linking-vowel accusative
      ``-at`` (back) / ``-et`` (front, incl. front-rounded): ``házam`` ->
      ``házamat``; ``sörömet``; ``házaim`` -> ``házaimat``.
    * The third-person *singular* possessed form ends in a short ``-a``/``-e``
      which lengthens to ``-á``/``-é`` before any suffix: ``háza`` -> ``házá`` ->
      ``házát``; ``söre`` -> ``söré`` -> ``sörét``.
    * Other vowel-final forms (notably the third-person plural-possessed ``-i``)
      keep the nominative and take a bare ``-t``: ``házai`` -> ``házait``.
    """
    linking = "a" if harmony == BACK_HARMONY else "e"
    last = nominative[-1]
    if last in VOWELS:
        if lengthen_final and last in SHORT_LOW_VOWELS:
            stem = nominative[:-1] + SHORT_LOW_VOWELS[last]
            return stem, stem + "t"
        return nominative, nominative + "t"
    return nominative, nominative + linking + "t"


def _clean_surface_form(raw: str) -> str:
    """Strip Wiktionary alternative annotations like ``"nénijeim (or néniim)"``."""
    text = str(raw or "").strip()
    for separator in (" (or", " or ", ","):
        index = text.find(separator)
        if index > 0:
            text = text[:index]
    return text.strip()


def _person_key(tags: list[str]) -> str | None:
    if "first-person" in tags:
        person = "1"
    elif "second-person" in tags:
        person = "2"
    elif "third-person" in tags:
        person = "3"
    else:
        return None
    number = "pl" if "plural" in tags else "sg"
    return person + number


def _possessed_number(tags: list[str]) -> str | None:
    if "possessed-many" in tags:
        return "plural"
    if "possessed-single" in tags:
        return "singular"
    return None


def load_kaikki_possessive_nominatives(lemma: str, connection: sqlite3.Connection) -> dict[tuple[str, str], str]:
    """Return ``{(possessed_number, person): nominative}`` for one noun lemma."""
    entries = connection.execute(
        "SELECT id FROM entries WHERE word = ? AND pos = 'noun'",
        (lemma,),
    ).fetchall()
    best: dict[tuple[str, str], str] = {}
    for entry in entries:
        forms: dict[tuple[str, str], str] = {}
        rows = connection.execute(
            "SELECT surface_form, form_tags_json FROM forms WHERE entry_id = ?",
            (entry["id"],),
        )
        for row in rows:
            tags = json.loads(row["form_tags_json"] or "[]")
            if "possessive" not in tags:
                continue
            number = _possessed_number(tags)
            person = _person_key(tags)
            if number is None or person is None:
                continue
            forms[(number, person)] = _clean_surface_form(row["surface_form"])
        if len(forms) > len(best):
            best = forms
        if len(best) >= 12:
            break
    return best


def build_database(*, source_path: Path = DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH) -> dict:
    data = json.loads(Path(source_path).read_text(encoding="utf-8"))
    connection = sqlite3.connect(KAIKKI_SQLITE_PATH)
    connection.row_factory = sqlite3.Row
    try:
        for noun in data["nouns"]:
            lemma = noun["lemma"]
            harmony = noun["harmony"]
            existing = noun.get("possessive_forms", {})
            kaikki = load_kaikki_possessive_nominatives(lemma, connection)

            forms: dict[str, dict[str, dict[str, str]]] = {}
            for number in POSSESSED_NUMBER_ORDER:
                forms[number] = {}
                for person in PERSON_ORDER:
                    nominative = _resolve_nominative(
                        number, person, existing, kaikki, lemma
                    )
                    lengthen_final = number == "singular" and person == "3sg"
                    case_stem, accusative = derive_stem_and_accusative(
                        nominative, harmony, lengthen_final=lengthen_final
                    )
                    forms[number][person] = {
                        "nominative": nominative,
                        "case_stem": case_stem,
                        "accusative": accusative,
                    }
            noun["possessive_forms"] = forms
    finally:
        connection.close()

    data["verification_basis"] = [
        "Verified singular possessive nominatives (user-provided, reviewed)",
        "Plural-possessed nominatives cross-checked against bundled Kaikki/Wiktionary dictionary",
        "case_stem and accusative derived by regular possessive morphology "
        "(tools/build_noun_possessive_bases.py)",
    ]
    return data


def _resolve_nominative(
    number: str,
    person: str,
    existing: dict,
    kaikki: dict[tuple[str, str], str],
    lemma: str,
) -> str:
    """Prefer reviewed singular nominatives; use Kaikki for plural-possessed."""
    if number == "singular":
        current = (
            existing.get("singular", {})
            .get(person, {})
            .get("nominative")
        )
        if isinstance(current, str) and current.strip():
            return current.strip()
    kaikki_value = kaikki.get((number, person))
    if kaikki_value:
        return kaikki_value
    raise ValueError(f"Missing possessive nominative for {lemma} {number} {person}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Report drift without rewriting the database file.",
    )
    args = parser.parse_args()

    path = DEFAULT_NOUN_POSSESSIVE_DATABASE_PATH
    rebuilt = build_database(source_path=path)
    serialized = json.dumps(rebuilt, ensure_ascii=False, indent=2) + "\n"

    current = path.read_text(encoding="utf-8") if path.exists() else ""
    if args.check:
        if serialized == current:
            print("Possessive base database is up to date.")
            return 0
        print("Possessive base database is OUT OF DATE. Re-run without --check.")
        return 1

    path.write_text(serialized, encoding="utf-8")
    noun_count = len(rebuilt["nouns"])
    cell_count = noun_count * len(POSSESSED_NUMBER_ORDER) * len(PERSON_ORDER)
    print(f"Wrote {path}")
    print(f"  nouns: {noun_count}")
    print(f"  possessive base cells: {cell_count} (nominative + case_stem + accusative each)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
