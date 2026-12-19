"""Explicit company-context API; owner is group administrator, operator needs a grant."""

from typing import Any, Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from core.companies.service import (
    ScopeDenied,
    company_access,
    assignment_in_company,
    company_statistics,
    scoped_audit,
    effective_agent,
)
from core.orchestration.queue import enqueue_task
from core.orchestration.service import (
    cancel_task,
    retry_task,
    add_task_dependency,
    can_retry_task,
)
from core.orchestration.lifecycle import lock_task, now, reconcile_parent, TERMINAL
from core.auth.service import hash_password
from core.permissions.engine import TOOL_PERMISSIONS, action_digest
from infrastructure.database.session import get_db
from infrastructure.database.models import (
    VirtualCompany,
    Organization,
    CompanyMembership,
    CompanyAssignment,
    CompanyMemory,
    Agent,
    AgentVersion,
    User,
    Task,
    ApprovalRequest,
    TaskHandoff,
    AuditEvent,
)

router = APIRouter(prefix="/api/v2/companies", tags=["managed-companies"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CompanyInput(Strict):
    name: str = Field(min_length=2, max_length=180)
    industry: str = Field(default="technology", min_length=1, max_length=120)
    mission: str = Field(default="", max_length=8000)


class MembershipInput(Strict):
    user_id: str
    role: Literal["operator", "manager"] = "operator"
    is_active: bool = True


class OperatorInput(Strict):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=12, max_length=256)
    role: Literal["operator", "manager"] = "operator"


class AssignmentTerms(Strict):
    role: str = Field(min_length=2, max_length=150)
    instructions: str = Field(default="", max_length=4000)
    manager_assignment_id: str | None = None
    allowed_tools: list[str] = Field(default_factory=lambda: ["system_analyze"])
    permission_classes: list[str] = Field(default_factory=lambda: ["Analyze"])
    max_tokens_per_task: int = Field(default=8192, ge=1, le=100000)
    max_tool_calls: int = Field(default=5, ge=0, le=100)
    max_duration_seconds: int = Field(default=120, ge=1, le=3600)


class AssignmentInput(AssignmentTerms):
    agent_id: str


class TransferInput(AssignmentTerms):
    destination_company_id: str


class TaskInput(Strict):
    assignment_id: str
    title: str = Field(min_length=2, max_length=250)
    objective: str = Field(min_length=2, max_length=12000)
    priority: int = Field(default=5, ge=1, le=10)
    requested_tool: str | None = None
    requested_permission: str | None = None
    input_payload: dict[str, Any] = Field(default_factory=dict)


class MemoryInput(Strict):
    assignment_id: str | None = None
    title: str = Field(min_length=2, max_length=250)
    content: str = Field(min_length=1, max_length=8000)


class DependencyInput(Strict):
    depends_on_task_id: str


class DecisionInput(Strict):
    decision: Literal["Approved", "Rejected"]
    action_digest: str = Field(min_length=64, max_length=64)


class PlanInput(Strict):
    manager_assignment_id: str
    title: str = Field(min_length=2, max_length=250)
    objective: str = Field(min_length=2, max_length=8000)
    subordinate_assignment_ids: list[str] = Field(min_length=1, max_length=20)


def owner(request):
    if request.state.operator_role != "owner":
        raise HTTPException(403, "Group owner required")


def access(db, request, company_id, manager=False):
    try:
        return company_access(
            db, company_id, request.state.operator_id, manager=manager
        )
    except ScopeDenied as exc:
        raise HTTPException(404, str(exc)) from exc


def assignment(db, company_id, assignment_id, active=False, lock=False):
    try:
        return assignment_in_company(
            db, company_id, assignment_id, active=active, lock=lock
        )
    except ScopeDenied as exc:
        raise HTTPException(404, str(exc)) from exc


def task_in(db, company_id, task_id):
    t = db.query(Task).filter_by(company_id=company_id, id=task_id).first()
    if not t:
        raise HTTPException(404, "Task not found in company")
    return t


def serialize_company(c):
    return {
        "id": c.id,
        "name": c.name,
        "industry": c.industry,
        "mission": c.mission,
        "status": c.status,
    }


def serialize_assignment(a):
    return {
        k: getattr(a, k)
        for k in (
            "id",
            "company_id",
            "agent_id",
            "version_id",
            "role",
            "manager_assignment_id",
            "allowed_tools",
            "permission_classes",
            "max_tokens_per_task",
            "max_tool_calls",
            "max_duration_seconds",
            "started_at",
            "ended_at",
        )
    }


def serialize_task(t):
    return {
        k: getattr(t, k)
        for k in (
            "id",
            "company_id",
            "assignment_id",
            "agent_id",
            "title",
            "objective",
            "status",
            "output_payload",
            "error_message",
            "failure_category",
            "created_at",
            "completed_at",
            "parent_task_id",
        )
    } | {"can_retry": can_retry_task(t)}


@router.get("")
def companies(request: Request, db: Session = Depends(get_db)):
    q = db.query(VirtualCompany).filter_by(managed=True, scope_kind='CLIENT_COMPANY')
    if request.state.operator_role != "owner":
        q = q.join(
            CompanyMembership, CompanyMembership.company_id == VirtualCompany.id
        ).filter(
            CompanyMembership.user_id == request.state.operator_id,
            CompanyMembership.is_active.is_(True),
        )
    return [
        serialize_company(c)
        | {
            "access_role": (
                "owner"
                if request.state.operator_role == "owner"
                else db.get(CompanyMembership, (c.id, request.state.operator_id)).role
            )
        }
        for c in q.order_by(VirtualCompany.name).all()
    ]


@router.post("", status_code=201)
def create_company(
    payload: CompanyInput, request: Request, db: Session = Depends(get_db)
):
    owner(request)
    org = Organization(name=payload.name + " [managed]", description=payload.mission)
    db.add(org)
    try:
        db.flush()
        c = VirtualCompany(
            **payload.model_dump(),
            organization_id=org.id,
            managed=True,
            status="Active",
        )
        db.add(c)
        db.flush()
        scoped_audit(db, c.id, "virtual_company", c.id, "company.managed_created")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Company or organization name already exists") from exc
    return serialize_company(c)


@router.put("/{company_id}/memberships")
def set_membership(
    company_id: str,
    payload: MembershipInput,
    request: Request,
    db: Session = Depends(get_db),
):
    owner(request)
    access(db, request, company_id)
    user = db.get(User, payload.user_id)
    if not user or user.role != "operator" or not user.is_active:
        raise HTTPException(404, "Active operator not found")
    m = db.get(CompanyMembership, (company_id, user.id))
    if not m:
        m = CompanyMembership(
            company_id=company_id,
            user_id=user.id,
            role=payload.role,
            is_active=payload.is_active,
        )
        db.add(m)
    else:
        m.role = payload.role
        m.is_active = payload.is_active
    scoped_audit(
        db,
        company_id,
        "virtual_company",
        company_id,
        "company.membership_changed",
        details={"user_id": user.id, "role": m.role, "is_active": m.is_active},
    )
    db.commit()
    return {"user_id": user.id, "role": m.role, "is_active": m.is_active}


@router.post("/{company_id}/operators", status_code=201)
def provision_operator(
    company_id: str,
    payload: OperatorInput,
    request: Request,
    db: Session = Depends(get_db),
):
    owner(request)
    access(db, request, company_id)
    user = User(
        username=payload.username,
        display_name=payload.username,
        role="operator",
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.flush()
        db.add(
            CompanyMembership(
                company_id=company_id,
                user_id=user.id,
                role=payload.role,
                is_active=True,
            )
        )
        scoped_audit(
            db,
            company_id,
            "virtual_company",
            company_id,
            "company.operator_provisioned",
            details={"user_id": user.id, "role": payload.role},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Username already exists") from exc
    return {"id": user.id, "username": user.username, "role": payload.role}


@router.get("/{company_id}/memberships")
def list_memberships(company_id: str, request: Request, db: Session = Depends(get_db)):
    owner(request)
    access(db, request, company_id)
    return [
        {
            "user_id": m.user_id,
            "username": u.username,
            "role": m.role,
            "is_active": m.is_active,
        }
        for m, u in db.query(CompanyMembership, User)
        .join(User, User.id == CompanyMembership.user_id)
        .filter(CompanyMembership.company_id == company_id)
        .all()
    ]


@router.get("/{company_id}/assignments")
def assignments(company_id: str, request: Request, db: Session = Depends(get_db)):
    access(db, request, company_id)
    return [
        serialize_assignment(a)
        for a in db.query(CompanyAssignment)
        .filter_by(company_id=company_id)
        .order_by(CompanyAssignment.started_at)
        .all()
    ]


def build_assignment(db, company_id: str, payload: AssignmentInput):
    agent = db.get(Agent, payload.agent_id)
    if not agent or agent.lifecycle_status != "Active":
        raise HTTPException(409, "Active agent required")
    version = (
        db.query(AgentVersion)
        .filter_by(agent_id=agent.id)
        .order_by(AgentVersion.version.desc())
        .first()
    )
    if not version:
        raise HTTPException(409, "Agent must have a version")
    spec = version.spec_snapshot or {}
    if (
        not set(payload.allowed_tools) <= set(TOOL_PERMISSIONS)
        or not set(payload.allowed_tools) <= set(agent.allowed_tools or [])
        or not set(payload.allowed_tools) <= set(spec.get("allowed_tools", []))
        or not set(payload.permission_classes) <= set(agent.permission_classes or [])
        or not set(payload.permission_classes)
        <= set(spec.get("permission_classes", []))
    ):
        raise HTTPException(
            409, "Assignment grants must be a subset of both current and version grants"
        )
    if payload.manager_assignment_id:
        assignment(
            db, company_id, payload.manager_assignment_id, active=True, lock=True
        )
    row = CompanyAssignment(
        company_id=company_id, version_id=version.id, **payload.model_dump()
    )
    db.add(row)
    return row


@router.post("/{company_id}/assignments", status_code=201)
def hire(
    company_id: str,
    payload: AssignmentInput,
    request: Request,
    db: Session = Depends(get_db),
):
    owner(request)
    access(db, request, company_id)
    row = build_assignment(db, company_id, payload)
    try:
        db.flush()
        scoped_audit(
            db, company_id, "company_assignment", row.id, "company.employee_hired"
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409, "An active assignment already exists or scope is invalid"
        ) from exc
    return serialize_assignment(row)


def require_assignment_idle(db, row):
    if (
        db.query(Task)
        .filter(Task.assignment_id == row.id, ~Task.status.in_(TERMINAL))
        .first()
    ):
        raise HTTPException(409, "Resolve active tasks before ending assignment")
    if (
        db.query(CompanyAssignment)
        .filter_by(manager_assignment_id=row.id, ended_at=None)
        .first()
    ):
        raise HTTPException(409, "Resolve active reporting assignments first")


@router.post("/{company_id}/assignments/{assignment_id}/end")
def end_assignment(
    company_id: str, assignment_id: str, request: Request, db: Session = Depends(get_db)
):
    owner(request)
    access(db, request, company_id)
    row = assignment(db, company_id, assignment_id, active=True, lock=True)
    require_assignment_idle(db, row)
    row.ended_at = now()
    scoped_audit(
        db,
        company_id,
        "company_assignment",
        row.id,
        "company.employee_assignment_ended",
    )
    db.commit()
    return serialize_assignment(row)


@router.post("/{company_id}/assignments/{assignment_id}/transfer", status_code=201)
def transfer_employee(
    company_id: str,
    assignment_id: str,
    payload: TransferInput,
    request: Request,
    db: Session = Depends(get_db),
):
    """End the source and create a fresh assignment atomically; never migrate data."""
    owner(request)
    access(db, request, company_id)
    if payload.destination_company_id == company_id:
        raise HTTPException(422, "Destination must be a different company")
    access(db, request, payload.destination_company_id)
    # Lock company rows consistently before assignment locks, serializing transfers.
    list(
        db.execute(
            select(VirtualCompany)
            .where(VirtualCompany.id.in_([company_id, payload.destination_company_id]))
            .order_by(VirtualCompany.id)
            .with_for_update()
        ).scalars()
    )
    source = assignment(db, company_id, assignment_id, active=True, lock=True)
    require_assignment_idle(db, source)
    try:
        dest = build_assignment(
            db,
            payload.destination_company_id,
            AssignmentInput(
                agent_id=source.agent_id,
                **payload.model_dump(exclude={"destination_company_id"}),
            ),
        )
        source.ended_at = now()
        db.flush()
        scoped_audit(
            db,
            company_id,
            "company_assignment",
            source.id,
            "company.employee_transferred_out",
        )
        scoped_audit(
            db,
            dest.company_id,
            "company_assignment",
            dest.id,
            "company.employee_transferred_in",
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409, "Destination already has an active assignment or scope is invalid"
        ) from exc
    return {"ended_assignment_id": source.id, "assignment": serialize_assignment(dest)}


@router.get("/{company_id}/tasks")
def list_tasks(company_id: str, request: Request, db: Session = Depends(get_db)):
    access(db, request, company_id)
    return [
        serialize_task(t)
        for t in db.query(Task)
        .filter_by(company_id=company_id)
        .order_by(Task.created_at.desc())
        .limit(100)
        .all()
    ]


@router.get("/{company_id}/tasks/{task_id}")
def task_detail(
    company_id: str, task_id: str, request: Request, db: Session = Depends(get_db)
):
    access(db, request, company_id)
    return serialize_task(task_in(db, company_id, task_id))


@router.post("/{company_id}/tasks", status_code=201)
def new_task(
    company_id: str, payload: TaskInput, request: Request, db: Session = Depends(get_db)
):
    access(db, request, company_id)
    a = assignment(db, company_id, payload.assignment_id, active=True, lock=True)
    if {
        "company_id",
        "assignment_id",
        "agent_id",
        "workspace_id",
    } & payload.input_payload.keys():
        raise HTTPException(422, "Reserved context keys in input")
    if payload.requested_tool and payload.requested_tool not in a.allowed_tools:
        raise HTTPException(403, "Tool outside assignment grants")
    try:
        t = enqueue_task(
            db,
            agent_id=a.agent_id,
            company_id=company_id,
            **payload.model_dump(),
            commit=False,
        )
        scoped_audit(db, company_id, "task", t.id, "company.task_queued")
        db.commit()
        return serialize_task(t)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{company_id}/tasks/{task_id}/cancel")
def cancel(
    company_id: str, task_id: str, request: Request, db: Session = Depends(get_db)
):
    access(db, request, company_id)
    try:
        return serialize_task(cancel_task(db, task=task_in(db, company_id, task_id)))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{company_id}/tasks/{task_id}/retry")
def retry(
    company_id: str, task_id: str, request: Request, db: Session = Depends(get_db)
):
    access(db, request, company_id)
    t = task_in(db, company_id, task_id)
    assignment(db, company_id, t.assignment_id, active=True)
    try:
        return serialize_task(retry_task(db, task=t))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{company_id}/tasks/{task_id}/dependencies", status_code=201)
def dependency(
    company_id: str,
    task_id: str,
    payload: DependencyInput,
    request: Request,
    db: Session = Depends(get_db),
):
    access(db, request, company_id)
    task_in(db, company_id, task_id)
    task_in(db, company_id, payload.depends_on_task_id)
    try:
        return {
            "id": add_task_dependency(
                db, task_id=task_id, depends_on_task_id=payload.depends_on_task_id
            ).id
        }
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{company_id}/plans", status_code=201)
def plan(
    company_id: str, payload: PlanInput, request: Request, db: Session = Depends(get_db)
):
    access(db, request, company_id, manager=True)
    ids = [payload.manager_assignment_id, *payload.subordinate_assignment_ids]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Duplicate or self assignment")
    rows = {
        i: assignment(db, company_id, i, active=True, lock=True) for i in sorted(ids)
    }
    manager = rows[payload.manager_assignment_id]
    if any(
        rows[i].manager_assignment_id != manager.id
        for i in payload.subordinate_assignment_ids
    ):
        raise HTTPException(403, "No reporting authority in this company")
    try:
        p = enqueue_task(
            db,
            title=payload.title,
            objective=payload.objective,
            agent_id=manager.agent_id,
            assignment_id=manager.id,
            company_id=company_id,
            commit=False,
        )
        p.status = "WaitingChildren"
        children = []
        for i in payload.subordinate_assignment_ids:
            a = rows[i]
            t = enqueue_task(
                db,
                title=f"{a.role}: {payload.title}"[:250],
                objective=payload.objective,
                agent_id=a.agent_id,
                assignment_id=a.id,
                company_id=company_id,
                commit=False,
            )
            t.parent_task_id = p.id
            t.delegated_by_agent_id = manager.agent_id
            t.delegation_depth = 1
            db.add(
                TaskHandoff(
                    task_id=t.id,
                    from_agent_id=manager.agent_id,
                    to_agent_id=a.agent_id,
                    contract_payload={"objective": payload.objective},
                    status="Pending",
                )
            )
            children.append(t.id)
        scoped_audit(db, company_id, "task", p.id, "company.plan_created")
        db.commit()
        return {"parent_task_id": p.id, "child_task_ids": children}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@router.get("/{company_id}/memories")
def memories(company_id: str, request: Request, db: Session = Depends(get_db)):
    access(db, request, company_id)
    return [
        {
            "id": m.id,
            "assignment_id": m.assignment_id,
            "title": m.title,
            "content": m.content,
        }
        for m in db.query(CompanyMemory)
        .filter_by(company_id=company_id)
        .order_by(CompanyMemory.created_at.desc())
        .limit(100)
        .all()
    ]


@router.post("/{company_id}/memories", status_code=201)
def new_memory(
    company_id: str,
    payload: MemoryInput,
    request: Request,
    db: Session = Depends(get_db),
):
    access(db, request, company_id, manager=True)
    if payload.assignment_id:
        assignment(db, company_id, payload.assignment_id, active=True, lock=True)
    m = CompanyMemory(
        company_id=company_id,
        created_by_user_id=request.state.operator_id,
        **payload.model_dump(),
    )
    db.add(m)
    db.flush()
    scoped_audit(db, company_id, "company_memory", m.id, "company.memory_created")
    db.commit()
    return {"id": m.id}


@router.get("/{company_id}/approvals")
def approvals(company_id: str, request: Request, db: Session = Depends(get_db)):
    access(db, request, company_id)
    q = (
        db.query(ApprovalRequest, Task)
        .join(Task, Task.id == ApprovalRequest.task_id)
        .filter(Task.company_id == company_id)
    )
    return [
        {
            "id": a.id,
            "task_id": t.id,
            "status": a.status,
            "action_digest": a.action_digest,
            "tool_name": a.tool_name,
            "permission_class": a.permission_class,
            "objective": t.objective,
            "input": t.input_payload,
        }
        for a, t in q.order_by(ApprovalRequest.created_at.desc()).limit(100).all()
    ]


@router.post("/{company_id}/approvals/{approval_id}/decide")
def decide(
    company_id: str,
    approval_id: str,
    payload: DecisionInput,
    request: Request,
    db: Session = Depends(get_db),
):
    access(db, request, company_id, manager=True)
    a = (
        db.query(ApprovalRequest)
        .join(Task, Task.id == ApprovalRequest.task_id)
        .filter(Task.company_id == company_id, ApprovalRequest.id == approval_id)
        .first()
    )
    if not a:
        raise HTTPException(404, "Approval not found in company")
    t = lock_task(db, a.task_id)
    db.refresh(a, with_for_update=True)
    agent = db.get(Agent, t.agent_id)
    actual = TOOL_PERMISSIONS.get(a.tool_name)
    if (
        not agent
        or not actual
        or t.company_id != company_id
        or t.status != "WaitingApproval"
        or a.status != "Pending"
        or a.consumed_at
        or a.agent_id != t.agent_id
        or a.tool_name != t.requested_tool
        or a.permission_class != actual
        or a.action_digest != payload.action_digest
        or a.action_digest != action_digest(t, agent, a.tool_name, actual)
    ):
        raise HTTPException(409, "Approval no longer matches pending action")
    if payload.decision == "Approved":
        try:
            effective, _ = effective_agent(db, t, agent)
        except ScopeDenied as exc:
            raise HTTPException(409, str(exc)) from exc
        if (
            agent.lifecycle_status != "Active"
            or a.tool_name not in effective.allowed_tools
            or actual not in effective.permission_classes
        ):
            raise HTTPException(409, "Assignment permissions no longer allow action")
    a.status = payload.decision
    a.decided_by = request.state.operator_id
    a.decided_at = now()
    if payload.decision == "Approved":
        t.status = "Queued"
        t.error_message = None
    else:
        t.status = "Failed"
        t.failure_category = "permission_denied"
        t.error_message = "Approval rejected"
        t.completed_at = now()
    scoped_audit(
        db,
        company_id,
        "approval_request",
        a.id,
        "approval." + payload.decision.lower(),
        details={"task_id": t.id},
    )
    db.commit()
    if t.status == "Failed":
        reconcile_parent(db, t.parent_task_id)
    return {"id": a.id, "status": a.status, "task_status": t.status}


@router.get("/{company_id}/analytics")
def analytics(company_id: str, request: Request, db: Session = Depends(get_db)):
    access(db, request, company_id)
    return company_statistics(db, company_id)


@router.get("/{company_id}/audit")
def audit(company_id: str, request: Request, db: Session = Depends(get_db)):
    access(db, request, company_id)
    return [
        {
            "id": a.id,
            "event_type": a.event_type,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "outcome": a.outcome,
            "created_at": a.created_at,
        }
        for a in db.query(AuditEvent)
        .filter_by(company_id=company_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(100)
        .all()
    ]
