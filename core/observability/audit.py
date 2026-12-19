"""Structured observability and persistent audit logging."""

from contextvars import ContextVar
import logging
import re
from typing import Any
from sqlalchemy.orm import Session

from infrastructure.database.models import AuditEvent, Task, ApprovalRequest

logger = logging.getLogger("factory_os.audit")
operator_identity: ContextVar[str | None] = ContextVar("operator_identity", default=None)

_SECRET_KEY_RE = re.compile(r"(key|token|secret|password|authorization|credential)", re.IGNORECASE)


def redact_secrets(data: Any) -> Any:
    """Recursively mask secret-looking keys before persisting or logging."""
    if isinstance(data, dict):
        return {
            k: ("***REDACTED***" if _SECRET_KEY_RE.search(str(k)) else redact_secrets(v))
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact_secrets(item) for item in data]
    return data


def record_audit_event(
    db: Session,
    *,
    event_type: str,
    actor_type: str,
    actor_id: str,
    resource_type: str,
    resource_id: str,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
    commit: bool = True,
    company_id: str | None = None,
) -> AuditEvent:
    """Persist an audit event with secret redaction."""
    if company_id is None:
        if resource_type == "task":
            task = db.get(Task, resource_id)
            company_id = task.company_id if task else None
        elif resource_type == "approval_request":
            approval = db.get(ApprovalRequest, resource_id)
            task = db.get(Task, approval.task_id) if approval else None
            company_id = task.company_id if task else None
    safe_details = redact_secrets(details or {})
    if operator_identity.get():
        if actor_type == "user":
            actor_id = operator_identity.get()
        else:
            safe_details["operator_id"] = operator_identity.get()
    event = AuditEvent(
        company_id=company_id,
        event_type=event_type,
        actor_type=actor_type,
        actor_id=actor_id,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        details=safe_details,
    )
    db.add(event)
    if commit:
        db.commit()
        db.refresh(event)
    else:
        db.flush()
    logger.info(
        "audit_event",
        extra={
            "event_type": event_type,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "outcome": outcome,
        },
    )
    return event
