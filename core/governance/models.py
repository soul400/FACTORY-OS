"""Scoped append-only governance records. No assignment or execution fields."""

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    UniqueConstraint,
    ForeignKeyConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from core.workforce.models import Scoped, scoped


def pin(key):
    return ForeignKeyConstraint(
        [key, "company_id", "unit_id"],
        [
            "governance_revisions.id",
            "governance_revisions.company_id",
            "governance_revisions.unit_id",
        ],
    )


class Definition(Scoped):
    __tablename__ = "governance_revisions"
    __table_args__ = scoped(
        UniqueConstraint("id", "company_id", "unit_id"),
        UniqueConstraint("series", "version"),
        UniqueConstraint("created_by", "request_id"),
        UniqueConstraint("company_id", "unit_id", "kind", "scope_key", "version"),
        *[pin(x) for x in ["previous", "framework_id", "source_id", "target_id"]],
    )
    request_id = Column(String(36), nullable=False)
    kind = Column(String, nullable=False)
    series = Column(String(36), nullable=False)
    previous = Column(String(36), unique=True)
    version = Column(Integer, nullable=False)
    scope_key = Column(String, nullable=False)
    framework_id = Column(String(36))
    source_id = Column(String(36))
    target_id = Column(String(36))
    body = Column(JSONB, nullable=False)
    digest = Column(String(64), nullable=False)
    effective = Column(DateTime(timezone=True), nullable=False)
    expires = Column(DateTime(timezone=True))


class Decision(Scoped):
    __tablename__ = "governance_decisions"
    __table_args__ = scoped(
        pin("revision_id"),
        UniqueConstraint("created_by", "request_id"),
        UniqueConstraint("revision_id", "seq"),
    )
    request_id = Column(String(36), nullable=False)
    revision_id = Column(String(36), nullable=False)
    seq = Column(Integer, nullable=False)
    state = Column(String, nullable=False)
    reason = Column(String, nullable=False)
