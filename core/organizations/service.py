"""Organization Engine: orgs, departments, teams, positions, assignments, and cycle-free reporting."""

from collections import deque
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from core.observability.audit import record_audit_event
from infrastructure.database.models import (
    Agent,
    Department,
    OrgAssignmentHistory,
    Organization,
    Position,
    ReportingRelationship,
    Team,
)


def create_organization(db: Session, *, name: str, description: str = "") -> Organization:
    if db.query(Organization).filter(Organization.name == name).first():
        raise ValueError(f"Organization '{name}' already exists.")
    org = Organization(name=name, description=description, status="Active")
    db.add(org)
    db.commit()
    db.refresh(org)
    record_audit_event(
        db,
        event_type="organization.created",
        actor_type="user",
        actor_id="operator",
        resource_type="organization",
        resource_id=org.id,
        outcome="success",
        details={"name": org.name},
    )
    return org


def create_department(db: Session, *, organization_id: str, name: str, description: str = "") -> Department:
    if not db.query(Organization).filter(Organization.id == organization_id).first():
        raise ValueError("Organization not found.")
    if db.query(Department).filter(Department.organization_id == organization_id, Department.name == name).first():
        raise ValueError(f"Department '{name}' already exists in this organization.")
    dept = Department(organization_id=organization_id, name=name, description=description)
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return dept


def create_team(
    db: Session,
    *,
    organization_id: str,
    name: str,
    department_id: str | None = None,
    description: str = "",
) -> Team:
    if not db.query(Organization).filter(Organization.id == organization_id).first():
        raise ValueError("Organization not found.")
    if db.query(Team).filter(Team.organization_id == organization_id, Team.name == name).first():
        raise ValueError(f"Team '{name}' already exists in this organization.")
    team = Team(organization_id=organization_id, department_id=department_id, name=name, description=description)
    db.add(team)
    db.commit()
    db.refresh(team)
    return team


def create_position(
    db: Session,
    *,
    organization_id: str,
    title: str,
    department_id: str | None = None,
    team_id: str | None = None,
    level: str = "specialist",
    is_manager: bool = False,
) -> Position:
    if not db.query(Organization).filter(Organization.id == organization_id).first():
        raise ValueError("Organization not found.")
    pos = Position(
        organization_id=organization_id,
        department_id=department_id,
        team_id=team_id,
        title=title,
        level=level,
        is_manager=is_manager,
    )
    db.add(pos)
    db.commit()
    db.refresh(pos)
    return pos


def assign_agent_to_org(
    db: Session,
    *,
    organization_id: str,
    agent_id: str,
    department_id: str | None = None,
    team_id: str | None = None,
    position_id: str | None = None,
    changed_by: str = "operator",
) -> OrgAssignmentHistory:
    """Assign an agent to an org/dept/team/position while preserving historical assignments."""
    if not db.query(Organization).filter(Organization.id == organization_id).first():
        raise ValueError("Organization not found.")
    if not db.query(Agent).filter(Agent.id == agent_id).first():
        raise ValueError("Agent not found.")

    now = datetime.now(timezone.utc)
    active_prev = (
        db.query(OrgAssignmentHistory)
        .filter(
            OrgAssignmentHistory.organization_id == organization_id,
            OrgAssignmentHistory.agent_id == agent_id,
            OrgAssignmentHistory.ended_at.is_(None),
        )
        .all()
    )
    for prev in active_prev:
        prev.ended_at = now

    assignment = OrgAssignmentHistory(
        organization_id=organization_id,
        agent_id=agent_id,
        department_id=department_id,
        team_id=team_id,
        position_id=position_id,
        assigned_at=now,
        changed_by=changed_by,
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)

    record_audit_event(
        db,
        event_type="organization.agent_assigned",
        actor_type="user",
        actor_id=changed_by,
        resource_type="org_assignment",
        resource_id=assignment.id,
        outcome="success",
        details={
            "organization_id": organization_id,
            "agent_id": agent_id,
            "department_id": department_id,
            "team_id": team_id,
            "position_id": position_id,
        },
    )
    return assignment


def _would_create_cycle(
    db: Session,
    *,
    organization_id: str,
    manager_agent_id: str,
    subordinate_agent_id: str,
) -> bool:
    """Detect if adding manager -> subordinate creates a cycle in the reporting graph."""
    if manager_agent_id == subordinate_agent_id:
        return True

    edges = (
        db.query(ReportingRelationship)
        .filter(ReportingRelationship.organization_id == organization_id)
        .all()
    )
    adj: dict[str, list[str]] = {}
    for edge in edges:
        adj.setdefault(edge.manager_agent_id, []).append(edge.subordinate_agent_id)

    # Check if manager_agent_id is reachable from subordinate_agent_id
    visited: set[str] = set()
    queue = deque([subordinate_agent_id])
    while queue:
        curr = queue.popleft()
        if curr == manager_agent_id:
            return True
        if curr in visited:
            continue
        visited.add(curr)
        for nxt in adj.get(curr, []):
            if nxt not in visited:
                queue.append(nxt)
    return False


def add_reporting_relationship(
    db: Session,
    *,
    organization_id: str,
    manager_agent_id: str,
    subordinate_agent_id: str,
    relationship_type: str = "direct",
) -> ReportingRelationship:
    if not db.query(Organization).filter(Organization.id == organization_id).first():
        raise ValueError("Organization not found.")
    if not db.query(Agent).filter(Agent.id == manager_agent_id).first():
        raise ValueError("Manager agent not found.")
    if not db.query(Agent).filter(Agent.id == subordinate_agent_id).first():
        raise ValueError("Subordinate agent not found.")

    if _would_create_cycle(
        db,
        organization_id=organization_id,
        manager_agent_id=manager_agent_id,
        subordinate_agent_id=subordinate_agent_id,
    ):
        raise ValueError("Circular reporting relationship detected; cycle is not permitted.")

    existing = (
        db.query(ReportingRelationship)
        .filter(
            ReportingRelationship.organization_id == organization_id,
            ReportingRelationship.manager_agent_id == manager_agent_id,
            ReportingRelationship.subordinate_agent_id == subordinate_agent_id,
        )
        .first()
    )
    if existing:
        raise ValueError("Reporting relationship already exists.")

    rel = ReportingRelationship(
        organization_id=organization_id,
        manager_agent_id=manager_agent_id,
        subordinate_agent_id=subordinate_agent_id,
        relationship_type=relationship_type,
    )
    db.add(rel)
    db.commit()
    db.refresh(rel)

    record_audit_event(
        db,
        event_type="organization.reporting_added",
        actor_type="user",
        actor_id="operator",
        resource_type="reporting_relationship",
        resource_id=rel.id,
        outcome="success",
        details={
            "organization_id": organization_id,
            "manager_agent_id": manager_agent_id,
            "subordinate_agent_id": subordinate_agent_id,
        },
    )
    return rel


def get_org_chart(db: Session, *, organization_id: str) -> dict[str, Any]:
    org = db.query(Organization).filter(Organization.id == organization_id).first()
    if not org:
        raise ValueError("Organization not found.")

    departments = db.query(Department).filter(Department.organization_id == organization_id).all()
    teams = db.query(Team).filter(Team.organization_id == organization_id).all()
    positions = db.query(Position).filter(Position.organization_id == organization_id).all()
    assignments = (
        db.query(OrgAssignmentHistory)
        .filter(
            OrgAssignmentHistory.organization_id == organization_id,
            OrgAssignmentHistory.ended_at.is_(None),
        )
        .all()
    )
    relationships = (
        db.query(ReportingRelationship)
        .filter(ReportingRelationship.organization_id == organization_id)
        .all()
    )
    agents = {a.id: a for a in db.query(Agent).all()}

    return {
        "organization": {"id": org.id, "name": org.name, "description": org.description, "status": org.status},
        "departments": [{"id": d.id, "name": d.name, "description": d.description} for d in departments],
        "teams": [{"id": t.id, "name": t.name, "department_id": t.department_id} for t in teams],
        "positions": [
            {
                "id": p.id,
                "title": p.title,
                "level": p.level,
                "is_manager": p.is_manager,
                "department_id": p.department_id,
                "team_id": p.team_id,
            }
            for p in positions
        ],
        "assignments": [
            {
                "id": a.id,
                "agent_id": a.agent_id,
                "agent_name": agents[a.agent_id].name if a.agent_id in agents else a.agent_id,
                "agent_role": agents[a.agent_id].role if a.agent_id in agents else "",
                "department_id": a.department_id,
                "team_id": a.team_id,
                "position_id": a.position_id,
                "assigned_at": a.assigned_at.isoformat(),
            }
            for a in assignments
        ],
        "reporting_relationships": [
            {
                "id": r.id,
                "manager_agent_id": r.manager_agent_id,
                "manager_name": agents[r.manager_agent_id].name if r.manager_agent_id in agents else r.manager_agent_id,
                "subordinate_agent_id": r.subordinate_agent_id,
                "subordinate_name": agents[r.subordinate_agent_id].name if r.subordinate_agent_id in agents else r.subordinate_agent_id,
                "relationship_type": r.relationship_type,
            }
            for r in relationships
        ],
    }
