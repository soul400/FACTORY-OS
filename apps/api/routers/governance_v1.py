"""API v1 router for Governance, Permission Policies, Emergency Stop, and Resource Budgets."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.observability.audit import record_audit_event
from infrastructure.database.models import Agent, PermissionPolicy, ResourceBudget
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/governance", tags=["governance-v1"])


class PolicyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    agent_id: str | None = None
    allowed_classes: list[str] = Field(default_factory=lambda: ["Read", "Analyze"])
    requires_approval_classes: list[str] = Field(
        default_factory=lambda: ["ExternalWrite", "Publish", "Financial", "DestructiveOperations"]
    )
    denied_classes: list[str] = Field(default_factory=list)


class EmergencyStopRequest(BaseModel):
    agent_id: str
    stop: bool = True
    reason: str = ""


class BudgetUpsertRequest(BaseModel):
    agent_id: str
    max_iterations: int = Field(default=5, ge=1, le=50)
    max_prompt_tokens: int = Field(default=6144, ge=1, le=131072)
    max_completion_tokens: int = Field(default=2048, ge=1, le=131072)
    max_tool_calls: int = Field(default=5, ge=0, le=50)
    max_tokens_per_task: int = Field(default=8192, ge=256, le=131072)
    max_duration_seconds: int = Field(default=120, ge=5, le=3600)


@router.get("/policies")
def list_policies(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(PermissionPolicy).order_by(PermissionPolicy.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "agent_id": p.agent_id,
            "allowed_classes": p.allowed_classes,
            "requires_approval_classes": p.requires_approval_classes,
            "denied_classes": p.denied_classes,
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


@router.post("/policies", status_code=201)
def create_policy(payload: PolicyCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    if db.query(PermissionPolicy).filter(PermissionPolicy.name == payload.name).first():
        raise HTTPException(status_code=400, detail=f"Policy '{payload.name}' already exists.")
    p = PermissionPolicy(**payload.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    record_audit_event(
        db,
        event_type="governance.policy_created",
        actor_type="user",
        actor_id="operator",
        resource_type="permission_policy",
        resource_id=p.id,
        outcome="success",
        details={"name": p.name, "agent_id": p.agent_id},
    )
    return {"id": p.id, "name": p.name}


@router.post("/emergency-stop")
def emergency_stop_endpoint(payload: EmergencyStopRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not db.query(Agent).filter(Agent.id == payload.agent_id).first():
        raise HTTPException(status_code=404, detail="Agent not found.")
    budget = db.query(ResourceBudget).filter(ResourceBudget.agent_id == payload.agent_id).first()
    if not budget:
        budget = ResourceBudget(agent_id=payload.agent_id, emergency_stop=payload.stop)
        db.add(budget)
    else:
        budget.emergency_stop = payload.stop
    db.commit()
    db.refresh(budget)

    record_audit_event(
        db,
        event_type="governance.emergency_stop",
        actor_type="user",
        actor_id="operator",
        resource_type="agent",
        resource_id=payload.agent_id,
        outcome="success",
        details={"emergency_stop": payload.stop, "reason": payload.reason},
    )
    return {"agent_id": payload.agent_id, "emergency_stop": budget.emergency_stop}


@router.get("/budgets")
def list_budgets(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(ResourceBudget).all()
    return [
        {
            "id": b.id,
            "agent_id": b.agent_id,
            "max_iterations": b.max_iterations,
            "max_prompt_tokens": b.max_prompt_tokens,
            "max_completion_tokens": b.max_completion_tokens,
            "max_tool_calls": b.max_tool_calls,
            "max_tokens_per_task": b.max_tokens_per_task,
            "max_duration_seconds": b.max_duration_seconds,
            "emergency_stop": b.emergency_stop,
        }
        for b in rows
    ]


@router.post("/budgets")
def upsert_budget(payload: BudgetUpsertRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not db.query(Agent).filter(Agent.id == payload.agent_id).first():
        raise HTTPException(status_code=404, detail="Agent not found.")
    b = db.query(ResourceBudget).filter(ResourceBudget.agent_id == payload.agent_id).first()
    if not b:
        b = ResourceBudget(**payload.model_dump())
        db.add(b)
    else:
        b.max_iterations = payload.max_iterations
        b.max_prompt_tokens = payload.max_prompt_tokens
        b.max_completion_tokens = payload.max_completion_tokens
        b.max_tool_calls = payload.max_tool_calls
        b.max_tokens_per_task = payload.max_tokens_per_task
        b.max_duration_seconds = payload.max_duration_seconds
    db.commit()
    db.refresh(b)
    return {
        "agent_id": b.agent_id,
        "max_iterations": b.max_iterations,
        "max_prompt_tokens": b.max_prompt_tokens,
        "max_completion_tokens": b.max_completion_tokens,
        "max_tool_calls": b.max_tool_calls,
        "max_tokens_per_task": b.max_tokens_per_task,
        "max_duration_seconds": b.max_duration_seconds,
        "emergency_stop": b.emergency_stop,
    }
