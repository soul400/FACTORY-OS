"""API v1 router for Skills Engine."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.models.gateway import ModelGatewayError
from core.skills.service import (
    add_skill_version,
    assign_skill_to_agent,
    get_active_skills_for_agent,
    inspect_and_import_skill,
    register_skill,
    review_imported_skill,
    test_skill_safe,
)
from infrastructure.database.models import Skill, SkillUsageLog, SkillVersion
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/skills", tags=["skills-v1"])


class SkillCreate(BaseModel):
    slug: str = Field(..., min_length=2, max_length=150)
    name: str = Field(..., min_length=2, max_length=200)
    description: str = ""
    category: str = "general"
    instructions: str = ""
    requirements: list[str] = Field(default_factory=list)
    associated_tools: list[str] = Field(default_factory=list)
    manifest_json: dict[str, Any] = Field(default_factory=dict)


class SkillVersionCreate(BaseModel):
    instructions: str
    requirements: list[str] = Field(default_factory=list)
    associated_tools: list[str] = Field(default_factory=list)
    manifest_json: dict[str, Any] = Field(default_factory=dict)


class SkillAssignRequest(BaseModel):
    agent_id: str
    is_enabled: bool = True


class SkillTestRequest(BaseModel):
    test_input: str = Field(..., min_length=2)
    model_name: str = "qwen2.5:3b"


class SkillReviewRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$")


@router.get("")
def list_skills(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    skills = db.query(Skill).order_by(Skill.created_at.desc()).all()
    return [
        {
            "id": s.id,
            "slug": s.slug,
            "name": s.name,
            "description": s.description,
            "category": s.category,
            "status": s.status,
            "security_status": s.security_status,
            "is_imported": s.is_imported,
            "created_at": s.created_at.isoformat(),
        }
        for s in skills
    ]


@router.post("", status_code=201)
def create_skill_endpoint(payload: SkillCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        s = register_skill(db, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": s.id, "slug": s.slug, "name": s.name, "status": s.status, "security_status": s.security_status}


@router.post("/import/inspect", status_code=201)
def import_inspect_endpoint(payload: SkillCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return inspect_and_import_skill(
            db,
            slug=payload.slug,
            name=payload.name,
            description=payload.description,
            instructions=payload.instructions,
            requirements=payload.requirements,
            associated_tools=payload.associated_tools,
            manifest_json=payload.manifest_json,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{skill_id}/review")
def review_skill_endpoint(skill_id: str, payload: SkillReviewRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    skill = db.query(Skill).filter(Skill.id == skill_id).first()
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found.")
    updated = review_imported_skill(db, skill=skill, decision=payload.decision)
    return {"id": updated.id, "slug": updated.slug, "security_status": updated.security_status, "status": updated.status}


@router.post("/{skill_id}/versions", status_code=201)
def add_version_endpoint(skill_id: str, payload: SkillVersionCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    skill = db.query(Skill).filter(Skill.id == skill_id).first()
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found.")
    ver = add_skill_version(db, skill=skill, **payload.model_dump())
    return {"id": ver.id, "skill_id": ver.skill_id, "version": ver.version}


@router.get("/{skill_id}/versions")
def list_versions_endpoint(skill_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(SkillVersion).filter(SkillVersion.skill_id == skill_id).order_by(SkillVersion.version.desc()).all()
    return [
        {
            "id": v.id,
            "version": v.version,
            "instructions": v.instructions,
            "requirements": v.requirements,
            "associated_tools": v.associated_tools,
            "created_at": v.created_at.isoformat(),
        }
        for v in rows
    ]


@router.post("/{skill_id}/assign", status_code=201)
def assign_skill_endpoint(skill_id: str, payload: SkillAssignRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        b = assign_skill_to_agent(db, agent_id=payload.agent_id, skill_id=skill_id, is_enabled=payload.is_enabled)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": b.id, "agent_id": b.agent_id, "skill_id": b.skill_id, "is_enabled": b.is_enabled}


@router.post("/{skill_id}/status")
def toggle_skill_status(skill_id: str, status: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    if status not in {"Active", "Inactive"}:
        raise HTTPException(status_code=400, detail="Status must be Active or Inactive.")
    skill = db.query(Skill).filter(Skill.id == skill_id).first()
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found.")
    skill.status = status
    db.commit()
    return {"id": skill.id, "status": skill.status}


@router.post("/{skill_id}/test")
def test_skill_endpoint(skill_id: str, payload: SkillTestRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    skill = db.query(Skill).filter(Skill.id == skill_id).first()
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found.")
    try:
        return test_skill_safe(db, skill=skill, test_input=payload.test_input, model_name=payload.model_name)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ModelGatewayError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/agent/{agent_id}")
def list_agent_skills_endpoint(agent_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return get_active_skills_for_agent(db, agent_id=agent_id)


@router.get("/{skill_id}/usage")
def list_skill_usage_endpoint(skill_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(SkillUsageLog).filter(SkillUsageLog.skill_id == skill_id).order_by(SkillUsageLog.created_at.desc()).limit(30).all()
    return [
        {
            "id": r.id,
            "agent_id": r.agent_id,
            "task_id": r.task_id,
            "outcome": r.outcome,
            "duration_ms": r.duration_ms,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
