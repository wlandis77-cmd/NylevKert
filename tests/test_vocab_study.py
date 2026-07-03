from app.core.curriculum_loader import CurriculumLoader
from app.core.progress_service import ProgressService
from app.core.vocab_study import UnitVocabStudyService
from app.storage.database import Database


def make_vocab_service(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    ProgressService(db, course)
    return course, db, UnitVocabStudyService(db, course)


def test_unit_vocab_study_initializes_cards(tmp_path):
    course, _db, service = make_vocab_service(tmp_path)
    unit = course.units[0]

    inserted = service.initialize_unit_vocab_study(unit.id)

    assert inserted == sum(len(lesson.vocabulary) for lesson in unit.lessons)
    assert service.get_unit_vocab_completion_percent(unit.id) == 0


def test_unit_vocab_study_moves_incomplete_card_to_back(tmp_path):
    course, _db, service = make_vocab_service(tmp_path)
    unit = course.units[0]
    service.initialize_unit_vocab_study(unit.id)
    first = service.get_next_vocab_card(unit.id)

    assert first is not None
    service.mark_flashcard_reviewed(int(first["vocab_item_id"]))
    second = service.get_next_vocab_card(unit.id)

    assert second is not None
    assert second["vocab_item_id"] != first["vocab_item_id"]


def test_unit_vocab_study_fetches_five_unreviewed_cards_for_batch(tmp_path):
    course, _db, service = make_vocab_service(tmp_path)
    unit = course.units[0]
    service.initialize_unit_vocab_study(unit.id)

    batch = service.get_next_vocab_cards(unit.id, limit=5, step="unreviewed")

    assert len(batch) == 5
    first_batch_ids = {int(card["vocab_item_id"]) for card in batch}
    for card in batch:
        service.mark_flashcard_reviewed(int(card["vocab_item_id"]))
    next_batch = service.get_next_vocab_cards(unit.id, limit=5, step="unreviewed")
    next_batch_ids = {int(card["vocab_item_id"]) for card in next_batch}

    assert len(next_batch) == 5
    assert first_batch_ids.isdisjoint(next_batch_ids)


def test_unit_vocab_study_step_batches_follow_review_choice_writing(tmp_path):
    course, _db, service = make_vocab_service(tmp_path)
    unit = course.units[0]
    service.initialize_unit_vocab_study(unit.id)
    card = service.get_next_vocab_cards(unit.id, limit=1, step="unreviewed")[0]
    vocab_item_id = int(card["vocab_item_id"])

    service.mark_flashcard_reviewed(vocab_item_id)
    choice_cards = service.get_next_vocab_cards(unit.id, limit=5, step="choice")
    assert vocab_item_id in {int(choice["vocab_item_id"]) for choice in choice_cards}

    assert service.grade_vocab_multiple_choice(vocab_item_id, str(card["hungarian"])) is True
    writing_cards = service.get_next_vocab_cards(unit.id, limit=5, step="writing")
    assert vocab_item_id in {int(writing["vocab_item_id"]) for writing in writing_cards}


def test_unit_vocab_study_completes_after_all_required_steps(tmp_path):
    course, _db, service = make_vocab_service(tmp_path)
    unit = course.units[0]
    service.initialize_unit_vocab_study(unit.id)
    card = service.get_next_vocab_card(unit.id)

    assert card is not None
    vocab_item_id = int(card["vocab_item_id"])
    assert service.mark_flashcard_reviewed(vocab_item_id) is False
    assert service.grade_vocab_multiple_choice(vocab_item_id, str(card["hungarian"])) is True
    assert service.grade_vocab_written_recall(vocab_item_id, str(card["hungarian"])) is True

    row = _db.query_one("SELECT completed_for_unit FROM unit_vocab_study WHERE vocab_item_id = ?", (vocab_item_id,))
    assert row is not None
    assert row["completed_for_unit"] == 1


def test_unit_vocab_multiple_choice_wrong_answer_moves_card_back(tmp_path):
    course, _db, service = make_vocab_service(tmp_path)
    unit = course.units[0]
    service.initialize_unit_vocab_study(unit.id)
    first = service.get_next_vocab_card(unit.id)

    assert first is not None
    vocab_item_id = int(first["vocab_item_id"])
    assert service.grade_vocab_multiple_choice(vocab_item_id, "definitely wrong") is False
    next_card = service.get_next_vocab_card(unit.id)

    assert next_card is not None
    assert int(next_card["vocab_item_id"]) != vocab_item_id


def test_unit_vocab_multiple_choice_options_include_correct_answer(tmp_path):
    course, _db, service = make_vocab_service(tmp_path)
    unit = course.units[0]
    service.initialize_unit_vocab_study(unit.id)
    card = service.get_next_vocab_card(unit.id)

    assert card is not None
    options = service.multiple_choice_options(unit.id, int(card["vocab_item_id"]))

    assert str(card["hungarian"]) in options
    assert len(options) >= 4


def test_unit_vocab_study_reports_complete_when_all_cards_done(tmp_path):
    course, _db, service = make_vocab_service(tmp_path)
    unit = course.units[0]
    service.initialize_unit_vocab_study(unit.id)

    while True:
        card = service.get_next_vocab_card(unit.id)
        if card is None:
            break
        vocab_item_id = int(card["vocab_item_id"])
        service.mark_flashcard_reviewed(vocab_item_id)
        service.grade_vocab_multiple_choice(vocab_item_id, str(card["hungarian"]))
        service.grade_vocab_written_recall(vocab_item_id, str(card["hungarian"]))

    assert service.is_unit_vocab_complete(unit.id) is True
    assert service.get_unit_vocab_completion_percent(unit.id) == 100
