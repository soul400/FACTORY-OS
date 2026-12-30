"""Managed-company authority. Legacy data is deliberately never auto-adopted."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from sqlalchemy import or_, select, func
from sqlalchemy.orm import Session
from core.agents.budget import BudgetLimits
from core.observability.audit import record_audit_event
from infrastructure.database.models import (
    Agent,
    AgentVersion,
    CompanyAssignment,
    CompanyMembership,
    CompanyMemory,
    VirtualCompany,
    Task,
    AgentExecution,
    ModelUsage,
    User,
    utcnow,
)


class ScopeDenied(ValueError):
    pass


def company_access(db: Session, company_id: str, user_id: str, *, manager=False, internal=False):
    company = db.query(VirtualCompany).filter_by(id=company_id, managed=True).first()
    user = db.get(User, user_id)
    if not company or not user or not user.is_active:
        raise ScopeDenied("Company not found or inaccessible")
    if (company.scope_kind == 'INTERNAL_FACTORY') != internal:
        raise ScopeDenied("Company not found or inaccessible")
    if internal:
        return company  # Factory routes enforce operation and unit capabilities first.
    if user.role == "owner":
        return company
    membership = db.get(CompanyMembership, (company_id, user_id))
    if (
        user.role != "operator"
        or not membership
        or not membership.is_active
        or (manager and membership.role != "manager")
    ):
        raise ScopeDenied("Company not found or inaccessible")
    return company


def assignment_in_company(db, company_id, assignment_id, *, active=False, lock=False):
    q = select(CompanyAssignment).where(
        CompanyAssignment.id == assignment_id,
        CompanyAssignment.company_id == company_id,
    )
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    row = db.execute(q).scalar_one_or_none()
    if not row or (active and row.ended_at is not None):
        raise ScopeDenied("Assignment not found or inactive in company")
    return row


def effective_agent(db, task, live_agent, limits=None):
    """Version and assignment capabilities are pinned; live global grants only narrow them."""
    if task.company_id is None:
        return live_agent, limits
    row = assignment_in_company(
        db, task.company_id, task.assignment_id, active=True, lock=True
    )
    company = db.get(VirtualCompany, task.company_id)
    version = db.get(AgentVersion, row.version_id)
    if (
        not company
        or not company.managed
        or company.status != "Active"
        or row.agent_id != live_agent.id
        or not version
        or version.agent_id != live_agent.id
    ):
        raise ScopeDenied("Invalid or inactive company execution context")
    if company.scope_kind == 'INTERNAL_FACTORY' and getattr(task, 'id', None):
        from infrastructure.database.models import PlacementAgreement
        has_placement_auth = db.query(PlacementAgreement).filter(
            PlacementAgreement.assignment_id == task.assignment_id,
            PlacementAgreement.company_id == task.company_id,
            PlacementAgreement.status == "Active",
            PlacementAgreement.runtime_activation_authorized.is_(True),
        ).first()
        if not has_placement_auth:
            from core.factory.service import task_authority, validate_reference_uses
            task_authority(db,task)
            validate_reference_uses(db,task)
    spec = version.spec_snapshot or {}
    tools = sorted(
        set(row.allowed_tools)
        & set(spec.get("allowed_tools", []))
        & set(live_agent.allowed_tools or [])
    )
    permissions = sorted(
        set(row.permission_classes)
        & set(spec.get("permission_classes", []))
        & set(live_agent.permission_classes or [])
    )
    # The reusable version is administrative configuration, never company memory.
    effective = SimpleNamespace(
        manufactured=getattr(live_agent,'manufactured',False),
        id=live_agent.id,
        name=live_agent.name,
        role=row.role,
        lifecycle_status=live_agent.lifecycle_status,
        allowed_tools=tools,
        permission_classes=permissions,
        provider_name=spec.get("provider_name", "ollama"),
        model_name=spec.get("model_name", "qwen2.5:3b"),
        system_instructions=f"Role: {row.role}\n{spec.get('system_instructions','')}\n{row.instructions}",
    )
    if limits is not None:
        limits = replace(
            limits,
            max_tokens_per_task=min(
                limits.max_tokens_per_task, row.max_tokens_per_task
            ),
            max_tool_calls=min(limits.max_tool_calls, row.max_tool_calls),
            max_duration_seconds=min(
                limits.max_duration_seconds, row.max_duration_seconds
            ),
        )
    return effective, limits


def scoped_workspace(root: Path, task, agent_id: str) -> Path:
    base = root.resolve()
    # A distinct namespace prevents shared employee identity from sharing files.
    parts = (
        ("companies", task.company_id, task.assignment_id)
        if task.company_id
        else (agent_id,)
    )
    p = base
    for part in parts:
        if not part or Path(part).name != part or part in {".", ".."}:
            raise ScopeDenied("Invalid workspace identifier")
        p = p / part
        if p.is_symlink() or p.resolve() != p:
            raise ScopeDenied("Workspace root may not be redirected")
    return p


def runtime_memories(db, task):
    return (
        db.query(CompanyMemory)
        .filter(
            CompanyMemory.company_id == task.company_id,
            or_(
                CompanyMemory.assignment_id.is_(None),
                CompanyMemory.assignment_id == task.assignment_id,
            ),
        )
        .order_by(CompanyMemory.created_at.desc(), CompanyMemory.id)
        .limit(5)
        .all()
    )


def company_statistics(db, company_id):
    states = dict(
        db.query(Task.status, func.count(Task.id))
        .filter(Task.company_id == company_id)
        .group_by(Task.status)
        .all()
    )
    usage = (
        db.query(
            func.coalesce(func.sum(ModelUsage.prompt_tokens), 0),
            func.coalesce(func.sum(ModelUsage.completion_tokens), 0),
            func.coalesce(func.sum(ModelUsage.estimated_tokens), 0),
            func.coalesce(func.sum(ModelUsage.estimated_cost_usd), 0.0),
        )
        .join(AgentExecution, AgentExecution.id == ModelUsage.execution_id)
        .join(Task, Task.id == AgentExecution.task_id)
        .filter(Task.company_id == company_id)
        .one()
    )
    return {
        "tasks_total": sum(states.values()),
        "tasks_by_status": states,
        "active_employees": db.query(CompanyAssignment)
        .filter_by(company_id=company_id, ended_at=None)
        .count(),
        "prompt_tokens": int(usage[0]),
        "completion_tokens": int(usage[1]),
        "estimated_tokens": int(usage[2]),
        "estimated_cost_usd": float(usage[3]),
        "cost_basis": "recorded usage only; no provider price catalog",
    }


def scoped_audit(
    db, company_id, resource_type, resource_id, event, *, commit=False, details=None
):
    record_audit_event(
        db,
        event_type=event,
        actor_type="user",
        actor_id="operator",
        resource_type=resource_type,
        resource_id=resource_id,
        company_id=company_id,
        details={"company_id": company_id, **(details or {})},
        commit=commit,
    )
