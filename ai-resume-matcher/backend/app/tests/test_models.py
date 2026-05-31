from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import (
    AnalysisReport,
    AnalysisTask,
    ExperienceChunk,
    ExperienceDocument,
    Job,
    JobMarketSnapshot,
    Resume,
    User,
    UserApplication,
)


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


def test_create_core_records() -> None:
    with session_factory() as session:
        user = User(email="candidate@example.com", display_name="Candidate")
        resume = Resume(
            user=user,
            original_filename="resume.pdf",
            file_path="/tmp/resume.pdf",
            file_type="application/pdf",
            raw_text="Experienced Python developer",
            parsed_json={"skills": ["python"]},
            content_hash="resume-hash",
        )
        job = Job(
            user=user,
            title="Backend Engineer",
            company="Example Co",
            location="Remote",
            raw_description="Build APIs",
            parsed_json={"skills": ["fastapi"]},
            content_hash="job-hash",
        )
        task = AnalysisTask(
            user=user,
            resume=resume,
            job=job,
            status="pending",
            current_step="queued",
            celery_task_id="celery-123",
        )
        report = AnalysisReport(
            user=user,
            task=task,
            resume=resume,
            job=job,
            overall_score=82,
            interview_probability_min=40,
            interview_probability_max=65,
            report_json={"summary": "strong match"},
        )
        snapshot = JobMarketSnapshot(
            target_role="Backend Engineer",
            location="Remote",
            source="test",
            snapshot_json={"count": 12},
        )
        application = UserApplication(
            user=user,
            resume=resume,
            job=job,
            company="Example Co",
            role_title="Backend Engineer",
            status="applied",
            notes="Applied through careers page",
        )
        experience_document = ExperienceDocument(
            user=user,
            title="Backend interview notes",
            source_type="manual",
            raw_text="Discuss FastAPI, PostgreSQL, and system design examples.",
        )
        experience_chunk = ExperienceChunk(
            document=experience_document,
            chunk_text="FastAPI interview questions and answers",
            metadata_={"topic": "backend"},
        )

        session.add_all(
            [
                user,
                resume,
                job,
                task,
                report,
                snapshot,
                application,
                experience_document,
                experience_chunk,
            ]
        )
        session.commit()

        created_user = session.scalar(
            select(User).where(User.email == "candidate@example.com")
        )
        created_task = session.scalar(
            select(AnalysisTask).where(AnalysisTask.status == "pending")
        )
        created_report = session.scalar(select(AnalysisReport))
        created_snapshot = session.scalar(select(JobMarketSnapshot))
        created_application = session.scalar(select(UserApplication))
        created_experience_chunk = session.scalar(select(ExperienceChunk))

        assert created_user is not None
        assert created_user.id is not None
        assert created_task is not None
        assert created_task.progress == 0
        assert created_report is not None
        assert created_report.report_json == {"summary": "strong match"}
        assert created_snapshot is not None
        assert created_snapshot.snapshot_json == {"count": 12}
        assert created_application is not None
        assert created_application.resume_id == resume.id
        assert created_experience_chunk is not None
        assert created_experience_chunk.metadata_ == {"topic": "backend"}


def test_core_model_indexes_are_declared() -> None:
    index_names = {
        index.name for table in Base.metadata.tables.values() for index in table.indexes
    }

    assert "ix_resumes_user_id" in index_names
    assert "ix_resumes_content_hash" in index_names
    assert "ix_jobs_content_hash" in index_names
    assert "ix_analysis_tasks_status" in index_names
    assert "ix_user_applications_status" in index_names
    assert "ix_experience_documents_user_id" in index_names
    assert "ix_experience_chunks_document_id" in index_names
    assert "ix_experience_chunks_embedding_hnsw" in index_names
