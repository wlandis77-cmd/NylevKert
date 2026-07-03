from datetime import datetime, timedelta, timezone

import pytest

from app.core.curriculum_loader import CurriculumLoader
from app.core.dictionary_models import DictionaryLookupResult
from app.core.progress_service import ProgressService
from app.core.srs import (
    DEFAULT_DECK_ID,
    DeckOptions,
    ReviewState,
    SRSService,
    check_srs_answer,
    parse_card_batch,
    rating_counts_as_correct,
    srs_card_audio_text,
)
from app.storage.database import Database
from progress_helpers import complete_unit_test, complete_unit_vocabulary_study


NOW = datetime(2026, 5, 28, 12, 0, tzinfo=timezone.utc)


def make_progress(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    return course, db, ProgressService(db, course)


def test_new_card_again_enters_learning_due_soon():
    state = SRSService().schedule(ReviewState(status="new"), "Again", now=NOW)

    assert state.status == "learning"
    assert state.due_at <= NOW + timedelta(minutes=5)


def test_new_card_good_enters_learning_steps():
    state = SRSService().schedule(ReviewState(status="new"), "Good", now=NOW)

    assert state.status == "learning"
    assert state.learning_step_index == 0
    assert state.due_at == NOW + timedelta(minutes=1)


def test_learning_card_good_advances_step():
    state = SRSService().schedule(
        ReviewState(status="learning", learning_step_index=0),
        "Good",
        now=NOW,
        options=DeckOptions(learning_steps_minutes=(1, 10)),
    )

    assert state.status == "learning"
    assert state.learning_step_index == 1
    assert state.due_at == NOW + timedelta(minutes=10)


def test_learning_card_good_on_final_step_graduates_to_review():
    state = SRSService().schedule(
        ReviewState(status="learning", learning_step_index=1),
        "Good",
        now=NOW,
        options=DeckOptions(learning_steps_minutes=(1, 10)),
    )

    assert state.status == "review"
    assert state.interval_days == 1
    assert state.correct_count == 1
    assert state.review_count == 1


def test_review_card_again_increments_lapses():
    state = SRSService().schedule(
        ReviewState(status="review", interval_days=20, lapses=2),
        "Again",
        now=NOW,
    )

    assert state.status == "relearning"
    assert state.lapses == 3
    assert state.due_at <= NOW + timedelta(minutes=10)


def test_review_card_hard_increases_interval_less_than_good():
    hard = SRSService().schedule(ReviewState(status="review", interval_days=10), "Hard", now=NOW)
    good = SRSService().schedule(ReviewState(status="review", interval_days=10), "Good", now=NOW)

    assert hard.interval_days == 12
    assert good.interval_days > hard.interval_days


def test_review_card_good_schedules_future_review():
    state = SRSService().schedule(ReviewState(status="review", interval_days=4), "Good", now=NOW)

    assert state.status == "review"
    assert state.interval_days >= 10
    assert state.due_at > NOW


def test_quality_score_compatibility_still_validates_range():
    with pytest.raises(ValueError):
        SRSService().review(ReviewState(), 6)


def test_review_log_is_written(tmp_path):
    _course, db, progress = make_progress(tmp_path)
    card = progress.srs.add_manual_card(front="szia", back="hello")

    progress.srs.answer_card(card["id"], "Good", now=NOW)

    row = db.query_one(
        "SELECT rating, previous_queue_state, next_queue_state, answered_correctly FROM srs_review_log"
    )
    assert dict(row) == {
        "rating": "Good",
        "previous_queue_state": "new",
        "next_queue_state": "learning",
        "answered_correctly": 1,
    }


def test_review_result_defaults_to_button_rating_not_typed_answer(tmp_path):
    _course, db, progress = make_progress(tmp_path)
    good_card = progress.srs.add_manual_card(front="apple", back="alma")
    again_card = progress.srs.add_manual_card(front="house", back="h\u00e1z")

    progress.srs.answer_card(good_card["id"], "Good", now=NOW, typed_answer="wrong")
    progress.srs.answer_card(again_card["id"], "Again", now=NOW, typed_answer="h\u00e1z")

    rows = db.query_all(
        "SELECT card_id, rating, typed_answer, answered_correctly "
        "FROM srs_review_log ORDER BY reviewed_at, card_id"
    )
    by_card = {row["card_id"]: dict(row) for row in rows}
    assert by_card[good_card["id"]]["typed_answer"] == "wrong"
    assert by_card[good_card["id"]]["answered_correctly"] == 1
    assert by_card[again_card["id"]]["typed_answer"] == "h\u00e1z"
    assert by_card[again_card["id"]]["answered_correctly"] == 0


def test_rating_counts_as_correct_uses_button_semantics():
    assert rating_counts_as_correct("Again") is False
    assert rating_counts_as_correct("Hard") is True
    assert rating_counts_as_correct("Good") is True


def test_cards_are_not_exported_before_lesson_two_vocab_is_complete(tmp_path):
    course, db, progress = make_progress(tmp_path)

    result = progress.export_unit_to_srs(course.units[0].id)

    assert result.exported is False
    assert "Lesson 2 vocabulary" in result.message
    assert db.query_one("SELECT COUNT(*) AS count FROM srs_cards")["count"] == 0


def test_lesson_two_vocab_completion_exports_before_unit_test(tmp_path):
    course, db, progress = make_progress(tmp_path)
    unit = course.units[0]

    complete_unit_vocabulary_study(progress, unit)
    assert progress.get_unit_progress(unit.id)["completed"] == 0

    result = progress.export_unit_to_srs(unit.id)

    assert result.exported is True
    assert result.cards_created == len(unit.unit_vocabulary) * 2
    row = db.query_one("SELECT COUNT(*) AS count FROM srs_cards WHERE source_unit_id = ?", (unit.id,))
    assert row["count"] == len(unit.unit_vocabulary) * 2


def test_completed_unit_exports_recognition_and_production_cards(tmp_path):
    course, db, progress = make_progress(tmp_path)
    unit = course.units[0]

    complete_unit_vocabulary_study(progress, unit)
    assert complete_unit_test(progress, unit) is True

    rows = db.query_all("SELECT card_type FROM srs_cards WHERE source_unit_id = ?", (unit.id,))
    card_types = {row["card_type"] for row in rows}
    assert card_types == {"recognition", "production"}
    assert len(rows) == len(unit.unit_vocabulary) * 2


def test_reexporting_completed_unit_does_not_duplicate_cards(tmp_path):
    course, db, progress = make_progress(tmp_path)
    unit = course.units[0]

    complete_unit_vocabulary_study(progress, unit)
    complete_unit_test(progress, unit)
    first_count = db.query_one("SELECT COUNT(*) AS count FROM srs_cards")["count"]
    result = progress.export_unit_to_srs(unit.id)
    second_count = db.query_one("SELECT COUNT(*) AS count FROM srs_cards")["count"]

    assert result.cards_created == 0
    assert second_count == first_count


def test_default_deck_options_created_and_retention_target_stored(tmp_path):
    _course, _db, progress = make_progress(tmp_path)

    options = progress.srs.get_deck_options()
    updated = progress.srs.update_deck_options(retention_target="0.9")

    assert options.new_cards_per_day == 20
    assert updated.retention_target == 0.9


def test_daily_new_card_limit_respected(tmp_path):
    _course, db, progress = make_progress(tmp_path)
    progress.srs.update_deck_options(new_cards_per_day=1)
    progress.srs.add_manual_card(front="one", back="egy")
    second = progress.srs.add_manual_card(front="two", back="ketto")
    db.execute("UPDATE srs_cards SET due_at = ?", (NOW.isoformat(),))

    first = progress.srs.get_next_card(now=NOW)
    progress.srs.answer_card(first["id"], "Good", now=NOW)
    next_card = progress.srs.get_next_card(now=NOW)

    assert next_card is not None
    assert next_card["id"] != second["id"]


def test_max_review_limit_respected(tmp_path):
    _course, db, progress = make_progress(tmp_path)
    progress.srs.update_deck_options(max_reviews_per_day=1)
    first = progress.srs.add_manual_card(front="one", back="egy")
    second = progress.srs.add_manual_card(front="two", back="ketto")
    for card in [first, second]:
        db.execute(
            "UPDATE srs_cards SET queue_state = 'review', interval_days = 5, due_at = ? WHERE id = ?",
            (NOW.isoformat(), card["id"]),
        )

    card = progress.srs.get_next_card(now=NOW)
    progress.srs.answer_card(card["id"], "Good", now=NOW)

    assert progress.srs.get_next_card(now=NOW) is None


def test_stats_count_queues_mature_lapses_and_retention(tmp_path):
    _course, db, progress = make_progress(tmp_path)
    new_card = progress.srs.add_manual_card(front="new", back="uj")
    learning = progress.srs.add_manual_card(front="learn", back="tanul")
    mature = progress.srs.add_manual_card(front="mature", back="erett")
    db.execute("UPDATE srs_cards SET queue_state = 'learning', due_at = ? WHERE id = ?", (NOW.isoformat(), learning["id"]))
    db.execute(
        "UPDATE srs_cards SET queue_state = 'review', interval_days = 21, lapses = 2, due_at = ? WHERE id = ?",
        (NOW.isoformat(), mature["id"]),
    )
    db.execute(
        """
        INSERT INTO srs_review_log (card_id, deck_id, rating, previous_queue_state, next_queue_state, reviewed_at)
        VALUES (?, ?, 'Good', 'review', 'review', ?), (?, ?, 'Hard', 'review', 'review', ?), (?, ?, 'Again', 'review', 'learning', ?)
        """,
        (
            new_card["id"],
            DEFAULT_DECK_ID,
            NOW.isoformat(),
            learning["id"],
            DEFAULT_DECK_ID,
            NOW.isoformat(),
            mature["id"],
            DEFAULT_DECK_ID,
            NOW.isoformat(),
        ),
    )

    stats = progress.srs.get_stats(now=NOW)

    assert stats["new_cards"] == 1
    assert stats["learning_cards"] == 1
    assert stats["mature_cards"] == 1
    assert stats["lapses"] == 2
    assert stats["retention"] == pytest.approx(2 / 3)


def test_card_browser_search_suspend_unsuspend_and_soft_delete(tmp_path):
    _course, _db, progress = make_progress(tmp_path)
    card = progress.srs.add_manual_card(front="alma", back="apple", tags="fruit")

    assert progress.srs.search_cards(search="alma")[0]["id"] == card["id"]
    progress.srs.suspend_card(card["id"], True)
    assert progress.srs.search_cards(state="suspended")[0]["id"] == card["id"]
    progress.srs.suspend_card(card["id"], False)
    assert progress.srs.get_card(card["id"])["is_suspended"] == 0
    progress.srs.soft_delete_card(card["id"])
    assert progress.srs.search_cards(search="alma") == []


def test_dictionary_lookup_card_adds_once(tmp_path):
    _course, db, progress = make_progress(tmp_path)
    result = DictionaryLookupResult(
        surface_form="dobozba",
        lemma="doboz",
        part_of_speech="noun",
        short_definition="box",
        form_note="illative singular",
        source="kaikki",
        source_url=None,
        confidence="form",
    )

    card, created = progress.srs.add_dictionary_lookup_card(result)
    duplicate, duplicate_created = progress.srs.add_dictionary_lookup_card(result)

    assert created is True
    assert duplicate_created is False
    assert duplicate["id"] == card["id"]
    assert card["front"] == "dobozba"
    assert card["back"] == "box"
    assert card["source_type"] == "dictionary_lookup"
    assert "lemma:doboz" in card["tags"]
    assert db.query_one("SELECT COUNT(*) AS count FROM srs_cards")["count"] == 1

    progress.srs.soft_delete_card(card["id"])
    restored, restored_created = progress.srs.add_dictionary_lookup_card(result)

    assert restored_created is True
    assert restored["id"] == card["id"]
    assert restored["is_deleted"] == 0
    assert db.query_one("SELECT COUNT(*) AS count FROM srs_cards")["count"] == 1


def test_card_edit_updates_all_editable_fields(tmp_path):
    _course, db, progress = make_progress(tmp_path)
    card = progress.srs.add_manual_card(front="front", back="back", tags="old")

    progress.srs.update_card_fields(
        card["id"],
        front="new front",
        back="new back",
        tags="one, two",
        example_hungarian="Pelda magyarul.",
        example_english="Example in English.",
    )

    updated = progress.srs.get_card(card["id"])
    assert updated["front"] == "new front"
    assert updated["back"] == "new back"
    assert updated["example_hungarian"] == "Pelda magyarul."
    assert updated["example_english"] == "Example in English."
    assert "one" in updated["tags"]
    note = db.query_one("SELECT fields_json, tags_json FROM srs_notes WHERE id = ?", (updated["note_id"],))
    assert "new front" in note["fields_json"]
    assert "one" in note["tags_json"]


def test_parse_card_batch_splits_on_commas_newlines_and_dash():
    pairs = parse_card_batch("dog - kutya\nthank you - köszönöm, house - ház")

    assert pairs == [("dog", "kutya"), ("thank you", "köszönöm"), ("house", "ház")]


def test_parse_card_batch_flags_lines_without_a_dash():
    pairs = parse_card_batch("good - jó\nbrokenline\n   \nwater - víz")

    assert pairs == [("good", "jó"), ("brokenline", ""), ("water", "víz")]


def test_import_manual_card_batch_creates_valid_cards_and_skips_bad_lines(tmp_path):
    _course, _db, progress = make_progress(tmp_path)

    result = progress.srs.import_manual_card_batch("dog - kutya\nbrokenline\nhouse - ház")

    assert result.created == 2
    assert result.skipped == 1
    assert result.errors
    fronts = {card["front"] for card in progress.srs.search_cards()}
    assert {"dog", "house"} <= fronts
    assert "brokenline" not in fronts


def test_soft_delete_all_cards_removes_every_card(tmp_path):
    _course, _db, progress = make_progress(tmp_path)
    progress.srs.add_manual_card(front="alma", back="apple")
    progress.srs.add_manual_card(front="körte", back="pear")

    assert progress.srs.count_active_cards() == 2
    removed = progress.srs.soft_delete_all_cards()

    assert removed == 2
    assert progress.srs.count_active_cards() == 0
    assert progress.srs.search_cards() == []


def test_accent_sensitive_grading_rejects_unaccented_hungarian():
    result = check_srs_answer({"back": "ház"}, "haz")

    assert result.is_correct is False


def test_whitespace_normalization_accepts_leading_and_trailing_spaces():
    result = check_srs_answer({"back": "jó napot"}, "  jó napot  ")

    assert result.is_correct is True


def test_srs_audio_prefers_hungarian_card_side():
    recognition = {
        "front": "csin\u00e1l",
        "back": "to do",
        "front_language": "Hungarian",
        "back_language": "English",
    }
    production = {
        "front": "to do",
        "back": "csin\u00e1l",
        "front_language": "English",
        "back_language": "Hungarian",
    }
    manual = {"front": "to do", "back": "csin\u00e1l", "front_language": "", "back_language": ""}

    assert srs_card_audio_text(recognition) == "csin\u00e1l"
    assert srs_card_audio_text(production) == "csin\u00e1l"
    assert srs_card_audio_text(manual) == "csin\u00e1l"


def test_accepted_variants_are_honored():
    result = check_srs_answer({"back": "viszontlátásra", "accepted_answers_json": '["szia; viszlát"]'}, "viszlát")

    assert result.is_correct is True
