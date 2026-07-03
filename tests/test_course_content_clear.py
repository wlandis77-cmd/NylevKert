import shutil
import json

from app.core.course_content import clear_course_content
from app.core.curriculum_loader import CurriculumLoader
from app.core.progress_service import ProgressService
from app.storage.database import Database
from app.storage.settings_store import SettingsStore
from progress_helpers import complete_unit_test, complete_unit_vocabulary_study


def copy_curriculum(tmp_path):
    curriculum_dir = tmp_path / "curriculum"
    spine_dir = curriculum_dir / "spines"
    backup_dir = tmp_path / "backups"
    spine_dir.mkdir(parents=True)
    curriculum_path = curriculum_dir / "hungarian.json"
    spine_path = spine_dir / "hungarian_spine.json"
    shutil.copy2("curriculum/hungarian.json", curriculum_path)
    shutil.copy2("curriculum/spines/hungarian_spine.json", spine_path)
    return curriculum_path, spine_path, backup_dir


def test_clear_content_removes_all_units_and_creates_backup(tmp_path):
    curriculum_path, _spine_path, backup_dir = copy_curriculum(tmp_path)
    original_ids = [
        unit["id"]
        for unit in json.loads(curriculum_path.read_text(encoding="utf-8"))["units"]
    ]

    result = clear_course_content(curriculum_path, backup_dir)
    course = CurriculumLoader(curriculum_path.parent).load("hungarian")

    assert result.backup_path.exists()
    assert course.units == []
    assert result.kept_unit_ids == []
    assert set(result.removed_unit_ids) == set(original_ids)


def test_clear_content_preserves_spine_file(tmp_path):
    curriculum_path, spine_path, backup_dir = copy_curriculum(tmp_path)
    original_spine = spine_path.read_text(encoding="utf-8")

    clear_course_content(curriculum_path, backup_dir)

    assert spine_path.read_text(encoding="utf-8") == original_spine


def test_clear_progress_and_clear_content_are_separate(tmp_path):
    curriculum_path, _spine_path, backup_dir = copy_curriculum(tmp_path)
    course = CurriculumLoader(curriculum_path.parent).load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    progress = ProgressService(db, course)
    complete_unit_test(progress, course.units[2])

    clear_course_content(curriculum_path, backup_dir)

    assert progress.get_unit_progress(course.units[2].id)["completed"] == 1
    assert len(CurriculumLoader(curriculum_path.parent).load("hungarian").units) == 0


def test_clear_content_preserves_settings_and_api_keys(tmp_path, monkeypatch):
    curriculum_path, _spine_path, backup_dir = copy_curriculum(tmp_path)
    monkeypatch.setattr(SettingsStore, "_check_keyring", lambda self: False)
    db = Database(tmp_path / "progress.sqlite3")
    settings = SettingsStore(db, tmp_path / "local_secrets.json")
    settings.set("ai_provider", "gemini")
    settings.set_api_key("gemini", "fake-test-key")

    clear_course_content(curriculum_path, backup_dir)

    assert settings.get("ai_provider") == "gemini"
    assert settings.get_api_key("gemini") == "fake-test-key"


def test_clear_content_does_not_delete_srs_cards_by_default(tmp_path):
    curriculum_path, _spine_path, backup_dir = copy_curriculum(tmp_path)
    course = CurriculumLoader(curriculum_path.parent).load("hungarian")
    db = Database(tmp_path / "progress.sqlite3")
    progress = ProgressService(db, course)
    complete_unit_vocabulary_study(progress, course.units[2])
    complete_unit_test(progress, course.units[2])
    before = db.query_one("SELECT COUNT(*) AS count FROM srs_cards")["count"]

    clear_course_content(curriculum_path, backup_dir)

    after = db.query_one("SELECT COUNT(*) AS count FROM srs_cards")["count"]
    assert before > 0
    assert after == before
