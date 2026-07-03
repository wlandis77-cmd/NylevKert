from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


CACHE_DIRECTORIES = (
    "app/assets/audio_cache",
    "assets/audio_cache",
    ".pytest_cache",
)
DIAGNOSTICS_DIRECTORY = "diagnostics"
PYTHON_CACHE_ROOTS = ("app", "tests", "tools")
BACKUP_DIRECTORIES = ("backups/curriculum",)
DEFAULT_BACKUPS_TO_KEEP = 3


@dataclass(frozen=True)
class MaintenanceCleanupResult:
    root: Path
    deleted_files: int = 0
    deleted_dirs: int = 0
    deleted_bytes: int = 0
    kept_backup_files: int = 0
    skipped_paths: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def deleted_items(self) -> int:
        return self.deleted_files + self.deleted_dirs


class _CleanupAccumulator:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.deleted_files = 0
        self.deleted_dirs = 0
        self.deleted_bytes = 0
        self.kept_backup_files = 0
        self.skipped_paths: list[str] = []
        self.errors: list[str] = []

    def result(self) -> MaintenanceCleanupResult:
        return MaintenanceCleanupResult(
            root=self.root,
            deleted_files=self.deleted_files,
            deleted_dirs=self.deleted_dirs,
            deleted_bytes=self.deleted_bytes,
            kept_backup_files=self.kept_backup_files,
            skipped_paths=self.skipped_paths,
            errors=self.errors,
        )


def clear_maintenance_files(
    root: Path | str,
    *,
    backups_to_keep: int = DEFAULT_BACKUPS_TO_KEEP,
) -> MaintenanceCleanupResult:
    """Clear generated app files while preserving user data and recent backups."""
    app_root = Path(root).resolve()
    state = _CleanupAccumulator(app_root)
    backups_to_keep = max(0, backups_to_keep)

    for relative_dir in CACHE_DIRECTORIES:
        _clear_directory_contents(app_root / relative_dir, state)

    _clear_directory_contents(app_root / DIAGNOSTICS_DIRECTORY, state)

    for pycache_dir in _iter_python_cache_dirs(app_root):
        _delete_path(pycache_dir, state)

    for relative_dir in BACKUP_DIRECTORIES:
        _clear_old_backups(app_root / relative_dir, backups_to_keep, state)

    return state.result()


def format_bytes(size: int) -> str:
    value = float(max(0, size))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def _clear_directory_contents(directory: Path, state: _CleanupAccumulator) -> None:
    if not directory.exists():
        return
    if directory.exists() and not _is_safe_child(directory, state.root):
        state.skipped_paths.append(str(directory))
        return
    if directory.is_symlink():
        state.skipped_paths.append(str(directory))
        return
    try:
        directory.mkdir(parents=True, exist_ok=True)
        for child in list(directory.iterdir()):
            _delete_path(child, state)
    except OSError as exc:
        state.errors.append(f"{directory}: {exc}")


def _clear_old_backups(directory: Path, backups_to_keep: int, state: _CleanupAccumulator) -> None:
    if not directory.exists():
        return
    if not _is_safe_child(directory, state.root) or directory.is_symlink():
        state.skipped_paths.append(str(directory))
        return
    try:
        backup_files = [path for path in directory.iterdir() if path.is_file() or path.is_symlink()]
        for group in _group_backup_files(backup_files):
            group.sort(key=lambda path: _mtime_ns(path), reverse=True)
            kept = group[:backups_to_keep]
            state.kept_backup_files += len(kept)
            for backup in group[backups_to_keep:]:
                _delete_path(backup, state)
    except OSError as exc:
        state.errors.append(f"{directory}: {exc}")


def _iter_python_cache_dirs(root: Path) -> list[Path]:
    cache_dirs: list[Path] = []
    root_cache = root / "__pycache__"
    if root_cache.exists():
        cache_dirs.append(root_cache)
    for relative_root in PYTHON_CACHE_ROOTS:
        search_root = root / relative_root
        if not search_root.exists() or search_root.is_symlink():
            continue
        cache_dirs.extend(path for path in search_root.rglob("__pycache__") if path.is_dir())
    return cache_dirs


def _delete_path(path: Path, state: _CleanupAccumulator) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if not _is_safe_child(path, state.root):
        state.skipped_paths.append(str(path))
        return
    if path == state.root:
        state.skipped_paths.append(str(path))
        return
    try:
        if path.is_dir() and not path.is_symlink():
            for child in list(path.iterdir()):
                _delete_path(child, state)
            path.rmdir()
            state.deleted_dirs += 1
            return
        try:
            state.deleted_bytes += path.stat().st_size
        except OSError:
            pass
        path.unlink()
        state.deleted_files += 1
    except OSError as exc:
        state.errors.append(f"{path}: {exc}")


def _is_safe_child(path: Path, root: Path) -> bool:
    try:
        resolved = path.resolve()
        return resolved == root or resolved.is_relative_to(root)
    except OSError:
        return False


def _mtime_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def _group_backup_files(backup_files: list[Path]) -> list[list[Path]]:
    groups: dict[str, list[Path]] = {}
    for backup in backup_files:
        key = _backup_group_key(backup)
        groups.setdefault(key, []).append(backup)
    return list(groups.values())


def _backup_group_key(path: Path) -> str:
    stem = path.stem
    if stem.startswith("hungarian_spine_"):
        return "hungarian_spine"
    if stem.startswith("hungarian_clear_content_"):
        return "hungarian_clear_content"
    if stem.startswith("hungarian_"):
        return "hungarian"
    return stem
