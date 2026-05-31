from pathlib import Path

import pytest

from app.services.storage.local import LocalStorage


def test_save_file_writes_bytes_with_safe_unique_name(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)

    first_path = storage.save_file(
        b"resume bytes", "../unsafe resume.pdf", "application/pdf"
    )
    second_path = storage.save_file(
        b"other bytes", "../unsafe resume.pdf", "application/pdf"
    )

    assert first_path != second_path
    assert ".." not in first_path
    assert "/" not in first_path
    assert "\\" not in first_path
    assert first_path.endswith("-unsafe_resume.pdf")
    assert storage.read_file(first_path) == b"resume bytes"
    assert storage.read_file(second_path) == b"other bytes"


def test_delete_file_removes_stored_file(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)
    stored_path = storage.save_file(b"resume bytes", "resume.pdf", "application/pdf")

    storage.delete_file(stored_path)

    assert not (tmp_path / stored_path).exists()


@pytest.mark.parametrize(
    "stored_path",
    [
        "../outside.txt",
        "nested/../../outside.txt",
        "nested\\..\\outside.txt",
        "/tmp/outside.txt",
        "",
        "bad\x00path.txt",
    ],
)
def test_read_file_rejects_unsafe_paths(tmp_path: Path, stored_path: str) -> None:
    storage = LocalStorage(tmp_path)

    with pytest.raises(ValueError, match="Invalid stored path"):
        storage.read_file(stored_path)


def test_delete_file_rejects_unsafe_paths(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)

    with pytest.raises(ValueError, match="Invalid stored path"):
        storage.delete_file("../outside.txt")
