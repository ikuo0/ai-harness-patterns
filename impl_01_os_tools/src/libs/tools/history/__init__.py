"""Store and retrieve file-based histories independently of any application."""

import json
import logging
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import TypedDict

from impl_01_os_tools.src.libs.definitions.config_template import config_template

_METADATA_FILE = ".history.json"
_LOGGER = logging.getLogger(__name__)


class History(TypedDict):
    history_id: str
    category: str
    created_at_ms: int
    files: list[str]


def _name(value: str, label: str) -> str:
    if not value or value in {".", ".."} or "/" in value or "\\" in value or "\x00" in value:
        raise ValueError(f"{label} must be a single non-empty name")
    return value


def _history_dir(root: Path, history_id: str) -> Path:
    path = root / _name(history_id, "history_id")
    if path.is_symlink():
        raise ValueError(f"History directory must not be a symlink: {path}")
    return path


def _metadata(path: Path) -> dict:
    with (path / _METADATA_FILE).open(encoding="utf-8") as file:
        metadata = json.load(file)
    if (
        not isinstance(metadata, dict)
        or metadata.get("history_id") != path.name
        or not isinstance(metadata.get("category"), str)
        or not isinstance(metadata.get("created_at_ms"), int)
        or isinstance(metadata.get("created_at_ms"), bool)
    ):
        raise ValueError(f"Invalid history metadata: {path / _METADATA_FILE}")
    return metadata


def _validate_limits(retention_days: int, max_files: int) -> None:
    if not isinstance(retention_days, int) or isinstance(retention_days, bool) or retention_days < 0:
        raise ValueError("retention_days must be a non-negative integer")
    if not isinstance(max_files, int) or isinstance(max_files, bool) or max_files < 0:
        raise ValueError("max_files must be a non-negative integer")


def generate_history_id(
    root: str | Path,
    category: str,
    history_id: str | None = None,
    created_at_ms: int | None = None,
) -> str:
    """Reserve a new history ID and save the category and creation time."""
    _name(category, "category")
    if created_at_ms is None:
        created_at_ms = time.time_ns() // 1_000_000
    if not isinstance(created_at_ms, int) or isinstance(created_at_ms, bool):
        raise ValueError("created_at_ms must be an integer")
    if history_id is None:
        history_id = f"{category}_{created_at_ms}_{uuid.uuid4()}"
    root_path = Path(root)
    history_path = _history_dir(root_path, history_id)
    root_path.mkdir(parents=True, exist_ok=True)
    history_path.mkdir()
    try:
        with (history_path / _METADATA_FILE).open("x", encoding="utf-8") as file:
            json.dump(
                {"history_id": history_id, "category": category, "created_at_ms": created_at_ms},
                file,
                ensure_ascii=False,
            )
    except (OSError, ValueError, TypeError):
        (history_path / _METADATA_FILE).unlink(missing_ok=True)
        history_path.rmdir()
        raise
    return history_id


def get_history(
    root: str | Path,
    history_id: str | None = None,
    category: str | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
) -> list[History]:
    """Return matching histories and their saved filenames."""
    if start_time is not None and end_time is not None and start_time > end_time:
        raise ValueError("start_time must not be later than end_time")
    root_path = Path(root)
    paths = [root_path / _name(history_id, "history_id")] if history_id is not None else sorted(root_path.iterdir())
    histories: list[History] = []
    for path in paths:
        if path.is_symlink():
            if history_id is not None:
                raise ValueError(f"History directory must not be a symlink: {path}")
            continue
        if history_id is None and (not path.is_dir() or not (path / _METADATA_FILE).exists()):
            continue
        metadata = _metadata(path)
        created_at_ms = metadata["created_at_ms"]
        if category is not None and metadata["category"] != category:
            continue
        if start_time is not None and created_at_ms < start_time:
            continue
        if end_time is not None and created_at_ms > end_time:
            continue
        histories.append(
            {
                "history_id": metadata["history_id"],
                "category": metadata["category"],
                "created_at_ms": created_at_ms,
                "files": sorted(
                    child.name
                    for child in path.iterdir()
                    if child.name != _METADATA_FILE and child.is_file() and not child.is_symlink()
                ),
            }
        )
    return sorted(histories, key=lambda history: (history["created_at_ms"], history["history_id"]))


def read_history_file(root: str | Path, history_id: str, filename: str) -> bytes:
    """Read one saved file without interpreting its contents."""
    path = _history_dir(Path(root), history_id)
    _metadata(path)
    _name(filename, "filename")
    if filename == _METADATA_FILE:
        raise ValueError("The history metadata file is reserved")
    file_path = path / filename
    if file_path.is_symlink():
        raise ValueError(f"History file must not be a symlink: {file_path}")
    return file_path.read_bytes()


def delete_history(root: str | Path, history_id: str) -> None:
    """Delete one explicitly identified, managed history."""
    path = _history_dir(Path(root), history_id)
    _metadata(path)
    shutil.rmtree(path)


def cleanup_history(
    root: str | Path,
    retention_days: int = config_template["history_retention_days"],
    max_files: int = config_template["history_max_files"],
    protected_id: str | None = None,
) -> list[str]:
    """Remove expired and excess histories or direct files, oldest first."""
    _validate_limits(retention_days, max_files)
    root_path = Path(root)
    if protected_id is not None:
        _name(protected_id, "protected_id")
    candidates: list[tuple[int, Path, bool]] = []
    for path in root_path.iterdir():
        if path.is_symlink():
            continue
        if path.is_file():
            candidates.append((path.stat().st_mtime_ns // 1_000_000, path, False))
        elif path.is_dir() and (path / _METADATA_FILE).exists():
            metadata = _metadata(path)
            if path.name != protected_id:
                candidates.append((metadata["created_at_ms"], path, True))
    candidates.sort(key=lambda item: (item[0], item[1].name))

    def file_count() -> int:
        def raise_walk_error(error: OSError) -> None:
            raise error

        return sum(len(files) for _, _, files in os.walk(root_path, followlinks=False, onerror=raise_walk_error))

    deadline_ms = time.time_ns() // 1_000_000 - retention_days * 86_400_000
    deleted: list[str] = []
    errors: list[str] = []
    for created_at_ms, path, is_history in candidates:
        if created_at_ms > deadline_ms and file_count() <= max_files:
            continue
        try:
            if is_history:
                delete_history(root_path, path.name)
            else:
                path.unlink()
            deleted.append(path.name)
        except OSError as error:
            message = f"Could not delete {path}: {error}"
            _LOGGER.error(message)
            errors.append(message)
    remaining = file_count()
    if remaining > max_files:
        message = f"History file limit exceeded: {remaining} files remain (limit {max_files})"
        _LOGGER.error(message)
        errors.append(message)
    if errors:
        raise OSError("; ".join(errors))
    return deleted


def save_history(
    root: str | Path,
    history_id: str,
    filename: str,
    content: str | bytes,
    retention_days: int = config_template["history_retention_days"],
    max_files: int = config_template["history_max_files"],
) -> Path:
    """Save a new file, then apply retention without deleting this history."""
    _validate_limits(retention_days, max_files)
    if not isinstance(content, (str, bytes)):
        raise TypeError("content must be str or bytes")
    root_path = Path(root)
    path = _history_dir(root_path, history_id)
    _metadata(path)
    _name(filename, "filename")
    if filename == _METADATA_FILE:
        raise ValueError("The history metadata file is reserved")
    data = content.encode("utf-8") if isinstance(content, str) else content
    file_path = path / filename
    with file_path.open("xb") as file:
        file.write(data)
    cleanup_history(root_path, retention_days, max_files, protected_id=history_id)
    return file_path
