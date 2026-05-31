from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import User
from app.services.dev_user import (
    DEFAULT_DEV_USER_DISPLAY_NAME,
    DEFAULT_DEV_USER_EMAIL,
    DEFAULT_DEV_USER_ID,
    ensure_default_development_user,
)


def test_ensure_default_development_user_creates_user_once() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
            first_user = ensure_default_development_user(session)
            second_user = ensure_default_development_user(session)
            session.commit()

            users = session.scalars(select(User)).all()

            assert first_user.id == DEFAULT_DEV_USER_ID
            assert second_user.id == DEFAULT_DEV_USER_ID
            assert len(users) == 1
            assert users[0].email == DEFAULT_DEV_USER_EMAIL
            assert users[0].display_name == DEFAULT_DEV_USER_DISPLAY_NAME
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
