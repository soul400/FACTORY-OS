"""Memory & Knowledge Engine: scoped persistence, permission-aware retrieval, and conflict correction."""

from datetime import datetime, timezone
from sqlalchemy import or_
from sqlalchemy.orm import Session

from core.observability.audit import record_audit_event
from infrastructure.database.models import Memory, MemoryAccessPolicy, OrgAssignmentHistory

VALID_MEMORY_SCOPES = {"Working", "Agent", "Team", "Organization", "KnowledgeBase"}
VALID_TRUST_LEVELS = {"unverified_model", "verified", "human_approved"}


def create_memory(
    db: Session,
    *,
    scope: str,
    owner_id: str,
    title: str,
    content: str,
    source_type: str = "user_input",
    source_ref: str = "",
    trust_level: str = "verified",
    expires_at: datetime | None = None,
    created_by_agent_id: str | None = None,
) -> Memory:
    if scope not in VALID_MEMORY_SCOPES:
        raise ValueError(f"Invalid memory scope '{scope}'.")
    if trust_level not in VALID_TRUST_LEVELS:
        raise ValueError(f"Invalid trust_level '{trust_level}'.")

    # Never silently turn unverified model output into trusted organizational knowledge
    effective_trust = "unverified_model" if source_type == "agent_output" else trust_level

    mem = Memory(
        scope=scope,
        owner_id=owner_id,
        title=title,
        content=content,
        source_type=source_type,
        source_ref=source_ref,
        trust_level=effective_trust,
        expires_at=expires_at,
        created_by_agent_id=created_by_agent_id,
    )
    db.add(mem)
    db.commit()
    db.refresh(mem)

    record_audit_event(
        db,
        event_type="memory.created",
        actor_type="agent" if created_by_agent_id else "user",
        actor_id=created_by_agent_id or "operator",
        resource_type="memory",
        resource_id=mem.id,
        outcome="success",
        details={"scope": scope, "owner_id": owner_id, "trust_level": effective_trust},
    )
    return mem


def authorize_memory_read(
    db: Session,
    *,
    requesting_agent_id: str,
    scope: str,
    owner_id: str,
) -> None:
    """Enforce strict scope isolation for agent memory reads."""
    if scope in {"Working", "Agent"}:
        if owner_id == requesting_agent_id:
            return
        policy = (
            db.query(MemoryAccessPolicy)
            .filter(
                MemoryAccessPolicy.scope == scope,
                MemoryAccessPolicy.owner_id == owner_id,
                MemoryAccessPolicy.allow_read.is_(True),
            )
            .first()
        )
        if policy and requesting_agent_id in (policy.allowed_agent_ids or []):
            return
        record_audit_event(
            db,
            event_type="memory.access_denied",
            actor_type="agent",
            actor_id=requesting_agent_id,
            resource_type="memory_scope",
            resource_id=f"{scope}:{owner_id}",
            outcome="denied",
            details={"reason": "cross_agent_memory_blocked"},
        )
        raise PermissionError(f"Agent '{requesting_agent_id}' is not authorized to access {scope} memory of '{owner_id}'.")

    if scope == "Team":
        member = (
            db.query(OrgAssignmentHistory)
            .filter(
                OrgAssignmentHistory.agent_id == requesting_agent_id,
                OrgAssignmentHistory.team_id == owner_id,
                OrgAssignmentHistory.ended_at.is_(None),
            )
            .first()
        )
        if member:
            return
        record_audit_event(
            db,
            event_type="memory.access_denied",
            actor_type="agent",
            actor_id=requesting_agent_id,
            resource_type="memory_scope",
            resource_id=f"{scope}:{owner_id}",
            outcome="denied",
            details={"reason": "not_team_member"},
        )
        raise PermissionError(f"Agent '{requesting_agent_id}' is not a member of team '{owner_id}'.")

    if scope == "Organization":
        member = (
            db.query(OrgAssignmentHistory)
            .filter(
                OrgAssignmentHistory.agent_id == requesting_agent_id,
                OrgAssignmentHistory.organization_id == owner_id,
                OrgAssignmentHistory.ended_at.is_(None),
            )
            .first()
        )
        if member:
            return
        record_audit_event(
            db,
            event_type="memory.access_denied",
            actor_type="agent",
            actor_id=requesting_agent_id,
            resource_type="memory_scope",
            resource_id=f"{scope}:{owner_id}",
            outcome="denied",
            details={"reason": "not_org_member"},
        )
        raise PermissionError(f"Agent '{requesting_agent_id}' does not belong to organization '{owner_id}'.")


def query_memories(
    db: Session,
    *,
    scope: str | None = None,
    owner_id: str | None = None,
    search: str | None = None,
    requesting_agent_id: str | None = None,
) -> list[Memory]:
    if requesting_agent_id:
        if not scope or not owner_id:
            if scope != "KnowledgeBase":
                raise PermissionError("Agent memory queries must specify both scope and owner_id (or KnowledgeBase).")
        if scope and scope != "KnowledgeBase":
            authorize_memory_read(db, requesting_agent_id=requesting_agent_id, scope=scope, owner_id=owner_id or "")

    now = datetime.now(timezone.utc)
    q = db.query(Memory).filter(or_(Memory.expires_at.is_(None), Memory.expires_at > now))
    if scope:
        q = q.filter(Memory.scope == scope)
    if owner_id:
        q = q.filter(Memory.owner_id == owner_id)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(or_(Memory.title.ilike(pattern), Memory.content.ilike(pattern)))
    return q.order_by(Memory.updated_at.desc()).limit(50).all()


def correct_memory(
    db: Session,
    *,
    memory: Memory,
    new_content: str,
    conflict_notes: str | None = None,
    mark_resolved: bool = True,
    actor_id: str = "operator",
) -> Memory:
    memory.content = new_content
    memory.trust_level = "human_approved"
    if mark_resolved:
        memory.is_conflict = False
    if conflict_notes is not None:
        memory.conflict_notes = conflict_notes
    db.commit()
    db.refresh(memory)

    record_audit_event(
        db,
        event_type="memory.corrected",
        actor_type="user",
        actor_id=actor_id,
        resource_type="memory",
        resource_id=memory.id,
        outcome="success",
        details={"scope": memory.scope, "trust_level": memory.trust_level},
    )
    return memory
