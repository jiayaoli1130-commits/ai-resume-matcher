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

from app.api.routes import analysis
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.models import AnalysisTask, Job, Resume, User
from app.db.session import get_db
from app.main import app
from app.services.dev_user import DEFAULT_DEV_USER_ID


@pytest.fixture
def client_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, object, list[tuple[str, list[str]]]]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    settings = Settings(
        database_url="sqlite://",
        local_storage_dir=tmp_path / "uploads",
    )
    sent_tasks: list[tuple[str, list[str]]] = []

    def override_db() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    def enqueue_analysis_task(task_id: uuid.UUID) -> str:
        sent_tasks.append(("worker.run_resume_analysis_task", [str(task_id)]))
        return "celery-123"

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    monkeypatch.setattr(analysis, "_enqueue_analysis_task", enqueue_analysis_task)

    try:
        yield TestClient(app), engine, sent_tasks
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_submit_analysis_creates_job_task_and_enqueues_celery(
    client_context: tuple[TestClient, object, list[tuple[str, list[str]]]],
) -> None:
    client, engine, sent_tasks = client_context
    user_id, resume_id = _create_resume(engine)

    response = client.post(
        "/api/analysis",
        json={
            "resume_id": str(resume_id),
            "job_description": "Build Python APIs with FastAPI.",
            "job_title": "Backend Engineer",
            "company": "Example Co",
            "location": "Remote",
            "user_id": str(user_id),
        },
    )

    assert response.status_code == 202
    body = response.json()
    assert uuid.UUID(body["task_id"])
    assert body == {
        "task_id": body["task_id"],
        "status": "pending",
        "progress": 0,
    }

    with Session(engine) as session:
        job = session.scalar(select(Job))
        task = session.scalar(select(AnalysisTask))

        assert job is not None
        assert job.user_id == user_id
        assert job.title == "Backend Engineer"
        assert job.company == "Example Co"
        assert job.location == "Remote"
        assert job.raw_description == "Build Python APIs with FastAPI."
        assert job.content_hash == hashlib.sha256(
            b"Build Python APIs with FastAPI."
        ).hexdigest()

        assert task is not None
        assert str(task.id) == body["task_id"]
        assert task.user_id == user_id
        assert task.resume_id == resume_id
        assert task.job_id == job.id
        assert task.status == "pending"
        assert task.progress == 0
        assert task.current_step == "Queued"
        assert task.celery_task_id == "celery-123"

    assert sent_tasks == [
        ("worker.run_resume_analysis_task", [body["task_id"]]),
    ]


def test_submit_analysis_reuses_parsed_json_for_same_job_description(
    client_context: tuple[TestClient, object, list[tuple[str, list[str]]]],
) -> None:
    client, engine, _ = client_context
    user_id, resume_id = _create_resume(engine)
    job_description = "Build Python APIs with FastAPI."
    parsed_json = {"role_title": "Backend Engineer"}

    with Session(engine) as session:
        cached_job = Job(
            user_id=user_id,
            raw_description=job_description,
            parsed_json=parsed_json,
            content_hash=hashlib.sha256(job_description.encode()).hexdigest(),
        )
        session.add(cached_job)
        session.commit()

    response = client.post(
        "/api/analysis",
        json={
            "resume_id": str(resume_id),
            "job_description": job_description,
            "user_id": str(user_id),
        },
    )

    assert response.status_code == 202
    body = response.json()

    with Session(engine) as session:
        jobs = session.scalars(
            select(Job).where(Job.raw_description == job_description)
        ).all()
        task = session.get(AnalysisTask, uuid.UUID(body["task_id"]))
        assert task is not None
        created_job = session.get(Job, task.job_id)

        assert len(jobs) == 2
        assert created_job is not None
        assert created_job.content_hash == hashlib.sha256(
            job_description.encode()
        ).hexdigest()
        assert created_job.parsed_json == parsed_json


def test_submit_analysis_uses_default_dev_user_when_user_id_is_omitted(
    client_context: tuple[TestClient, object, list[tuple[str, list[str]]]],
) -> None:
    client, engine, sent_tasks = client_context
    _, resume_id = _create_resume(engine, DEFAULT_DEV_USER_ID)

    response = client.post(
        "/api/analysis",
        json={
            "resume_id": str(resume_id),
            "job_description": "Build APIs.",
        },
    )

    assert response.status_code == 202
    with Session(engine) as session:
        task = session.scalar(select(AnalysisTask))

        assert task is not None
        assert task.user_id == DEFAULT_DEV_USER_ID

    assert len(sent_tasks) == 1


def test_submit_analysis_does_not_use_another_resume_when_user_id_is_omitted(
    client_context: tuple[TestClient, object, list[tuple[str, list[str]]]],
) -> None:
    client, engine, sent_tasks = client_context
    _, resume_id = _create_resume(engine)

    response = client.post(
        "/api/analysis",
        json={
            "resume_id": str(resume_id),
            "job_description": "Build APIs.",
        },
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Resume not found"}
    assert sent_tasks == []

    with Session(engine) as session:
        assert session.scalar(select(Job)) is None
        assert session.scalar(select(AnalysisTask)) is None


def test_submit_analysis_rejects_resume_from_another_user(
    client_context: tuple[TestClient, object, list[tuple[str, list[str]]]],
) -> None:
    client, engine, sent_tasks = client_context
    _, resume_id = _create_resume(engine)

    response = client.post(
        "/api/analysis",
        json={
            "resume_id": str(resume_id),
            "job_description": "Build APIs.",
            "user_id": str(uuid.uuid4()),
        },
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Resume not found"}
    assert sent_tasks == []

    with Session(engine) as session:
        assert session.scalar(select(Job)) is None
        assert session.scalar(select(AnalysisTask)) is None


def test_get_analysis_task_status_returns_owned_task(
    client_context: tuple[TestClient, object, list[tuple[str, list[str]]]],
) -> None:
    client, engine, _ = client_context
    user_id, resume_id = _create_resume(engine)
    task_id = _create_analysis_task(engine, user_id, resume_id)

    response = client.get(
        f"/api/analysis/{task_id}/status",
        params={"user_id": str(user_id)},
    )

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "task_id": str(task_id),
        "status": "running",
        "progress": 40,
        "current_step": "Parsing resume",
        "error_message": None,
        "created_at": body["created_at"],
        "updated_at": body["updated_at"],
        "finished_at": None,
    }
    assert body["created_at"]
    assert body["updated_at"]


def test_get_analysis_task_status_uses_default_dev_user_when_user_id_is_omitted(
    client_context: tuple[TestClient, object, list[tuple[str, list[str]]]],
) -> None:
    client, engine, _ = client_context
    _, resume_id = _create_resume(engine, DEFAULT_DEV_USER_ID)
    task_id = _create_analysis_task(engine, DEFAULT_DEV_USER_ID, resume_id)

    response = client.get(f"/api/analysis/{task_id}/status")

    assert response.status_code == 200
    assert response.json()["task_id"] == str(task_id)


def test_get_analysis_task_status_returns_404_for_missing_task(
    client_context: tuple[TestClient, object, list[tuple[str, list[str]]]],
) -> None:
    client, engine, _ = client_context
    user_id, _ = _create_resume(engine)

    response = client.get(
        f"/api/analysis/{uuid.uuid4()}/status",
        params={"user_id": str(user_id)},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Analysis task not found"}


def test_get_analysis_task_status_returns_404_for_another_user(
    client_context: tuple[TestClient, object, list[tuple[str, list[str]]]],
) -> None:
    client, engine, _ = client_context
    user_id, resume_id = _create_resume(engine)
    task_id = _create_analysis_task(engine, user_id, resume_id)

    response = client.get(
        f"/api/analysis/{task_id}/status",
        params={"user_id": str(uuid.uuid4())},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Analysis task not found"}


def _create_resume(
    engine: object,
    user_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    with Session(engine) as session:
        if user_id is None:
            user = User(display_name="Candidate")
        else:
            user = User(id=user_id, display_name="Candidate")
        resume = Resume(
            user=user,
            original_filename="resume.txt",
            file_path="resume.txt",
            file_type="text/plain",
            raw_text="Jane Chen\nPython FastAPI",
            content_hash=uuid.uuid4().hex,
        )
        session.add_all([user, resume])
        session.commit()
        return user.id, resume.id


def _create_analysis_task(
    engine: object,
    user_id: uuid.UUID,
    resume_id: uuid.UUID,
) -> uuid.UUID:
    with Session(engine) as session:
        job = Job(
            user_id=user_id,
            raw_description="Build FastAPI services.",
            content_hash=uuid.uuid4().hex,
        )
        task = AnalysisTask(
            user_id=user_id,
            resume_id=resume_id,
            job=job,
            status="running",
            progress=40,
            current_step="Parsing resume",
        )
        session.add(task)
        session.commit()
        return task.id
