"""SQLAlchemy 2.0 engine and session management."""

from collections.abc import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from core.config import get_settings
from infrastructure.database.test_guard import validated_test_database_url
import os


class Base(DeclarativeBase):
    pass


def _build_engine():
    settings = get_settings()
    if settings.app_env == "test":
        # Unit tests can import models without opening any database.
        if not os.environ.get("TEST_DATABASE_URL"):
            return None
        url = validated_test_database_url()
    else:
        url = settings.database_url
    return create_engine(
        url,
        pool_pre_ping=True,
        future=True,
    )


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
