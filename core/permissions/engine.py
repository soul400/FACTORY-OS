"""Autonomy and Permission Engine with workspace sandboxing and approval gates."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from sqlalchemy.orm import Session

from core.observability.audit import record_audit_event
from infrastructure.database.models import (
    Agent,
    ApprovalRequest,
    PermissionPolicy,
    ResourceBudget,
)


class PermissionClass(str, Enum):
    READ = "Read"
    ANALYZE = "Analyze"
    WRITE_WORKSPACE = "WriteWorkspace"
    EXECUTE_WORKSPACE = "ExecuteWorkspace"
    BROWSER_READ = "BrowserRead"
    EXTERNAL_WRITE = "ExternalWrite"
    PUBLISH = "Publish"
    FINANCIAL = "Financial"
    DESTRUCTIVE_OPERATIONS = "DestructiveOperations"


APPROVAL_REQUIRED_BY_DEFAULT = {
    PermissionClass.EXTERNAL_WRITE.value,
    PermissionClass.PUBLISH.value,
    PermissionClass.FINANCIAL.value,
    PermissionClass.DESTRUCTIVE_OPERATIONS.value,
}


class PermissionDecision(str, Enum):
    ALLOW = "allow"
    REQUIRE_APPROVAL = "require_approval"
    DENY = "deny"


@dataclass(frozen=True)
class AuthorizationResult:
    decision: PermissionDecision
    reason: str
    approval_request_id: str | None = None


def resolve_sandbox_path(workspace_root: Path, requested_path: str) -> Path:
    """Ensure requested_path stays strictly inside workspace_root."""
    base = workspace_root.resolve()
    target = (base / requested_path).resolve()
    if target != base and base not in target.parents:
        raise PermissionError(f"Path '{requested_path}' escapes assigned workspace '{base}'")
    return target


def authorize_tool_call(
    db: Session,
    *,
    agent: Agent,
    task_id: str,
    tool_name: str,
    permission_class: str,
) -> AuthorizationResult:
    """Evaluate budget, emergency stop, tool allowlist, and permission policy before tool execution."""
    budget = db.query(ResourceBudget).filter(ResourceBudget.agent_id == agent.id).first()
    if budget and budget.emergency_stop:
        record_audit_event(
            db,
            event_type="permission.denied.emergency_stop",
            actor_type="agent",
            actor_id=agent.id,
            resource_type="task",
            resource_id=task_id,
            outcome="denied",
            details={"tool_name": tool_name, "permission_class": permission_class},
        )
        return AuthorizationResult(PermissionDecision.DENY, "Emergency stop is active for this agent.")

    policy = db.query(PermissionPolicy).filter(PermissionPolicy.agent_id == agent.id).first()
    denied_classes = set(policy.denied_classes) if policy else set()
    approval_classes = set(policy.requires_approval_classes) if policy else set(APPROVAL_REQUIRED_BY_DEFAULT)
    allowed_classes = set(policy.allowed_classes) if policy else set(agent.permission_classes or ["Read", "Analyze"])

    if permission_class in denied_classes:
        record_audit_event(
            db,
            event_type="permission.denied.policy",
            actor_type="agent",
            actor_id=agent.id,
            resource_type="task",
            resource_id=task_id,
            outcome="denied",
            details={"tool_name": tool_name, "permission_class": permission_class},
        )
        return AuthorizationResult(PermissionDecision.DENY, f"Permission '{permission_class}' is explicitly denied.")

    if permission_class in approval_classes or permission_class in APPROVAL_REQUIRED_BY_DEFAULT:
        existing = (
            db.query(ApprovalRequest)
            .filter(
                ApprovalRequest.task_id == task_id,
                ApprovalRequest.tool_name == tool_name,
                ApprovalRequest.permission_class == permission_class,
            )
            .order_by(ApprovalRequest.created_at.desc())
            .first()
        )
        if existing and existing.status == "Approved":
            record_audit_event(
                db,
                event_type="permission.allowed.approved",
                actor_type="agent",
                actor_id=agent.id,
                resource_type="task",
                resource_id=task_id,
                outcome="allowed",
                details={"tool_name": tool_name, "approval_id": existing.id},
            )
            return AuthorizationResult(PermissionDecision.ALLOW, "Human approval granted.", existing.id)
        if existing and existing.status == "Rejected":
            return AuthorizationResult(PermissionDecision.DENY, "Human approval was rejected.", existing.id)

        if not existing:
            existing = ApprovalRequest(
                task_id=task_id,
                agent_id=agent.id,
                permission_class=permission_class,
                tool_name=tool_name,
                reason=f"Tool '{tool_name}' requires human approval for '{permission_class}'.",
                status="Pending",
            )
            db.add(existing)
            db.commit()
            db.refresh(existing)

        record_audit_event(
            db,
            event_type="permission.waiting_approval",
            actor_type="agent",
            actor_id=agent.id,
            resource_type="approval_request",
            resource_id=existing.id,
            outcome="waiting_approval",
            details={"task_id": task_id, "tool_name": tool_name, "permission_class": permission_class},
        )
        return AuthorizationResult(
            PermissionDecision.REQUIRE_APPROVAL,
            f"Requires human approval for '{permission_class}' on tool '{tool_name}'.",
            existing.id,
        )

    if agent.allowed_tools and tool_name not in agent.allowed_tools:
        record_audit_event(
            db,
            event_type="permission.denied.tool_allowlist",
            actor_type="agent",
            actor_id=agent.id,
            resource_type="task",
            resource_id=task_id,
            outcome="denied",
            details={"tool_name": tool_name, "allowed_tools": agent.allowed_tools},
        )
        return AuthorizationResult(PermissionDecision.DENY, f"Tool '{tool_name}' is not in agent allowlist.")

    if permission_class not in allowed_classes:
        record_audit_event(
            db,
            event_type="permission.denied.class",
            actor_type="agent",
            actor_id=agent.id,
            resource_type="task",
            resource_id=task_id,
            outcome="denied",
            details={"tool_name": tool_name, "permission_class": permission_class},
        )
        return AuthorizationResult(
            PermissionDecision.DENY,
            f"Agent lacks '{permission_class}' permission.",
        )

    record_audit_event(
        db,
        event_type="permission.allowed",
        actor_type="agent",
        actor_id=agent.id,
        resource_type="task",
        resource_id=task_id,
        outcome="allowed",
        details={"tool_name": tool_name, "permission_class": permission_class},
    )
    return AuthorizationResult(PermissionDecision.ALLOW, "Authorized.")
