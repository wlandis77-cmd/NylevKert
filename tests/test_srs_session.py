from datetime import datetime, timedelta, timezone

from app.core.curriculum_loader import CurriculumLoader
from app.core.progress_service import ProgressService
from app.storage.database import Database


NOW = datetime(2026, 5, 28, 12, 0, tzinfo=timezone.utc)


def make_progress(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    return db, ProgressService(db, course)


def test_get_next_card_prioritizes_due_learning_before_review(tmp_path):
    db, progress = make_progress(tmp_path)
    learning = progress.srs.add_manual_card(front="learn", back="tanul")
    review = progress.srs.add_manual_card(front="review", back="ismetles")
    db.execute(
        "UPDATE srs_cards SET queue_state = 'learning', due_at = ? WHERE id = ?",
        (NOW.isoformat(), learning["id"]),
    )
    db.execute(
        "UPDATE srs_cards SET queue_state = 'review', interval_days = 5, due_at = ? WHERE id = ?",
        (NOW.isoformat(), review["id"]),
    )

    card = progress.srs.get_next_card(now=NOW)

    assert card["id"] == learning["id"]


def test_get_next_card_shows_review_before_new_when_no_learning_due(tmp_path):
    db, progress = make_progress(tmp_path)
    review = progress.srs.add_manual_card(front="review", back="ismetles")
    new = progress.srs.add_manual_card(front="new", back="uj")
    db.execute(
        "UPDATE srs_cards SET queue_state = 'review', interval_days = 5, due_at = ? WHERE id = ?",
        (NOW.isoformat(), review["id"]),
    )
    db.execute("UPDATE srs_cards SET due_at = ? WHERE id = ?", (NOW.isoformat(), new["id"]))

    card = progress.srs.get_next_card(now=NOW)

    assert card["id"] == review["id"]


def test_learn_ahead_shows_waiting_learning_when_no_review_or_new_available(tmp_path):
    db, progress = make_progress(tmp_path)
    card = progress.srs.add_manual_card(front="soon", back="mindjart")
    db.execute(
        "UPDATE srs_cards SET queue_state = 'learning', due_at = ? WHERE id = ?",
        ((NOW + timedelta(minutes=10)).isoformat(), card["id"]),
    )

    next_card = progress.srs.get_next_card(now=NOW)

    assert next_card["id"] == card["id"]


def test_session_answer_persists_state_and_completed_count(tmp_path):
    _db, progress = make_progress(tmp_path)
    card = progress.srs.add_manual_card(front="apple", back="alma")
    session = progress.srs.create_study_session()

    state = session.answer_card(card["id"], "Again", now=NOW, typed_answer="korte", answered_correctly=False)
    stored = progress.srs.get_card(card["id"])

    assert state.status == "learning"
    assert stored["queue_state"] == "learning"
    assert stored["incorrect_count"] == 1
    assert session.get_stats(now=NOW)["completed_this_session"] == 1


def test_existing_exact_front_back_cards_still_load(tmp_path):
    _db, progress = make_progress(tmp_path)
    card = progress.srs.add_manual_card(front="front", back="back")

    loaded = progress.srs.get_card(card["id"])

    assert loaded["front"] == "front"
    assert loaded["back"] == "back"
