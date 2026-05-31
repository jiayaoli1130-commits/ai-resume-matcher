from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ExperienceChunk, ExperienceDocument

_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+")


@dataclass(frozen=True)
class ExperienceSearchResult:
    source_title: str
    chunk_text: str
    score: int


def search_experience_chunks(
    db: Session,
    *,
    query: str,
    limit: int,
) -> list[ExperienceSearchResult]:
    query_terms = set(_tokenize(query))
    if not query_terms:
        return []

    rows = db.execute(
        select(ExperienceChunk.chunk_text, ExperienceDocument.title)
        .join(ExperienceDocument, ExperienceChunk.document_id == ExperienceDocument.id)
        .order_by(ExperienceChunk.created_at.desc())
    ).all()

    results: list[ExperienceSearchResult] = []
    for chunk_text, title in rows:
        score = _keyword_score(chunk_text, query_terms)
        if score == 0:
            continue
        results.append(
            ExperienceSearchResult(
                source_title=title,
                chunk_text=chunk_text,
                score=score,
            )
        )

    results.sort(key=lambda result: result.score, reverse=True)
    return results[:limit]


def _keyword_score(text: str, query_terms: set[str]) -> int:
    token_counts = Counter(_tokenize(text))
    return sum(token_counts[term] for term in query_terms)


def _tokenize(text: str) -> list[str]:
    return [match.group(0).casefold() for match in _TOKEN_PATTERN.finditer(text)]
