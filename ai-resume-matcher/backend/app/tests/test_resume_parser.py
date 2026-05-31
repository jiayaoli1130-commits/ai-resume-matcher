from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import Resume, User
from app.services.llm import MockLLMClient
from app.services.resume_parser import ResumeParserError, parse_resume
from app.services.storage.base import Storage


@contextmanager
def session_factory() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
            yield session
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


class MemoryStorage(Storage):
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.reads: list[str] = []

    def save_file(self, file_bytes: bytes, filename: str, content_type: str) -> str:
        del content_type
        self.files[filename] = file_bytes
        return filename

    def read_file(self, stored_path: str) -> bytes:
        self.reads.append(stored_path)
        return self.files[stored_path]

    def delete_file(self, stored_path: str) -> None:
        self.files.pop(stored_path, None)


def test_parse_resume_saves_structured_json_with_mock_llm() -> None:
    with session_factory() as session:
        resume = _create_resume(
            session,
            raw_text="Jane Chen\nBackend Engineer\nSkills: Python, FastAPI",
        )
        llm = MockLLMClient(json_response=_structured_response())

        structured = parse_resume(session, resume.id, llm_client=llm)

        saved_resume = session.get(Resume, resume.id)
        assert structured.basics.full_name == "Jane Chen"
        assert structured.extraction_confidence == 0.9
        assert saved_resume is not None
        assert saved_resume.parsed_json == _structured_response()
        assert llm.calls[0]["method"] == "generate_json"
        assert llm.calls[0]["response_schema"].__name__ == "ResumeStructuredData"
        assert "Do not invent" in llm.calls[0]["system_prompt"]
        assert "Jane Chen" in llm.calls[0]["user_prompt"]


def test_parse_resume_extracts_raw_text_when_missing() -> None:
    with session_factory() as session:
        resume = _create_resume(
            session,
            file_path="resume.txt",
            file_type="text/plain",
            raw_text=None,
        )
        storage = MemoryStorage({"resume.txt": b"Summary\r\nBackend engineer"})
        llm = MockLLMClient(json_response=_structured_response())

        parse_resume(session, resume.id, llm_client=llm, storage=storage)

        saved_resume = session.get(Resume, resume.id)
        assert storage.reads == ["resume.txt"]
        assert saved_resume is not None
        assert saved_resume.raw_text == "Summary\nBackend engineer"
        assert "Summary\nBackend engineer" in llm.calls[0]["user_prompt"]


def test_parse_resume_reuses_cached_json_for_same_user_content_hash() -> None:
    with session_factory() as session:
        user = User(display_name="Candidate")
        cached_resume = Resume(
            user=user,
            original_filename="resume.txt",
            file_path="cached.txt",
            file_type="text/plain",
            raw_text="Jane Chen",
            parsed_json=_structured_response(),
            content_hash="same-hash",
        )
        duplicate_resume = Resume(
            user=user,
            original_filename="copy.txt",
            file_path="copy.txt",
            file_type="text/plain",
            raw_text="Jane Chen",
            content_hash="same-hash",
        )
        session.add_all([user, cached_resume, duplicate_resume])
        session.commit()
        session.refresh(duplicate_resume)
        llm = MockLLMClient(json_response={})

        structured = parse_resume(session, duplicate_resume.id, llm_client=llm)

        saved_resume = session.get(Resume, duplicate_resume.id)
        assert structured.basics.full_name == "Jane Chen"
        assert saved_resume is not None
        assert saved_resume.parsed_json == _structured_response()
        assert llm.calls == []


def test_parse_resume_validates_llm_response() -> None:
    with session_factory() as session:
        resume = _create_resume(session, raw_text="Jane Chen")
        llm = MockLLMClient(json_response={"basics": {"full_name": "Jane Chen"}})

        with pytest.raises(ValidationError):
            parse_resume(session, resume.id, llm_client=llm)


def test_parse_resume_raises_for_missing_resume() -> None:
    with session_factory() as session:
        with pytest.raises(ResumeParserError):
            parse_resume(session, uuid.uuid4(), llm_client=MockLLMClient())


def _create_resume(
    session: Session,
    *,
    file_path: str = "resume.txt",
    file_type: str = "text/plain",
    raw_text: str | None,
) -> Resume:
    user = User(display_name="Candidate")
    resume = Resume(
        user=user,
        original_filename="resume.txt",
        file_path=file_path,
        file_type=file_type,
        raw_text=raw_text,
        content_hash=uuid.uuid4().hex,
    )
    session.add_all([user, resume])
    session.commit()
    session.refresh(resume)
    return resume


def _structured_response() -> dict[str, object]:
    return {
        "basics": {
            "full_name": "Jane Chen",
            "email": None,
            "phone": None,
            "location": None,
            "headline": "Backend Engineer",
            "summary": None,
        },
        "education": [],
        "work_experience": [],
        "projects": [],
        "skills": [{"category": "Technical", "items": ["Python", "FastAPI"]}],
        "certifications": [],
        "languages": [],
        "links": [],
        "raw_strengths": ["Backend engineering experience is visible."],
        "raw_weaknesses": ["No education section found."],
        "extraction_confidence": 0.9,
        "warnings": ["Email address was not present in the source resume."],
    }
