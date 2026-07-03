from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class UnitPacketValidationOptions:
    strict: bool = False
    allow_count_mismatch: bool = False
    allow_draft_incomplete: bool = False
    allow_raw_audio_upload: bool = False


@dataclass(frozen=True)
class UnitPacketStats:
    unit_id: str = ""
    unit_number: int = 0
    title: str = ""
    title_hu: str = ""
    title_en: str = ""
    cefr_level: str = ""
    status: str = ""
    target_lemma_count: int = 0
    actual_target_lemma_count: int = 0
    reading_count: int = 0
    listening_count: int = 0
    writing_prompt_count: int = 0
    speaking_prompt_count: int = 0
    mini_quiz_count: int = 0
    unit_test_question_count: int = 0


@dataclass(frozen=True)
class UnitPacketValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: UnitPacketStats = field(default_factory=UnitPacketStats)
    strict: bool = False

    @property
    def ok(self) -> bool:
        if self.errors:
            return False
        return not (self.strict and self.warnings)

    @property
    def blocking_issue_count(self) -> int:
        return len(self.errors) + (len(self.warnings) if self.strict else 0)


@dataclass(frozen=True)
class UnitPacketLoadResult:
    packet: dict
    extracted_from_block: bool


@dataclass(frozen=True)
class UnitPacketImportOptions:
    dry_run: bool = False
    strict: bool = False
    allow_overwrite: bool = False
    allow_count_mismatch: bool = False
    update_spine_status: bool = True
    create_backup: bool = True
    allow_draft_incomplete: bool = False
    allow_raw_audio_upload: bool = False


@dataclass(frozen=True)
class UnitPacketImportReport:
    input_path: str = ""
    extracted_json: bool = False
    unit_id: str = ""
    unit_number: int = 0
    title_hu: str = ""
    title_en: str = ""
    cefr_level: str = ""
    status: str = ""
    target_lemma_count: int = 0
    actual_lemma_count: int = 0
    reading_count: int = 0
    listening_count: int = 0
    writing_prompt_count: int = 0
    speaking_prompt_count: int = 0
    mini_quiz_count: int = 0
    unit_test_question_count: int = 0
    spine_match: bool = False
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dry_run: bool = False
    curriculum_written: bool = False
    backup_path: str | None = None
    imported: bool = False
    message: str = ""
    validation_report: UnitPacketValidationReport = field(default_factory=UnitPacketValidationReport)
    spine_written: bool = False
    spine_backup_path: str | None = None
    extracted_from_block: bool = False

    @property
    def ok(self) -> bool:
        return not self.errors and self.validation_report.ok

    @property
    def input_file(self) -> str:
        return self.input_path
