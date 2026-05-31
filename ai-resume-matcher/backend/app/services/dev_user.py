from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.db.models import User

DEFAULT_DEV_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
DEFAULT_DEV_USER_EMAIL = "dev@example.local"
DEFAULT_DEV_USER_DISPLAY_NAME = "Development User"


def ensure_default_development_user(db: Session) -> User:
    user = db.get(User, DEFAULT_DEV_USER_ID)
    if user is not None:
        return user

    user = User(
        id=DEFAULT_DEV_USER_ID,
        email=DEFAULT_DEV_USER_EMAIL,
        display_name=DEFAULT_DEV_USER_DISPLAY_NAME,
    )
    db.add(user)
    db.flush()
    return user


def get_or_create_development_user(
    db: Session,
    user_id: uuid.UUID | None,
) -> User:
    # TODO(auth): Replace this dev fallback with the authenticated user identity.
    if user_id is None:
        return ensure_default_development_user(db)

    user = db.get(User, user_id)
    if user is not None:
        return user

    user = User(id=user_id, display_name=DEFAULT_DEV_USER_DISPLAY_NAME)
    db.add(user)
    db.flush()
    return user


def resolve_development_user_id(
    db: Session,
    user_id: uuid.UUID | None,
) -> uuid.UUID:
    # TODO(auth): Read user_id from verified auth claims instead of request input.
    if user_id is not None:
        return user_id
    return ensure_default_development_user(db).id
