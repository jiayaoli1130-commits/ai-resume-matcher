from __future__ import annotations

import hashlib
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSessionDep
from app.db.models import AnalysisReport, AnalysisTask, Job, Resume
from app.schemas.report import ReportAIOutput
from app.services.dev_user import resolve_development_user_id

router = APIRouter(tags=["analysis"])


class AnalysisSubmissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    resume_id: uuid.UUID
    job_description: str = Field(min_length=1)
    job_title: str | None = Field(default=None, min_length=1)
    company: str | None = Field(default=None, min_length=1)
    location: str | None = Field(default=None, min_length=1)
    user_id: uuid.UUID | None = None


class AnalysisSubmissionResponse(BaseModel):
    task_id: uuid.UUID
    status: str
    progress: int


class AnalysisTaskStatusResponse(BaseModel):
    task_id: uuid.UUID
    status: str
    progress: int
    current_step: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None


class AnalysisReportPendingResponse(BaseModel):
    task_id: uuid.UUID
    status: str
    progress: int
    current_step: str | None
    message: str


class AnalysisReportFailedResponse(BaseModel):
    task_id: uuid.UUID
    status: str
    error_message: str | None


@router.post(
    "",
    response_model=AnalysisSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_analysis(
    payload: AnalysisSubmissionRequest,
    db: DbSessionDep,
) -> AnalysisSubmissionResponse:
    resume = db.get(Resume, payload.resume_id)
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found",
        )

    user_id = resolve_development_user_id(db, payload.user_id)
    if resume.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found",
        )

    content_hash = hashlib.sha256(payload.job_description.encode()).hexdigest()
    existing_job = db.scalar(
        select(Job)
        .where(
            Job.content_hash == content_hash,
            Job.parsed_json.is_not(None),
        )
        .order_by(Job.created_at.desc())
    )
    job = Job(
        user_id=user_id,
        title=payload.job_title,
        company=payload.company,
        location=payload.location,
        raw_description=payload.job_description,
        parsed_json=existing_job.parsed_json if existing_job else None,
        content_hash=content_hash,
    )
    task = AnalysisTask(
        user_id=user_id,
        resume_id=resume.id,
        job=job,
        status="pending",
        progress=0,
        current_step="Queued",
    )

    try:
        db.add(task)
        db.commit()
        db.refresh(task)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create analysis task",
        ) from exc

    try:
        task.celery_task_id = _enqueue_analysis_task(task.id)
    except Exception as exc:
        task.status = "failed"
        task.current_step = "Queueing failed"
        task.error_message = "Failed to enqueue analysis task"
        db.add(task)
        db.commit()
        db.refresh(task)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to enqueue analysis task",
        ) from exc

    try:
        db.add(task)
        db.commit()
        db.refresh(task)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save celery task id",
        ) from exc

    return AnalysisSubmissionResponse(
        task_id=task.id,
        status=task.status,
        progress=task.progress,
    )


@router.get(
    "/{task_id}/report",
    response_model=ReportAIOutput,
    responses={
        status.HTTP_202_ACCEPTED: {"model": AnalysisReportPendingResponse},
        status.HTTP_409_CONFLICT: {"model": AnalysisReportFailedResponse},
    },
)
def get_analysis_report(
    task_id: uuid.UUID,
    db: DbSessionDep,
    user_id: uuid.UUID | None = None,
) -> ReportAIOutput | JSONResponse:
    resolved_user_id = resolve_development_user_id(db, user_id)
    task = db.scalar(
        select(AnalysisTask).where(
            AnalysisTask.id == task_id,
            AnalysisTask.user_id == resolved_user_id,
        )
    )
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis task not found",
        )

    if task.status in {"pending", "running"}:
        pending = AnalysisReportPendingResponse(
            task_id=task.id,
            status=task.status,
            progress=task.progress,
            current_step=task.current_step,
            message="Analysis report is not ready yet",
        )
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content=pending.model_dump(mode="json"),
        )

    if task.status == "failed":
        failed = AnalysisReportFailedResponse(
            task_id=task.id,
            status=task.status,
            error_message=task.error_message,
        )
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=failed.model_dump(mode="json"),
        )

    report = db.scalar(
        select(AnalysisReport).where(
            AnalysisReport.task_id == task.id,
            AnalysisReport.user_id == resolved_user_id,
        )
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis report not found",
        )

    return ReportAIOutput.model_validate(_report_schema_payload(report.report_json))


@router.get("/{task_id}/status", response_model=AnalysisTaskStatusResponse)
def get_analysis_task_status(
    task_id: uuid.UUID,
    db: DbSessionDep,
    user_id: uuid.UUID | None = None,
) -> AnalysisTaskStatusResponse:
    resolved_user_id = resolve_development_user_id(db, user_id)
    task = db.scalar(
        select(AnalysisTask).where(
            AnalysisTask.id == task_id,
            AnalysisTask.user_id == resolved_user_id,
        )
    )
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis task not found",
        )

    return AnalysisTaskStatusResponse(
        task_id=task.id,
        status=task.status,
        progress=task.progress,
        current_step=task.current_step,
        error_message=task.error_message,
        created_at=task.created_at,
        updated_at=task.updated_at,
        finished_at=task.finished_at,
    )


def _report_schema_payload(report_json: dict[str, Any]) -> dict[str, Any]:
    return {
        field_name: report_json[field_name]
        for field_name in ReportAIOutput.model_fields
        if field_name in report_json
    }


def _enqueue_analysis_task(task_id: uuid.UUID) -> str:
    from app.core.celery_client import celery_client

    celery_result = celery_client.send_task(
        "worker.run_resume_analysis_task",
        args=[str(task_id)],
    )
    return str(celery_result.id)
