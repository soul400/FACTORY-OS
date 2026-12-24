"""Multi-Agent Orchestration & Hybrid Executive Management service."""

from collections import deque
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session
from sqlalchemy import text

from core.observability.audit import record_audit_event
from core.orchestration.lifecycle import lock_task, request_cancellation, reconcile_parent
from infrastructure.database.models import (
    Agent,
    ReportingRelationship,
    Task,
    TaskDependency,
    TaskHandoff,
    VirtualCompany,
)

MAX_DELEGATION_DEPTH = 4
NON_RETRYABLE_FAILURES = frozenset({
    "needs_reconciliation", "budget_exceeded", "agent_inactive", "cancelled", "permission_denied",
})


def can_retry_task(task: Task) -> bool:
    """Local eligibility for queue controls. Retry also locks and validates ancestors."""
    return (task.status == "Failed" and task.failure_category not in NON_RETRYABLE_FAILURES
            and task.retry_count < task.max_retries)


def _has_ancestor_agent_loop(db: Session, *, parent_task: Task, target_agent_id: str) -> bool:
    """Prevent recursive agent delegation loops along the parent_task_id chain."""
    curr: Task | None = parent_task
    visited_tasks: set[str] = set()
    while curr is not None:
        if curr.id in visited_tasks:
            return True
        visited_tasks.add(curr.id)
        if curr.agent_id == target_agent_id or curr.delegated_by_agent_id == target_agent_id:
            return True
        if not curr.parent_task_id:
            break
        curr = db.query(Task).filter(Task.id == curr.parent_task_id).first()
    return False


def delegate_task(
    db: Session,
    *,
    from_agent_id: str,
    to_agent_id: str,
    title: str,
    objective: str,
    parent_task_id: str | None = None,
    organization_id: str | None = None,
    require_reporting_link: bool = True,
    handoff_contract: dict[str, Any] | None = None,
    priority: int = 5,
    requested_tool: str | None = None,
    requested_permission: str | None = None,
    commit: bool = True,
) -> tuple[Task, TaskHandoff]:
    """Delegate a task from a manager/leader agent to a subordinate agent with strict guardrails."""
    if organization_id and db.query(VirtualCompany).filter_by(organization_id=organization_id, managed=True).first():
        raise PermissionError("Managed organizations require scoped delegation")
    if from_agent_id == to_agent_id:
        raise ValueError("Self-delegation is not permitted.")

    from_agent = db.query(Agent).filter(Agent.id == from_agent_id).first()
    to_agent = db.query(Agent).filter(Agent.id == to_agent_id).first()
    if not from_agent or not to_agent:
        raise ValueError("Source or target agent not found.")

    if from_agent.lifecycle_status != "Active" or to_agent.lifecycle_status != "Active":
        raise ValueError("Delegation requires active agents")
    if not require_reporting_link:
        raise PermissionError("Reporting-link bypass is prohibited")
    if require_reporting_link:
        q = db.query(ReportingRelationship).filter(
            ReportingRelationship.manager_agent_id == from_agent_id,
            ReportingRelationship.subordinate_agent_id == to_agent_id,
        )
        if organization_id:
            q = q.filter(ReportingRelationship.organization_id == organization_id)
        if not q.first():
            record_audit_event(
                db,
                event_type="orchestration.delegation_denied",
                actor_type="agent",
                actor_id=from_agent_id,
                resource_type="agent",
                resource_id=to_agent_id,
                outcome="denied",
                details={"reason": "no_reporting_authority", "organization_id": organization_id},
                commit=commit,
            )
            raise PermissionError(
                f"Agent '{from_agent.name}' has no reporting authority to delegate to '{to_agent.name}'."
            )

    depth = 1
    if parent_task_id:
        parent = lock_task(db, parent_task_id)
        if not parent:
            raise ValueError("Parent task not found.")
        if parent.company_id is not None:
            raise PermissionError("Managed-company delegation requires the scoped plan endpoint")
        if parent.status != "WaitingChildren":
            raise ValueError("Parent cannot accept delegation")
        if parent.agent_id != from_agent_id:
            raise PermissionError("Delegator must own the parent task")
        depth = parent.delegation_depth + 1
        if depth > MAX_DELEGATION_DEPTH:
            raise ValueError(f"Maximum delegation depth ({MAX_DELEGATION_DEPTH}) exceeded.")
        if _has_ancestor_agent_loop(db, parent_task=parent, target_agent_id=to_agent_id):
            raise ValueError("Recursive agent delegation loop detected.")

    contract = handoff_contract or {"objective": objective, "expected_output": "structured_summary"}
    child = Task(
        title=title,
        objective=objective,
        agent_id=to_agent_id,
        status="Queued",
        priority=priority,
        requested_tool=requested_tool,
        requested_permission=requested_permission,
        parent_task_id=parent_task_id,
        delegated_by_agent_id=from_agent_id,
        delegation_depth=depth,
        handoff_contract=contract,
    )
    db.add(child)
    db.flush()

    handoff = TaskHandoff(
        task_id=child.id,
        from_agent_id=from_agent_id,
        to_agent_id=to_agent_id,
        contract_payload=contract,
        status="Pending",
    )
    db.add(handoff)
    db.flush()

    record_audit_event(
        db,
        event_type="orchestration.task_delegated",
        actor_type="agent",
        actor_id=from_agent_id,
        resource_type="task",
        resource_id=child.id,
        outcome="success",
        details={
            "to_agent_id": to_agent_id,
            "parent_task_id": parent_task_id,
            "delegation_depth": depth,
            "handoff_id": handoff.id,
        },
        commit=False,
    )
    if commit:
        db.commit()
        db.refresh(child)
        db.refresh(handoff)
    return child, handoff


def add_task_dependency(db: Session, *, task_id: str, depends_on_task_id: str, commit: bool = True) -> TaskDependency:
    if task_id == depends_on_task_id:
        raise ValueError("A task cannot depend on itself.")
    # Serialize dependency graph edits and lock the dependent before a worker claims it.
    db.execute(text("SELECT pg_advisory_xact_lock(672563019)"))
    dependent = lock_task(db, task_id)
    prerequisite = db.get(Task, depends_on_task_id)
    if not dependent or not prerequisite:
        raise ValueError("Task or dependency task not found.")
    if dependent.company_id != prerequisite.company_id:
        raise ValueError("Cross-company dependency denied")
    if dependent.status != "Queued":
        raise ValueError("Dependencies can only be added to queued tasks")

    # Cycle check: ensure task_id is not reachable from depends_on_task_id
    deps = db.query(TaskDependency).all()
    adj: dict[str, list[str]] = {}
    for d in deps:
        adj.setdefault(d.task_id, []).append(d.depends_on_task_id)

    visited: set[str] = set()
    q = deque([depends_on_task_id])
    while q:
        curr = q.popleft()
        if curr == task_id:
            raise ValueError("Circular task dependency detected.")
        if curr in visited:
            continue
        visited.add(curr)
        for nxt in adj.get(curr, []):
            if nxt not in visited:
                q.append(nxt)

    row = TaskDependency(task_id=task_id, depends_on_task_id=depends_on_task_id)
    db.add(row)
    db.flush()
    if commit:
        db.commit()
        db.refresh(row)
    return row


def cancel_task(db: Session, *, task: Task, actor_id: str = "operator") -> Task:
    task = request_cancellation(db, task)
    parent_id = task.parent_task_id
    db.commit()
    reconcile_parent(db, task.id)
    reconcile_parent(db, parent_id)
    db.refresh(task)
    return task


def retry_task(db: Session, *, task: Task, actor_id: str = "operator") -> Task:
    task = lock_task(db, task.id)
    if task.status != "Failed":
        raise ValueError("Only failed tasks may be retried")
    ancestor_id = task.parent_task_id
    visited = set()
    while ancestor_id:
        if ancestor_id in visited:
            raise ValueError("Invalid ancestor chain")
        visited.add(ancestor_id)
        ancestor = lock_task(db, ancestor_id)
        if not ancestor or ancestor.status in {"Cancelled", "CancellationRequested", "Completed"}:
            raise ValueError("Ancestor no longer accepts retries")
        ancestor_id = ancestor.parent_task_id
    if task.failure_category in NON_RETRYABLE_FAILURES:
        raise ValueError("Failure requires operator resolution rather than retry")
    if task.retry_count >= task.max_retries:
        raise ValueError(f"Max retries ({task.max_retries}) reached for this task.")
    task.retry_count += 1
    task.status = "Queued"
    task.error_message = None
    task.locked_by = None
    task.locked_at = None
    task.completed_at = None
    task.next_retry_at = None
    if task.parent_task_id:
        parent = lock_task(db, task.parent_task_id)
        if parent and parent.status == "Failed" and parent.failure_category == "child_failed":
            parent.status = "WaitingChildren"
            parent.completed_at = None
    db.commit()
    db.refresh(task)
    record_audit_event(
        db,
        event_type="task.retried",
        actor_type="user",
        actor_id=actor_id,
        resource_type="task",
        resource_id=task.id,
        outcome="success",
        details={"retry_count": task.retry_count},
    )
    return task


def escalate_task(db: Session, *, task: Task, reason: str, actor_id: str = "operator") -> Task:
    task.review_status = "escalated"
    task.error_message = reason
    db.commit()
    db.refresh(task)
    record_audit_event(
        db,
        event_type="task.escalated",
        actor_type="user",
        actor_id=actor_id,
        resource_type="task",
        resource_id=task.id,
        outcome="escalated",
        details={"reason": reason},
    )
    return task


def review_task(db: Session, *, task: Task, review_status: str, actor_id: str = "operator") -> Task:
    if review_status not in {"approved", "changes_requested", "escalated"}:
        raise ValueError("Invalid review_status.")
    task.review_status = review_status
    db.commit()
    db.refresh(task)
    record_audit_event(
        db,
        event_type="task.reviewed",
        actor_type="user",
        actor_id=actor_id,
        resource_type="task",
        resource_id=task.id,
        outcome="success",
        details={"review_status": review_status},
    )
    return task


def get_task_tree(db: Session, *, root_task_id: str) -> dict[str, Any]:
    root = db.query(Task).filter(Task.id == root_task_id).first()
    if not root:
        raise ValueError("Task not found.")

    def _build_node(t: Task) -> dict[str, Any]:
        children = db.query(Task).filter(Task.parent_task_id == t.id).order_by(Task.created_at.asc()).all()
        handoffs = db.query(TaskHandoff).filter(TaskHandoff.task_id == t.id).all()
        deps = db.query(TaskDependency).filter(TaskDependency.task_id == t.id).all()
        return {
            "id": t.id,
            "title": t.title,
            "agent_id": t.agent_id,
            "delegated_by_agent_id": t.delegated_by_agent_id,
            "delegation_depth": t.delegation_depth,
            "status": t.status,
            "review_status": t.review_status,
            "output_payload": t.output_payload,
            "error_message": t.error_message,
            "depends_on": [d.depends_on_task_id for d in deps],
            "handoffs": [
                {
                    "id": h.id,
                    "from_agent_id": h.from_agent_id,
                    "to_agent_id": h.to_agent_id,
                    "status": h.status,
                    "result_payload": h.result_payload,
                }
                for h in handoffs
            ],
            "children": [_build_node(c) for c in children],
        }

    return _build_node(root)


def create_executive_plan(
    db: Session,
    *,
    executive_agent_id: str,
    organization_id: str,
    strategic_goal: str,
) -> dict[str, Any]:
    """Hybrid Executive Management: create an operational parent task and delegate to direct subordinates."""
    if db.query(VirtualCompany).filter_by(organization_id=organization_id, managed=True).first():
        raise ValueError("Managed organizations require a scoped plan")
    exec_agent = db.query(Agent).filter(Agent.id == executive_agent_id).first()
    if not exec_agent or exec_agent.lifecycle_status != "Active":
        raise ValueError("Executive agent not found.")

    sub_rels = (
        db.query(ReportingRelationship)
        .filter(
            ReportingRelationship.organization_id == organization_id,
            ReportingRelationship.manager_agent_id == executive_agent_id,
        )
        .all()
    )
    if not sub_rels:
        raise ValueError("Executive agent has no direct subordinates in this organization to delegate to.")

    parent = Task(
        title=f"Executive Plan: {strategic_goal[:80]}",
        objective=strategic_goal,
        agent_id=executive_agent_id,
        status="WaitingChildren",
        delegation_depth=0,
        handoff_contract={"type": "executive_plan", "organization_id": organization_id},
    )
    db.add(parent)
    db.flush()

    delegated: list[dict[str, Any]] = []
    for idx, rel in enumerate(sub_rels, start=1):
        sub_agent = db.query(Agent).filter(Agent.id == rel.subordinate_agent_id).first()
        if not sub_agent:
            continue
        child, handoff = delegate_task(
            db,
            from_agent_id=executive_agent_id,
            to_agent_id=sub_agent.id,
            title=f"Subtask {idx} ({sub_agent.role}): {strategic_goal[:50]}",
            objective=f"Execute your part as '{sub_agent.role}' for strategic goal: {strategic_goal}",
            parent_task_id=parent.id,
            organization_id=organization_id,
            require_reporting_link=True,
            commit=False,
        )
        delegated.append({"task_id": child.id, "handoff_id": handoff.id, "agent_id": sub_agent.id, "agent_name": sub_agent.name})

    record_audit_event(
        db,
        event_type="executive.plan_created",
        actor_type="agent",
        actor_id=executive_agent_id,
        resource_type="task",
        resource_id=parent.id,
        outcome="success",
        details={"organization_id": organization_id, "delegated_count": len(delegated)},
        commit=False,
    )
    db.commit()
    return {"parent_task_id": parent.id, "delegated_tasks": delegated}
