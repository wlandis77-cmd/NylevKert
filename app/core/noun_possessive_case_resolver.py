"""Deterministic resolver for possessive + case noun forms.

Given a noun's verified possessive base (possessive nominative, case stem and
possessive accusative for one possessed-number/person), this module appends the
regular Hungarian case suffix to the case stem.  Only the case suffixes are
generated here; the stems themselves are verified data in the possessive base
database.

The suffix helpers are small, deterministic, and individually tested:

    * :func:`choose_front_back_suffix`   - two-way vowel harmony (``-ban/-ben``)
    * :func:`choose_three_way_suffix`    - three-way harmony (``-on/-en/-ön``)
    * :func:`apply_v_assimilation`       - the ``-val/-vel`` / ``-vá/-vé`` ``v``
      assimilation
    * :func:`resolve_superessive_suffix` - the superessive, including the bare
      ``-n`` after vowels

Vowel harmony is determined from the stem itself using standard vowel
transparency (neutral ``e é i í`` are skipped when looking for the last
back/front-rounded vowel).  This correctly classifies possessive stems such as
the back-harmony plural ``házai`` (``-ban`` -> ``házaiban``) without needing
external metadata, while the front-rounded ``söreim`` keeps the unrounded
``-en`` superessive (``söreimen``) because its last vowel is ``i``.
"""

from __future__ import annotations

from app.core.noun_case_database import CASE_ORDER
from app.core.noun_possessive_database import (
    NounPossessiveEntry,
    PERSON_ORDER,
    POSSESSED_NUMBER_ORDER,
)

BACK_VOWELS = set("aáoóuú")
FRONT_UNROUNDED_VOWELS = set("eéií")
FRONT_ROUNDED_VOWELS = set("öőüű")
VOWELS = BACK_VOWELS | FRONT_UNROUNDED_VOWELS | FRONT_ROUNDED_VOWELS

# Case ids that never take a suffix-on-stem treatment here.
NOMINATIVE = "nominative"
ACCUSATIVE = "accusative"
ESSIVE_MODAL = "essive_modal"


def is_back_harmony(stem: str) -> bool:
    """Return ``True`` when a stem selects back-vowel suffixes.

    Scans the vowels from the end; the last back vowel wins, the last
    front-rounded vowel forces front, and neutral vowels (``e é i í``) are
    transparent.  All-neutral stems default to front.
    """
    for char in reversed(stem.lower()):
        if char in BACK_VOWELS:
            return True
        if char in FRONT_ROUNDED_VOWELS:
            return False
    return False


def last_vowel(stem: str) -> str | None:
    for char in reversed(stem.lower()):
        if char in VOWELS:
            return char
    return None


def ends_in_vowel(stem: str) -> bool:
    return bool(stem) and stem[-1].lower() in VOWELS


def choose_front_back_suffix(stem: str, back: str, front: str) -> str:
    """Two-way harmony: e.g. ``choose_front_back_suffix(stem, "ban", "ben")``."""
    return back if is_back_harmony(stem) else front


def choose_three_way_suffix(
    stem: str,
    back: str,
    front_unrounded: str,
    front_rounded: str,
) -> str:
    """Three-way harmony: e.g. superessive ``-on`` / ``-en`` / ``-ön``.

    Back harmony wins first; otherwise roundedness is decided by the *last*
    vowel so that neutral-final stems take the unrounded variant.
    """
    if is_back_harmony(stem):
        return back
    if last_vowel(stem) in FRONT_ROUNDED_VOWELS:
        return front_rounded
    return front_unrounded


def apply_v_assimilation(stem: str, suffix_vowel: str) -> str:
    """Return the ``v``-suffix core for instrumental/translative.

    After a vowel the ``v`` is kept (``háza`` -> ``-val``); after a consonant the
    ``v`` assimilates, doubling the final consonant (``házam`` -> ``-mal``).
    """
    if ends_in_vowel(stem):
        return f"v{suffix_vowel}"
    return f"{stem[-1]}{suffix_vowel}"


def resolve_superessive_suffix(stem: str) -> str:
    """Superessive: bare ``-n`` after a vowel, else ``-on/-en/-ön``."""
    if ends_in_vowel(stem):
        return "n"
    return choose_three_way_suffix(stem, "on", "en", "ön")


def resolve_possessive_case_form(
    noun_entry: NounPossessiveEntry,
    person: str,
    possessed_number: str,
    case_id: str,
) -> str | None:
    """Resolve one possessive + case form, or ``None`` if unavailable."""
    if (
        noun_entry is None
        or person not in PERSON_ORDER
        or possessed_number not in POSSESSED_NUMBER_ORDER
        or case_id not in CASE_ORDER
    ):
        return None
    form = noun_entry.possessive_forms.get(possessed_number, {}).get(person)
    if form is None:
        return None
    if case_id == NOMINATIVE:
        return form.nominative
    if case_id == ACCUSATIVE:
        return form.accusative
    if case_id == ESSIVE_MODAL:
        return None
    stem = form.case_stem
    if not stem:
        return None
    suffix = case_suffix(stem, case_id)
    return f"{stem}{suffix}" if suffix else None


def case_suffix(stem: str, case_id: str) -> str | None:
    """Return the case suffix to append to a possessive case stem."""
    if case_id == "dative":
        return choose_front_back_suffix(stem, "nak", "nek")
    if case_id == "causal_final":
        return "ért"
    if case_id == "terminative":
        return "ig"
    if case_id == "essive_formal":
        return "ként"
    if case_id == "inessive":
        return choose_front_back_suffix(stem, "ban", "ben")
    if case_id == "illative":
        return choose_front_back_suffix(stem, "ba", "be")
    if case_id == "elative":
        return choose_front_back_suffix(stem, "ból", "ből")
    if case_id == "superessive":
        return resolve_superessive_suffix(stem)
    if case_id == "sublative":
        return choose_front_back_suffix(stem, "ra", "re")
    if case_id == "delative":
        return choose_front_back_suffix(stem, "ról", "ről")
    if case_id == "adessive":
        return choose_front_back_suffix(stem, "nál", "nél")
    if case_id == "ablative":
        return choose_front_back_suffix(stem, "tól", "től")
    if case_id == "allative":
        return choose_three_way_suffix(stem, "hoz", "hez", "höz")
    if case_id == "instrumental":
        return apply_v_assimilation(stem, choose_front_back_suffix(stem, "a", "e")) + "l"
    if case_id == "translative":
        return apply_v_assimilation(stem, choose_front_back_suffix(stem, "á", "é"))
    return None
