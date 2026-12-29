"""Core Phase 1 relational database models for FACTORY OS."""

from decimal import Decimal
from datetime import datetime, timezone
import uuid
from sqlalchemy import (
    Boolean,
    CheckConstraint, ForeignKeyConstraint, Index, text, true, false,
    DateTime,
    Float,
    Numeric,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from infrastructure.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(50), nullable=False, default="operator")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    password_hash: Mapped[str | None] = mapped_column(String(256))
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class UserSession(Base):
    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    root_path: Mapped[str] = mapped_column(String(500), nullable=False)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Factory(Base):
    __tablename__ = "factories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    factory_type: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Ready")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class FactoryVersion(Base):
    __tablename__ = "factory_versions"
    __table_args__ = (UniqueConstraint("factory_id", "version", name="uq_factory_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    factory_id: Mapped[str] = mapped_column(ForeignKey("factories.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False, default="0.1.0")
    config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (CheckConstraint("NOT manufactured OR (lifecycle_status = 'Draft' AND status = 'Draft')", name="ck_manufactured_inactive"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    manufactured: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    role: Mapped[str] = mapped_column(String(150), nullable=False)
    mission: Mapped[str] = mapped_column(Text, nullable=False, default="")
    system_instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    model_name: Mapped[str] = mapped_column(String(150), nullable=False, default="qwen2.5:3b")
    provider_name: Mapped[str] = mapped_column(String(80), nullable=False, default="ollama")
    allowed_tools: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    permission_classes: Mapped[list] = mapped_column(JSON, nullable=False, default=lambda: ["Read", "Analyze"])
    personality: Mapped[str] = mapped_column(Text, nullable=False, default="")
    communication_style: Mapped[str] = mapped_column(String(100), nullable=False, default="professional")
    goals: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    lifecycle_status: Mapped[str] = mapped_column(String(40), nullable=False, default="Active", index=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Active")
    factory_id: Mapped[str | None] = mapped_column(ForeignKey("factories.id", ondelete="SET NULL"))
    workspace_id: Mapped[str | None] = mapped_column(ForeignKey("workspaces.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AgentVersion(Base):
    __tablename__ = "agent_versions"
    __table_args__ = (UniqueConstraint("agent_id", "version", name="uq_agent_version"), UniqueConstraint("id", "agent_id", name="uq_agent_version_identity"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    spec_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        ForeignKeyConstraint(["foundry_revision_id", "agent_id", "company_id"], ["employee_revisions.id", "employee_revisions.agent_id", "employee_revisions.company_id"], name="fk_task_foundry_revision"),
        CheckConstraint("(company_id IS NULL AND assignment_id IS NULL) OR (company_id IS NOT NULL AND assignment_id IS NOT NULL AND workspace_id IS NULL)", name="ck_task_company_context"),
        ForeignKeyConstraint(["assignment_id", "company_id", "agent_id"], ["company_assignments.id", "company_assignments.company_id", "company_assignments.agent_id"], name="fk_task_company_assignment"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    academy_activity_id: Mapped[str | None] = mapped_column(ForeignKey('academy_activities.id', deferrable=True, initially='DEFERRED'))
    foundry_revision_id: Mapped[str | None] = mapped_column(String(36))
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[str | None] = mapped_column(ForeignKey("virtual_companies.id"), index=True)
    assignment_id: Mapped[str | None] = mapped_column(String(36))
    workspace_id: Mapped[str | None] = mapped_column(ForeignKey("workspaces.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Queued", index=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=5, index=True)
    requested_tool: Mapped[str | None] = mapped_column(String(120))
    requested_permission: Mapped[str | None] = mapped_column(String(60))
    input_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    output_payload: Mapped[dict | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    locked_by: Mapped[str | None] = mapped_column(String(120))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[str | None] = mapped_column(String(36))
    lease_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_category: Mapped[str | None] = mapped_column(String(60))
    cumulative_prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cumulative_completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    iterations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tool_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    elapsed_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parent_task_id: Mapped[str | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"), index=True)
    delegated_by_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"))
    delegation_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    handoff_contract: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    review_status: Mapped[str] = mapped_column(String(40), nullable=False, default="none")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ToolEffect(Base):
    __tablename__ = "tool_effects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, unique=True)
    action_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Pending")
    result: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"

    worker_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Running")
    model_used: Mapped[str | None] = mapped_column(String(150))
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trace: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    output_text: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ModelProvider(Base):
    __tablename__ = "model_providers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    provider_type: Mapped[str] = mapped_column(String(50), nullable=False)
    base_url: Mapped[str] = mapped_column(String(300), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_local: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelConfiguration(Base):
    __tablename__ = "model_configurations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_id: Mapped[str] = mapped_column(ForeignKey("model_providers.id", ondelete="CASCADE"), nullable=False)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    context_window: Mapped[int] = mapped_column(Integer, nullable=False, default=8192)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelUsage(Base):
    __tablename__ = "model_usage"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    execution_id: Mapped[str | None] = mapped_column(ForeignKey("agent_executions.id", ondelete="SET NULL"))
    provider_name: Mapped[str] = mapped_column(String(80), nullable=False)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    usage_source: Mapped[str] = mapped_column(String(20), nullable=False, default="actual")
    estimated_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelHealthCheck(Base):
    __tablename__ = "model_health_checks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_healthy: Mapped[bool] = mapped_column(Boolean, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discovered_models: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    error_message: Mapped[str | None] = mapped_column(Text)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PermissionPolicy(Base):
    __tablename__ = "permission_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    allowed_classes: Mapped[list] = mapped_column(JSON, nullable=False, default=lambda: ["Read", "Analyze"])
    requires_approval_classes: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: ["ExternalWrite", "Publish", "Financial"],
    )
    denied_classes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    permission_class: Mapped[str] = mapped_column(String(60), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(120), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Pending")
    decided_by: Mapped[str | None] = mapped_column(String(120))
    action_digest: Mapped[str | None] = mapped_column(String(64))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str | None] = mapped_column(ForeignKey("virtual_companies.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    actor_type: Mapped[str] = mapped_column(String(50), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(100), nullable=False)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False, default="success")
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ResourceBudget(Base):
    __tablename__ = "resource_budgets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, unique=True)
    max_iterations: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=6144)
    max_completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=2048)
    max_tool_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_tokens_per_task: Mapped[int] = mapped_column(Integer, nullable=False, default=8192)
    max_duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    emergency_stop: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_department_org_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_team_org_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Position(Base):
    __tablename__ = "positions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    level: Mapped[str] = mapped_column(String(60), nullable=False, default="specialist")
    is_manager: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReportingRelationship(Base):
    __tablename__ = "reporting_relationships"
    __table_args__ = (
        UniqueConstraint("organization_id", "manager_agent_id", "subordinate_agent_id", name="uq_reporting_edge"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    manager_agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    subordinate_agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(50), nullable=False, default="direct")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OrgAssignmentHistory(Base):
    __tablename__ = "org_assignment_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
    position_id: Mapped[str | None] = mapped_column(ForeignKey("positions.id", ondelete="SET NULL"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    changed_by: Mapped[str] = mapped_column(String(120), nullable=False, default="operator")


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="general")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Active")
    security_status: Mapped[str] = mapped_column(String(40), nullable=False, default="approved")
    is_imported: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class SkillVersion(Base):
    __tablename__ = "skill_versions"
    __table_args__ = (UniqueConstraint("skill_id", "version", name="uq_skill_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    requirements: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    associated_tools: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    manifest_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AgentSkill(Base):
    __tablename__ = "agent_skills"
    __table_args__ = (UniqueConstraint("agent_id", "skill_id", name="uq_agent_skill"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SkillUsageLog(Base):
    __tablename__ = "skill_usage_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"))
    outcome: Mapped[str] = mapped_column(String(40), nullable=False, default="success")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Memory(Base):
    __tablename__ = "memories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scope: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    owner_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, default="user_input")
    source_ref: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    trust_level: Mapped[str] = mapped_column(String(40), nullable=False, default="verified")
    is_conflict: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    conflict_notes: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class MemoryAccessPolicy(Base):
    __tablename__ = "memory_access_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scope: Mapped[str] = mapped_column(String(40), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(100), nullable=False)
    allowed_agent_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    allow_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allow_write: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class TaskDependency(Base):
    __tablename__ = "task_dependencies"
    __table_args__ = (UniqueConstraint("task_id", "depends_on_task_id", name="uq_task_dependency"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    depends_on_task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class TaskHandoff(Base):
    __tablename__ = "task_handoffs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    from_agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    to_agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    contract_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    result_payload: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Evaluation(Base):
    __tablename__ = "evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False, default="agent")
    target_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    criteria: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    evaluation_id: Mapped[str] = mapped_column(ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True)
    evaluator_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Completed")
    summary_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    metric_name: Mapped[str] = mapped_column(String(120), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class VirtualCompany(Base):
    __tablename__ = "virtual_companies"
    scope_kind: Mapped[str] = mapped_column(String(30), nullable=False, default="CLIENT_COMPANY", server_default="CLIENT_COMPANY")

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    managed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    industry: Mapped[str] = mapped_column(String(120), nullable=False, default="technology")
    mission: Mapped[str] = mapped_column(Text, nullable=False, default="")
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    executive_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CompanyObjective(Base):
    __tablename__ = "company_objectives"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("virtual_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CompanyKPI(Base):
    __tablename__ = "company_kpis"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("virtual_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    objective_id: Mapped[str | None] = mapped_column(ForeignKey("company_objectives.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    target_value: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    current_value: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    unit: Mapped[str] = mapped_column(String(40), nullable=False, default="%")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CompanyWorkflow(Base):
    __tablename__ = "company_workflows"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("virtual_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    steps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Ready")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProductProject(Base):
    __tablename__ = "product_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    idea_summary: Mapped[str] = mapped_column(Text, nullable=False)
    current_stage: Mapped[str] = mapped_column(String(60), nullable=False, default="idea_intake")
    workspace_path: Mapped[str] = mapped_column(String(500), nullable=False)
    git_initialized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ProjectArtifact(Base):
    __tablename__ = "project_artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("product_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(60), nullable=False)
    artifact_type: Mapped[str] = mapped_column(String(60), nullable=False, default="markdown")
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    file_path: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProjectRelease(Base):
    __tablename__ = "project_releases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("product_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(40), nullable=False, default="0.1.0")
    release_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    test_evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    security_status: Mapped[str] = mapped_column(String(40), nullable=False, default="reviewed")
    approval_status: Mapped[str] = mapped_column(String(40), nullable=False, default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

class CompanyMembership(Base):
    __tablename__ = 'company_memberships'
    __table_args__ = (CheckConstraint("role IN ('manager','operator')", name='ck_company_member_role'),)
    company_id: Mapped[str] = mapped_column(ForeignKey('virtual_companies.id'), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), primary_key=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())


class CompanyAssignment(Base):
    __tablename__ = 'company_assignments'
    technical_validation: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    placement_agreement_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("placement_agreements.id"), nullable=True)
    __table_args__ = (
        UniqueConstraint('id','company_id',name='uq_company_assignment_scope'),
        UniqueConstraint('id','company_id','agent_id',name='uq_company_assignment_identity'),
        ForeignKeyConstraint(['version_id','agent_id'],['agent_versions.id','agent_versions.agent_id'],name='fk_company_assignment_version'),
        ForeignKeyConstraint(['manager_assignment_id','company_id'],['company_assignments.id','company_assignments.company_id'],name='fk_company_assignment_manager'),
        CheckConstraint('max_tokens_per_task > 0 AND max_tool_calls >= 0 AND max_duration_seconds > 0',name='ck_company_assignment_budget'),
        CheckConstraint('ended_at IS NULL OR ended_at >= started_at',name='ck_company_assignment_dates'),
        CheckConstraint('manager_assignment_id IS NULL OR manager_assignment_id <> id',name='ck_company_assignment_manager'),
        Index('uq_company_active_agent','company_id','agent_id',unique=True,postgresql_where=text('ended_at IS NULL')),
    )
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=new_id)
    company_id: Mapped[str] = mapped_column(ForeignKey('virtual_companies.id'),nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey('agents.id'),nullable=False)
    version_id: Mapped[str] = mapped_column(String(36),nullable=False)
    role: Mapped[str] = mapped_column(String(150),nullable=False)
    instructions: Mapped[str] = mapped_column(Text,nullable=False,default='')
    allowed_tools: Mapped[list] = mapped_column(JSON,nullable=False,default=list)
    permission_classes: Mapped[list] = mapped_column(JSON,nullable=False,default=list)
    max_tokens_per_task: Mapped[int] = mapped_column(Integer,nullable=False,default=8192)
    max_tool_calls: Mapped[int] = mapped_column(Integer,nullable=False,default=5)
    max_duration_seconds: Mapped[int] = mapped_column(Integer,nullable=False,default=120)
    manager_assignment_id: Mapped[str | None] = mapped_column(String(36))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CompanyMemory(Base):
    __tablename__ = 'company_memories'
    __table_args__ = (ForeignKeyConstraint(['assignment_id','company_id'],['company_assignments.id','company_assignments.company_id'],name='fk_company_memory_assignment'),)
    id: Mapped[str] = mapped_column(String(36),primary_key=True,default=new_id)
    company_id: Mapped[str] = mapped_column(ForeignKey('virtual_companies.id'),nullable=False,index=True)
    assignment_id: Mapped[str | None] = mapped_column(String(36))
    title: Mapped[str] = mapped_column(String(250),nullable=False)
    content: Mapped[str] = mapped_column(Text,nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey('users.id'),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=utcnow)

# Register additive factory metadata after all reused models have been declared.
from core.factory import models as factory_models  # noqa: E402,F401
from core.workforce import models as workforce_models  # noqa: E402,F401

from core.academy import models as academy_models  # noqa: E402,F401


class CompanyCostCenter(Base):
    __tablename__ = "company_cost_centers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))
    allocated_budget: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    reserved_budget: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    currency: Mapped[str] = mapped_column(String(16), default="USD")
    status: Mapped[str] = mapped_column(String(32), default="Active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PlacementRequest(Base):
    __tablename__ = "placement_requests"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    unit_id: Mapped[str] = mapped_column(String(64), index=True)
    mobility_request_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    initial_factory_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    recruitment_request_id: Mapped[str | None] = mapped_column(String(64), index=True)
    candidate_employee_id: Mapped[str] = mapped_column(String(64), index=True)
    candidate_revision_id: Mapped[str] = mapped_column(String(64), index=True)
    cost_center_id: Mapped[str] = mapped_column(String(64), ForeignKey("company_cost_centers.id"), index=True)
    requested_by: Mapped[str] = mapped_column(String(120))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reserved_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(32), default="PendingApproval", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PlacementAuthorization(Base):
    __tablename__ = "placement_authorizations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    placement_request_id: Mapped[str] = mapped_column(String(64), ForeignKey("placement_requests.id"), unique=True)
    reviewer_id: Mapped[str] = mapped_column(String(120))
    decision: Mapped[str] = mapped_column(String(32))  # Approved | Rejected
    reason: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PlacementAgreement(Base):
    __tablename__ = "placement_agreements"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    placement_request_id: Mapped[str] = mapped_column(String(64), ForeignKey("placement_requests.id"), unique=True)
    company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    candidate_employee_id: Mapped[str] = mapped_column(String(64), index=True)
    assignment_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="Active", index=True)  # Active | Revoked | Cancelled | Completed
    runtime_activation_authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmployeeCapacityWindow(Base):
    __tablename__ = "employee_capacity_windows"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    candidate_employee_id: Mapped[str] = mapped_column(String(64), index=True)
    company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    placement_request_id: Mapped[str] = mapped_column(String(64), ForeignKey("placement_requests.id"), index=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(32), default="Reserved", index=True)  # Reserved | Released
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CompanyAccountingHold(Base):
    __tablename__ = "company_accounting_holds"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    cost_center_id: Mapped[str] = mapped_column(String(64), ForeignKey("company_cost_centers.id"), index=True)
    placement_request_id: Mapped[str] = mapped_column(String(64), ForeignKey("placement_requests.id"), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(32), default="Held", index=True)  # Held | Released
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PlacementHistory(Base):
    __tablename__ = "placement_history"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    placement_request_id: Mapped[str] = mapped_column(String(64), ForeignKey("placement_requests.id"), index=True)
    company_id: Mapped[str] = mapped_column(String(64), index=True)
    actor_id: Mapped[str] = mapped_column(String(120))
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmployeeLifecycleActivation(Base):
    __tablename__ = "employee_lifecycle_activations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    placement_agreement_id: Mapped[str] = mapped_column(String(64), ForeignKey("placement_agreements.id"), index=True)
    company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    requested_by: Mapped[str] = mapped_column(String(120))
    approved_by: Mapped[str] = mapped_column(String(120))
    decision: Mapped[str] = mapped_column(String(32))  # Approved | Rejected
    action_kind: Mapped[str] = mapped_column(String(32), default="Activate")  # Activate | Reactivate
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmployeeLifecycleEvent(Base):
    __tablename__ = "employee_lifecycle_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    placement_agreement_id: Mapped[str] = mapped_column(String(64), ForeignKey("placement_agreements.id"), index=True)
    company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    actor_id: Mapped[str] = mapped_column(String(120))
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmployeeMobilityRequest(Base):
    __tablename__ = "employee_mobility_requests"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    mobility_type: Mapped[str] = mapped_column(String(32), index=True)  # PermanentTransfer | TemporarySecondment
    employee_id: Mapped[str] = mapped_column(String(64), index=True)
    revision_id: Mapped[str] = mapped_column(String(64), ForeignKey("employee_revisions.id"), index=True)
    source_company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    source_assignment_id: Mapped[str] = mapped_column(String(64), ForeignKey("company_assignments.id"), index=True)
    source_agreement_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("placement_agreements.id"), nullable=True)
    destination_company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    destination_unit_id: Mapped[str] = mapped_column(String(64), index=True)
    binding_id: Mapped[str | None] = mapped_column(String(36))
    destination_role: Mapped[str] = mapped_column(String(120))
    destination_cost_center_id: Mapped[str] = mapped_column(String(64), ForeignKey("company_cost_centers.id"), index=True)
    recruitment_request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reserved_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    capacity_share: Mapped[int] = mapped_column(Integer, default=1)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="PendingSourceApproval", index=True)
    requested_by: Mapped[str] = mapped_column(String(120))
    destination_assignment_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("company_assignments.id"), nullable=True)
    destination_agreement_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("placement_agreements.id"), nullable=True)
    return_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmployeeMobilityApproval(Base):
    __tablename__ = "employee_mobility_approvals"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    mobility_request_id: Mapped[str] = mapped_column(String(64), ForeignKey("employee_mobility_requests.id"), index=True)
    company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    side: Mapped[str] = mapped_column(String(16))  # Source | Destination
    decision: Mapped[str] = mapped_column(String(16))  # Approved | Rejected
    reviewer_id: Mapped[str] = mapped_column(String(120))
    reason: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmployeeMobilityAgreement(Base):
    __tablename__ = "employee_mobility_agreements"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    mobility_request_id: Mapped[str] = mapped_column(String(64), ForeignKey("employee_mobility_requests.id"), unique=True, index=True)
    mobility_type: Mapped[str] = mapped_column(String(32))
    employee_id: Mapped[str] = mapped_column(String(64), index=True)
    revision_id: Mapped[str] = mapped_column(String(64), ForeignKey("employee_revisions.id"))
    source_company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    destination_company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="Active", index=True)  # Active | Extended | Returned | Completed | Revoked
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmployeeMobilityEvent(Base):
    __tablename__ = "employee_mobility_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    mobility_request_id: Mapped[str] = mapped_column(String(64), ForeignKey("employee_mobility_requests.id"), index=True)
    company_id: Mapped[str] = mapped_column(String(64), ForeignKey("virtual_companies.id"), index=True)
    actor_id: Mapped[str] = mapped_column(String(120))
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmployeeMobilityExtension(Base):
    __tablename__ = "employee_mobility_extensions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    mobility_request_id: Mapped[str] = mapped_column(String(64), ForeignKey("employee_mobility_requests.id"), index=True)
    requested_by: Mapped[str] = mapped_column(String(120))
    new_end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="PendingSourceApproval", index=True)
    source_decision: Mapped[str | None] = mapped_column(String(16), nullable=True)
    source_reviewer_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    destination_decision: Mapped[str | None] = mapped_column(String(16), nullable=True)
    destination_reviewer_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
