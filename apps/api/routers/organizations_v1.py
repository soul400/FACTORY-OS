"""API v1 router for Organization Engine."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.organizations.service import (
    add_reporting_relationship,
    assign_agent_to_org,
    create_department,
    create_organization,
    create_position,
    create_team,
    get_org_chart,
)
from infrastructure.database.models import OrgAssignmentHistory, Organization, VirtualCompany
from infrastructure.database.session import get_db

def legacy_organization_only(request: Request, db: Session = Depends(get_db)):
    oid = request.path_params.get("org_id")
    if oid and db.query(VirtualCompany).filter_by(organization_id=oid, managed=True).first():
        raise HTTPException(404, "Legacy organization not found")


router = APIRouter(prefix="/api/v1/organizations", tags=["organizations-v1"], dependencies=[Depends(legacy_organization_only)])


class OrgCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    description: str = ""


class DeptCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: str = ""


class TeamCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    department_id: str | None = None
    description: str = ""


class PositionCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=150)
    department_id: str | None = None
    team_id: str | None = None
    level: str = "specialist"
    is_manager: bool = False


class AssignAgentRequest(BaseModel):
    agent_id: str
    department_id: str | None = None
    team_id: str | None = None
    position_id: str | None = None


class ReportingCreate(BaseModel):
    manager_agent_id: str
    subordinate_agent_id: str
    relationship_type: str = "direct"


@router.get("")
def list_organizations(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    orgs = db.query(Organization).filter(~Organization.id.in_(db.query(VirtualCompany.organization_id).filter_by(managed=True))).order_by(Organization.created_at.desc()).all()
    return [
        {
            "id": o.id,
            "name": o.name,
            "description": o.description,
            "status": o.status,
            "created_at": o.created_at.isoformat(),
        }
        for o in orgs
    ]


@router.post("", status_code=201)
def create_org_endpoint(payload: OrgCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        o = create_organization(db, name=payload.name, description=payload.description)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": o.id, "name": o.name, "description": o.description, "status": o.status}


@router.post("/{org_id}/departments", status_code=201)
def create_dept_endpoint(org_id: str, payload: DeptCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        d = create_department(db, organization_id=org_id, name=payload.name, description=payload.description)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": d.id, "organization_id": d.organization_id, "name": d.name, "description": d.description}


@router.post("/{org_id}/teams", status_code=201)
def create_team_endpoint(org_id: str, payload: TeamCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        t = create_team(
            db,
            organization_id=org_id,
            name=payload.name,
            department_id=payload.department_id,
            description=payload.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": t.id, "organization_id": t.organization_id, "department_id": t.department_id, "name": t.name}


@router.post("/{org_id}/positions", status_code=201)
def create_position_endpoint(org_id: str, payload: PositionCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        p = create_position(
            db,
            organization_id=org_id,
            title=payload.title,
            department_id=payload.department_id,
            team_id=payload.team_id,
            level=payload.level,
            is_manager=payload.is_manager,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": p.id, "organization_id": p.organization_id, "title": p.title, "level": p.level, "is_manager": p.is_manager}


@router.post("/{org_id}/assignments", status_code=201)
def assign_agent_endpoint(org_id: str, payload: AssignAgentRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        a = assign_agent_to_org(
            db,
            organization_id=org_id,
            agent_id=payload.agent_id,
            department_id=payload.department_id,
            team_id=payload.team_id,
            position_id=payload.position_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": a.id, "organization_id": a.organization_id, "agent_id": a.agent_id, "assigned_at": a.assigned_at.isoformat()}


@router.get("/{org_id}/assignments/history")
def assignment_history_endpoint(org_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = (
        db.query(OrgAssignmentHistory)
        .filter(OrgAssignmentHistory.organization_id == org_id)
        .order_by(OrgAssignmentHistory.assigned_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "agent_id": r.agent_id,
            "department_id": r.department_id,
            "team_id": r.team_id,
            "position_id": r.position_id,
            "assigned_at": r.assigned_at.isoformat(),
            "ended_at": r.ended_at.isoformat() if r.ended_at else None,
        }
        for r in rows
    ]


@router.post("/{org_id}/reporting", status_code=201)
def add_reporting_endpoint(org_id: str, payload: ReportingCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        rel = add_reporting_relationship(
            db,
            organization_id=org_id,
            manager_agent_id=payload.manager_agent_id,
            subordinate_agent_id=payload.subordinate_agent_id,
            relationship_type=payload.relationship_type,
        )
    except ValueError as exc:
        msg = str(exc)
        status_code = 422 if "cycle" in msg.lower() or "circular" in msg.lower() else 400
        raise HTTPException(status_code=status_code, detail=msg) from exc
    return {
        "id": rel.id,
        "manager_agent_id": rel.manager_agent_id,
        "subordinate_agent_id": rel.subordinate_agent_id,
        "relationship_type": rel.relationship_type,
    }


@router.get("/{org_id}/chart")
def org_chart_endpoint(org_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return get_org_chart(db, organization_id=org_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
