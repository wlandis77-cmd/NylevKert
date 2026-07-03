from __future__ import annotations

import json
import shutil
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.curriculum_validation import validate_course_spine, validate_playable_course
from app.core.models import CurriculumValidationError, parse_course
from app.core.spine import parse_course_spine
from app.core.unit_packet_models import (
    UnitPacketImportOptions,
    UnitPacketImportReport,
    UnitPacketStats,
    UnitPacketValidationOptions,
    UnitPacketValidationReport,
)
from app.core.unit_packet_validation import (
    UnitPacketExtractionError,
    collect_unit_packet_stats,
    load_spine_data,
    load_unit_packet_file,
    validate_unit_packet,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CURRICULUM_PATH = ROOT / "curriculum" / "hungarian.json"
DEFAULT_SPINE_PATH = ROOT / "curriculum" / "spines" / "hungarian_spine.json"
DEFAULT_BACKUP_DIR = ROOT / "backups" / "curriculum"
DEFAULT_IMPORT_ERROR_LOG = ROOT / "diagnostics" / "last_import_error.log"
SECRET_FIELD_MARKERS = {
    "api_key",
    "apikey",
    "authorization",
    "bearer",
    "client_secret",
    "hf_token",
    "password",
    "refresh_token",
    "secret",
    "token",
}


class UnitPacketImportService:
    def __init__(
        self,
        *,
        curriculum_path: Path | str = DEFAULT_CURRICULUM_PATH,
        spine_path: Path | str = DEFAULT_SPINE_PATH,
        backup_dir: Path | str = DEFAULT_BACKUP_DIR,
        diagnostics_log_path: Path | str = DEFAULT_IMPORT_ERROR_LOG,
    ) -> None:
        self.curriculum_path = Path(curriculum_path)
        self.spine_path = Path(spine_path)
        self.backup_dir = Path(backup_dir)
        self.diagnostics_log_path = Path(diagnostics_log_path)

    def extract_packet_from_file(self, path: Path | str) -> dict[str, Any]:
        return load_unit_packet_file(path).packet

    def validate_packet(
        self,
        packet: dict[str, Any],
        strict: bool = False,
        allow_count_mismatch: bool = False,
    ) -> UnitPacketValidationReport:
        spine_data = load_spine_data(self.spine_path)
        return validate_unit_packet(
            packet,
            spine_data=spine_data,
            options=UnitPacketValidationOptions(
                strict=strict,
                allow_count_mismatch=allow_count_mismatch,
            ),
        )

    def validate_file(
        self,
        path: Path | str,
        options: UnitPacketImportOptions | None = None,
    ) -> UnitPacketImportReport:
        options = options or UnitPacketImportOptions()
        return self._run(path, replace(options, dry_run=True), validate_only=True)

    def dry_run_import(
        self,
        path: Path | str,
        options: UnitPacketImportOptions | None = None,
    ) -> UnitPacketImportReport:
        options = options or UnitPacketImportOptions()
        return self._run(path, replace(options, dry_run=True))

    def import_packet(
        self,
        path: Path | str,
        options: UnitPacketImportOptions | None = None,
    ) -> UnitPacketImportReport:
        options = options or UnitPacketImportOptions()
        return self._run(path, replace(options, dry_run=False))

    def _run(
        self,
        input_path: Path | str,
        options: UnitPacketImportOptions,
        *,
        validate_only: bool = False,
    ) -> UnitPacketImportReport:
        input_path = Path(input_path)
        try:
            load_result = load_unit_packet_file(input_path)
            packet = load_result.packet
            stats = collect_unit_packet_stats(packet)
        except (OSError, UnitPacketExtractionError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            report = _empty_report(
                input_path,
                options,
                errors=[str(exc)],
                message="Could not extract a unit packet from the selected file.",
            )
            self._log_failure(report)
            return report

        try:
            spine_data = load_spine_data(self.spine_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            validation_report = UnitPacketValidationReport(
                errors=[f"Could not load spine data: {exc}"],
                stats=stats,
                strict=options.strict,
            )
            report = _report_from_validation(
                input_path,
                options,
                validation_report,
                extracted_json=True,
                extracted_from_block=load_result.extracted_from_block,
                errors=validation_report.errors,
                message="Could not validate against the course roadmap.",
            )
            self._log_failure(report)
            return report

        validation_report = validate_unit_packet(
            packet,
            spine_data=spine_data,
            options=UnitPacketValidationOptions(
                strict=options.strict,
                allow_count_mismatch=options.allow_count_mismatch,
                allow_draft_incomplete=options.allow_draft_incomplete,
                allow_raw_audio_upload=options.allow_raw_audio_upload,
            ),
        )
        secret_errors = _find_secret_field_errors(packet)
        validation_errors = [*validation_report.errors, *secret_errors]
        validation_report = UnitPacketValidationReport(
            errors=validation_errors,
            warnings=validation_report.warnings,
            stats=validation_report.stats,
            strict=validation_report.strict,
        )
        if not validation_report.ok:
            report = _report_from_validation(
                input_path,
                options,
                validation_report,
                extracted_json=True,
                extracted_from_block=load_result.extracted_from_block,
                errors=validation_report.errors,
                message="Validation found issues to fix before import.",
            )
            self._log_failure(report)
            return report

        if validate_only:
            return _report_from_validation(
                input_path,
                options,
                validation_report,
                extracted_json=True,
                extracted_from_block=load_result.extracted_from_block,
                message="Validation passed. Review any warnings before running a dry run.",
            )

        try:
            curriculum_data = _read_json(self.curriculum_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            report = _report_from_validation(
                input_path,
                options,
                validation_report,
                extracted_json=True,
                extracted_from_block=load_result.extracted_from_block,
                errors=[f"Could not load playable curriculum: {exc}"],
                message="The playable curriculum could not be loaded.",
            )
            self._log_failure(report)
            return report

        updated_curriculum, update_errors = _updated_curriculum_data(curriculum_data, packet, options)
        updated_spine = _updated_spine_data(spine_data, packet) if options.update_spine_status else spine_data
        import_warnings = _validate_updated_course_data(updated_curriculum, updated_spine)
        import_errors = list(update_errors)
        blocking_validation = [
            warning.removeprefix("ERROR: ")
            for warning in import_warnings
            if warning.startswith("ERROR:")
        ]
        import_errors.extend(blocking_validation)
        import_warnings = [warning for warning in import_warnings if not warning.startswith("ERROR:")]

        if import_errors:
            report = _report_from_validation(
                input_path,
                options,
                validation_report,
                extracted_json=True,
                extracted_from_block=load_result.extracted_from_block,
                errors=import_errors,
                warnings=import_warnings,
                message="The import cannot proceed yet.",
            )
            self._log_failure(report)
            return report

        if options.dry_run:
            return _report_from_validation(
                input_path,
                options,
                validation_report,
                extracted_json=True,
                extracted_from_block=load_result.extracted_from_block,
                warnings=import_warnings,
                message="Dry run passed. No curriculum files were changed.",
            )

        backup_path: Path | None = None
        spine_backup_path: Path | None = None
        try:
            if options.create_backup:
                backup_path, spine_backup_path = self._create_backups(options.update_spine_status)
            _write_json(self.curriculum_path, updated_curriculum)
            if options.update_spine_status:
                _write_json(self.spine_path, updated_spine)
        except (OSError, ValueError) as exc:
            report = _report_from_validation(
                input_path,
                options,
                validation_report,
                extracted_json=True,
                extracted_from_block=load_result.extracted_from_block,
                errors=[f"Curriculum write failed: {exc}"],
                warnings=import_warnings,
                backup_path=str(backup_path) if backup_path else None,
                spine_backup_path=str(spine_backup_path) if spine_backup_path else None,
                message="Import failed before all changes could be written.",
            )
            self._log_failure(report)
            return report

        return _report_from_validation(
            input_path,
            options,
            validation_report,
            extracted_json=True,
            extracted_from_block=load_result.extracted_from_block,
            warnings=import_warnings,
            curriculum_written=True,
            spine_written=options.update_spine_status,
            backup_path=str(backup_path) if backup_path else None,
            spine_backup_path=str(spine_backup_path) if spine_backup_path else None,
            imported=True,
            message=f"Imported Unit {validation_report.stats.unit_number} into NyelvKert.",
        )

    def _create_backups(self, include_spine: bool) -> tuple[Path, Path | None]:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup_path = self.backup_dir / f"hungarian_{timestamp}.json"
        shutil.copy2(self.curriculum_path, backup_path)
        spine_backup_path = None
        if include_spine:
            spine_backup_path = self.backup_dir / f"hungarian_spine_{timestamp}.json"
            shutil.copy2(self.spine_path, spine_backup_path)
        return backup_path, spine_backup_path

    def _log_failure(self, report: UnitPacketImportReport) -> None:
        if report.ok:
            return
        try:
            self.diagnostics_log_path.parent.mkdir(parents=True, exist_ok=True)
            lines = [
                "NyelvKert Unit Packet Import Error",
                f"Input path: {report.input_path}",
                f"Message: {report.message}",
                "",
                "Errors:",
                *[f"- {_sanitize_log_line(error)}" for error in report.errors],
                "",
                "Warnings:",
                *[f"- {_sanitize_log_line(warning)}" for warning in report.warnings],
            ]
            self.diagnostics_log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except Exception:
            pass


def import_unit_packet(
    input_path: Path | str,
    *,
    curriculum_path: Path | str = DEFAULT_CURRICULUM_PATH,
    spine_path: Path | str = DEFAULT_SPINE_PATH,
    backup_dir: Path | str = DEFAULT_BACKUP_DIR,
    options: UnitPacketImportOptions | None = None,
) -> UnitPacketImportReport:
    service = UnitPacketImportService(
        curriculum_path=curriculum_path,
        spine_path=spine_path,
        backup_dir=backup_dir,
    )
    options = options or UnitPacketImportOptions()
    if options.dry_run:
        return service.dry_run_import(input_path, options)
    return service.import_packet(input_path, options)


def _report_from_validation(
    input_path: Path,
    options: UnitPacketImportOptions,
    validation_report: UnitPacketValidationReport,
    *,
    extracted_json: bool,
    extracted_from_block: bool,
    errors: list[str] | None = None,
    warnings: list[str] | None = None,
    curriculum_written: bool = False,
    spine_written: bool = False,
    backup_path: str | None = None,
    spine_backup_path: str | None = None,
    imported: bool = False,
    message: str = "",
) -> UnitPacketImportReport:
    stats = validation_report.stats
    all_warnings = [*validation_report.warnings, *(warnings or [])]
    return UnitPacketImportReport(
        input_path=str(input_path),
        extracted_json=extracted_json,
        unit_id=stats.unit_id,
        unit_number=stats.unit_number,
        title_hu=stats.title_hu or stats.title,
        title_en=stats.title_en,
        cefr_level=stats.cefr_level,
        status=stats.status,
        target_lemma_count=stats.target_lemma_count,
        actual_lemma_count=stats.actual_target_lemma_count,
        reading_count=stats.reading_count,
        listening_count=stats.listening_count,
        writing_prompt_count=stats.writing_prompt_count,
        speaking_prompt_count=stats.speaking_prompt_count,
        mini_quiz_count=stats.mini_quiz_count,
        unit_test_question_count=stats.unit_test_question_count,
        spine_match=_spine_match(validation_report),
        errors=errors or [],
        warnings=all_warnings,
        dry_run=options.dry_run,
        curriculum_written=curriculum_written,
        backup_path=backup_path,
        imported=imported,
        message=message,
        validation_report=validation_report,
        spine_written=spine_written,
        spine_backup_path=spine_backup_path,
        extracted_from_block=extracted_from_block,
    )


def _empty_report(
    input_path: Path,
    options: UnitPacketImportOptions,
    *,
    errors: list[str],
    warnings: list[str] | None = None,
    message: str = "",
) -> UnitPacketImportReport:
    validation_report = UnitPacketValidationReport(errors=errors, strict=options.strict)
    return UnitPacketImportReport(
        input_path=str(input_path),
        errors=errors,
        warnings=warnings or [],
        dry_run=options.dry_run,
        message=message,
        validation_report=validation_report,
    )


def _updated_curriculum_data(
    curriculum_data: dict[str, Any],
    packet: dict[str, Any],
    options: UnitPacketImportOptions,
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    units = curriculum_data.get("units")
    if not isinstance(units, list):
        return curriculum_data, ["Playable curriculum does not contain a units list."]

    packet_id = str(packet.get("id", ""))
    packet_number = int(packet.get("unit_number", packet.get("number", 0)) or 0)
    matching_indexes = [
        index
        for index, unit in enumerate(units)
        if isinstance(unit, dict)
        and (unit.get("id") == packet_id or int(unit.get("unit_number", unit.get("number", 0)) or 0) == packet_number)
    ]
    if len(matching_indexes) > 1:
        errors.append(f"Refusing import because multiple existing units match {packet_id}.")
        return curriculum_data, errors
    if matching_indexes:
        if not options.allow_overwrite:
            errors.append(f"Refusing to overwrite existing unit {packet_id}; pass --allow-overwrite to update it.")
            return curriculum_data, errors

    updated = deepcopy(curriculum_data)
    updated_units = list(updated["units"])
    if matching_indexes:
        updated_units[matching_indexes[0]] = packet
    else:
        updated_units.append(packet)
    updated_units.sort(key=lambda unit: int(unit.get("unit_number", unit.get("number", 0)) or 0))
    updated["units"] = updated_units
    return updated, errors


def _updated_spine_data(spine_data: dict[str, Any], packet: dict[str, Any]) -> dict[str, Any]:
    updated = deepcopy(spine_data)
    unit_number = int(packet.get("unit_number", packet.get("number", 0)) or 0)
    units = updated.get("units", [])
    if not isinstance(units, list):
        return updated
    for spine_unit in units:
        if isinstance(spine_unit, dict) and int(spine_unit.get("unit_number", 0) or 0) == unit_number:
            spine_unit["status"] = "draft_playable"
            spine_unit["content_completeness"] = {
                "vocabulary": True,
                "grammar": True,
                "reading": True,
                "listening": True,
                "writing": True,
                "speaking": True,
                "quiz": True,
                "unit_test": True,
            }
            spine_unit["notes"] = "Draft playable user-curated content exists in curriculum/hungarian.json."
            break
    return updated


def _validate_updated_course_data(curriculum_data: dict[str, Any], spine_data: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    try:
        course = parse_course(curriculum_data)
    except CurriculumValidationError as exc:
        return [f"ERROR: Updated playable curriculum does not parse: {exc}"]
    report = validate_playable_course(course)
    warnings.extend(report.warnings)
    if report.errors:
        return [f"ERROR: Updated playable curriculum validation failed: {'; '.join(report.errors)}", *warnings]

    try:
        spine = parse_course_spine(spine_data)
    except CurriculumValidationError as exc:
        return [f"ERROR: Updated course spine does not parse: {exc}", *warnings]
    spine_report = validate_course_spine(spine)
    warnings.extend(spine_report.warnings)
    if spine_report.errors:
        return [f"ERROR: Updated course spine validation failed: {'; '.join(spine_report.errors)}", *warnings]
    return warnings


def _read_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    temp_path = path.with_name(f".{path.name}.tmp")
    temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp_path.replace(path)


def _spine_match(report: UnitPacketValidationReport) -> bool:
    spine_markers = (
        "Spine alignment",
        "CEFR level",
        "grammar_concepts",
        "functional_vocabulary_frame",
    )
    messages = [*report.errors, *report.warnings]
    return not any(any(marker in message for marker in spine_markers) for message in messages)


def _find_secret_field_errors(packet: dict[str, Any]) -> list[str]:
    matches: list[str] = []
    _collect_secret_fields(packet, "$", matches)
    return [f"Unit packet contains a secret-like field name at {path}; remove secrets before importing." for path in matches]


def _collect_secret_fields(value: Any, path: str, matches: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = str(key).strip().lower()
            if lowered in SECRET_FIELD_MARKERS or any(marker in lowered for marker in {"api_key", "access_token", "refresh_token"}):
                matches.append(f"{path}.{key}")
            _collect_secret_fields(child, f"{path}.{key}", matches)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _collect_secret_fields(child, f"{path}[{index}]", matches)


def _sanitize_log_line(text: str) -> str:
    lowered = text.lower()
    secret_markers = ["api_key", "apikey", "authorization", "bearer ", "local_secrets", "password"]
    if any(marker in lowered for marker in secret_markers):
        return "[redacted line that may contain a secret]"
    return text
