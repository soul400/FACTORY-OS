"""Persistent PostgreSQL-backed task queue using SKIP LOCKED."""

from datetime import datetime, timezone
from sqlalchemy import asc, exists, select
from sqlalchemy.orm import Session, aliased

from core.observability.audit import record_audit_event
from infrastructure.database.models import Task, TaskDependency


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
) -> Task:
    task = Task(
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
    db.commit()
    db.refresh(task)

    record_audit_event(
        db,
        event_type="task.queued",
        actor_type="system",
        actor_id="orchestrator",
        resource_type="task",
        resource_id=task.id,
        outcome="success",
        details={"agent_id": agent_id, "title": title, "priority": priority},
    )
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
        .where(Task.status == "Queued", ~unmet_dep)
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
    db.commit()
    db.refresh(task)
    return task
