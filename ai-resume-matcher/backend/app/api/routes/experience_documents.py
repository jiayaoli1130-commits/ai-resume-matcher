from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSessionDep
from app.db.models import ExperienceChunk, ExperienceDocument
from app.services.dev_user import get_or_create_development_user
from app.services.experience_chunking import split_text_into_chunks

router = APIRouter(tags=["experience-documents"])


class ExperienceDocumentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=512)
    raw_text: str = Field(min_length=1)
    source_type: str = Field(min_length=1, max_length=100)
    user_id: uuid.UUID | None = None

    @field_validator("title", "source_type")
    @classmethod
    def strip_required_label(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field must contain text")
        return stripped


class ExperienceDocumentCreateResponse(BaseModel):
    document_id: uuid.UUID
    title: str
    source_type: str
    chunk_count: int
    created_at: datetime


@router.post(
    "",
    response_model=ExperienceDocumentCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_experience_document(
    payload: ExperienceDocumentCreateRequest,
    db: DbSessionDep,
) -> ExperienceDocumentCreateResponse:
    chunks = split_text_into_chunks(payload.raw_text)
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="raw_text must contain text",
        )

    user = get_or_create_development_user(db, payload.user_id)
    document = ExperienceDocument(
        user=user,
        title=payload.title,
        source_type=payload.source_type,
        raw_text=payload.raw_text,
    )
    document.chunks = [
        ExperienceChunk(
            chunk_text=chunk.text,
            embedding=None,
            metadata_={
                "chunk_index": chunk.index,
                "start_char": chunk.start_char,
                "end_char": chunk.end_char,
            },
        )
        for chunk in chunks
    ]

    try:
        db.add(document)
        db.commit()
        db.refresh(document)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create experience document",
        ) from exc

    return ExperienceDocumentCreateResponse(
        document_id=document.id,
        title=document.title,
        source_type=document.source_type,
        chunk_count=len(document.chunks),
        created_at=document.created_at,
    )
