from __future__ import annotations

import uuid

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Resume
from app.schemas.resume import ResumeStructuredData
from app.services.llm import LLMClient, get_llm_client
from app.services.parsing import extract_and_update_resume_text
from app.services.storage.base import Storage
from app.services.storage.factory import get_storage


class ResumeParserError(RuntimeError):
    """Raised when a resume cannot be loaded or parsed."""


SYSTEM_PROMPT = """You extract structured data from resumes.

Rules:
- Use only facts explicitly present in the resume text.
- Do not invent names, dates, employers, schools, titles, skills, links, or metrics.
- If a value is missing or uncertain, use null for optional scalar fields and []
  for lists.
- Preserve dates as written when no exact normalized date is obvious.
- Separate responsibilities from quantified achievements when possible.
- Put caveats, missing critical fields, OCR issues, or ambiguity in warnings.
- Set extraction_confidence between 0 and 1 based on source completeness and clarity.
- Return valid JSON matching the requested schema and nothing else.
"""


def parse_resume(
    db: Session,
    resume_id: uuid.UUID | str,
    *,
    llm_client: LLMClient | None = None,
    storage: Storage | None = None,
) -> ResumeStructuredData:
    resume_uuid = _coerce_resume_id(resume_id)
    resume = db.get(Resume, resume_uuid)
    if resume is None:
        raise ResumeParserError(f"Resume not found: {resume_uuid}")

    cached_resume = _find_cached_resume(db, resume)
    if cached_resume is not None:
        resume.parsed_json = cached_resume.parsed_json
        db.add(resume)
        db.commit()
        db.refresh(resume)
        return ResumeStructuredData.model_validate(resume.parsed_json)

    raw_text = _ensure_raw_text(db, resume, storage=storage)
    llm = llm_client or get_llm_client()
    response = llm.generate_json(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=_build_user_prompt(raw_text),
        response_schema=ResumeStructuredData,
    )

    try:
        structured_data = ResumeStructuredData.model_validate(response)
    except ValidationError:
        db.rollback()
        raise

    resume.parsed_json = structured_data.model_dump(mode="json")
    db.add(resume)
    db.commit()
    db.refresh(resume)
    return structured_data


def _coerce_resume_id(resume_id: uuid.UUID | str) -> uuid.UUID:
    if isinstance(resume_id, uuid.UUID):
        return resume_id

    try:
        return uuid.UUID(resume_id)
    except ValueError as exc:
        raise ResumeParserError(f"Invalid resume_id: {resume_id}") from exc


def _find_cached_resume(db: Session, resume: Resume) -> Resume | None:
    if resume.parsed_json:
        return resume

    return db.scalar(
        select(Resume)
        .where(
            Resume.user_id == resume.user_id,
            Resume.content_hash == resume.content_hash,
            Resume.id != resume.id,
            Resume.parsed_json.is_not(None),
        )
        .order_by(Resume.created_at.desc())
    )


def _ensure_raw_text(
    db: Session,
    resume: Resume,
    *,
    storage: Storage | None,
) -> str:
    if resume.raw_text and resume.raw_text.strip():
        return resume.raw_text

    file_bytes = (storage or get_storage()).read_file(resume.file_path)
    result = extract_and_update_resume_text(db, resume, file_bytes)
    if not result.text.strip():
        raise ResumeParserError("Resume raw_text is empty after text extraction.")

    db.flush()
    return result.text


def _build_user_prompt(raw_text: str) -> str:
    return f"""Extract structured resume data from the text below.

Only use information inside <resume_text>. Do not infer missing information
from common knowledge, email domains, company names, or job titles.

<resume_text>
{raw_text}
</resume_text>
"""
