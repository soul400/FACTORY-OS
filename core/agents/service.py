"""Agent lifecycle, version history, comparison, rollback, and safe testing service."""

from typing import Any
from sqlalchemy import func
from sqlalchemy.orm import Session

from core.models.gateway import ModelGateway
from core.observability.audit import record_audit_event
from infrastructure.database.models import Agent, AgentVersion

VALID_LIFECYCLE_STATUSES = {"Draft", "Configured", "Tested", "Approved", "Active", "Paused", "Retired"}

TRACKED_SPEC_FIELDS = (
    "name",
    "role",
    "mission",
    "personality",
    "communication_style",
    "goals",
    "system_instructions",
    "model_name",
    "provider_name",
    "allowed_tools",
    "permission_classes",
)


def snapshot_agent(agent: Agent) -> dict[str, Any]:
    return {
        "name": agent.name,
        "role": agent.role,
        "mission": agent.mission,
        "personality": agent.personality,
        "communication_style": agent.communication_style,
        "goals": list(agent.goals or []),
        "system_instructions": agent.system_instructions,
        "model_name": agent.model_name,
        "provider_name": agent.provider_name,
        "allowed_tools": list(agent.allowed_tools or []),
        "permission_classes": list(agent.permission_classes or []),
        "lifecycle_status": agent.lifecycle_status,
    }


def _next_version_number(db: Session, agent_id: str) -> int:
    current = db.query(func.max(AgentVersion.version)).filter(AgentVersion.agent_id == agent_id).scalar()
    return int(current or 0) + 1


def create_agent_with_version(
    db: Session,
    *,
    name: str,
    role: str,
    mission: str = "",
    personality: str = "",
    communication_style: str = "professional",
    goals: list[str] | None = None,
    system_instructions: str = "",
    model_name: str = "qwen2.5:3b",
    provider_name: str = "ollama",
    allowed_tools: list[str] | None = None,
    permission_classes: list[str] | None = None,
    lifecycle_status: str = "Draft",
    actor_id: str = "operator",
    manufactured: bool = False,
    commit: bool = True,
) -> Agent:
    if lifecycle_status not in VALID_LIFECYCLE_STATUSES:
        raise ValueError(f"Invalid lifecycle_status '{lifecycle_status}'.")
    if db.query(Agent).filter(Agent.name == name).first():
        raise ValueError(f"Agent '{name}' already exists.")

    agent = Agent(
        manufactured=manufactured,
        name=name,
        role=role,
        mission=mission,
        personality=personality,
        communication_style=communication_style,
        goals=goals or [],
        system_instructions=system_instructions,
        model_name=model_name,
        provider_name=provider_name,
        allowed_tools=allowed_tools if allowed_tools is not None else ["workspace_read", "system_analyze"],
        permission_classes=permission_classes if permission_classes is not None else ["Read", "Analyze"],
        lifecycle_status=lifecycle_status,
        status="Active" if lifecycle_status == "Active" else "Draft",
    )
    db.add(agent)
    db.flush()

    v1 = AgentVersion(
        agent_id=agent.id,
        version=1,
        spec_snapshot=snapshot_agent(agent),
    )
    db.add(v1)
    record_audit_event(
        db,
        event_type="agent.created",
        actor_type="user",
        actor_id=actor_id,
        resource_type="agent",
        resource_id=agent.id,
        outcome="success",
        details={"name": agent.name, "version": 1, "lifecycle_status": agent.lifecycle_status},
        commit=False,
    )
    db.flush()
    if commit:
        db.commit()
        db.refresh(agent)
    return agent


def update_agent_with_version(
    db: Session,
    *,
    agent: Agent,
    updates: dict[str, Any],
    actor_id: str = "operator",
) -> tuple[Agent, AgentVersion]:
    """Update agent fields and append an immutable AgentVersion snapshot."""
    if agent.manufactured:
        raise ValueError("Manufactured employees require the workforce foundry")
    for field, value in updates.items():
        if value is not None and field in TRACKED_SPEC_FIELDS:
            if field == "name" and value != agent.name:
                if db.query(Agent).filter(Agent.name == value, Agent.id != agent.id).first():
                    raise ValueError(f"Agent name '{value}' is already taken.")
            setattr(agent, field, value)

    if agent.lifecycle_status == "Draft" and agent.role and agent.model_name:
        agent.lifecycle_status = "Configured"

    next_ver = _next_version_number(db, agent.id)
    version_row = AgentVersion(
        agent_id=agent.id,
        version=next_ver,
        spec_snapshot=snapshot_agent(agent),
    )
    db.add(version_row)
    db.commit()
    db.refresh(agent)
    db.refresh(version_row)

    record_audit_event(
        db,
        event_type="agent.updated",
        actor_type="user",
        actor_id=actor_id,
        resource_type="agent",
        resource_id=agent.id,
        outcome="success",
        details={"version": next_ver, "updated_fields": sorted(k for k, v in updates.items() if v is not None)},
    )
    return agent, version_row


def compare_agent_versions(db: Session, *, agent_id: str, v1: int, v2: int) -> dict[str, Any]:
    ver1 = db.query(AgentVersion).filter(AgentVersion.agent_id == agent_id, AgentVersion.version == v1).first()
    ver2 = db.query(AgentVersion).filter(AgentVersion.agent_id == agent_id, AgentVersion.version == v2).first()
    if not ver1 or not ver2:
        raise ValueError(f"Requested version(s) v{v1}, v{v2} not found for agent '{agent_id}'.")

    snap1 = ver1.spec_snapshot or {}
    snap2 = ver2.spec_snapshot or {}
    keys = sorted(set(snap1.keys()) | set(snap2.keys()))
    diffs: list[dict[str, Any]] = []
    for k in keys:
        if snap1.get(k) != snap2.get(k):
            diffs.append({"field": k, "from": snap1.get(k), "to": snap2.get(k)})
    return {"agent_id": agent_id, "v1": v1, "v2": v2, "differences": diffs}


def rollback_agent_version(
    db: Session,
    *,
    agent: Agent,
    target_version: int,
    actor_id: str = "operator",
) -> tuple[Agent, AgentVersion]:
    if agent.manufactured:
        raise ValueError("Manufactured employees require a new foundry revision")
    target = (
        db.query(AgentVersion)
        .filter(AgentVersion.agent_id == agent.id, AgentVersion.version == target_version)
        .first()
    )
    if not target:
        raise ValueError(f"Version {target_version} not found for agent '{agent.id}'.")

    snap = target.spec_snapshot or {}
    for field in TRACKED_SPEC_FIELDS:
        if field in snap:
            setattr(agent, field, snap[field])

    next_ver = _next_version_number(db, agent.id)
    restored_row = AgentVersion(
        agent_id=agent.id,
        version=next_ver,
        spec_snapshot={**snapshot_agent(agent), "rolled_back_from": target_version},
    )
    db.add(restored_row)
    db.commit()
    db.refresh(agent)
    db.refresh(restored_row)

    record_audit_event(
        db,
        event_type="agent.rolled_back",
        actor_type="user",
        actor_id=actor_id,
        resource_type="agent",
        resource_id=agent.id,
        outcome="success",
        details={"restored_to_version": target_version, "new_version": next_ver},
    )
    return agent, restored_row


def test_agent_safe(
    db: Session,
    *,
    agent: Agent,
    test_prompt: str,
    gateway: ModelGateway | None = None,
) -> dict[str, Any]:
    """Run a read-only test prompt without executing tools or activating the agent."""
    if agent.manufactured:
        raise ValueError("Manufactured employees require budgeted technical validation")
    gw = gateway or ModelGateway()
    sys_prompt = (
        f"Role: {agent.role}\n"
        f"Mission: {agent.mission}\n"
        f"Personality: {agent.personality}\n"
        f"Style: {agent.communication_style}\n"
        f"Instructions: {agent.system_instructions}"
    ).strip()
    resp = gw.generate(
        provider=agent.provider_name,
        model=agent.model_name,
        system_prompt=sys_prompt,
        user_prompt=test_prompt,
        timeout_seconds=60,
    )
    if agent.lifecycle_status in {"Draft", "Configured"}:
        agent.lifecycle_status = "Tested"
        db.commit()

    record_audit_event(
        db,
        event_type="agent.tested",
        actor_type="user",
        actor_id="operator",
        resource_type="agent",
        resource_id=agent.id,
        outcome="success",
        details={"model": resp.model, "duration_ms": resp.duration_ms},
    )
    return {
        "agent_id": agent.id,
        "lifecycle_status": agent.lifecycle_status,
        "model": resp.model,
        "duration_ms": resp.duration_ms,
        "output": resp.content,
    }


def activate_agent(db: Session, *, agent: Agent, actor_id: str = "operator") -> Agent:
    """Validate required fields and permissions before activating an agent."""
    if agent.manufactured:
        raise ValueError("B3 does not authorize operational activation or qualification")
    errors: list[str] = []
    if not agent.name or len(agent.name.strip()) < 2:
        errors.append("Agent name is required.")
    if not agent.role or len(agent.role.strip()) < 2:
        errors.append("Agent role is required.")
    if not agent.model_name:
        errors.append("Agent model_name is required.")
    if not agent.permission_classes:
        errors.append("At least one permission class must be assigned.")
    if errors:
        raise ValueError("; ".join(errors))

    agent.lifecycle_status = "Active"
    agent.status = "Active"
    db.commit()
    db.refresh(agent)

    record_audit_event(
        db,
        event_type="agent.activated",
        actor_type="user",
        actor_id=actor_id,
        resource_type="agent",
        resource_id=agent.id,
        outcome="success",
        details={"name": agent.name},
    )
    return agent
