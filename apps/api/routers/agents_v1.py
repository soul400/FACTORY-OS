"""API v1 router for Agent management, versioning, comparison, rollback, safe testing, and activation."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.agents.service import (
    activate_agent,
    compare_agent_versions,
    create_agent_with_version,
    rollback_agent_version,
    test_agent_safe,
    update_agent_with_version,
)
from core.models.gateway import ModelGatewayError
from infrastructure.database.models import Agent, AgentExecution, AgentVersion, Task
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/agents", tags=["agents-v1"])


class AgentV1Create(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    role: str = Field(..., min_length=2, max_length=150)
    mission: str = ""
    personality: str = ""
    communication_style: str = "professional"
    goals: list[str] = Field(default_factory=list)
    system_instructions: str = ""
    model_name: str = "qwen2.5:3b"
    provider_name: str = "ollama"
    allowed_tools: list[str] = Field(default_factory=lambda: ["workspace_read", "system_analyze"])
    permission_classes: list[str] = Field(default_factory=lambda: ["Read", "Analyze"])
    lifecycle_status: str = "Draft"


class AgentV1Update(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    role: str | None = Field(default=None, min_length=2, max_length=150)
    mission: str | None = None
    personality: str | None = None
    communication_style: str | None = None
    goals: list[str] | None = None
    system_instructions: str | None = None
    model_name: str | None = None
    provider_name: str | None = None
    allowed_tools: list[str] | None = None
    permission_classes: list[str] | None = None


class AgentTestRequest(BaseModel):
    prompt: str = Field(..., min_length=2)


def _serialize_agent(a: Agent) -> dict[str, Any]:
    return {
        "id": a.id,
        "name": a.name,
        "role": a.role,
        "mission": a.mission,
        "personality": a.personality,
        "communication_style": a.communication_style,
        "goals": a.goals or [],
        "system_instructions": a.system_instructions,
        "model_name": a.model_name,
        "provider_name": a.provider_name,
        "allowed_tools": a.allowed_tools or [],
        "permission_classes": a.permission_classes or [],
        "lifecycle_status": a.lifecycle_status,
        "status": a.status,
        "created_at": a.created_at.isoformat(),
        "updated_at": a.updated_at.isoformat(),
    }


@router.get("")
def list_agents_v1(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    agents = db.query(Agent).order_by(Agent.created_at.desc()).all()
    return [_serialize_agent(a) for a in agents]


@router.post("", status_code=201)
def create_agent_v1(payload: AgentV1Create, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        agent = create_agent_with_version(db, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_agent(agent)


@router.get("/{agent_id}")
def get_agent_v1(agent_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    return _serialize_agent(agent)


@router.patch("/{agent_id}")
def update_agent_v1(agent_id: str, payload: AgentV1Update, db: Session = Depends(get_db)) -> dict[str, Any]:
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    try:
        updated, version = update_agent_with_version(db, agent=agent, updates=payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"agent": _serialize_agent(updated), "version": version.version}


@router.get("/{agent_id}/versions")
def list_agent_versions_v1(agent_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    versions = (
        db.query(AgentVersion)
        .filter(AgentVersion.agent_id == agent_id)
        .order_by(AgentVersion.version.desc())
        .all()
    )
    return [
        {
            "id": v.id,
            "agent_id": v.agent_id,
            "version": v.version,
            "spec_snapshot": v.spec_snapshot,
            "created_at": v.created_at.isoformat(),
        }
        for v in versions
    ]


@router.get("/{agent_id}/versions/compare")
def compare_versions_v1(
    agent_id: str,
    v1: int = Query(..., ge=1),
    v2: int = Query(..., ge=1),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return compare_agent_versions(db, agent_id=agent_id, v1=v1, v2=v2)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{agent_id}/rollback/{version}")
def rollback_version_v1(agent_id: str, version: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    try:
        restored, new_ver = rollback_agent_version(db, agent=agent, target_version=version)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"agent": _serialize_agent(restored), "new_version": new_ver.version, "restored_from": version}


@router.post("/{agent_id}/test")
def test_agent_v1(agent_id: str, payload: AgentTestRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    try:
        return test_agent_safe(db, agent=agent, test_prompt=payload.prompt)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ModelGatewayError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{agent_id}/activate")
def activate_agent_v1(agent_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    try:
        activated = activate_agent(db, agent=agent)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _serialize_agent(activated)


@router.get("/{agent_id}/executions")
def list_agent_executions_v1(agent_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = (
        db.query(AgentExecution).join(Task,Task.id==AgentExecution.task_id)
        .filter(AgentExecution.agent_id == agent_id,Task.company_id.is_(None))
        .order_by(AgentExecution.created_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": r.id,
            "task_id": r.task_id,
            "status": r.status,
            "model_used": r.model_used,
            "duration_ms": r.duration_ms,
            "output_text": r.output_text,
            "error_message": r.error_message,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
