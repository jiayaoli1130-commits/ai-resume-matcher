from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import Job, JobMarketSnapshot
from app.db.session import get_db
from app.main import app
from app.schemas.job import JobStructuredData
from app.services.dev_user import DEFAULT_DEV_USER_ID
from app.services.market_analysis import SNAPSHOT_SOURCE, analyze_job_market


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


def test_analyze_job_market_aggregates_and_saves_snapshot() -> None:
    with session_factory() as session:
        result = analyze_job_market(
            session,
            target_role="AI Engineer",
            location="Tokyo",
            job_descriptions=["jd-1", "jd-2", "jd-3"],
            user_id=DEFAULT_DEV_USER_ID,
            job_parser=_fake_job_parser,
        )

        assert result.target_role == "AI Engineer"
        assert result.location == "Tokyo"
        assert result.skill_frequency == {
            "AWS": 3,
            "Python": 3,
            "FastAPI": 2,
            "Docker": 1,
            "Machine Learning": 1,
            "SQL": 1,
        }
        assert result.common_requirements == ["Python", "FastAPI"]
        assert result.common_nice_to_have_skills == ["AWS"]
        assert result.competition_level == "medium"
        assert result.market_summary == (
            "Analyzed 3 pasted JD(s) for AI Engineer in Tokyo. "
            "Competition is estimated as medium. "
            "Top skills: AWS (3), Python (3), FastAPI (2), Docker (1), "
            "Machine Learning (1). "
            "Common must-have skills: Python, FastAPI. "
            "Common nice-to-have skills: AWS."
        )

        jobs = session.scalars(select(Job).order_by(Job.raw_description)).all()
        snapshot = session.scalar(select(JobMarketSnapshot))

        assert [job.raw_description for job in jobs] == ["jd-1", "jd-2", "jd-3"]
        assert all(job.title == "AI Engineer" for job in jobs)
        assert all(job.location == "Tokyo" for job in jobs)
        assert all(job.parsed_json for job in jobs)

        assert snapshot is not None
        assert snapshot.target_role == "AI Engineer"
        assert snapshot.location == "Tokyo"
        assert snapshot.source == SNAPSHOT_SOURCE
        assert snapshot.snapshot_json == result.model_dump(mode="json")


def test_analyze_job_market_estimates_high_competition_for_strict_jds() -> None:
    with session_factory() as session:
        result = analyze_job_market(
            session,
            target_role="Platform Engineer",
            location=None,
            job_descriptions=["strict"],
            user_id=DEFAULT_DEV_USER_ID,
            job_parser=_strict_job_parser,
        )

        assert result.competition_level == "high"
        assert result.common_requirements == [
            "AWS",
            "Docker",
            "FastAPI",
            "Kubernetes",
            "PostgreSQL",
            "Python",
        ]


def test_market_analyze_endpoint_returns_snapshot(monkeypatch) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    def override_db() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(
        "app.services.market_analysis.parse_job",
        _fake_job_parser,
    )

    try:
        response = TestClient(app).post(
            "/api/market/analyze",
            json={
                "target_role": "AI Engineer",
                "location": "Tokyo",
                "job_descriptions": ["jd-1", "jd-2", "jd-3"],
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["target_role"] == "AI Engineer"
        assert body["location"] == "Tokyo"
        assert body["skill_frequency"] == {
            "AWS": 3,
            "Python": 3,
            "FastAPI": 2,
            "Docker": 1,
            "Machine Learning": 1,
            "SQL": 1,
        }
        assert body["common_requirements"] == ["Python", "FastAPI"]
        assert body["common_nice_to_have_skills"] == ["AWS"]
        assert body["competition_level"] == "medium"

        with Session(engine) as session:
            assert session.scalar(select(JobMarketSnapshot)) is not None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


def _fake_job_parser(db: Session, job_id: uuid.UUID) -> JobStructuredData:
    job = db.get(Job, job_id)
    assert job is not None
    data_by_jd = {
        "jd-1": _job_data(
            must_have_skills=["Python", "FastAPI", "SQL"],
            nice_to_have_skills=["AWS"],
        ),
        "jd-2": _job_data(
            must_have_skills=["python", "FastAPI"],
            nice_to_have_skills=["AWS", "Docker"],
        ),
        "jd-3": _job_data(
            must_have_skills=["Python", "Machine Learning"],
            nice_to_have_skills=["AWS"],
        ),
    }
    data = data_by_jd[job.raw_description]
    job.parsed_json = data
    db.add(job)
    db.commit()
    return JobStructuredData.model_validate(data)


def _strict_job_parser(db: Session, job_id: uuid.UUID) -> JobStructuredData:
    job = db.get(Job, job_id)
    assert job is not None
    data = _job_data(
        must_have_skills=[
            "Python",
            "FastAPI",
            "PostgreSQL",
            "AWS",
            "Kubernetes",
            "Docker",
        ],
        nice_to_have_skills=[],
    )
    job.parsed_json = data
    db.add(job)
    db.commit()
    return JobStructuredData.model_validate(data)


def _job_data(
    *,
    must_have_skills: list[str],
    nice_to_have_skills: list[str],
) -> dict[str, object]:
    return {
        "role_title": "AI Engineer",
        "company": None,
        "location": None,
        "salary": None,
        "seniority": None,
        "responsibilities": [],
        "must_have_skills": must_have_skills,
        "nice_to_have_skills": nice_to_have_skills,
        "soft_skills": [],
        "domain": None,
        "required_years_experience": None,
        "education_preference": None,
        "keywords": [],
        "extraction_confidence": 0.9,
        "warnings": [],
    }
