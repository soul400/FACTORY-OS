"""Skills Engine: versioned capability packages, security inspection, assignment, and safe testing."""

import re
from typing import Any
from sqlalchemy import func
from sqlalchemy.orm import Session

from core.models.gateway import ModelGateway
from core.observability.audit import record_audit_event
from infrastructure.database.models import Agent, AgentSkill, Skill, SkillUsageLog, SkillVersion

_DANGEROUS_PATTERN_RE = re.compile(
    r"(os\.system|subprocess\.|rm\s+-rf|Invoke-Expression|eval\(|exec\(|__import__|powershell\s+-enc)",
    re.IGNORECASE,
)


def register_skill(
    db: Session,
    *,
    slug: str,
    name: str,
    description: str = "",
    category: str = "general",
    instructions: str = "",
    requirements: list[str] | None = None,
    associated_tools: list[str] | None = None,
    manifest_json: dict[str, Any] | None = None,
    is_imported: bool = False,
    security_status: str = "approved",
) -> Skill:
    if db.query(Skill).filter(Skill.slug == slug).first():
        raise ValueError(f"Skill slug '{slug}' already exists.")

    skill = Skill(
        slug=slug,
        name=name,
        description=description,
        category=category,
        status="Active" if security_status == "approved" else "Inactive",
        security_status=security_status,
        is_imported=is_imported,
    )
    db.add(skill)
    db.flush()

    v1 = SkillVersion(
        skill_id=skill.id,
        version=1,
        instructions=instructions,
        requirements=requirements or [],
        associated_tools=associated_tools or [],
        manifest_json=manifest_json or {},
    )
    db.add(v1)
    db.commit()
    db.refresh(skill)

    record_audit_event(
        db,
        event_type="skill.registered",
        actor_type="user",
        actor_id="operator",
        resource_type="skill",
        resource_id=skill.id,
        outcome="success",
        details={"slug": slug, "is_imported": is_imported, "security_status": security_status},
    )
    return skill


def add_skill_version(
    db: Session,
    *,
    skill: Skill,
    instructions: str,
    requirements: list[str] | None = None,
    associated_tools: list[str] | None = None,
    manifest_json: dict[str, Any] | None = None,
) -> SkillVersion:
    current = db.query(func.max(SkillVersion.version)).filter(SkillVersion.skill_id == skill.id).scalar()
    next_ver = int(current or 0) + 1
    row = SkillVersion(
        skill_id=skill.id,
        version=next_ver,
        instructions=instructions,
        requirements=requirements or [],
        associated_tools=associated_tools or [],
        manifest_json=manifest_json or {},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def inspect_and_import_skill(
    db: Session,
    *,
    slug: str,
    name: str,
    description: str = "",
    instructions: str = "",
    requirements: list[str] | None = None,
    associated_tools: list[str] | None = None,
    manifest_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Inspect an external skill package without executing it; always hold as pending_review."""
    combined_text = f"{instructions}\n{manifest_json or ''}"
    findings = _DANGEROUS_PATTERN_RE.findall(combined_text)

    skill = register_skill(
        db,
        slug=slug,
        name=name,
        description=description,
        category="imported",
        instructions=instructions,
        requirements=requirements,
        associated_tools=associated_tools,
        manifest_json=manifest_json,
        is_imported=True,
        security_status="pending_review",
    )
    return {
        "skill_id": skill.id,
        "slug": skill.slug,
        "security_status": skill.security_status,
        "status": skill.status,
        "security_findings": sorted(set(findings)),
        "message": "Imported skill held for security review; execution is blocked until approved.",
    }


def review_imported_skill(db: Session, *, skill: Skill, decision: str, actor_id: str = "operator") -> Skill:
    if decision not in {"approved", "rejected"}:
        raise ValueError("Decision must be 'approved' or 'rejected'.")
    skill.security_status = decision
    skill.status = "Active" if decision == "approved" else "Inactive"
    db.commit()
    db.refresh(skill)
    record_audit_event(
        db,
        event_type=f"skill.security_{decision}",
        actor_type="user",
        actor_id=actor_id,
        resource_type="skill",
        resource_id=skill.id,
        outcome="success",
        details={"slug": skill.slug},
    )
    return skill


def assign_skill_to_agent(db: Session, *, agent_id: str, skill_id: str, is_enabled: bool = True) -> AgentSkill:
    if not db.query(Agent).filter(Agent.id == agent_id).first():
        raise ValueError("Agent not found.")
    skill = db.query(Skill).filter(Skill.id == skill_id).first()
    if not skill:
        raise ValueError("Skill not found.")
    if skill.security_status != "approved":
        raise PermissionError(f"Skill '{skill.slug}' is not security-approved ({skill.security_status}).")

    existing = (
        db.query(AgentSkill)
        .filter(AgentSkill.agent_id == agent_id, AgentSkill.skill_id == skill_id)
        .first()
    )
    if existing:
        existing.is_enabled = is_enabled
        db.commit()
        db.refresh(existing)
        return existing

    binding = AgentSkill(agent_id=agent_id, skill_id=skill_id, is_enabled=is_enabled)
    db.add(binding)
    db.commit()
    db.refresh(binding)
    record_audit_event(
        db,
        event_type="skill.assigned",
        actor_type="user",
        actor_id="operator",
        resource_type="agent",
        resource_id=agent_id,
        outcome="success",
        details={"skill_id": skill_id, "slug": skill.slug},
    )
    return binding


def test_skill_safe(
    db: Session,
    *,
    skill: Skill,
    test_input: str,
    model_name: str = "qwen2.5:3b",
    gateway: ModelGateway | None = None,
) -> dict[str, Any]:
    if skill.security_status != "approved":
        raise PermissionError(f"Skill '{skill.slug}' cannot be tested while security_status='{skill.security_status}'.")
    if skill.status != "Active":
        raise ValueError(f"Skill '{skill.slug}' is inactive.")

    latest = (
        db.query(SkillVersion)
        .filter(SkillVersion.skill_id == skill.id)
        .order_by(SkillVersion.version.desc())
        .first()
    )
    instructions = latest.instructions if latest else ""
    gw = gateway or ModelGateway()
    resp = gw.generate(
        provider="ollama",
        model=model_name,
        system_prompt=f"Skill: {skill.name}\nInstructions:\n{instructions}",
        user_prompt=test_input,
        timeout_seconds=60,
    )
    return {
        "skill_id": skill.id,
        "slug": skill.slug,
        "version": latest.version if latest else 1,
        "model": resp.model,
        "duration_ms": resp.duration_ms,
        "output": resp.content,
    }


def record_skill_usage(
    db: Session,
    *,
    skill_id: str,
    agent_id: str,
    task_id: str | None = None,
    outcome: str = "success",
    duration_ms: int = 0,
    commit: bool = True,
) -> SkillUsageLog:
    row = SkillUsageLog(
        skill_id=skill_id,
        agent_id=agent_id,
        task_id=task_id,
        outcome=outcome,
        duration_ms=duration_ms,
    )
    db.add(row)
    if commit:
        db.commit()
        db.refresh(row)
    else:
        db.flush()
    return row


def get_active_skills_for_agent(db: Session, *, agent_id: str) -> list[dict[str, Any]]:
    bindings = (
        db.query(AgentSkill)
        .filter(AgentSkill.agent_id == agent_id, AgentSkill.is_enabled.is_(True))
        .all()
    )
    result: list[dict[str, Any]] = []
    for b in bindings:
        skill = db.query(Skill).filter(Skill.id == b.skill_id).first()
        if not skill or skill.status != "Active" or skill.security_status != "approved":
            continue
        latest = (
            db.query(SkillVersion)
            .filter(SkillVersion.skill_id == skill.id)
            .order_by(SkillVersion.version.desc())
            .first()
        )
        result.append(
            {
                "skill_id": skill.id,
                "slug": skill.slug,
                "name": skill.name,
                "instructions": latest.instructions if latest else "",
                "version": latest.version if latest else 1,
            }
        )
    return result
