from sqlalchemy.orm import Session

from app.db.session import get_db


def test_get_db_dependency_creates_session() -> None:
    dependency = get_db()
    db = next(dependency)

    try:
        assert isinstance(db, Session)
    finally:
        dependency.close()
