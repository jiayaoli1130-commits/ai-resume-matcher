from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel as PydanticBaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AnalysisReport, AnalysisTask, Job, Resume, UserApplication
from app.schemas.job import JobStructuredData
from app.schemas.report import ReportAIOutput
from app.schemas.resume import ResumeStructuredData
from app.services.job_parser import parse_job
from app.services.matching.probability import estimate_interview_probability
from app.services.matching.scoring import MatchingScoreResult, score_resume_job_match
from app.services.parsing import extract_and_update_resume_text
from app.services.resume_parser import parse_resume
from app.services.storage.base import Storage
from app.services.storage.factory import get_storage

ResumeParser = Callable[[Session, uuid.UUID], ResumeStructuredData]
JobParser = Callable[[Session, uuid.UUID], JobStructuredData]
Scorer = Callable[[Mapping[str, Any], Mapping[str, Any]], MatchingScoreResult]


class AnalysisTaskNotFoundError(RuntimeError):
    """Raised when an analysis task cannot be found."""


def run_resume_analysis(
    db: Session,
    task_id: uuid.UUID | str,
    *,
    resume_parser: ResumeParser | None = None,
    job_parser: JobParser | None = None,
    scorer: Scorer | None = None,
    storage: Storage | None = None,
) -> AnalysisReport:
    task_uuid = _coerce_task_id(task_id)
    task = db.get(AnalysisTask, task_uuid)
    if task is None:
        raise AnalysisTaskNotFoundError(f"Analysis task not found: {task_uuid}")

    existing_report = _get_existing_report(db, task.id)
    if task.status == "succeeded" and existing_report is not None:
        return existing_report

    try:
        _update_task(db, task, status="running", progress=5, step="Starting analysis")

        resume = db.get(Resume, task.resume_id)
        job = db.get(Job, task.job_id)
        if resume is None:
            raise ValueError(f"Resume not found: {task.resume_id}")
        if job is None:
            raise ValueError(f"Job not found: {task.job_id}")

        _ensure_resume_text(db, resume, storage=storage)
        _update_task(db, task, progress=15, step="Resume text ready")

        resume_data = _load_or_parse_resume(
            db,
            resume,
            resume_parser=resume_parser,
        )
        _update_task(db, task, progress=35, step="Resume parsed")

        job_data = _load_or_parse_job(db, job, job_parser=job_parser)
        _update_task(db, task, progress=50, step="Job parsed")

        score_result = (scorer or score_resume_job_match)(
            _as_dict(resume_data),
            _as_dict(job_data),
        )
        _update_task(db, task, progress=70, step="Matching scored")

        competition_score = _competition_score(score_result)
        probability = estimate_interview_probability(
            overall_score=score_result.overall_score,
            competition_score=competition_score,
            seniority=job_data.seniority,
            user_application_stats=_application_stats(db, task.user_id),
        )
        _update_task(db, task, progress=80, step="Interview probability estimated")

        report_json = _build_report_json(
            resume_data=resume_data,
            job_data=job_data,
            score_result=score_result,
            competition_score=competition_score,
            probability=probability,
        )
        report = _upsert_report(
            db,
            task=task,
            report_json=report_json,
            score_result=score_result,
        )
        _update_task(db, task, progress=90, step="Report saved")

        task.status = "succeeded"
        task.progress = 100
        task.current_step = "Analysis complete"
        task.error_message = None
        task.finished_at = datetime.now(UTC)
        db.add(task)
        db.commit()
        db.refresh(report)
        return report
    except Exception as exc:
        db.rollback()
        failed_task = db.get(AnalysisTask, task_uuid)
        if failed_task is not None:
            failed_task.status = "failed"
            failed_task.error_message = str(exc)
            failed_task.current_step = "Analysis failed"
            db.add(failed_task)
            db.commit()
        raise


def _coerce_task_id(task_id: uuid.UUID | str) -> uuid.UUID:
    if isinstance(task_id, uuid.UUID):
        return task_id

    try:
        return uuid.UUID(task_id)
    except ValueError as exc:
        raise ValueError(f"Invalid task_id: {task_id}") from exc


def _update_task(
    db: Session,
    task: AnalysisTask,
    *,
    progress: int,
    step: str,
    status: str | None = None,
) -> None:
    if status is not None:
        task.status = status
    task.progress = progress
    task.current_step = step
    task.error_message = None
    db.add(task)
    db.commit()
    db.refresh(task)


def _ensure_resume_text(
    db: Session,
    resume: Resume,
    *,
    storage: Storage | None,
) -> None:
    if resume.raw_text and resume.raw_text.strip():
        return

    file_bytes = (storage or get_storage()).read_file(resume.file_path)
    result = extract_and_update_resume_text(db, resume, file_bytes)
    if not result.text.strip():
        raise ValueError("Resume raw_text is empty after text extraction.")
    db.commit()
    db.refresh(resume)


def _load_or_parse_resume(
    db: Session,
    resume: Resume,
    *,
    resume_parser: ResumeParser | None,
) -> ResumeStructuredData:
    if resume.parsed_json:
        return ResumeStructuredData.model_validate(resume.parsed_json)
    parser = resume_parser or _parse_resume
    return parser(db, resume.id)


def _load_or_parse_job(
    db: Session,
    job: Job,
    *,
    job_parser: JobParser | None,
) -> JobStructuredData:
    if job.parsed_json:
        return JobStructuredData.model_validate(job.parsed_json)
    parser = job_parser or _parse_job
    return parser(db, job.id)


def _parse_resume(db: Session, resume_id: uuid.UUID) -> ResumeStructuredData:
    return parse_resume(db, resume_id)


def _parse_job(db: Session, job_id: uuid.UUID) -> JobStructuredData:
    return parse_job(db, job_id)


def _application_stats(db: Session, user_id: uuid.UUID) -> dict[str, int]:
    applications = db.scalars(
        select(UserApplication).where(UserApplication.user_id == user_id)
    ).all()
    interview_count = sum(
        1
        for application in applications
        if application.status.strip().lower() in {"interview", "interviewing"}
    )
    return {
        "application_count": len(applications),
        "interview_count": interview_count,
    }


def _competition_score(score_result: MatchingScoreResult) -> int:
    return min(100, max(0, abs(score_result.competition_adjustment) * 20))


def _build_report_json(
    *,
    resume_data: ResumeStructuredData,
    job_data: JobStructuredData,
    score_result: MatchingScoreResult,
    competition_score: int,
    probability: Any,
) -> dict[str, Any]:
    strengths = _strengths(resume_data, score_result)
    weaknesses = _weaknesses(score_result)
    evidence = _evidence(score_result)
    report = ReportAIOutput(
        overall_score=score_result.overall_score,
        jd_match_score=score_result.jd_match_score,
        market_fit_score=score_result.market_fit_score,
        project_strength_score=score_result.project_strength_score,
        resume_quality_score=score_result.resume_quality_score,
        tech_stack_score=score_result.tech_stack_score,
        competition_score=competition_score,
        interview_probability_range={
            "minimum": probability.probability_min,
            "maximum": probability.probability_max,
        },
        strengths=strengths,
        weaknesses=weaknesses,
        missing_skills=score_result.missing_skills,
        suggested_resume_bullets=_suggested_bullets(score_result),
        action_plan=_action_plan(score_result),
        evidence=evidence,
        caveats=[
            *resume_data.warnings,
            *job_data.warnings,
            probability.explanation,
        ],
    )
    data = report.model_dump(mode="json")
    data["matched_skills"] = score_result.matched_skills
    data["weak_evidence"] = score_result.weak_evidence
    data["score_reasons"] = score_result.score_reasons
    data["probability_confidence"] = probability.confidence
    return data


def _strengths(
    resume_data: ResumeStructuredData,
    score_result: MatchingScoreResult,
) -> list[str]:
    strengths = list(resume_data.raw_strengths)
    if score_result.matched_skills:
        strengths.append(
            "Matched skills: " + ", ".join(score_result.matched_skills) + "."
        )
    if score_result.overall_score >= 70:
        strengths.append("Overall match score is strong.")
    return strengths or ["Resume has some evidence relevant to the job."]


def _weaknesses(score_result: MatchingScoreResult) -> list[str]:
    weaknesses = list(score_result.weak_evidence)
    if score_result.missing_skills:
        weaknesses.append(
            "Missing skills: " + ", ".join(score_result.missing_skills) + "."
        )
    return weaknesses or ["No major weaknesses were detected by the scoring engine."]


def _evidence(score_result: MatchingScoreResult) -> list[dict[str, str]]:
    evidence: list[dict[str, str]] = []
    for score_name, reasons in score_result.score_reasons.items():
        if not reasons:
            continue
        evidence.append(
            {
                "claim": score_name,
                "source": "matching_scoring_engine",
                "detail": reasons[0],
            }
        )
    return evidence or [
        {
            "claim": "Scoring completed",
            "source": "matching_scoring_engine",
            "detail": "The scoring engine completed without detailed reasons.",
        }
    ]


def _suggested_bullets(score_result: MatchingScoreResult) -> list[str]:
    return [
        f"Add specific resume evidence for {skill} if you have real experience."
        for skill in score_result.missing_skills[:5]
    ]


def _action_plan(score_result: MatchingScoreResult) -> list[dict[str, str]]:
    if score_result.missing_skills:
        return [
            {
                "priority": "high",
                "action": "Address missing must-have and nice-to-have skills.",
                "rationale": "The scoring engine found skill gaps against the JD.",
            }
        ]
    return [
        {
            "priority": "medium",
            "action": "Strengthen quantified evidence in the resume.",
            "rationale": "Clear metrics improve reviewer confidence.",
        }
    ]


def _upsert_report(
    db: Session,
    *,
    task: AnalysisTask,
    report_json: dict[str, Any],
    score_result: MatchingScoreResult,
) -> AnalysisReport:
    report = _get_existing_report(db, task.id)
    probability_range = report_json["interview_probability_range"]
    if report is None:
        report = AnalysisReport(
            user_id=task.user_id,
            task_id=task.id,
            resume_id=task.resume_id,
            job_id=task.job_id,
            overall_score=score_result.overall_score,
            interview_probability_min=probability_range["minimum"],
            interview_probability_max=probability_range["maximum"],
            report_json=report_json,
        )
    else:
        report.overall_score = score_result.overall_score
        report.interview_probability_min = probability_range["minimum"]
        report.interview_probability_max = probability_range["maximum"]
        report.report_json = report_json

    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def _get_existing_report(db: Session, task_id: uuid.UUID) -> AnalysisReport | None:
    return db.scalar(select(AnalysisReport).where(AnalysisReport.task_id == task_id))


def _as_dict(value: Mapping[str, Any] | PydanticBaseModel) -> dict[str, Any]:
    if isinstance(value, PydanticBaseModel):
        return value.model_dump(mode="json")
    return dict(value)
