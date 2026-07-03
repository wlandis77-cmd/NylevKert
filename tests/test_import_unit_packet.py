from __future__ import annotations

import json
from pathlib import Path

from app.core.curriculum_loader import CurriculumLoader
from app.core.unit_packet_importer import UnitPacketImportService, import_unit_packet
from app.core.unit_packet_models import UnitPacketImportOptions, UnitPacketImportReport, UnitPacketValidationReport
from main import main
from tests.unit_packet_helpers import copy_curriculum_files, make_valid_packet, write_packet_file


def remove_unit_from_temp_curriculum(curriculum_path: Path, unit_number: int = 168) -> int:
    data = json.loads(curriculum_path.read_text(encoding="utf-8"))
    data["units"] = [unit for unit in data["units"] if unit["unit_number"] != unit_number]
    curriculum_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return unit_number


def test_service_extracts_json_from_raw_json(tmp_path):
    packet_path = write_packet_file(tmp_path, make_valid_packet(), markdown=False)
    service = UnitPacketImportService()

    packet = service.extract_packet_from_file(packet_path)

    assert packet["id"] == "unit_003"
    assert packet["unit_number"] == 3


def test_service_extracts_json_from_import_block(tmp_path):
    packet_path = write_packet_file(tmp_path, make_valid_packet(), markdown=True)
    service = UnitPacketImportService()

    packet = service.extract_packet_from_file(packet_path)

    assert packet["id"] == "unit_003"
    assert packet["unit_number"] == 3


def test_validation_report_contains_unit_preview_metadata():
    service = UnitPacketImportService()

    report = service.validate_packet(make_valid_packet())

    assert report.ok, report.errors
    assert report.stats.unit_id == "unit_003"
    assert report.stats.unit_number == 3
    assert report.stats.title_hu == "Test Packet Unit"
    assert report.stats.cefr_level == "A1"
    assert report.stats.actual_target_lemma_count == 43


def test_packet_for_existing_unit_1_can_be_overwritten(tmp_path):
    curriculum_path, spine_path, backup_dir = copy_curriculum_files(tmp_path)
    packet_path = write_packet_file(tmp_path, make_valid_packet(unit_number=1))
    service = UnitPacketImportService(
        curriculum_path=curriculum_path,
        spine_path=spine_path,
        backup_dir=backup_dir,
        diagnostics_log_path=tmp_path / "last_import_error.log",
    )

    report = service.import_packet(
        packet_path,
        options=UnitPacketImportOptions(allow_overwrite=True),
    )

    assert report.ok, [*report.validation_report.errors, *report.errors]
    data = json.loads(curriculum_path.read_text(encoding="utf-8"))
    matching_units = [unit for unit in data["units"] if unit["unit_number"] == 1]
    assert len(matching_units) == 1
    assert matching_units[0]["title"] == "Test Packet Unit"


def test_import_refuses_existing_unit_without_overwrite(tmp_path):
    curriculum_path, spine_path, backup_dir = copy_curriculum_files(tmp_path)
    unit_number = remove_unit_from_temp_curriculum(curriculum_path)
    packet_path = write_packet_file(tmp_path, make_valid_packet(unit_number=unit_number))
    service = UnitPacketImportService(
        curriculum_path=curriculum_path,
        spine_path=spine_path,
        backup_dir=backup_dir,
        diagnostics_log_path=tmp_path / "last_import_error.log",
    )

    first_report = service.import_packet(packet_path)
    second_report = service.import_packet(packet_path)

    assert first_report.ok, [*first_report.validation_report.errors, *first_report.errors]
    assert not second_report.ok
    assert any("Refusing to overwrite existing unit" in error for error in second_report.errors)


def test_import_allows_existing_unit_with_overwrite(tmp_path):
    curriculum_path, spine_path, backup_dir = copy_curriculum_files(tmp_path)
    unit_number = remove_unit_from_temp_curriculum(curriculum_path)
    first_packet = make_valid_packet(unit_number=unit_number)
    first_packet_path = write_packet_file(tmp_path, first_packet)
    service = UnitPacketImportService(
        curriculum_path=curriculum_path,
        spine_path=spine_path,
        backup_dir=backup_dir,
        diagnostics_log_path=tmp_path / "last_import_error.log",
    )

    first_report = service.import_packet(first_packet_path)
    updated_packet = make_valid_packet(unit_number=unit_number)
    updated_packet["title"] = "Updated Test Packet Unit"
    updated_packet["title_hu"] = "Updated Test Packet Unit"
    updated_packet["title_en"] = "Updated Test Packet Unit"
    updated_packet_path = tmp_path / "packet_updated.md"
    updated_packet_path.write_text(
        "NYELVKERT_IMPORT_JSON\n\n```json\n"
        + json.dumps(updated_packet, ensure_ascii=False, indent=2)
        + "\n```\n",
        encoding="utf-8",
    )

    second_report = service.import_packet(
        updated_packet_path,
        options=UnitPacketImportOptions(allow_overwrite=True),
    )

    assert first_report.ok, [*first_report.validation_report.errors, *first_report.errors]
    assert second_report.ok, [*second_report.validation_report.errors, *second_report.errors]
    data = json.loads(curriculum_path.read_text(encoding="utf-8"))
    matching_units = [unit for unit in data["units"] if unit["unit_number"] == unit_number]
    assert len(matching_units) == 1
    assert matching_units[0]["title"] == "Updated Test Packet Unit"


def test_dry_run_import_does_not_modify_curriculum(tmp_path):
    curriculum_path, spine_path, backup_dir = copy_curriculum_files(tmp_path)
    original_spine = spine_path.read_text(encoding="utf-8")
    unit_number = remove_unit_from_temp_curriculum(curriculum_path)
    original_curriculum = curriculum_path.read_text(encoding="utf-8")
    packet_path = write_packet_file(tmp_path, make_valid_packet(unit_number=unit_number))

    report = import_unit_packet(
        packet_path,
        curriculum_path=curriculum_path,
        spine_path=spine_path,
        backup_dir=backup_dir,
        options=UnitPacketImportOptions(dry_run=True),
    )

    assert report.ok, [*report.validation_report.errors, *report.errors]
    assert not report.curriculum_written
    assert curriculum_path.read_text(encoding="utf-8") == original_curriculum
    assert spine_path.read_text(encoding="utf-8") == original_spine
    assert not backup_dir.exists()


def test_import_creates_backup_before_writing(tmp_path):
    curriculum_path, spine_path, backup_dir = copy_curriculum_files(tmp_path)
    unit_number = remove_unit_from_temp_curriculum(curriculum_path)
    original_curriculum = curriculum_path.read_text(encoding="utf-8")
    packet_path = write_packet_file(tmp_path, make_valid_packet(unit_number=unit_number))

    report = import_unit_packet(
        packet_path,
        curriculum_path=curriculum_path,
        spine_path=spine_path,
        backup_dir=backup_dir,
    )

    assert report.ok, [*report.validation_report.errors, *report.errors]
    assert report.curriculum_written
    assert report.backup_path
    assert report.spine_backup_path
    assert json.loads(open(report.backup_path, encoding="utf-8").read()) == json.loads(original_curriculum)


def test_imported_unit_is_sorted_by_unit_number(tmp_path):
    curriculum_path, spine_path, backup_dir = copy_curriculum_files(tmp_path)
    unit_number = remove_unit_from_temp_curriculum(curriculum_path)
    packet_path = write_packet_file(tmp_path, make_valid_packet(unit_number=unit_number))

    report = import_unit_packet(
        packet_path,
        curriculum_path=curriculum_path,
        spine_path=spine_path,
        backup_dir=backup_dir,
    )

    assert report.ok, [*report.validation_report.errors, *report.errors]
    data = json.loads(curriculum_path.read_text(encoding="utf-8"))
    unit_numbers = [unit["unit_number"] for unit in data["units"]]
    assert unit_number in unit_numbers
    assert unit_numbers == sorted(unit_numbers)


def test_existing_playable_units_still_load_after_importer_changes():
    course = CurriculumLoader("curriculum").load("hungarian")

    assert [unit.number for unit in course.units[:2]] == [1, 2]
    assert [unit.status for unit in course.units[:2]] == ["draft_playable", "draft_playable"]


def test_smoke_test_still_passes_after_importer_changes():
    assert main(["--smoke-test"]) == 0


def test_import_cli_uses_shared_service(monkeypatch):
    import tools.import_unit_packet as cli

    calls: list[tuple[str, Path]] = []

    class FakeService:
        def dry_run_import(self, path, options):
            calls.append(("dry", Path(path)))
            return UnitPacketImportReport(
                input_path=str(path),
                dry_run=True,
                validation_report=UnitPacketValidationReport(),
                message="fake dry run",
            )

        def import_packet(self, path, options):
            calls.append(("import", Path(path)))
            return UnitPacketImportReport(
                input_path=str(path),
                validation_report=UnitPacketValidationReport(),
                message="fake import",
            )

    monkeypatch.setattr(cli, "UnitPacketImportService", FakeService)

    assert cli.main(["packet.md", "--dry-run"]) == 0
    assert calls == [("dry", Path("packet.md"))]


def test_validate_cli_uses_shared_service(monkeypatch):
    import tools.validate_unit_packet as cli

    calls: list[Path] = []

    class FakeService:
        def validate_file(self, path, options):
            calls.append(Path(path))
            return UnitPacketImportReport(
                input_path=str(path),
                extracted_json=True,
                unit_id="unit_003",
                unit_number=3,
                title_hu="Test",
                cefr_level="A1",
                validation_report=UnitPacketValidationReport(),
                message="fake validation",
            )

    monkeypatch.setattr(cli, "UnitPacketImportService", FakeService)

    assert cli.main(["packet.md"]) == 0
    assert calls == [Path("packet.md")]


def test_import_view_can_be_imported_and_constructed_when_tk_is_available(tmp_path):
    import pytest
    import customtkinter as ctk

    from app.gui.import_view import ImportUnitView

    try:
        root = ctk.CTk()
        root.withdraw()
    except Exception as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    class DummyApp:
        root_dir = tmp_path

        def show_unit_data(self):
            return None

    try:
        view = ImportUnitView(root, DummyApp(), service=UnitPacketImportService())
        assert view.winfo_exists()
        assert view._default_options(dry_run=True).allow_overwrite is True
    finally:
        root.destroy()
