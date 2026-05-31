from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSessionDep, SettingsDep, StorageDep
from app.db.models import Resume
from app.services.dev_user import get_or_create_development_user
from app.services.parsing import extract_and_update_resume_text

router = APIRouter(tags=["resumes"])

_SUPPORTED_FILE_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".txt": "text/plain",
}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_resume(
    db: DbSessionDep,
    storage: StorageDep,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
    user_id: Annotated[uuid.UUID | None, Form()] = None,
) -> dict[str, str]:
    file_type = _detect_file_type(file.filename)
    file_bytes = await file.read(settings.max_resume_upload_size_bytes + 1)

    if len(file_bytes) > settings.max_resume_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File is too large",
        )

    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is empty",
        )

    user = get_or_create_development_user(db, user_id)
    content_hash = hashlib.sha256(file_bytes).hexdigest()
    existing_resume = db.scalar(
        select(Resume)
        .where(
            Resume.user_id == user.id,
            Resume.content_hash == content_hash,
            Resume.parsed_json.is_not(None),
        )
        .order_by(Resume.created_at.desc())
    )
    stored_path = storage.save_file(file_bytes, file.filename or "resume", file_type)
    resume = Resume(
        user=user,
        original_filename=file.filename or "resume",
        file_path=stored_path,
        file_type=file_type,
        content_hash=content_hash,
        parsed_json=existing_resume.parsed_json if existing_resume else None,
    )
    extract_and_update_resume_text(db, resume, file_bytes)

    try:
        db.add(resume)
        db.commit()
        db.refresh(resume)
    except SQLAlchemyError as exc:
        db.rollback()
        storage.delete_file(stored_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create resume record",
        ) from exc

    return {
        "resume_id": str(resume.id),
        "filename": resume.original_filename,
        "file_type": resume.file_type,
        "created_at": resume.created_at.isoformat(),
    }


def _detect_file_type(filename: str | None) -> str:
    suffix = Path(filename or "").suffix.lower()
    file_type = _SUPPORTED_FILE_TYPES.get(suffix)
    if file_type is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type",
        )
    return file_type
