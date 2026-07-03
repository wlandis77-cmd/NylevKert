import os
from pathlib import Path

from app.core.maintenance import clear_maintenance_files, format_bytes


def test_clear_maintenance_files_removes_generated_cache_and_logs(tmp_path):
    root = tmp_path
    audio_cache = root / "app" / "assets" / "audio_cache"
    legacy_audio_cache = root / "assets" / "audio_cache"
    diagnostics = root / "diagnostics"
    pycache = root / "app" / "core" / "__pycache__"
    for directory in (audio_cache, legacy_audio_cache, diagnostics, pycache):
        directory.mkdir(parents=True)
    (audio_cache / "tts.mp3").write_bytes(b"audio")
    (legacy_audio_cache / "legacy.mp3").write_bytes(b"legacy")
    (diagnostics / "last_error.log").write_text("error", encoding="utf-8")
    (pycache / "module.pyc").write_bytes(b"pyc")

    result = clear_maintenance_files(root)

    assert result.ok
    assert result.deleted_files == 4
    assert result.deleted_bytes >= len(b"audiolegacypyc")
    assert audio_cache.exists()
    assert legacy_audio_cache.exists()
    assert diagnostics.exists()
    assert not pycache.exists()
    assert not any(audio_cache.iterdir())
    assert not any(legacy_audio_cache.iterdir())
    assert not any(diagnostics.iterdir())


def test_clear_maintenance_files_keeps_current_data_and_recent_backups(tmp_path):
    root = tmp_path
    current_curriculum = root / "curriculum" / "hungarian.json"
    local_db = root / "data" / "langfocus.sqlite3"
    secrets = root / "data" / "local_secrets.json"
    backup_dir = root / "backups" / "curriculum"
    current_curriculum.parent.mkdir(parents=True)
    local_db.parent.mkdir(parents=True)
    backup_dir.mkdir(parents=True)
    current_curriculum.write_text("current", encoding="utf-8")
    local_db.write_bytes(b"db")
    secrets.write_text("secret", encoding="utf-8")
    backup_files: list[Path] = []
    for index in range(5):
        backup = backup_dir / f"hungarian_2026060{index}_000000.json"
        backup.write_text(str(index), encoding="utf-8")
        os.utime(backup, (1000 + index, 1000 + index))
        backup_files.append(backup)

    result = clear_maintenance_files(root, backups_to_keep=2)

    assert result.ok
    assert current_curriculum.read_text(encoding="utf-8") == "current"
    assert local_db.read_bytes() == b"db"
    assert secrets.read_text(encoding="utf-8") == "secret"
    assert result.kept_backup_files == 2
    assert sorted(path.name for path in backup_dir.iterdir()) == [
        backup_files[3].name,
        backup_files[4].name,
    ]


def test_format_bytes_uses_human_readable_units():
    assert format_bytes(0) == "0 B"
    assert format_bytes(1536) == "1.5 KB"
