"""Persistent PostgreSQL-backed task queue using SKIP LOCKED."""

from datetime import datetime, timezone, timedelta
from uuid import uuid4
from sqlalchemy import asc, exists, select, or_
from sqlalchemy.orm import Session, aliased

from core.observability.audit import record_audit_event
from infrastructure.database.models import Task, TaskDependency, Agent
from core.orchestration.lifecycle import LEASE_SECONDS


def enqueue_task(
    db: Session,
    *,
    title: str,
    objective: str,
    agent_id: str,
    priority: int = 5,
    requested_tool: str | None = None,
    requested_permission: str | None = None,
    input_payload: dict | None = None,
    workspace_id: str | None = None,
    company_id: str | None = None,
    assignment_id: str | None = None,
    foundry_revision_id: str | None = None,
    academy_activity_id: str | None = None,
    commit: bool = True,
) -> Task:
    agent = db.get(Agent, agent_id)
    if agent and agent.manufactured and academy_activity_id:
        if foundry_revision_id or company_id is None or assignment_id is None:
            raise ValueError("Academy context required")
    elif agent and agent.manufactured:
        from core.workforce.models import EmployeeRevision
        revision = db.get(EmployeeRevision, foundry_revision_id) if foundry_revision_id else None
        if not revision or revision.agent_id != agent_id or revision.company_id != company_id or revision.state != 'PendingTechnicalReview' or requested_tool is not None or requested_permission is not None:
            raise ValueError("Manufactured employees require an enrolled model-only validation")
    elif not agent or agent.lifecycle_status != "Active" or foundry_revision_id is not None or academy_activity_id is not None:
        raise ValueError("Agent must be Active to receive tasks")
    if company_id is not None or assignment_id is not None:
        from core.companies.service import assignment_in_company, effective_agent
        a = assignment_in_company(db, company_id, assignment_id, active=True, lock=True)
        if a.agent_id != agent_id or workspace_id is not None:
            raise ValueError("Invalid company assignment context")
        from types import SimpleNamespace
        effective_agent(db, SimpleNamespace(company_id=company_id, assignment_id=assignment_id), agent)
    task = Task(
        academy_activity_id=academy_activity_id,
        foundry_revision_id=foundry_revision_id,
        company_id=company_id, assignment_id=assignment_id,
        title=title,
        objective=objective,
        agent_id=agent_id,
        workspace_id=workspace_id,
        status="Queued",
        priority=priority,
        requested_tool=requested_tool,
        requested_permission=requested_permission,
        input_payload=input_payload or {},
    )
    db.add(task)
    db.flush()

    record_audit_event(
        db,
        event_type="task.queued",
        actor_type="system",
        actor_id="orchestrator",
        resource_type="task",
        resource_id=task.id,
        outcome="success",
        details={"agent_id": agent_id, "title": title, "priority": priority},
        commit=False,
    )
    if commit:
        db.commit()
        db.refresh(task)
    return task


def claim_next_queued_task(db: Session, *, worker_id: str) -> Task | None:
    """Atomically claim the highest-priority queued task whose dependencies are all Completed."""
    dep_task = aliased(Task)
    unmet_dep = exists(
        select(TaskDependency.id)
        .join(dep_task, TaskDependency.depends_on_task_id == dep_task.id)
        .where(TaskDependency.task_id == Task.id, dep_task.status != "Completed")
    )
    stmt = (
        select(Task)
        .where(Task.status == "Queued", ~unmet_dep,
               or_(Task.next_retry_at.is_(None), Task.next_retry_at <= datetime.now(timezone.utc)))
        .order_by(asc(Task.priority), asc(Task.created_at))
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    task = db.execute(stmt).scalar_one_or_none()
    if task is None:
        return None

    now = datetime.now(timezone.utc)
    task.status = "Running"
    task.locked_by = worker_id
    task.locked_at = now
    task.started_at = task.started_at or now
    task.lease_token = str(uuid4())
    task.lease_generation += 1
    task.heartbeat_at = now
    task.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
    task.next_retry_at = None
    db.commit()
    db.refresh(task)
    return task
