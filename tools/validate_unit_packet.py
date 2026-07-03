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
    parser = argparse.ArgumentParser(description="Validate a NyelvKert unit packet.")
    parser.add_argument("packet_file", help="Path to a JSON, text, or Markdown unit packet file.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as validation failures.")
    parser.add_argument("--allow-count-mismatch", action="store_true", help="Downgrade target lemma count mismatches to warnings.")
    parser.add_argument("--allow-draft-incomplete", action="store_true", help="Allow incomplete draft packets for author review.")
    parser.add_argument("--allow-raw-audio-upload", action="store_true", help="Allow speaking prompts to request raw audio upload.")
    args = parser.parse_args(argv)

    packet_path = Path(args.packet_file)
    service = UnitPacketImportService()
    import_report = service.validate_file(
        packet_path,
        options=UnitPacketImportOptions(
            strict=args.strict,
            allow_count_mismatch=args.allow_count_mismatch,
            allow_draft_incomplete=args.allow_draft_incomplete,
            allow_raw_audio_upload=args.allow_raw_audio_upload,
        ),
    )
    print_validation_report(
        packet_path,
        import_report.validation_report,
        extracted_from_block=import_report.extracted_from_block,
    )
    if import_report.message and not import_report.validation_report.ok:
        print(import_report.message)
    return 0 if import_report.ok else 1


def print_validation_report(packet_path: Path, report, *, extracted_from_block: bool) -> None:
    stats = report.stats
    print("========================================")
    print("NyelvKert Unit Packet Validation")
    print("========================================")
    print(f"Input file: {packet_path}")
    print(f"Extracted NYELVKERT_IMPORT_JSON block: {'yes' if extracted_from_block else 'no'}")
    print(f"Unit id: {stats.unit_id}")
    print(f"Unit number: {stats.unit_number}")
    print(f"Unit title: {stats.title}")
    print(f"CEFR level: {stats.cefr_level}")
    print(f"Target lemma count: {stats.target_lemma_count}")
    print(f"Actual target lemma count: {stats.actual_target_lemma_count}")
    print(f"Reading count: {stats.reading_count}")
    print(f"Listening count: {stats.listening_count}")
    print(f"Writing prompt count: {stats.writing_prompt_count}")
    print(f"Speaking prompt count: {stats.speaking_prompt_count}")
    print(f"Mini quiz count: {stats.mini_quiz_count}")
    print(f"Unit test question count: {stats.unit_test_question_count}")
    print("")
    _print_list("Errors", report.errors)
    _print_list("Warnings", report.warnings)
    if report.strict and report.warnings:
        print("Strict mode: warnings are blocking.")
    print("")
    print(f"Validation result: {'PASS' if report.ok else 'FAIL'}")


def _print_list(title: str, items: list[str]) -> None:
    print(f"{title}:")
    if not items:
        print("  none")
        return
    for item in items:
        print(f"  - {item}")


if __name__ == "__main__":
    raise SystemExit(main())
