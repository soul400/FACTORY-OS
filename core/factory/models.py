"""Additive factory records. All identities reuse the managed B1 scope."""

from datetime import datetime
from decimal import Decimal
from sqlalchemy import (
    String,
    Text,
    Integer,
    BigInteger,
    Boolean,
    DateTime,
    JSON,
    Numeric,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from infrastructure.database.session import Base
from infrastructure.database.models import new_id, utcnow


class FactoryUnit(Base):
    __tablename__ = "factory_units"
    __table_args__ = (
        UniqueConstraint("id", "company_id", name="uq_factory_unit_scope"),
        UniqueConstraint("company_id", "code", name="uq_factory_unit_code"),
        ForeignKeyConstraint(
            ["parent_id", "company_id"],
            ["factory_units.id", "factory_units.company_id"],
        ),
        CheckConstraint(
            "kind IN ('factory','department','team','position','assignment')",
            name="ck_factory_unit_kind",
        ),
        CheckConstraint(
            "parent_id IS NULL OR parent_id <> id", name="ck_factory_unit_parent"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("virtual_companies.id"), nullable=False
    )
    parent_id: Mapped[str | None] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    purpose: Mapped[str] = mapped_column(Text, default="", nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FactoryGrant(Base):
    __tablename__ = "factory_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["unit_id", "company_id"], ["factory_units.id", "factory_units.company_id"]
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("virtual_companies.id"), nullable=False
    )
    unit_id: Mapped[str] = mapped_column(String(36), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    capability: Mapped[str] = mapped_column(String(50), nullable=False)
    granted_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FactoryPlacement(Base):
    __tablename__ = "factory_placements"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assignment_id", "company_id"],
            ["company_assignments.id", "company_assignments.company_id"],
        ),
        ForeignKeyConstraint(
            ["unit_id", "company_id"], ["factory_units.id", "factory_units.company_id"]
        ),
        ForeignKeyConstraint(
            ["position_id", "company_id"],
            ["factory_units.id", "factory_units.company_id"],
        ),
    )
    assignment_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("virtual_companies.id"), nullable=False
    )
    unit_id: Mapped[str] = mapped_column(String(36), nullable=False)
    position_id: Mapped[str | None] = mapped_column(String(36))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class FactoryTaskAuthority(Base):
    __tablename__ = "factory_task_authorities"
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)


class FactoryReference(Base):
    __tablename__ = "factory_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["unit_id", "company_id"], ["factory_units.id", "factory_units.company_id"]
        ),
        ForeignKeyConstraint(
            ["assignment_id", "company_id"],
            ["company_assignments.id", "company_assignments.company_id"],
        ),
        CheckConstraint(
            "state IN ('Pending','Approved','Rejected','Revoked')",
            name="ck_factory_reference_state",
        ),
        CheckConstraint(
            "kind IN ('knowledge','skill')", name="ck_factory_reference_kind"
        ),
        UniqueConstraint("memory_id"),
        UniqueConstraint("skill_version_id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("virtual_companies.id"), nullable=False
    )
    unit_id: Mapped[str] = mapped_column(String(36), nullable=False)
    assignment_id: Mapped[str | None] = mapped_column(String(36))
    memory_id: Mapped[str | None] = mapped_column(ForeignKey("company_memories.id"))
    skill_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("skill_versions.id")
    )
    previous_id: Mapped[str | None] = mapped_column(ForeignKey("factory_references.id"))
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(500), nullable=False)
    state: Mapped[str] = mapped_column(String(20), default="Pending", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FactorySkillGrant(Base):
    __tablename__ = "factory_skill_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assignment_id", "company_id"],
            ["company_assignments.id", "company_assignments.company_id"],
        ),
        UniqueConstraint("reference_id", "assignment_id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("virtual_companies.id"), nullable=False
    )
    reference_id: Mapped[str] = mapped_column(
        ForeignKey("factory_references.id"), nullable=False
    )
    assignment_id: Mapped[str] = mapped_column(String(36), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class FactorySkillUse(Base):
    __tablename__ = "factory_skill_uses"
    __table_args__ = (UniqueConstraint("execution_id", "reference_id"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    reference_id: Mapped[str] = mapped_column(
        ForeignKey("factory_references.id"), nullable=False
    )
    execution_id: Mapped[str] = mapped_column(
        ForeignKey("agent_executions.id"), nullable=False
    )
    assignment_id: Mapped[str] = mapped_column(
        ForeignKey("company_assignments.id"), nullable=False
    )


class FactoryModelPolicy(Base):
    __tablename__ = "factory_model_policies"
    company_id: Mapped[str] = mapped_column(
        ForeignKey("virtual_companies.id"), primary_key=True
    )
    provider: Mapped[str] = mapped_column(String(50), default="ollama", nullable=False)
    model: Mapped[str] = mapped_column(String(150), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    configuration_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_configurations.id")
    )


class FactoryBudget(Base):
    __tablename__ = "factory_budgets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["unit_id", "company_id"], ["factory_units.id", "factory_units.company_id"]
        ),
        CheckConstraint(
            "token_limit>0 AND concurrency_limit>0 AND (tool_limit IS NULL OR tool_limit>=0)",
            name="ck_factory_budget_limits",
        ),
    )
    unit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    company_id: Mapped[str] = mapped_column(
        ForeignKey("virtual_companies.id"), nullable=False
    )
    token_limit: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tool_limit: Mapped[int | None] = mapped_column(BigInteger)
    concurrency_limit: Mapped[int] = mapped_column(Integer, nullable=False)


class FactoryPeriod(Base):
    __tablename__ = "factory_periods"
    __table_args__ = (
        UniqueConstraint("unit_id", "period"),
        CheckConstraint(
            "consumed>=0 AND reserved>=0 AND tools>=0 AND active>=0",
            name="ck_factory_period_nonnegative",
        ),
    )
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    unit_id: Mapped[str] = mapped_column(
        ForeignKey("factory_budgets.unit_id"), nullable=False
    )
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    consumed: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    reserved: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    tools: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    active: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class FactoryReservation(Base):
    __tablename__ = "factory_reservations"
    __table_args__ = (
        UniqueConstraint("task_id", "execution_id", "generation", "kind"),
        CheckConstraint(
            "state IN ('RESERVED','SETTLED','UNCERTAIN','RELEASED')",
            name="ck_factory_reservation_state",
        ),
        CheckConstraint(
            "generation>0 AND proposed>=0 AND (actual IS NULL OR actual>=0) AND kind IN ('tool','model')",
            name="ck_factory_reservation_amount",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    execution_id: Mapped[str] = mapped_column(
        ForeignKey("agent_executions.id"), nullable=False
    )
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(15), nullable=False)
    period_ids: Mapped[list] = mapped_column(JSON, nullable=False)
    proposed: Mapped[int] = mapped_column(BigInteger, nullable=False)
    actual: Mapped[int | None] = mapped_column(BigInteger)
    state: Mapped[str] = mapped_column(String(15), default="RESERVED", nullable=False)
    usage_source: Mapped[str | None] = mapped_column(String(20))
    price_id: Mapped[str | None] = mapped_column(ForeignKey("factory_prices.id"))
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(24, 10))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class FactoryLedger(Base):
    __tablename__ = "factory_ledger"
    __table_args__ = (UniqueConstraint("reservation_id", "event"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    reservation_id: Mapped[str] = mapped_column(
        ForeignKey("factory_reservations.id"), nullable=False
    )
    event: Mapped[str] = mapped_column(String(15), nullable=False)
    tokens: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class FactoryPrice(Base):
    __tablename__ = "factory_prices"
    __table_args__ = (
        CheckConstraint(
            "per_tokens>0 AND input_price>=0 AND output_price>=0",
            name="ck_factory_price_amount",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(150), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    per_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False)
    input_price: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    output_price: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    source: Mapped[str] = mapped_column(String(500), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
