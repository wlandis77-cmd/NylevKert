from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.models import CurriculumValidationError, parse_course


@dataclass(frozen=True)
class ClearCourseContentResult:
    backup_path: Path
    removed_unit_ids: list[str]
    kept_unit_ids: list[str]


def clear_course_content(
    curriculum_path: Path | str = "curriculum/hungarian.json",
    backup_dir: Path | str = "backups/curriculum",
) -> ClearCourseContentResult:
    """Remove all playable units from the local curriculum after creating a backup."""

    curriculum_path = Path(curriculum_path)
    backup_dir = Path(backup_dir)
    data = _read_json(curriculum_path)
    units = data.get("units")
    if not isinstance(units, list) or not units:
        raise CurriculumValidationError("Playable curriculum must contain a non-empty units list.")

    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backup_dir / f"{curriculum_path.stem}_clear_content_{timestamp}.json"
    shutil.copy2(curriculum_path, backup_path)

    kept_units: list[dict] = []
    kept_ids: list[str] = []
    removed_ids = [
        str(unit.get("id", ""))
        for unit in units
        if isinstance(unit, dict)
    ]
    updated = dict(data)
    updated["units"] = kept_units
    parse_course(updated)
    _write_json(curriculum_path, updated)
    return ClearCourseContentResult(
        backup_path=backup_path,
        removed_unit_ids=removed_ids,
        kept_unit_ids=kept_ids,
    )


def _read_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise CurriculumValidationError(f"{path} must contain a JSON object.")
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    temp_path = path.with_name(f".{path.name}.tmp")
    temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp_path.replace(path)
