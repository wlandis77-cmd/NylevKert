from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.unit_packet_importer import UnitPacketImportService
from app.core.unit_packet_models import UnitPacketImportOptions


def _configure_utf8_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_output()
    parser = argparse.ArgumentParser(description="Import one validated NyelvKert unit packet.")
    parser.add_argument("packet_file", help="Path to a JSON, text, or Markdown unit packet file.")
    parser.add_argument("--dry-run", action="store_true", help="Validate and preview the import without writing files.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as import-blocking failures.")
    parser.add_argument("--allow-overwrite", action="store_true", help="Allow updating an existing unit.")
    parser.add_argument("--allow-count-mismatch", action="store_true", help="Downgrade target lemma count mismatches to warnings.")
    parser.add_argument("--allow-draft-incomplete", action="store_true", help="Allow incomplete draft packets for author review.")
    parser.add_argument("--allow-raw-audio-upload", action="store_true", help="Allow speaking prompts to request raw audio upload.")
    args = parser.parse_args(argv)

    service = UnitPacketImportService()
    options = UnitPacketImportOptions(
        dry_run=args.dry_run,
        strict=args.strict,
        allow_overwrite=args.allow_overwrite,
        allow_count_mismatch=args.allow_count_mismatch,
        allow_draft_incomplete=args.allow_draft_incomplete,
        allow_raw_audio_upload=args.allow_raw_audio_upload,
    )
    if args.dry_run:
        report = service.dry_run_import(Path(args.packet_file), options)
    else:
        report = service.import_packet(Path(args.packet_file), options)
    print_import_report(report)
    return 0 if report.ok else 1


def print_import_report(report) -> None:
    print("========================================")
    print("NyelvKert Unit Packet Import")
    print("========================================")
    print(f"Input file: {report.input_file}")
    print(f"Extracted NYELVKERT_IMPORT_JSON block: {'yes' if report.extracted_from_block else 'no'}")
    print(f"Unit id: {report.unit_id}")
    print(f"Unit number: {report.unit_number}")
    print(f"Hungarian title: {report.title_hu}")
    print(f"English title: {report.title_en}")
    print(f"CEFR level: {report.cefr_level}")
    print(f"Status: {report.status}")
    print(f"Target lemma count: {report.target_lemma_count}")
    print(f"Actual target lemma count: {report.actual_lemma_count}")
    print(f"Reading count: {report.reading_count}")
    print(f"Listening count: {report.listening_count}")
    print(f"Writing prompt count: {report.writing_prompt_count}")
    print(f"Speaking prompt count: {report.speaking_prompt_count}")
    print(f"Mini quiz count: {report.mini_quiz_count}")
    print(f"Unit test question count: {report.unit_test_question_count}")
    print(f"Spine match: {'yes' if report.spine_match else 'no'}")
    print(f"Dry run: {'yes' if report.dry_run else 'no'}")
    print(f"Curriculum written: {'yes' if report.curriculum_written else 'no'}")
    print(f"Spine written: {'yes' if report.spine_written else 'no'}")
    print(f"Backup path: {report.backup_path or 'not written'}")
    if report.spine_backup_path:
        print(f"Spine backup path: {report.spine_backup_path}")
    if report.message:
        print(f"Message: {report.message}")
    print("")
    _print_list("Errors", report.errors)
    _print_list("Warnings", report.warnings)
    if report.validation_report.strict and report.validation_report.warnings:
        print("Strict mode: warnings are blocking.")
    print("")
    print(f"Import result: {'PASS' if report.ok else 'FAIL'}")


def _print_list(title: str, items: list[str]) -> None:
    print(f"{title}:")
    if not items:
        print("  none")
        return
    for item in items:
        print(f"  - {item}")


if __name__ == "__main__":
    raise SystemExit(main())
