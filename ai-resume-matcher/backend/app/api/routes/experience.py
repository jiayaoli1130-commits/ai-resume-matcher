from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import DbSessionDep
from app.services.experience_search import search_experience_chunks

router = APIRouter(tags=["experience"])


class ExperienceSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str = Field(min_length=1)
    limit: int = Field(default=5, ge=1, le=50)


class ExperienceSearchChunk(BaseModel):
    source_title: str
    chunk_text: str


class ExperienceSearchResponse(BaseModel):
    results: list[ExperienceSearchChunk]


@router.post("/search", response_model=ExperienceSearchResponse)
def search_experience(
    payload: ExperienceSearchRequest,
    db: DbSessionDep,
) -> ExperienceSearchResponse:
    results = search_experience_chunks(
        db,
        query=payload.query,
        limit=payload.limit,
    )
    return ExperienceSearchResponse(
        results=[
            ExperienceSearchChunk(
                source_title=result.source_title,
                chunk_text=result.chunk_text,
            )
            for result in results
        ]
    )
