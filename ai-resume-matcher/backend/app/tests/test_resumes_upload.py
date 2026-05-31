from __future__ import annotations

import hashlib
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.models import Resume, User
from app.db.session import get_db
from app.main import app
from app.services.dev_user import DEFAULT_DEV_USER_ID
from app.services.storage import LocalStorage, get_storage


@pytest.fixture
def client_context(tmp_path: Path) -> Iterator[tuple[TestClient, LocalStorage, object]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    storage = LocalStorage(tmp_path / "uploads")
    settings = Settings(
        database_url="sqlite://",
        local_storage_dir=tmp_path / "uploads",
        max_resume_upload_size_bytes=32,
    )

    def override_db() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_settings] = lambda: settings

    try:
        yield TestClient(app), storage, engine
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.mark.parametrize(
    ("filename", "expected_file_type"),
    [
        ("resume.pdf", "application/pdf"),
        (
            "resume.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        ("resume.md", "text/markdown"),
        ("resume.txt", "text/plain"),
    ],
)
def test_upload_resume_accepts_supported_file_types(
    client_context: tuple[TestClient, LocalStorage, object],
    filename: str,
    expected_file_type: str,
) -> None:
    client, _, _ = client_context

    response = client.post(
        "/api/resumes/upload",
        files={"file": (filename, b"resume bytes", expected_file_type)},
    )

    assert response.status_code == 201
    body = response.json()
    assert uuid.UUID(body["resume_id"])
    assert body["filename"] == filename
    assert body["file_type"] == expected_file_type
    assert body["created_at"]


def test_upload_resume_saves_file_and_creates_database_record(
    client_context: tuple[TestClient, LocalStorage, object],
) -> None:
    client, storage, engine = client_context
    user_id = uuid.uuid4()

    response = client.post(
        "/api/resumes/upload",
        data={"user_id": str(user_id)},
        files={"file": ("resume.pdf", b"%PDF-1.4", "application/pdf")},
    )

    assert response.status_code == 201
    body = response.json()

    with Session(engine) as session:
        resume = session.scalar(select(Resume))
        user = session.get(User, user_id)

        assert resume is not None
        assert user is not None
        assert str(resume.id) == body["resume_id"]
        assert resume.user_id == user_id
        assert resume.original_filename == "resume.pdf"
        assert resume.content_hash == hashlib.sha256(b"%PDF-1.4").hexdigest()
        assert storage.read_file(resume.file_path) == b"%PDF-1.4"


def test_upload_resume_uses_default_dev_user_when_user_id_is_omitted(
    client_context: tuple[TestClient, LocalStorage, object],
) -> None:
    client, _, engine = client_context

    response = client.post(
        "/api/resumes/upload",
        files={"file": ("resume.txt", b"Python FastAPI", "text/plain")},
    )

    assert response.status_code == 201

    with Session(engine) as session:
        resume = session.scalar(select(Resume))
        user = session.get(User, DEFAULT_DEV_USER_ID)

        assert resume is not None
        assert user is not None
        assert resume.user_id == DEFAULT_DEV_USER_ID


def test_upload_resume_extracts_text_to_database(
    client_context: tuple[TestClient, LocalStorage, object],
) -> None:
    client, _, engine = client_context

    response = client.post(
        "/api/resumes/upload",
        files={"file": ("resume.txt", b"Skills\r\n\r\nPython   SQL", "text/plain")},
    )

    assert response.status_code == 201

    with Session(engine) as session:
        resume = session.scalar(select(Resume))

        assert resume is not None
        assert resume.raw_text == "Skills\nPython SQL"


def test_upload_resume_reuses_parsed_json_for_same_user_and_content_hash(
    client_context: tuple[TestClient, LocalStorage, object],
) -> None:
    client, _, engine = client_context
    user_id = uuid.uuid4()
    file_bytes = b"Python FastAPI"
    parsed_json = {"basics": {"full_name": "Jane Chen"}}

    with Session(engine) as session:
        user = User(id=user_id, display_name="Candidate")
        cached_resume = Resume(
            user=user,
            original_filename="resume.txt",
            file_path="cached.txt",
            file_type="text/plain",
            raw_text="Python FastAPI",
            parsed_json=parsed_json,
            content_hash=hashlib.sha256(file_bytes).hexdigest(),
        )
        session.add_all([user, cached_resume])
        session.commit()

    response = client.post(
        "/api/resumes/upload",
        data={"user_id": str(user_id)},
        files={"file": ("copy.txt", file_bytes, "text/plain")},
    )

    assert response.status_code == 201

    with Session(engine) as session:
        resume = session.scalar(
            select(Resume).where(Resume.original_filename == "copy.txt")
        )

        assert resume is not None
        assert resume.content_hash == hashlib.sha256(file_bytes).hexdigest()
        assert resume.parsed_json == parsed_json


def test_upload_resume_rejects_unsupported_file_type(
    client_context: tuple[TestClient, LocalStorage, object],
) -> None:
    client, _, _ = client_context

    response = client.post(
        "/api/resumes/upload",
        files={"file": ("resume.exe", b"binary", "application/octet-stream")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Unsupported file type"}


def test_upload_resume_rejects_large_file(
    client_context: tuple[TestClient, LocalStorage, object],
) -> None:
    client, _, _ = client_context

    response = client.post(
        "/api/resumes/upload",
        files={"file": ("resume.txt", b"x" * 33, "text/plain")},
    )

    assert response.status_code == 413
    assert response.json() == {"detail": "File is too large"}
