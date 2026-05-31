from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import AnalysisReport, AnalysisTask, Job, Resume, User
from app.schemas.job import JobStructuredData
from app.schemas.resume import ResumeStructuredData
from app.services.analysis_runner import run_resume_analysis
from app.services.matching.scoring import MatchingScoreResult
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


def test_run_resume_analysis_completes_task_and_saves_report() -> None:
    with session_factory() as session:
        task = _create_task(session, resume_raw_text=None)
        storage = MemoryStorage({"resume.txt": b"Jane Chen\r\nPython FastAPI"})
        calls: list[str] = []

        report = run_resume_analysis(
            session,
            task.id,
            resume_parser=_resume_parser(calls),
            job_parser=_job_parser(calls),
            scorer=_scorer(calls),
            storage=storage,
        )

        saved_task = session.get(AnalysisTask, task.id)
        saved_resume = session.get(Resume, task.resume_id)
        assert saved_task is not None
        assert saved_task.status == "succeeded"
        assert saved_task.progress == 100
        assert saved_task.current_step == "Analysis complete"
        assert saved_task.finished_at is not None
        assert saved_task.error_message is None
        assert saved_resume is not None
        assert saved_resume.raw_text == "Jane Chen\nPython FastAPI"
        assert storage.reads == ["resume.txt"]
        assert calls == ["parse_resume", "parse_job", "score"]
        assert report.overall_score == 82
        assert report.interview_probability_min == 25
        assert report.interview_probability_max == 40
        assert report.report_json["overall_score"] == 82
        assert report.report_json["matched_skills"] == ["Python", "FastAPI"]


def test_run_resume_analysis_updates_existing_report_on_retry() -> None:
    with session_factory() as session:
        task = _create_task(
            session,
            resume_raw_text="Jane Chen\nPython FastAPI",
            resume_parsed_json=_resume_data(),
            job_parsed_json=_job_data(),
        )
        first_report = run_resume_analysis(
            session,
            task.id,
            scorer=_scorer([]),
        )
        saved_task = session.get(AnalysisTask, task.id)
        assert saved_task is not None
        saved_task.status = "running"
        saved_task.progress = 90
        session.add(saved_task)
        session.commit()

        second_report = run_resume_analysis(
            session,
            task.id,
            scorer=_scorer([]),
        )

        report_count = session.scalar(select(func.count(AnalysisReport.id)))
        assert report_count == 1
        assert second_report.id == first_report.id
        assert second_report.task_id == task.id


def test_run_resume_analysis_marks_task_failed_without_report_on_error() -> None:
    with session_factory() as session:
        task = _create_task(session, resume_raw_text="Jane Chen")

        def failing_resume_parser(
            db: Session,
            resume_id: uuid.UUID,
        ) -> ResumeStructuredData:
            del db, resume_id
            raise ValueError("resume validation failed")

        with pytest.raises(ValueError, match="resume validation failed"):
            run_resume_analysis(
                session,
                task.id,
                resume_parser=failing_resume_parser,
                job_parser=_job_parser([]),
                scorer=_scorer([]),
            )

        saved_task = session.get(AnalysisTask, task.id)
        assert saved_task is not None
        assert saved_task.status == "failed"
        assert saved_task.current_step == "Analysis failed"
        assert saved_task.error_message == "resume validation failed"
        assert session.scalar(select(func.count(AnalysisReport.id))) == 0


def _create_task(
    session: Session,
    *,
    resume_raw_text: str | None,
    resume_parsed_json: dict[str, object] | None = None,
    job_parsed_json: dict[str, object] | None = None,
) -> AnalysisTask:
    user = User(display_name="Candidate")
    resume = Resume(
        user=user,
        original_filename="resume.txt",
        file_path="resume.txt",
        file_type="text/plain",
        raw_text=resume_raw_text,
        parsed_json=resume_parsed_json,
        content_hash=uuid.uuid4().hex,
    )
    job = Job(
        user=user,
        title="Backend Engineer",
        raw_description="Build Python APIs with FastAPI.",
        parsed_json=job_parsed_json,
        content_hash=uuid.uuid4().hex,
    )
    task = AnalysisTask(
        user=user,
        resume=resume,
        job=job,
        status="pending",
        progress=0,
        current_step="Queued",
    )
    session.add_all([user, resume, job, task])
    session.commit()
    session.refresh(task)
    return task


def _resume_parser(calls: list[str]):
    def parse(db: Session, resume_id: uuid.UUID) -> ResumeStructuredData:
        calls.append("parse_resume")
        resume = db.get(Resume, resume_id)
        assert resume is not None
        resume.parsed_json = _resume_data()
        db.add(resume)
        db.commit()
        return ResumeStructuredData.model_validate(_resume_data())

    return parse


def _job_parser(calls: list[str]):
    def parse(db: Session, job_id: uuid.UUID) -> JobStructuredData:
        calls.append("parse_job")
        job = db.get(Job, job_id)
        assert job is not None
        job.parsed_json = _job_data()
        db.add(job)
        db.commit()
        return JobStructuredData.model_validate(_job_data())

    return parse


def _scorer(calls: list[str]):
    def score(
        resume: dict[str, object],
        job: dict[str, object],
    ) -> MatchingScoreResult:
        calls.append("score")
        assert resume["basics"]["full_name"] == "Jane Chen"
        assert job["role_title"] == "Backend Engineer"
        return MatchingScoreResult(
            overall_score=82,
            jd_match_score=34,
            market_fit_score=10,
            project_strength_score=13,
            resume_quality_score=10,
            tech_stack_score=10,
            competition_adjustment=0,
            matched_skills=["Python", "FastAPI"],
            missing_skills=["PostgreSQL"],
            weak_evidence=["PostgreSQL evidence is missing."],
            score_reasons={
                "overall_score": ["Overall score is strong."],
                "jd_match_score": ["Matched most required skills."],
            },
        )

    return score


def _resume_data() -> dict[str, object]:
    return {
        "basics": {
            "full_name": "Jane Chen",
            "email": None,
            "phone": None,
            "location": None,
            "headline": "Backend Engineer",
            "summary": "Builds Python APIs.",
        },
        "education": [],
        "work_experience": [],
        "projects": [
            {
                "name": "API Platform",
                "description": "Built FastAPI services.",
                "role": "Developer",
                "technologies": ["Python", "FastAPI"],
                "outcomes": ["Reduced latency by 30%."],
                "links": [],
            }
        ],
        "skills": [{"category": "Backend", "items": ["Python", "FastAPI"]}],
        "certifications": [],
        "languages": [],
        "links": [],
        "raw_strengths": ["Strong Python API experience."],
        "raw_weaknesses": [],
        "extraction_confidence": 0.9,
        "warnings": [],
    }


def _job_data() -> dict[str, object]:
    return {
        "role_title": "Backend Engineer",
        "company": None,
        "location": None,
        "salary": None,
        "seniority": "Mid-level",
        "responsibilities": ["Build production APIs"],
        "must_have_skills": ["Python", "FastAPI", "PostgreSQL"],
        "nice_to_have_skills": [],
        "soft_skills": [],
        "domain": None,
        "required_years_experience": None,
        "education_preference": None,
        "keywords": ["API"],
        "extraction_confidence": 0.9,
        "warnings": [],
    }
