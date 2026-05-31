from __future__ import annotations

import uuid

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Job
from app.schemas.job import JobStructuredData
from app.services.cache import RedisCache, get_redis_cache
from app.services.llm import LLMClient, get_llm_client


class JobParserError(RuntimeError):
    """Raised when a job description cannot be loaded or parsed."""


SYSTEM_PROMPT = """You extract structured data from job descriptions.

Rules:
- Use only facts explicitly present in the job description text.
- Do not invent salary, company, location, role title, skills, seniority, domain,
  responsibilities, experience, education, or keywords.
- If a value is missing or uncertain, use null for optional scalar fields and []
  for lists.
- Separate must-have skills from nice-to-have skills based on the wording in the
  job description.
- Detect seniority from explicit titles, years of experience, or seniority words
  present in the source text only.
- Put caveats, missing critical fields, or ambiguity in warnings.
- Set extraction_confidence between 0 and 1 based on source completeness and clarity.
- Return valid JSON matching the requested schema and nothing else.
"""


def parse_job(
    db: Session,
    job_id: uuid.UUID | str,
    *,
    llm_client: LLMClient | None = None,
    cache: RedisCache | None = None,
) -> JobStructuredData:
    job_uuid = _coerce_job_id(job_id)
    job = db.get(Job, job_uuid)
    if job is None:
        raise JobParserError(f"Job not found: {job_uuid}")

    redis_cache = cache or get_redis_cache()
    cached_parsed_jd = redis_cache.get_parsed_jd(job.content_hash)
    if cached_parsed_jd is not None:
        structured_data = JobStructuredData.model_validate(cached_parsed_jd)
        job.parsed_json = structured_data.model_dump(mode="json")
        db.add(job)
        db.commit()
        db.refresh(job)
        return structured_data

    cached_job = _find_cached_job(db, job)
    if cached_job is not None:
        job.parsed_json = cached_job.parsed_json
        db.add(job)
        db.commit()
        db.refresh(job)
        structured_data = JobStructuredData.model_validate(job.parsed_json)
        redis_cache.set_parsed_jd(
            job.content_hash,
            structured_data.model_dump(mode="json"),
        )
        return structured_data

    raw_description = job.raw_description
    if not raw_description.strip():
        raise JobParserError(f"Job raw_description is empty: {job_uuid}")

    llm = llm_client or get_llm_client()
    response = llm.generate_json(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=_build_user_prompt(raw_description),
        response_schema=JobStructuredData,
    )

    try:
        structured_data = JobStructuredData.model_validate(response)
    except ValidationError:
        db.rollback()
        raise

    job.parsed_json = structured_data.model_dump(mode="json")
    db.add(job)
    db.commit()
    db.refresh(job)
    redis_cache.set_parsed_jd(job.content_hash, structured_data.model_dump(mode="json"))
    return structured_data


def _coerce_job_id(job_id: uuid.UUID | str) -> uuid.UUID:
    if isinstance(job_id, uuid.UUID):
        return job_id

    try:
        return uuid.UUID(job_id)
    except ValueError as exc:
        raise JobParserError(f"Invalid job_id: {job_id}") from exc


def _find_cached_job(db: Session, job: Job) -> Job | None:
    if job.parsed_json:
        return job

    return db.scalar(
        select(Job)
        .where(
            Job.content_hash == job.content_hash,
            Job.id != job.id,
            Job.parsed_json.is_not(None),
        )
        .order_by(Job.created_at.desc())
    )


def _build_user_prompt(raw_description: str) -> str:
    return f"""Extract structured job description data from the text below.

Only use information inside <job_description>. Do not infer missing information
from common knowledge, role titles, company reputation, or surrounding metadata.

<job_description>
{raw_description}
</job_description>
"""
