"""Lease fencing, cooperative cancellation, bounded recovery and parent reconciliation."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, or_
from sqlalchemy.orm import Session, aliased
from core.observability.audit import record_audit_event
from infrastructure.database.models import (
    AgentExecution, ApprovalRequest, ModelUsage, Task, TaskDependency,
    TaskHandoff, ToolEffect, WorkerHeartbeat,
)

LEASE_SECONDS = 180
HEARTBEAT_SECONDS = 10
CANCEL_GRACE_SECONDS = 30
TERMINAL = {"Completed", "Failed", "Cancelled"}


class LostLease(RuntimeError):
    pass


def now():
    return datetime.now(timezone.utc)


def lock_task(db: Session, task_id: str) -> Task | None:
    return db.execute(select(Task).where(Task.id == task_id)
                      .with_for_update().execution_options(populate_existing=True)).scalar_one_or_none()


def owned_task(db: Session, task_id: str, token: str, generation: int) -> Task:
    task = lock_task(db, task_id)
    if (not task or task.status not in {"Running", "CancellationRequested"}
            or not token or task.lease_token != token or task.lease_generation != generation
            or not task.lease_expires_at or task.lease_expires_at <= now()):
        db.rollback()
        raise LostLease("Task ownership expired or changed")
    return task


def clear_lease(task: Task):
    task.lease_token = None
    task.lease_expires_at = None
    task.locked_by = None
    task.locked_at = None
    task.heartbeat_at = None


def audit(db, task, event, details=None):
    record_audit_event(db, event_type=event, actor_type="system", actor_id="orchestrator",
                       resource_type="task", resource_id=task.id, details=details, commit=False)


def reconcile_parent(db: Session, parent_id: str | None):
    visited = set()
    while parent_id and parent_id not in visited:
        visited.add(parent_id)
        parent = lock_task(db, parent_id)
        if not parent:
            db.rollback()
            return
        children = db.query(Task).filter(Task.parent_task_id == parent.id).all()
        if children and all(c.status in TERMINAL for c in children) and parent.status in {
            "WaitingChildren", "CancellationRequested"
        }:
            parent.status = ("Cancelled" if parent.status == "CancellationRequested" else
                             "Completed" if all(c.status == "Completed" for c in children) else "Failed")
            parent.completed_at = now()
            parent.failure_category = None if parent.status == "Completed" else (
                "cancelled" if parent.status == "Cancelled" else "child_failed")
            parent.output_payload = {"children": [
                {"id": c.id, "status": c.status, "failure_category": c.failure_category, "output": c.output_payload} for c in children]}
            audit(db, parent, "task.parent_reconciled", {"status": parent.status})
            parent_id = parent.parent_task_id
            db.commit()
        else:
            db.rollback()
            return


def bounded_failure(task, category, message, *, retryable):
    task.error_message = message
    task.failure_category = category
    # Charge uncertain reserved tokens rather than making retries a budget bypass.
    task.cumulative_prompt_tokens += task.reserved_tokens
    task.reserved_tokens = 0
    clear_lease(task)
    if retryable and task.retry_count < task.max_retries:
        task.retry_count += 1
        task.next_retry_at = now() + timedelta(seconds=min(300, 5 * 2 ** (task.retry_count - 1)))
        task.status = "Queued"
        task.completed_at = None
    else:
        task.status = "Failed"
        task.completed_at = now()


def request_cancellation(db, task):
    task = lock_task(db, task.id)
    if task.status in TERMINAL:
        raise ValueError(f"Task in status '{task.status}' cannot be cancelled.")
    children = db.query(Task).filter(Task.parent_task_id == task.id).order_by(Task.id).all()
    task.cancel_requested_at = now()
    if task.status == "WaitingApproval":
        # Decisions also lock the task first. Close the request without
        # attributing an approval or rejection to a human.
        for request in db.query(ApprovalRequest).filter_by(
            task_id=task.id, status="Pending"
        ).with_for_update():
            request.status = "Cancelled"
    if task.lease_token or any(c.status not in TERMINAL for c in children):
        task.status = "CancellationRequested"
    else:
        task.status = "Cancelled"
        task.failure_category = "cancelled"
        task.completed_at = now()
        clear_lease(task)
        handoff = db.query(TaskHandoff).filter_by(task_id=task.id).first()
        if handoff:
            handoff.status = "Cancelled"
            handoff.completed_at = now()
    audit(db, task, "task.cancel_requested")
    from core.workforce.service import finalize_validation
    finalize_validation(db, task)
    from core.academy.service import finalize
    finalize(db, task)
    for child in children:
        if child.status not in TERMINAL:
            request_cancellation(db, child)
    return task


def heartbeat(db, worker_id, task_id=None, token=None, generation=None):
    from sqlalchemy.dialects.postgresql import insert
    stmt = insert(WorkerHeartbeat).values(worker_id=worker_id, seen_at=now())
    db.execute(stmt.on_conflict_do_update(index_elements=["worker_id"], set_={"seen_at": now()}))
    if task_id:
        task = owned_task(db, task_id, token, generation)
        if task.status == "Running":
            task.heartbeat_at = now()
            task.lease_expires_at = now() + timedelta(seconds=LEASE_SECONDS)
    db.commit()


def recover_expired_leases(db):
    """Recover owned leaves and settle legacy unknown work conservatively."""
    t = now()
    candidates = db.execute(select(Task).where(
        Task.status.in_(["Running", "CancellationRequested"]),
        or_(Task.lease_expires_at <= t, Task.lease_token.is_(None),
            Task.cancel_requested_at <= t - timedelta(seconds=CANCEL_GRACE_SECONDS))
    ).with_for_update(skip_locked=True).execution_options(populate_existing=True)).scalars().all()
    parents = []
    for task in candidates:
        children = db.query(Task).filter(Task.parent_task_id == task.id).all()
        if children and not task.lease_token:
            if task.status == "Running":
                task.status = "WaitingChildren"
            parents.append(task.id)
            continue
        if task.lease_token and task.lease_expires_at and task.lease_expires_at > t and (
            task.status != "CancellationRequested" or not task.cancel_requested_at
            or task.cancel_requested_at > t - timedelta(seconds=CANCEL_GRACE_SECONDS)
        ):
            continue
        effect = db.query(ToolEffect).filter_by(task_id=task.id).first()
        from core.factory.resources import settle_open
        settle_open(db,task,recovery=True)
        if task.locked_at:
            # The lease is a fencing deadline, not evidence of execution.
            # Charge confirmed runtime plus one uncertain heartbeat interval.
            end = t
            if task.lease_token and task.heartbeat_at:
                end = min(t, task.heartbeat_at + timedelta(seconds=HEARTBEAT_SECONDS))
            task.elapsed_seconds += max(0.0, (end - task.locked_at).total_seconds())
        reserved = task.reserved_tokens
        running_execs = db.query(AgentExecution).filter_by(task_id=task.id, status="Running").all()
        if reserved and running_execs:
            db.add(ModelUsage(execution_id=running_execs[-1].id, provider_name="unknown",
                              model_name=running_execs[-1].model_used or "unknown",
                              prompt_tokens=reserved, usage_source="estimated", estimated_tokens=reserved))
        if effect and effect.status == "Pending":
            bounded_failure(task, "needs_reconciliation", "Tool effect outcome unknown", retryable=False)
        elif task.status == "CancellationRequested":
            task.status = "Cancelled"
            task.failure_category = "cancelled"
            task.completed_at = t
            task.cumulative_prompt_tokens += task.reserved_tokens
            task.reserved_tokens = 0
            clear_lease(task)
        elif not task.lease_token:
            bounded_failure(task, "needs_reconciliation", "Legacy running task requires review", retryable=False)
        else:
            bounded_failure(task, "worker_lost", "Worker lease expired", retryable=True)
        if task.status in TERMINAL:
            handoff = db.query(TaskHandoff).filter_by(task_id=task.id).first()
            if handoff:
                handoff.status = task.status
                handoff.completed_at = t
                handoff.result_payload = task.output_payload
        for execution in running_execs:
            execution.status = task.status if task.status in TERMINAL else "Failed"
            execution.error_message = task.error_message or task.failure_category
            execution.finished_at = t
        audit(db, task, "task.lease_recovered", {"status": task.status, "category": task.failure_category})
        from core.workforce.service import finalize_validation
        finalize_validation(db, task)
        from core.academy.service import finalize
        finalize(db, task)
        parents.append(task.parent_task_id)
    db.commit()
    # A failed upstream dependency must not leave its dependents queued forever.
    dependency = aliased(Task)
    blocked = db.execute(select(Task).where(Task.status == "Queued", Task.id.in_(
        select(TaskDependency.task_id).join(dependency, dependency.id == TaskDependency.depends_on_task_id)
        .where(dependency.status.in_(["Failed", "Cancelled"]))
    )).with_for_update(skip_locked=True)).scalars().all()
    for task in blocked:
        bounded_failure(task, "dependency_failed", "Required task did not complete", retryable=False)
        audit(db, task, "task.dependency_failed")
        parents.append(task.parent_task_id)
    db.commit()
    waiting = db.query(Task.id).filter(Task.status.in_(["WaitingChildren", "CancellationRequested"])).all()
    db.rollback()
    for parent_id in set(parents + [row[0] for row in waiting]):
        if parent_id:
            reconcile_parent(db, parent_id)
