from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.models import AnalysisReport, AnalysisTask, Job, Resume, User
from app.db.session import get_db
from app.main import app
from app.services.dev_user import DEFAULT_DEV_USER_ID


@pytest.fixture
def client_context(tmp_path: Path) -> Iterator[tuple[TestClient, object]]:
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

    def override_db() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings

    try:
        yield TestClient(app), engine
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_get_analysis_report_returns_completed_report(
    client_context: tuple[TestClient, object],
) -> None:
    client, engine = client_context
    user_id, task_id = _create_task_with_report(engine)

    response = client.get(
        f"/api/analysis/{task_id}/report",
        params={"user_id": str(user_id)},
    )

    assert response.status_code == 200
    assert response.json() == _expected_report_json()


def test_get_analysis_report_uses_default_dev_user_when_user_id_is_omitted(
    client_context: tuple[TestClient, object],
) -> None:
    client, engine = client_context
    _, task_id = _create_task_with_report(engine, DEFAULT_DEV_USER_ID)

    response = client.get(f"/api/analysis/{task_id}/report")

    assert response.status_code == 200
    assert response.json() == _expected_report_json()


@pytest.mark.parametrize("task_status", ["pending", "running"])
def test_get_analysis_report_returns_202_for_incomplete_task(
    client_context: tuple[TestClient, object],
    task_status: str,
) -> None:
    client, engine = client_context
    user_id, task_id = _create_task(engine, status=task_status)

    response = client.get(
        f"/api/analysis/{task_id}/report",
        params={"user_id": str(user_id)},
    )

    assert response.status_code == 202
    assert response.json() == {
        "task_id": str(task_id),
        "status": task_status,
        "progress": 25,
        "current_step": "Scoring",
        "message": "Analysis report is not ready yet",
    }


def test_get_analysis_report_returns_error_details_for_failed_task(
    client_context: tuple[TestClient, object],
) -> None:
    client, engine = client_context
    user_id, task_id = _create_task(
        engine,
        status="failed",
        error_message="resume validation failed",
    )

    response = client.get(
        f"/api/analysis/{task_id}/report",
        params={"user_id": str(user_id)},
    )

    assert response.status_code == 409
    assert response.json() == {
        "task_id": str(task_id),
        "status": "failed",
        "error_message": "resume validation failed",
    }


def test_get_analysis_report_returns_404_for_missing_task(
    client_context: tuple[TestClient, object],
) -> None:
    client, engine = client_context
    user_id, _ = _create_task(engine, status="pending")

    response = client.get(
        f"/api/analysis/{uuid.uuid4()}/report",
        params={"user_id": str(user_id)},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Analysis task not found"}


def test_get_analysis_report_returns_404_for_another_user(
    client_context: tuple[TestClient, object],
) -> None:
    client, engine = client_context
    _, task_id = _create_task_with_report(engine)

    response = client.get(
        f"/api/analysis/{task_id}/report",
        params={"user_id": str(uuid.uuid4())},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Analysis task not found"}


def _create_task_with_report(
    engine: object,
    user_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    with Session(engine) as session:
        user, resume, job, task = _build_task(status="succeeded", user_id=user_id)
        report = AnalysisReport(
            user=user,
            task=task,
            resume=resume,
            job=job,
            overall_score=82,
            interview_probability_min=45,
            interview_probability_max=70,
            report_json={**_expected_report_json(), "matched_skills": ["FastAPI"]},
        )
        session.add(report)
        session.commit()
        return user.id, task.id


def _create_task(
    engine: object,
    *,
    status: str,
    error_message: str | None = None,
    user_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    with Session(engine) as session:
        user, _, _, task = _build_task(
            status=status,
            error_message=error_message,
            user_id=user_id,
        )
        session.add(task)
        session.commit()
        return user.id, task.id


def _build_task(
    *,
    status: str,
    error_message: str | None = None,
    user_id: uuid.UUID | None = None,
) -> tuple[User, Resume, Job, AnalysisTask]:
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
    job = Job(
        user=user,
        title="Backend Engineer",
        raw_description="Build Python APIs with FastAPI.",
        content_hash=uuid.uuid4().hex,
    )
    task = AnalysisTask(
        user=user,
        resume=resume,
        job=job,
        status=status,
        progress=25,
        current_step="Scoring",
        error_message=error_message,
    )
    return user, resume, job, task


def _expected_report_json() -> dict[str, object]:
    return {
        "overall_score": 82,
        "jd_match_score": 86,
        "market_fit_score": 78,
        "project_strength_score": 80,
        "resume_quality_score": 75,
        "tech_stack_score": 88,
        "competition_score": 70,
        "interview_probability_range": {
            "minimum": 45,
            "maximum": 70,
        },
        "strengths": ["Python/FastAPI experience matches core JD needs."],
        "weaknesses": ["Resume lacks explicit cloud deployment metrics."],
        "missing_skills": ["Kubernetes"],
        "suggested_resume_bullets": [
            "Built FastAPI services handling 2M monthly requests."
        ],
        "action_plan": [
            {
                "priority": "high",
                "action": "Add one quantified API reliability bullet.",
                "rationale": "The JD emphasizes production ownership.",
            }
        ],
        "evidence": [
            {
                "claim": "Strong backend API fit",
                "source": "resume.work_experience[0]",
                "detail": "Candidate reports reducing API latency by 35%.",
            }
        ],
        "caveats": ["Market fit estimate depends on limited JD detail."],
    }
