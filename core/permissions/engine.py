"""Autonomy and Permission Engine with workspace sandboxing and approval gates."""

from dataclasses import dataclass
import hashlib
import json
from enum import Enum
from pathlib import Path
from sqlalchemy.orm import Session
from sqlalchemy import or_

from core.observability.audit import record_audit_event
from infrastructure.database.models import (
    Agent,
    ApprovalRequest,
    PermissionPolicy,
    ResourceBudget,
    Task,
    ToolEffect,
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


# The caller's requested_permission is only a claim. This is the executable registry.
TOOL_PERMISSIONS = {
    "workspace_read": PermissionClass.READ.value,
    "workspace_write": PermissionClass.WRITE_WORKSPACE.value,
    "system_analyze": PermissionClass.ANALYZE.value,
}


def action_digest(task: Task, agent: Agent, tool_name: str, permission_class: str) -> str:
    payload = {"task": task.id, "agent": agent.id, "tool": tool_name,
               "permission": permission_class, "input": task.input_payload,
               "objective": task.objective}
    if task.company_id is not None:
        payload.update(company_id=task.company_id, assignment_id=task.assignment_id)
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                      separators=(",", ":")).encode()).hexdigest()


def authorize_tool_call(db: Session, *, agent: Agent, task_id: str,
                        tool_name: str, permission_class: str | None,
                        reserved_effect_id: str | None = None) -> AuthorizationResult:
    """Deny unknown or unauthorized tools before considering approval."""
    task = db.get(Task, task_id)
    actual = TOOL_PERMISSIONS.get(tool_name)
    def deny(reason, category="policy"):
        record_audit_event(db, event_type=f"permission.denied.{category}", actor_type="agent",
                           actor_id=agent.id, resource_type="task", resource_id=task_id,
                           outcome="denied", details={"tool_name": tool_name}, commit=False)
        return AuthorizationResult(PermissionDecision.DENY, reason)

    if not task or task.agent_id != agent.id or not actual:
        return deny("Unknown tool or invalid task")
    if permission_class is not None and permission_class != actual:
        return deny("Requested permission does not match registered tool")
    if agent.lifecycle_status != "Active":
        return deny("Agent is not active")
    budget = db.query(ResourceBudget).filter_by(agent_id=agent.id).first()
    if budget and budget.emergency_stop:
        return deny("Emergency stop is active for this agent.", "emergency_stop")
    if tool_name not in (agent.allowed_tools or []):
        return deny("Tool is not in agent allowlist", "tool_allowlist")
    if actual not in (agent.permission_classes or []):
        return deny("Agent lacks registered permission", "class")
    policies = db.query(PermissionPolicy).filter(or_(PermissionPolicy.agent_id == agent.id, PermissionPolicy.agent_id.is_(None))).all()
    approval_required = actual in APPROVAL_REQUIRED_BY_DEFAULT or bool(task.academy_activity_id and tool_name == "workspace_write")
    for policy in policies:
        if actual in policy.denied_classes or actual not in policy.allowed_classes:
            return deny("Permission denied by policy")
        approval_required |= actual in policy.requires_approval_classes

    if not approval_required:
        return AuthorizationResult(PermissionDecision.ALLOW, "Authorized.")
    digest = action_digest(task, agent, tool_name, actual)
    existing = db.query(ApprovalRequest).filter_by(
        task_id=task.id, agent_id=agent.id, tool_name=tool_name,
        permission_class=actual, action_digest=digest
    ).order_by(ApprovalRequest.created_at.desc()).first()
    if existing and existing.status == "Approved" and existing.consumed_at:
        effect = db.query(ToolEffect).filter_by(task_id=task.id, action_digest=digest).first()
        if effect and effect.status == "Completed":
            return AuthorizationResult(PermissionDecision.ALLOW, "Approved effect already completed.")
        if effect and effect.status == "Pending" and effect.id == reserved_effect_id:
            return AuthorizationResult(PermissionDecision.ALLOW, "Approved effect reserved for this attempt.")
        return deny("Approval already consumed; effect requires reconciliation")
    if existing and existing.status == "Approved" and not existing.consumed_at:
        return AuthorizationResult(PermissionDecision.ALLOW, "Human approval granted.", existing.id)
    if existing and existing.status == "Rejected":
        return deny("Human approval was rejected")
    if not existing or existing.consumed_at:
        existing = ApprovalRequest(task_id=task.id, agent_id=agent.id, permission_class=actual,
                                   tool_name=tool_name, action_digest=digest,
                                   reason=f"Approval required for {tool_name}", status="Pending")
        db.add(existing)
        db.flush()
    record_audit_event(db, event_type="permission.waiting_approval", actor_type="agent",
                       actor_id=agent.id, resource_type="approval_request", resource_id=existing.id,
                       outcome="waiting_approval", commit=False)
    return AuthorizationResult(PermissionDecision.REQUIRE_APPROVAL, existing.reason, existing.id)
