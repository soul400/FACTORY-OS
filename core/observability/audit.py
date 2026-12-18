"""Structured observability and persistent audit logging."""

from contextvars import ContextVar
import logging
import re
from typing import Any
from sqlalchemy.orm import Session

from infrastructure.database.models import AuditEvent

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
) -> AuditEvent:
    """Persist an audit event with secret redaction."""
    safe_details = redact_secrets(details or {})
    if operator_identity.get():
        if actor_type == "user":
            actor_id = operator_identity.get()
        else:
            safe_details["operator_id"] = operator_identity.get()
    event = AuditEvent(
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
