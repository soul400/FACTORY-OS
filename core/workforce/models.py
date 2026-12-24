"""Foundry records reuse Agent/AgentVersion and the internal factory boundary."""

from datetime import datetime
from sqlalchemy import (
    String,
    Text,
    JSON,
    Boolean,
    Integer,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    CheckConstraint,
    Index,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from infrastructure.database.session import Base
from infrastructure.database.models import new_id, utcnow


def scoped(*extra):
    return (
        ForeignKeyConstraint(
            ["unit_id", "company_id"], ["factory_units.id", "factory_units.company_id"]
        ),
        UniqueConstraint("id", "company_id"),
        *extra,
    )


class Scoped(Base):
    __abstract__ = True
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("virtual_companies.id"), nullable=False
    )
    unit_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class JobFamily(Scoped):
    __tablename__ = "job_families"
    __table_args__ = scoped(UniqueConstraint("company_id", "unit_id", "code"))
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    name_en: Mapped[str] = mapped_column(String(180), nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ProfessionalJob(Scoped):
    __tablename__ = "professional_jobs"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["family_id", "company_id"], ["job_families.id", "job_families.company_id"]
        ),
        UniqueConstraint("company_id", "unit_id", "code"),
    )
    family_id: Mapped[str] = mapped_column(String(36), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class JobRevision(Scoped):
    __tablename__ = "job_revisions"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["job_id", "company_id"],
            ["professional_jobs.id", "professional_jobs.company_id"],
        ),
        UniqueConstraint("job_id", "version"),
        CheckConstraint("version>0"),
    )
    job_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)


class JobBlueprint(Scoped):
    __tablename__ = "job_blueprints"
    __table_args__ = scoped(UniqueConstraint("company_id", "unit_id", "code"))
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class BlueprintRevision(Scoped):
    __tablename__ = "blueprint_revisions"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["blueprint_id", "company_id"],
            ["job_blueprints.id", "job_blueprints.company_id"],
        ),
        ForeignKeyConstraint(
            ["job_revision_id", "company_id"],
            ["job_revisions.id", "job_revisions.company_id"],
        ),
        UniqueConstraint("blueprint_id", "version"),
        CheckConstraint(
            "state IN ('Draft','PendingReview','Approved','Rejected','Revoked')"
        ),
        CheckConstraint("version>0"),
    )
    blueprint_id: Mapped[str] = mapped_column(String(36), nullable=False)
    job_revision_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(32), default="Draft", nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BlueprintReference(Base):
    __tablename__ = "blueprint_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["blueprint_revision_id", "company_id"],
            ["blueprint_revisions.id", "blueprint_revisions.company_id"],
        ),
    )
    blueprint_revision_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    reference_id: Mapped[str] = mapped_column(
        ForeignKey("factory_references.id"), primary_key=True
    )
    company_id: Mapped[str] = mapped_column(
        ForeignKey("virtual_companies.id"), nullable=False
    )
    digest: Mapped[str] = mapped_column(String(64), nullable=False)


class ManufacturedEmployee(Scoped):
    __tablename__ = "manufactured_employees"
    __table_args__ = scoped(
        UniqueConstraint("id", "agent_id", "company_id"),
        ForeignKeyConstraint(
            ["position_id", "company_id"],
            ["factory_units.id", "factory_units.company_id"],
        ),
    )
    agent_id: Mapped[str] = mapped_column(
        ForeignKey("agents.id"), unique=True, nullable=False
    )
    position_id: Mapped[str | None] = mapped_column(String(36))
    suspended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class EmployeeRevision(Scoped):
    __tablename__ = "employee_revisions"
    __table_args__ = scoped(
        ForeignKeyConstraint(
            ["employee_id", "agent_id", "company_id"],
            [
                "manufactured_employees.id",
                "manufactured_employees.agent_id",
                "manufactured_employees.company_id",
            ],
        ),
        ForeignKeyConstraint(
            ["agent_version_id", "agent_id"],
            ["agent_versions.id", "agent_versions.agent_id"],
        ),
        ForeignKeyConstraint(
            ["blueprint_revision_id", "company_id"],
            ["blueprint_revisions.id", "blueprint_revisions.company_id"],
        ),
        UniqueConstraint("agent_version_id"),
        UniqueConstraint("id", "agent_id", "company_id"),
        CheckConstraint(
            "state IN ('Draft','Configured','PendingTechnicalReview','TechnicallyValidated','ValidationFailed','Suspended','Archived')"
        ),
    )
    employee_id: Mapped[str] = mapped_column(String(36), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    agent_version_id: Mapped[str] = mapped_column(String(36), nullable=False)
    blueprint_revision_id: Mapped[str] = mapped_column(String(36), nullable=False)
    previous_id: Mapped[str | None] = mapped_column(ForeignKey("employee_revisions.id"))
    restored_from_id: Mapped[str | None] = mapped_column(
        ForeignKey("employee_revisions.id")
    )
    configuration: Mapped[dict] = mapped_column(JSON, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(32), default="Draft", nullable=False)


class TechnicalValidation(Scoped):
    __tablename__ = "technical_validations"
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
            ["assignment_id", "company_id"],
            ["company_assignments.id", "company_assignments.company_id"],
        ),
        UniqueConstraint("task_id"),
        Index(
            "uq_foundry_open_validation",
            "agent_id",
            unique=True,
            postgresql_where=text("finalized_at IS NULL"),
        ),
        CheckConstraint("state IN ('Pending','Passed','Failed','Cancelled')"),
    )
    employee_revision_id: Mapped[str] = mapped_column(String(36), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    assignment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    state: Mapped[str] = mapped_column(String(20), default="Pending", nullable=False)
    result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FoundryDecision(Scoped):
    __tablename__ = "foundry_decisions"
    __table_args__ = scoped()
    entity_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    digest: Mapped[str | None] = mapped_column(String(64))
