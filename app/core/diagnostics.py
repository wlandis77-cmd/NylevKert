from __future__ import annotations

import importlib
import importlib.metadata
import contextlib
import io
import os
import platform
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

from app.ai.gemini_provider import DEFAULT_GEMINI_MODEL
from app.ai.groq_provider import DEFAULT_GROQ_FALLBACK_MODEL, DEFAULT_GROQ_MODEL
from app.core.curriculum_loader import CurriculumLoader, curriculum_warnings
from app.core.curriculum_validation import validate_course_spine
from app.core.progress_service import ProgressService
from app.core.spine import CourseSpineLoader
from app.identity import APP_NAME, database_path
from app.storage.database import Database
from app.storage.settings_store import SettingsStore


OPTIONAL_AUDIO_MODULES = ["edge_tts", "pygame", "sounddevice", "soundfile", "faster_whisper"]
OPTIONAL_AI_MODULES = ["openai", "google.genai"]
CORE_MODULES = ["app.gui.app", "app.core.curriculum_loader", "app.storage.database"]


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def import_status(module_name: str) -> str:
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            importlib.import_module(module_name)
        return "available"
    except Exception as exc:
        return f"unavailable: {exc.__class__.__name__}: {exc}"


def run_command(args: list[str], cwd: Path | None = None) -> str:
    try:
        completed = subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        output = "\n".join(part for part in [completed.stdout.strip(), completed.stderr.strip()] if part)
        return output or f"(exit code {completed.returncode}, no output)"
    except Exception as exc:
        return f"command failed: {exc}"


def smoke_test() -> None:
    root = project_root()
    course = CurriculumLoader(root / "curriculum").load("hungarian")
    spine = CourseSpineLoader(root / "curriculum" / "spines").load("hungarian")
    spine_report = validate_course_spine(spine)
    if not spine_report.ok:
        raise RuntimeError(f"Course spine validation failed: {'; '.join(spine_report.errors)}")
    db = Database(database_path(root))
    try:
        settings = SettingsStore(db, root / "data" / "local_secrets.json")
        ProgressService(db, course)
        for module_name in CORE_MODULES:
            importlib.import_module(module_name)
        settings.get("tts_voice", "hu-HU-NoemiNeural")
    finally:
        db.close()


def diagnostic_text(root: Path | None = None) -> str:
    root = root or project_root()
    lines: list[str] = []
    selected_whisper_model = "tiny"
    lines.append(f"{APP_NAME} Diagnostic Report")
    lines.append(f"Timestamp UTC: {datetime.now(timezone.utc).isoformat()}")
    lines.append(f"Project root: {root}")
    lines.append(f"Platform: {platform.platform()}")
    lines.append(f"Python executable: {sys.executable}")
    lines.append(f"Python version: {sys.version.replace(chr(10), ' ')}")
    lines.append("")
    lines.append("Windows Python launcher:")
    lines.append(run_command(["py", "-0p"], cwd=root))
    lines.append("")
    lines.append("Python 3.12:")
    lines.append(run_command(["py", "-3.12", "--version"], cwd=root))
    lines.append("")

    venv_python = root / ".venv" / "Scripts" / "python.exe"
    lines.append(".venv:")
    if venv_python.exists():
        lines.append(run_command([str(venv_python), "--version"], cwd=root))
        lines.append(run_command([str(venv_python), "-m", "pip", "--version"], cwd=root))
        lines.append("")
        lines.append("Installed packages:")
        lines.append(run_command([str(venv_python), "-m", "pip", "list"], cwd=root))
    else:
        lines.append(".venv\\Scripts\\python.exe not found")
    lines.append("")

    lines.append("Project files:")
    for relative in [
        "requirements.txt",
        "requirements-dev.txt",
        "requirements-audio.txt",
        "requirements-build.txt",
        "curriculum/hungarian.json",
        "data",
        "app/assets/audio_cache",
    ]:
        lines.append(f"{relative}: {'present' if (root / relative).exists() else 'missing'}")
    lines.append("")

    lines.append("Curriculum warnings:")
    try:
        course = CurriculumLoader(root / "curriculum").load("hungarian")
        warnings = curriculum_warnings(course)
        lines.extend(warnings or ["No curriculum warnings."])
    except Exception as exc:
        lines.append(f"Could not load curriculum: {exc}")
    lines.append("")

    lines.append("Course spine validation:")
    try:
        spine = CourseSpineLoader(root / "curriculum" / "spines").load("hungarian")
        report = validate_course_spine(spine)
        lines.append(f"Units: {len(spine.units)}")
        lines.append(f"Target lemmas: {sum(unit.target_lemma_count for unit in spine.units)}")
        lines.extend(report.errors or ["No spine validation errors."])
        if report.warnings:
            lines.extend(report.warnings)
    except Exception as exc:
        lines.append(f"Could not load course spine: {exc}")
    lines.append("")

    lines.append("Optional audio dependencies:")
    for module_name in OPTIONAL_AUDIO_MODULES:
        lines.append(f"{module_name}: {import_status(module_name)}")
    lines.append("")

    lines.append("Optional AI dependencies:")
    for module_name in OPTIONAL_AI_MODULES:
        lines.append(f"{module_name}: {import_status(module_name)}")
    try:
        lines.append(f"openai package: {importlib.metadata.version('openai')}")
    except Exception as exc:
        lines.append(f"openai package: unavailable ({exc.__class__.__name__})")
    try:
        lines.append(f"google-genai package: {importlib.metadata.version('google-genai')}")
    except Exception as exc:
        lines.append(f"google-genai package: unavailable ({exc.__class__.__name__})")
    lines.append("")

    lines.append("Local AI/audio configuration:")
    try:
        db = Database(database_path(root))
        try:
            settings = SettingsStore(db, root / "data" / "local_secrets.json")
            provider = settings.get("ai_provider", "none")
            lines.append(f"AI provider: {provider}")
            lines.append(f"Groq configured: {'yes' if bool(settings.get_api_key('groq')) else 'no'}")
            lines.append(f"Groq model: {settings.get('groq_model', DEFAULT_GROQ_MODEL)}")
            lines.append(f"Groq fallback model: {settings.get('groq_fallback_model', DEFAULT_GROQ_FALLBACK_MODEL)}")
            lines.append(f"Gemini configured: {'yes' if bool(settings.get_api_key('gemini')) else 'no'}")
            lines.append(f"Gemini model: {settings.get('gemini_model', DEFAULT_GEMINI_MODEL)}")
            selected_whisper_model = settings.get("whisper_model_size", "tiny")
            lines.append(f"Selected Whisper model size: {selected_whisper_model}")
        finally:
            db.close()
    except Exception as exc:
        lines.append(f"Could not read local configuration: {exc}")
    lines.append(f"HF_TOKEN present: {'yes' if os.environ.get('HF_TOKEN') else 'no'}")
    lines.append("")

    faster_whisper_status = import_status("faster_whisper")
    context_builder_status = import_status("app.core.transcription_context_builder")
    transcription_service_status = import_status("app.audio.transcriber")
    lines.append("Speech transcription:")
    lines.append(
        f"faster-whisper installed: {'yes' if faster_whisper_status == 'available' else 'no'}"
        f" ({faster_whisper_status})"
    )
    lines.append(f"selected Whisper model size: {selected_whisper_model}")
    lines.append(
        "transcription context builder import: "
        f"{'ok' if context_builder_status == 'available' else 'fail'} ({context_builder_status})"
    )
    lines.append(
        "TranscriptionService import: "
        f"{'ok' if transcription_service_status == 'available' else 'fail'} ({transcription_service_status})"
    )
    lines.append("")

    lines.append("Core imports:")
    for module_name in CORE_MODULES:
        lines.append(f"{module_name}: {import_status(module_name)}")
    lines.append("")

    lines.append("Recent safe error logs:")
    for filename in [
        "last_run_error.log",
        "last_groq_error.log",
        "last_gemini_error.log",
        "last_audio_error.log",
        "last_speaking_error.log",
        "last_import_error.log",
    ]:
        recent_error = root / "diagnostics" / filename
        lines.append(f"{filename}:")
        if recent_error.exists():
            lines.append(_safe_recent_log(recent_error))
        else:
            lines.append(f"No diagnostics/{filename} found.")
    lines.append("")

    lines.append("File tree summary:")
    lines.extend(file_tree_summary(root))
    return "\n".join(lines) + "\n"


def create_diagnostic_report(root: Path | None = None) -> Path:
    root = root or project_root()
    diagnostics_dir = root / "diagnostics"
    diagnostics_dir.mkdir(parents=True, exist_ok=True)
    report_path = diagnostics_dir / "latest_diagnostic_report.txt"
    report_path.write_text(diagnostic_text(root), encoding="utf-8")
    return report_path


def log_exception(path: Path, exc: BaseException) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    path.write_text(text, encoding="utf-8")


def file_tree_summary(root: Path) -> list[str]:
    excluded_dirs = {".venv", "build", "dist", "__pycache__", ".pytest_cache", "data", "installer_output", "diagnostics"}
    excluded_suffixes = {".sqlite3", ".sqlite", ".db", ".mp3", ".wav", ".log"}
    lines: list[str] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        parts = set(relative.parts)
        if parts & excluded_dirs:
            continue
        if any(part.endswith(".egg-info") for part in relative.parts):
            continue
        if path.name.lower() == "local_secrets.json":
            continue
        if path.suffix.lower() in excluded_suffixes:
            continue
        if path.is_file():
            lines.append(str(relative))
        if len(lines) >= 250:
            lines.append("(truncated)")
            break
    return lines


def _safe_recent_log(path: Path, max_chars: int = 12000) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return f"Could not read error log: {exc}"
    secret_markers = ["api_key", "apikey", "authorization", "bearer ", "local_secrets"]
    filtered_lines = []
    for line in text.splitlines():
        lowered = line.lower()
        if any(marker in lowered for marker in secret_markers):
            filtered_lines.append("[redacted line that may contain a secret]")
        else:
            filtered_lines.append(line)
    filtered = "\n".join(filtered_lines)
    if len(filtered) > max_chars:
        return filtered[-max_chars:]
    return filtered
