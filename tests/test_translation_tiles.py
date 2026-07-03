from __future__ import annotations

from html import escape
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from app.core.curriculum_loader import CurriculumLoader
from app.core.progress_service import ProgressService
from app.core.translation_tiles import (
    TranslationTileService,
    TranslationTileWorkbookError,
    grade_translation_text_prompt,
    grade_translation_tile_prompt,
    load_translation_tile_workbook,
)
from app.storage.database import Database


PROMPT_HEADERS = [
    "prompt_id",
    "unit_id",
    "unit_number",
    "cefr_level",
    "exercise_type",
    "source_language",
    "target_language",
    "english_prompt",
    "target_grammar",
    "required_vocabulary_hu",
    "tile_set_id",
    "difficulty",
    "status",
    "notes",
]
ANSWER_HEADERS = [
    "prompt_id",
    "answer_id",
    "accepted_answer_hu",
    "tile_sequence_hu",
    "is_primary",
    "notes",
]
TILE_HEADERS = [
    "tile_set_id",
    "tile_text_hu",
    "tile_type",
    "is_required",
    "sort_order",
    "notes",
]


def workbook_rows() -> dict[str, list[list[str]]]:
    return {
        "Prompts": [
            PROMPT_HEADERS,
            [
                "translation_u001_001",
                "unit_001",
                "1",
                "A1",
                "sentence_builder",
                "en",
                "hu",
                "I see a house.",
                "indefinite verb + object",
                "lát; egy; ház",
                "tiles_u001_001",
                "4/4",
                "ready",
                "Use the visible tiles.",
            ],
            [
                "translation_u001_002",
                "unit_001",
                "1",
                "A1",
                "sentence_builder",
                "en",
                "hu",
                "Hi!",
                "informal greeting",
                "szia",
                "tiles_u001_002",
                "4/4",
                "ready",
                "",
            ],
            [
                "translation_u001_draft",
                "unit_001",
                "1",
                "A1",
                "sentence_builder",
                "en",
                "hu",
                "Draft prompt.",
                "",
                "",
                "tiles_u001_draft",
                "4/4",
                "draft",
                "",
            ],
        ],
        "Accepted Answers": [
            ANSWER_HEADERS,
            [
                "translation_u001_001",
                "answer_001",
                "Látok egy házat.",
                "Látok|egy|házat.",
                "1",
                "Primary answer.",
            ],
            [
                "translation_u001_001",
                "answer_002",
                "Látok házat egy.",
                "Látok|házat.|egy",
                "0",
                "Alternative answer.",
            ],
            [
                "translation_u001_002",
                "answer_001",
                "Szia!",
                "Szia!",
                "1",
                "",
            ],
        ],
        "Tile Bank": [
            TILE_HEADERS,
            ["tiles_u001_001", "Látok", "target", "1", "1", ""],
            ["tiles_u001_001", "egy", "target", "1", "2", ""],
            ["tiles_u001_001", "házat.", "target", "1", "3", ""],
            ["tiles_u001_001", "Egy", "optional", "0", "4", ""],
            ["tiles_u001_001", "házat", "optional", "0", "5", ""],
            ["tiles_u001_001", "látok.", "optional", "0", "6", ""],
            ["tiles_u001_001", "kutyát", "distractor", "0", "7", ""],
            ["tiles_u001_002", "Szia!", "target", "1", "1", ""],
            ["tiles_u001_002", "viszlát", "distractor", "0", "2", ""],
        ],
    }


def write_xlsx(path: Path, sheets: dict[str, list[list[str]]]) -> Path:
    sheet_names = list(sheets)
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
</Types>""",
        )
        archive.writestr(
            "_rels/.rels",
            """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>""",
        )
        sheet_entries = "\n".join(
            f'<sheet name="{escape(name)}" sheetId="{index}" r:id="rId{index}"/>'
            for index, name in enumerate(sheet_names, start=1)
        )
        archive.writestr(
            "xl/workbook.xml",
            f"""<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>{sheet_entries}</sheets>
</workbook>""",
        )
        rel_entries = "\n".join(
            f'<Relationship Id="rId{index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{index}.xml"/>'
            for index in range(1, len(sheet_names) + 1)
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            f"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  {rel_entries}
</Relationships>""",
        )
        for index, name in enumerate(sheet_names, start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", sheet_xml(sheets[name]))
    return path


def sheet_xml(rows: list[list[str]]) -> str:
    row_xml = []
    for row_index, row in enumerate(rows, start=1):
        cells = []
        for column_index, value in enumerate(row, start=1):
            ref = f"{column_name(column_index)}{row_index}"
            cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>')
        row_xml.append(f'<row r="{row_index}">{"".join(cells)}</row>')
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>{''.join(row_xml)}</sheetData>
</worksheet>"""


def column_name(index: int) -> str:
    name = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def make_workbook(tmp_path: Path, rows: dict[str, list[list[str]]] | None = None) -> Path:
    return write_xlsx(tmp_path / "translation_tiles.xlsx", rows or workbook_rows())


def test_loads_and_joins_translation_tile_workbook(tmp_path):
    workbook = load_translation_tile_workbook(make_workbook(tmp_path))

    assert workbook.prompt_count == 2
    first = workbook.prompts[0]
    assert first.prompt_id == "translation_u001_001"
    assert len(first.accepted_answers) == 2
    assert len(first.tile_bank) == 7
    assert first.accepted_answers[0].tile_sequence_hu == ["Látok", "egy", "házat."]
    assert first.tile_bank[2].tile_text_hu == "házat."
    assert workbook.skipped_prompt_count == 1
    assert any("guessing is harder" in warning for warning in workbook.warnings)


def test_curriculum_loader_can_load_translation_tile_workbook(tmp_path):
    workbook = CurriculumLoader("curriculum").load_translation_tiles(make_workbook(tmp_path))

    assert workbook.prompts[0].english_prompt == "I see a house."


def test_loader_rejects_prompt_missing_prompt_id(tmp_path):
    rows = workbook_rows()
    rows["Prompts"][1][0] = ""

    with pytest.raises(TranslationTileWorkbookError) as exc_info:
        load_translation_tile_workbook(make_workbook(tmp_path, rows))

    assert any("prompt_id is required" in error for error in exc_info.value.errors)


def test_loader_rejects_missing_accepted_answers(tmp_path):
    rows = workbook_rows()
    rows["Accepted Answers"] = [ANSWER_HEADERS]

    with pytest.raises(TranslationTileWorkbookError) as exc_info:
        load_translation_tile_workbook(make_workbook(tmp_path, rows))

    assert any("at least one accepted answer" in error for error in exc_info.value.errors)


def test_loader_rejects_missing_tile_bank_entries(tmp_path):
    rows = workbook_rows()
    rows["Tile Bank"] = [TILE_HEADERS]

    with pytest.raises(TranslationTileWorkbookError) as exc_info:
        load_translation_tile_workbook(make_workbook(tmp_path, rows))

    assert any("tile bank rows are required" in error for error in exc_info.value.errors)


def test_loader_accepts_b2_four_of_four_prompt_shape(tmp_path):
    rows = {
        "Prompts": [
            PROMPT_HEADERS,
            [
                "translation_b2_1700",
                "b2_bank_170",
                "170",
                "B2",
                "sentence_builder",
                "en",
                "hu",
                "We would have helped Kata if they had asked us earlier.",
                "counterfactual conditional",
                "segít; volna; korábban",
                "tiles_b2_1700",
                "4/4",
                "ready",
                "B2 4/4 local tile prompt.",
            ],
        ],
        "Accepted Answers": [
            ANSWER_HEADERS,
            [
                "translation_b2_1700",
                "answer_001",
                "Segítettünk volna Katának, ha korábban megkérdezett volna minket.",
                "Segítettünk|volna|Katának,|ha|korábban|megkérdezett|volna|minket.",
                "1",
                "",
            ],
        ],
        "Tile Bank": [
            TILE_HEADERS,
            ["tiles_b2_1700", "Segítettünk", "target", "1", "1", ""],
            ["tiles_b2_1700", "volna", "target", "1", "2", ""],
            ["tiles_b2_1700", "Katának,", "target", "1", "3", ""],
            ["tiles_b2_1700", "ha", "target", "1", "4", ""],
            ["tiles_b2_1700", "korábban", "target", "1", "5", ""],
            ["tiles_b2_1700", "megkérdezett", "target", "1", "6", ""],
            ["tiles_b2_1700", "volna", "target", "1", "7", ""],
            ["tiles_b2_1700", "minket.", "target", "1", "8", ""],
        ],
    }

    workbook = load_translation_tile_workbook(make_workbook(tmp_path, rows))

    prompt = workbook.prompts[0]
    assert prompt.prompt_id == "translation_b2_1700"
    assert prompt.cefr_level == "B2"
    assert prompt.difficulty == "4/4"
    assert prompt.unit_number == 170


def test_import_updates_matching_prompts_without_deleting_unrelated_tiles(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "tiles.sqlite3")
    service = TranslationTileService(db, course.course_id)
    service.import_workbook(make_workbook(tmp_path))

    rows = workbook_rows()
    rows["Prompts"] = [PROMPT_HEADERS, rows["Prompts"][1]]
    rows["Prompts"][1][7] = "I see one house."
    rows["Accepted Answers"] = [ANSWER_HEADERS, rows["Accepted Answers"][1]]
    rows["Tile Bank"] = [TILE_HEADERS, *rows["Tile Bank"][1:8]]
    service.import_workbook(write_xlsx(tmp_path / "translation_tiles_update.xlsx", rows))

    updated = service.get_prompt("translation_u001_001")
    untouched = service.get_prompt("translation_u001_002")

    assert updated is not None
    assert updated.english_prompt == "I see one house."
    assert untouched is not None
    assert untouched.english_prompt == "Hi!"


def test_service_lists_all_ready_translation_tile_prompts(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    db = Database(tmp_path / "tiles.sqlite3")
    service = TranslationTileService(db, course.course_id)
    service.import_workbook(make_workbook(tmp_path))

    prompts = service.list_ready_prompts()

    assert [prompt.prompt_id for prompt in prompts] == ["translation_u001_001", "translation_u001_002"]


def test_exact_accepted_tile_sequence_passes(tmp_path):
    prompt = load_translation_tile_workbook(make_workbook(tmp_path)).prompts[0]

    result = grade_translation_tile_prompt(prompt, ["Látok", "egy", "házat."])

    assert result.is_correct is True


def test_exact_accepted_typed_answer_passes(tmp_path):
    prompt = load_translation_tile_workbook(make_workbook(tmp_path)).prompts[0]
    answer = prompt.accepted_answers[0].accepted_answer_hu

    result = grade_translation_text_prompt(prompt, answer)

    assert result.is_correct is True
    assert result.learner_answer_text == answer


def test_typed_answer_preserves_hungarian_accents(tmp_path):
    prompt = load_translation_tile_workbook(make_workbook(tmp_path)).prompts[0]

    result = grade_translation_text_prompt(prompt, "Latok egy hazat.")

    assert result.is_correct is False


def test_wrong_tile_order_fails(tmp_path):
    prompt = load_translation_tile_workbook(make_workbook(tmp_path)).prompts[0]

    result = grade_translation_tile_prompt(prompt, ["egy", "Látok", "házat."])

    assert result.is_correct is False
    assert "order" in result.feedback_message


def test_missing_required_tile_fails(tmp_path):
    prompt = load_translation_tile_workbook(make_workbook(tmp_path)).prompts[0]

    result = grade_translation_tile_prompt(prompt, ["Látok", "egy"])

    assert result.is_correct is False
    assert result.missing_required_tiles == ["házat."]


def test_extra_distractor_tile_fails(tmp_path):
    prompt = load_translation_tile_workbook(make_workbook(tmp_path)).prompts[0]

    result = grade_translation_tile_prompt(prompt, ["Látok", "egy", "házat.", "kutyát"])

    assert result.is_correct is False
    assert "kutyát" in result.extra_tiles


def test_accepted_alternative_sequence_passes(tmp_path):
    prompt = load_translation_tile_workbook(make_workbook(tmp_path)).prompts[0]

    result = grade_translation_tile_prompt(prompt, ["Látok", "házat.", "egy"])

    assert result.is_correct is True


def test_whitespace_normalization_preserves_hungarian_accents(tmp_path):
    prompt = load_translation_tile_workbook(make_workbook(tmp_path)).prompts[0]

    correct = grade_translation_tile_prompt(prompt, [" Látok ", "  egy", "házat.  "])
    accentless = grade_translation_tile_prompt(prompt, ["Latok", "egy", "házat."])

    assert correct.is_correct is True
    assert accentless.is_correct is False


def test_progress_tracks_translation_tile_attempts_and_passes_separately(tmp_path):
    course = CurriculumLoader("curriculum").load("hungarian")
    unit = course.units[0]
    db = Database(tmp_path / "progress.sqlite3")
    service = TranslationTileService(db, course.course_id)
    report = service.import_workbook(make_workbook(tmp_path))
    assert report.ok
    progress = ProgressService(db, course)
    prompts = service.list_prompts_for_unit(unit)

    first = prompts[0]
    first_result = grade_translation_tile_prompt(first, first.accepted_answers[0].tile_sequence_hu)
    progress.record_translation_tile_result(unit.id, first_result)

    assert progress.get_required_translation_tile_count(unit) == 2
    assert progress.get_attempted_translation_tile_count(unit) == 1
    assert progress.get_completed_translation_tile_count(unit) == 1
    prompt_ids = [prompt.prompt_id for prompt in prompts]
    assert progress.get_attempted_translation_tile_prompt_ids(prompt_ids) == {first.prompt_id}
    assert progress.get_completed_translation_tile_prompt_ids(prompt_ids) == {first.prompt_id}
    assert progress.is_translation_tile_activity_complete(unit) is False

    second = prompts[1]
    second_result = grade_translation_tile_prompt(second, ["viszlát"])
    progress.record_translation_tile_result(unit.id, second_result)

    assert progress.get_attempted_translation_tile_count(unit) == 2
    assert progress.get_completed_translation_tile_count(unit) == 1
    assert progress.is_translation_tile_activity_complete(unit) is True
    assert progress.get_unit_progress(unit.id)["completed"] == 0
