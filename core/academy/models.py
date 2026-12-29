"""Additive Academy records; executable identity remains Agent/AgentVersion."""

from datetime import datetime
from sqlalchemy import (
    String,
    Text,
    JSON,
    Integer,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from core.workforce.models import Scoped, scoped


class AcademyRevision(Scoped):
    __tablename__ = "academy_revisions"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["framework_id", "company_id"],
            ["academy_revisions.id", "academy_revisions.company_id"],
        ),
        ForeignKeyConstraint(
            ["program_id", "company_id"],
            ["academy_revisions.id", "academy_revisions.company_id"],
        ),
        ForeignKeyConstraint(
            ["blueprint_revision_id", "company_id"],
            ["blueprint_revisions.id", "blueprint_revisions.company_id"],
        ),
        UniqueConstraint("unit_id", "kind", "code", "version"),
        CheckConstraint("kind IN ('Framework','Program','Assessment')"),
        CheckConstraint(
            "state IN ('Draft','PendingReview','Approved','Rejected','Revoked')"
        ),
        CheckConstraint("version>0"),
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    blueprint_revision_id: Mapped[str] = mapped_column(String(36), nullable=False)
    framework_id: Mapped[str | None] = mapped_column(String(36))
    program_id: Mapped[str | None] = mapped_column(String(36))
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(20), default="Draft", nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AcademyEnrollment(Scoped):
    __tablename__ = "academy_enrollments"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["employee_revision_id", "agent_id", "company_id"],
            [
                "employee_revisions.id",
                "employee_revisions.agent_id",
                "employee_revisions.company_id",
            ],
        ),
        ForeignKeyConstraint(
            ["program_id", "company_id"],
            ["academy_revisions.id", "academy_revisions.company_id"],
        ),
        ForeignKeyConstraint(
            ["assessment_id", "company_id"],
            ["academy_revisions.id", "academy_revisions.company_id"],
        ),
        UniqueConstraint("employee_revision_id", "program_id", "assessment_id"),
    )
    employee_revision_id: Mapped[str] = mapped_column(String(36), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    program_id: Mapped[str] = mapped_column(String(36), nullable=False)
    assessment_id: Mapped[str] = mapped_column(String(36), nullable=False)


class AcademyActivity(Scoped):
    __tablename__ = "academy_activities"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["enrollment_id", "company_id"],
            ["academy_enrollments.id", "academy_enrollments.company_id"],
        ),
        UniqueConstraint("enrollment_id", "phase", "case_id", "attempt"),
        CheckConstraint("phase IN ('Baseline','Training','Final')"),
        CheckConstraint("attempt>0 AND token_cap>0"),
    )
    enrollment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    task_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id"), unique=True, nullable=False
    )
    phase: Mapped[str] = mapped_column(String(20), nullable=False)
    case_id: Mapped[str] = mapped_column(String(80), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    token_cap: Mapped[int] = mapped_column(Integer, nullable=False)


class AcademyEvidence(Scoped):
    __tablename__ = "academy_evidence"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["activity_id", "company_id"],
            ["academy_activities.id", "academy_activities.company_id"],
        ),
        UniqueConstraint("activity_id"),
        CheckConstraint("score IN (0,100)"),
        CheckConstraint("source='Automated'"),
    )
    activity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    raw_output: Mapped[dict | None] = mapped_column(JSON)
    output_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    checks: Mapped[dict] = mapped_column(JSON, nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="Automated", nullable=False)


class AcademyRating(Scoped):
    __tablename__ = "academy_ratings"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["evidence_id", "company_id"],
            ["academy_evidence.id", "academy_evidence.company_id"],
        ),
        UniqueConstraint("evidence_id", "source", "created_by"),
        CheckConstraint("source IN ('Human','Self')"),
        CheckConstraint("score>=0 AND score<=100"),
    )
    evidence_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)


class AcademyCertificate(Scoped):
    owner_mandate: Mapped[str | None] = mapped_column(String(36))
    __tablename__ = "academy_certificates"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["enrollment_id", "company_id"],
            ["academy_enrollments.id", "academy_enrollments.company_id"],
        ),
        UniqueConstraint("enrollment_id"),
    )
    enrollment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    evidence_ids: Mapped[list] = mapped_column(JSON, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AcademyCertificateEvent(Scoped):
    __tablename__ = "academy_certificate_events"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["certificate_id", "company_id"],
            ["academy_certificates.id", "academy_certificates.company_id"],
        ),
        CheckConstraint("action IN ('Suspended','Revoked')"),
        UniqueConstraint("certificate_id", "action"),
    )
    certificate_id: Mapped[str] = mapped_column(String(36), nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
