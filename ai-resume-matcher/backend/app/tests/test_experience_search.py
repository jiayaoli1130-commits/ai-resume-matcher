from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import ExperienceChunk, ExperienceDocument, User
from app.db.session import get_db
from app.main import app
from app.services.experience_search import search_experience_chunks


@pytest.fixture
def db_session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        yield session

    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client_context() -> Iterator[tuple[TestClient, object]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    def override_db() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_db

    try:
        yield TestClient(app), engine
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_search_experience_chunks_returns_top_keyword_matches(
    db_session: Session,
) -> None:
    _seed_experience_documents(db_session)

    results = search_experience_chunks(
        db_session,
        query="junior AI engineer project advice",
        limit=2,
    )

    assert [(result.source_title, result.chunk_text) for result in results] == [
        (
            "Junior AI Project Notes",
            "Junior AI engineer project project with Python model evaluation.",
        ),
        (
            "Resume Advice",
            "Resume advice for junior engineers: show project impact clearly.",
        ),
    ]


def test_search_experience_chunks_returns_empty_list_without_matches(
    db_session: Session,
) -> None:
    _seed_experience_documents(db_session)

    results = search_experience_chunks(
        db_session,
        query="kubernetes",
        limit=5,
    )

    assert results == []


def test_search_experience_endpoint_returns_source_title_and_chunk_text(
    client_context: tuple[TestClient, object],
) -> None:
    client, engine = client_context
    with Session(engine) as session:
        _seed_experience_documents(session)

    response = client.post(
        "/api/experience/search",
        json={
            "query": "junior AI engineer project advice",
            "limit": 1,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "results": [
            {
                "source_title": "Junior AI Project Notes",
                "chunk_text": (
                    "Junior AI engineer project project with Python model evaluation."
                ),
            }
        ]
    }


def _seed_experience_documents(session: Session) -> None:
    user = User(display_name="Candidate")
    project_document = ExperienceDocument(
        user=user,
        title="Junior AI Project Notes",
        source_type="manual",
        raw_text="Project notes",
        chunks=[
            ExperienceChunk(
                chunk_text=(
                    "Junior AI engineer project project with Python model evaluation."
                ),
                embedding=None,
                metadata_={},
            )
        ],
    )
    resume_document = ExperienceDocument(
        user=user,
        title="Resume Advice",
        source_type="manual",
        raw_text="Resume notes",
        chunks=[
            ExperienceChunk(
                chunk_text=(
                    "Resume advice for junior engineers: show project impact clearly."
                ),
                embedding=None,
                metadata_={},
            )
        ],
    )
    unrelated_document = ExperienceDocument(
        user=user,
        title="Backend Notes",
        source_type="manual",
        raw_text="Backend notes",
        chunks=[
            ExperienceChunk(
                chunk_text="Build FastAPI services with PostgreSQL migrations.",
                embedding=None,
                metadata_={},
            )
        ],
    )
    session.add_all([project_document, resume_document, unrelated_document])
    session.commit()
