import re
from pathlib import Path
from uuid import uuid4

from app.services.storage.base import Storage

_SAFE_FILENAME_PATTERN = re.compile(r"[^A-Za-z0-9._-]+")


class LocalStorage(Storage):
    def __init__(self, storage_dir: str | Path) -> None:
        self.storage_dir = Path(storage_dir).expanduser().resolve()
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def save_file(
        self, file_bytes: bytes, filename: str, content_type: str
    ) -> str:
        del content_type

        stored_path = self._generate_stored_path(filename)
        destination = self._resolve_stored_path(stored_path)
        destination.write_bytes(file_bytes)
        return stored_path

    def read_file(self, stored_path: str) -> bytes:
        return self._resolve_stored_path(stored_path).read_bytes()

    def delete_file(self, stored_path: str) -> None:
        self._resolve_stored_path(stored_path).unlink(missing_ok=True)

    def _generate_stored_path(self, filename: str) -> str:
        safe_name = self._sanitize_filename(filename)
        return f"{uuid4().hex}-{safe_name}"

    def _sanitize_filename(self, filename: str) -> str:
        original_name = filename.replace("\x00", "").replace("\\", "/").split("/")[-1]
        if not original_name:
            return "file"

        path = Path(original_name)
        suffix = _SAFE_FILENAME_PATTERN.sub("_", path.suffix.lower())
        stem = _SAFE_FILENAME_PATTERN.sub("_", path.stem).strip("._")
        stem = stem[:100] or "file"
        return f"{stem}{suffix}"

    def _resolve_stored_path(self, stored_path: str) -> Path:
        if not stored_path or "\x00" in stored_path:
            raise ValueError("Invalid stored path")

        path = Path(stored_path.replace("\\", "/"))
        if path.is_absolute() or any(part == ".." for part in path.parts):
            raise ValueError("Invalid stored path")

        resolved_path = (self.storage_dir / path).resolve()
        if not resolved_path.is_relative_to(self.storage_dir):
            raise ValueError("Invalid stored path")

        return resolved_path
