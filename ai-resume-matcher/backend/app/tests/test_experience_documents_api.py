from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import ExperienceChunk, ExperienceDocument, User
from app.db.session import get_db
from app.main import app
from app.services.dev_user import DEFAULT_DEV_USER_ID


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


def test_create_experience_document_saves_document_and_chunks(
    client_context: tuple[TestClient, object],
) -> None:
    client, engine = client_context
    user_id = uuid.uuid4()
    raw_text = "Alpha beta gamma delta epsilon. " * 80

    response = client.post(
        "/api/experience-documents",
        json={
            "title": "Backend project notes",
            "raw_text": raw_text,
            "source_type": "manual",
            "user_id": str(user_id),
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert uuid.UUID(body["document_id"])
    assert body["title"] == "Backend project notes"
    assert body["source_type"] == "manual"
    assert body["chunk_count"] > 1
    assert body["created_at"]

    with Session(engine) as session:
        document = session.scalar(select(ExperienceDocument))
        chunks = session.scalars(
            select(ExperienceChunk).order_by(ExperienceChunk.created_at)
        ).all()
        user = session.get(User, user_id)

        assert user is not None
        assert document is not None
        assert str(document.id) == body["document_id"]
        assert document.user_id == user_id
        assert document.title == "Backend project notes"
        assert document.raw_text == raw_text
        assert len(chunks) == body["chunk_count"]
        assert [chunk.metadata_["chunk_index"] for chunk in chunks] == list(
            range(len(chunks))
        )
        assert all(chunk.chunk_text for chunk in chunks)
        assert all(chunk.embedding is None for chunk in chunks)
        assert all("start_char" in chunk.metadata_ for chunk in chunks)
        assert all("end_char" in chunk.metadata_ for chunk in chunks)


def test_create_experience_document_uses_default_dev_user_when_user_id_is_omitted(
    client_context: tuple[TestClient, object],
) -> None:
    client, engine = client_context

    response = client.post(
        "/api/experience-documents",
        json={
            "title": "Interview notes",
            "raw_text": "Built a FastAPI service with PostgreSQL.",
            "source_type": "manual",
        },
    )

    assert response.status_code == 201

    with Session(engine) as session:
        document = session.scalar(select(ExperienceDocument))
        user = session.get(User, DEFAULT_DEV_USER_ID)

        assert user is not None
        assert document is not None
        assert document.user_id == DEFAULT_DEV_USER_ID


def test_create_experience_document_rejects_blank_raw_text(
    client_context: tuple[TestClient, object],
) -> None:
    client, engine = client_context

    response = client.post(
        "/api/experience-documents",
        json={
            "title": "Blank notes",
            "raw_text": "   ",
            "source_type": "manual",
        },
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "raw_text must contain text"}

    with Session(engine) as session:
        assert session.scalar(select(ExperienceDocument)) is None
