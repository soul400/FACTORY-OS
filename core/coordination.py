from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from core.workforce.models import Scoped, scoped


class Revision(Scoped):
    __tablename__ = "coordination_revisions"
    __table_args__ = scoped(
        UniqueConstraint("id", "company_id", "unit_id"),
        UniqueConstraint("series", "version"),
        ForeignKeyConstraint(
            ["previous", "company_id", "unit_id"],
            [
                "coordination_revisions.id",
                "coordination_revisions.company_id",
                "coordination_revisions.unit_id",
            ],
        ),
    )
    series = Column(String(36), nullable=False)
    previous = Column(String(36), unique=True)
    version = Column(Integer, nullable=False)
    kind = Column(String, nullable=False)
    body = Column(JSONB, nullable=False)


class Event(Scoped):
    __tablename__ = "coordination_events"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["revision_id", "company_id", "unit_id"],
            [
                "coordination_revisions.id",
                "coordination_revisions.company_id",
                "coordination_revisions.unit_id",
            ],
        ),
        UniqueConstraint("revision_id", "seq"),
        UniqueConstraint("created_by", "request_id"),
    )
    revision_id = Column(String(36), nullable=False)
    seq = Column(Integer, nullable=False)
    action = Column(String, nullable=False)
    note = Column(String, nullable=False)
    step = Column(Integer, nullable=False)
    request_id = Column(String(36), nullable=False)
