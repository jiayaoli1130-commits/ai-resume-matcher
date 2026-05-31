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
from app.db.models import Job, User
from app.services.job_parser import JobParserError, parse_job
from app.services.llm import MockLLMClient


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


def test_parse_job_saves_structured_json_with_mock_llm() -> None:
    with session_factory() as session:
        job = _create_job(
            session,
            raw_description=(
                "Senior Backend Engineer\n"
                "Responsibilities: Build production APIs and improve observability.\n"
                "Must have: Python, FastAPI, PostgreSQL.\n"
                "Nice to have: AWS, Celery.\n"
                "Domain: HR tech."
            ),
        )
        llm = MockLLMClient(json_response=_structured_response())

        structured = parse_job(session, job.id, llm_client=llm)

        saved_job = session.get(Job, job.id)
        assert structured.role_title == "Senior Backend Engineer"
        assert structured.must_have_skills == ["Python", "FastAPI", "PostgreSQL"]
        assert structured.nice_to_have_skills == ["AWS", "Celery"]
        assert structured.seniority == "Senior"
        assert structured.domain == "HR tech"
        assert saved_job is not None
        assert saved_job.parsed_json == _structured_response()
        assert llm.calls[0]["method"] == "generate_json"
        assert llm.calls[0]["response_schema"].__name__ == "JobStructuredData"
        assert (
            "Do not invent salary, company, location"
            in llm.calls[0]["system_prompt"]
        )
        assert "Senior Backend Engineer" in llm.calls[0]["user_prompt"]


def test_parse_job_preserves_missing_company_location_and_salary_as_null() -> None:
    with session_factory() as session:
        job = _create_job(
            session,
            company="Metadata Co",
            location="Metadata City",
            raw_description="Backend Engineer\nMust have: Python.",
        )
        response = _structured_response(
            company=None,
            location=None,
            salary=None,
            warnings=[
                "Company was not present in the source job description.",
                "Location was not present in the source job description.",
                "Salary was not present in the source job description.",
            ],
        )
        llm = MockLLMClient(json_response=response)

        structured = parse_job(session, job.id, llm_client=llm)

        assert structured.company is None
        assert structured.location is None
        assert structured.salary is None
        assert session.get(Job, job.id).parsed_json["company"] is None
        assert "Metadata Co" not in llm.calls[0]["user_prompt"]
        assert "Metadata City" not in llm.calls[0]["user_prompt"]


def test_parse_job_reuses_cached_json_for_same_content_hash() -> None:
    with session_factory() as session:
        user = User(display_name="Candidate")
        cached_job = Job(
            user=user,
            raw_description="Backend Engineer\nMust have: Python.",
            parsed_json=_structured_response(),
            content_hash="same-hash",
        )
        duplicate_job = Job(
            user=user,
            raw_description="Backend Engineer\nMust have: Python.",
            content_hash="same-hash",
        )
        session.add_all([user, cached_job, duplicate_job])
        session.commit()
        session.refresh(duplicate_job)
        llm = MockLLMClient(json_response={})

        structured = parse_job(session, duplicate_job.id, llm_client=llm)

        saved_job = session.get(Job, duplicate_job.id)
        assert structured.role_title == "Senior Backend Engineer"
        assert saved_job is not None
        assert saved_job.parsed_json == _structured_response()
        assert llm.calls == []


def test_parse_job_validates_llm_response() -> None:
    with session_factory() as session:
        job = _create_job(session, raw_description="Backend Engineer")
        llm = MockLLMClient(json_response={"role_title": "Backend Engineer"})

        with pytest.raises(ValidationError):
            parse_job(session, job.id, llm_client=llm)


def test_parse_job_raises_for_missing_job() -> None:
    with session_factory() as session:
        with pytest.raises(JobParserError):
            parse_job(session, uuid.uuid4(), llm_client=MockLLMClient())


def _create_job(
    session: Session,
    *,
    raw_description: str,
    company: str | None = None,
    location: str | None = None,
) -> Job:
    user = User(display_name="Candidate")
    job = Job(
        user=user,
        title="Backend Engineer",
        company=company,
        location=location,
        raw_description=raw_description,
        content_hash=uuid.uuid4().hex,
    )
    session.add_all([user, job])
    session.commit()
    session.refresh(job)
    return job


def _structured_response(
    *,
    company: str | None = None,
    location: str | None = None,
    salary: str | None = None,
    warnings: list[str] | None = None,
) -> dict[str, object]:
    return {
        "role_title": "Senior Backend Engineer",
        "company": company,
        "location": location,
        "salary": salary,
        "seniority": "Senior",
        "responsibilities": [
            "Build production APIs",
            "Improve observability",
        ],
        "must_have_skills": ["Python", "FastAPI", "PostgreSQL"],
        "nice_to_have_skills": ["AWS", "Celery"],
        "soft_skills": [],
        "domain": "HR tech",
        "required_years_experience": None,
        "education_preference": None,
        "keywords": ["API", "observability"],
        "extraction_confidence": 0.9,
        "warnings": warnings or ["Company, location, and salary were not present."],
    }
