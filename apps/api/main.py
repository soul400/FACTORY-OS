"""FACTORY OS — FastAPI Application (Phase 1)."""

from datetime import datetime, timezone
from typing import Any
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from core.config import get_settings
from core.models.gateway import ModelGateway, ModelGatewayError
from core.observability.audit import record_audit_event
from core.orchestration.queue import enqueue_task
from infrastructure.database.models import (
    Agent,
    AgentExecution,
    AgentVersion,
    ApprovalRequest,
    AuditEvent,
    ModelHealthCheck,
    Task,
)
from infrastructure.database.session import get_db

from apps.api.routers.agents_v1 import router as agents_v1_router
from apps.api.routers.companies_v1 import router as companies_v1_router
from apps.api.routers.evaluations_v1 import router as evaluations_v1_router
from apps.api.routers.factories_v1 import router as factories_v1_router
from apps.api.routers.foundry_v1 import router as foundry_v1_router
from apps.api.routers.governance_v1 import router as governance_v1_router
from apps.api.routers.memory_v1 import router as memory_v1_router
from apps.api.routers.orchestration_v1 import router as orchestration_v1_router
from apps.api.routers.organizations_v1 import router as organizations_v1_router
from apps.api.routers.skills_v1 import router as skills_v1_router

settings = get_settings()
app = FastAPI(title="FACTORY OS API", version="0.8.0")

app.include_router(agents_v1_router)
app.include_router(organizations_v1_router)
app.include_router(skills_v1_router)
app.include_router(memory_v1_router)
app.include_router(orchestration_v1_router)
app.include_router(governance_v1_router)
app.include_router(evaluations_v1_router)
app.include_router(companies_v1_router)
app.include_router(foundry_v1_router)
app.include_router(factories_v1_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AgentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    role: str = Field(..., min_length=2, max_length=150)
    mission: str = ""
    system_instructions: str = ""
    model_name: str = "qwen2.5:3b"
    provider_name: str = "ollama"
    allowed_tools: list[str] = Field(default_factory=lambda: ["workspace_read", "system_analyze"])
    permission_classes: list[str] = Field(default_factory=lambda: ["Read", "Analyze"])


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=250)
    objective: str = Field(..., min_length=2)
    agent_id: str
    priority: int = Field(default=5, ge=1, le=10)
    requested_tool: str | None = None
    requested_permission: str | None = None
    input_payload: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecision(BaseModel):
    decision: str = Field(..., pattern="^(Approved|Rejected)$")
    decided_by: str = "operator"


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    db_ok = False
    db_error = None
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        db_error = str(exc)

    gw = ModelGateway()
    ollama_health = gw.check_health()

    return {
        "status": "healthy" if db_ok else "degraded",
        "database": {"connected": db_ok, "error": db_error},
        "ollama": ollama_health,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/models")
def list_models(db: Session = Depends(get_db)) -> dict[str, Any]:
    gw = ModelGateway()
    try:
        models = gw.list_local_models()
        check = ModelHealthCheck(
            provider_name="ollama",
            is_healthy=True,
            latency_ms=0,
            discovered_models=[m.name for m in models],
        )
        db.add(check)
        db.commit()
        return {
            "provider": "ollama",
            "models": [
                {
                    "name": m.name,
                    "provider": m.provider,
                    "size_bytes": m.size_bytes,
                    "family": m.family,
                    "parameter_size": m.parameter_size,
                }
                for m in models
            ],
        }
    except ModelGatewayError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/agents")
def list_agents(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    agents = db.query(Agent).order_by(Agent.created_at.desc()).all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "role": a.role,
            "mission": a.mission,
            "model_name": a.model_name,
            "provider_name": a.provider_name,
            "allowed_tools": a.allowed_tools,
            "permission_classes": a.permission_classes,
            "status": a.status,
            "created_at": a.created_at.isoformat(),
        }
        for a in agents
    ]


@app.post("/agents", status_code=201)
def create_agent(payload: AgentCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    existing = db.query(Agent).filter(Agent.name == payload.name).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Agent '{payload.name}' already exists.")

    agent = Agent(
        name=payload.name,
        role=payload.role,
        mission=payload.mission,
        system_instructions=payload.system_instructions,
        model_name=payload.model_name,
        provider_name=payload.provider_name,
        allowed_tools=payload.allowed_tools,
        permission_classes=payload.permission_classes,
        status="Active",
    )
    db.add(agent)
    db.flush()

    version = AgentVersion(
        agent_id=agent.id,
        version=1,
        spec_snapshot=payload.model_dump(),
    )
    db.add(version)
    db.commit()
    db.refresh(agent)

    record_audit_event(
        db,
        event_type="agent.created",
        actor_type="user",
        actor_id="operator",
        resource_type="agent",
        resource_id=agent.id,
        outcome="success",
        details={"name": agent.name, "role": agent.role, "model_name": agent.model_name},
    )

    return {
        "id": agent.id,
        "name": agent.name,
        "role": agent.role,
        "model_name": agent.model_name,
        "status": agent.status,
        "created_at": agent.created_at.isoformat(),
    }


@app.get("/tasks")
def list_tasks(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    tasks = db.query(Task).order_by(Task.created_at.desc()).limit(50).all()
    return [
        {
            "id": t.id,
            "title": t.title,
            "objective": t.objective,
            "agent_id": t.agent_id,
            "status": t.status,
            "priority": t.priority,
            "requested_tool": t.requested_tool,
            "requested_permission": t.requested_permission,
            "output_payload": t.output_payload,
            "error_message": t.error_message,
            "created_at": t.created_at.isoformat(),
            "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        }
        for t in tasks
    ]


@app.post("/tasks", status_code=201)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    agent = db.query(Agent).filter(Agent.id == payload.agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")

    task = enqueue_task(
        db,
        title=payload.title,
        objective=payload.objective,
        agent_id=payload.agent_id,
        priority=payload.priority,
        requested_tool=payload.requested_tool,
        requested_permission=payload.requested_permission,
        input_payload=payload.input_payload,
    )
    return {
        "id": task.id,
        "title": task.title,
        "status": task.status,
        "agent_id": task.agent_id,
        "created_at": task.created_at.isoformat(),
    }


@app.get("/tasks/{task_id}")
def get_task(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    executions = (
        db.query(AgentExecution)
        .filter(AgentExecution.task_id == task_id)
        .order_by(AgentExecution.created_at.desc())
        .all()
    )
    return {
        "id": task.id,
        "title": task.title,
        "objective": task.objective,
        "agent_id": task.agent_id,
        "status": task.status,
        "requested_tool": task.requested_tool,
        "requested_permission": task.requested_permission,
        "output_payload": task.output_payload,
        "error_message": task.error_message,
        "created_at": task.created_at.isoformat(),
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
        "executions": [
            {
                "id": e.id,
                "status": e.status,
                "model_used": e.model_used,
                "prompt_tokens": e.prompt_tokens,
                "completion_tokens": e.completion_tokens,
                "duration_ms": e.duration_ms,
                "output_text": e.output_text,
                "error_message": e.error_message,
                "trace": e.trace,
            }
            for e in executions
        ],
    }


@app.get("/approvals")
def list_approvals(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    items = db.query(ApprovalRequest).order_by(ApprovalRequest.created_at.desc()).limit(50).all()
    return [
        {
            "id": a.id,
            "task_id": a.task_id,
            "agent_id": a.agent_id,
            "permission_class": a.permission_class,
            "tool_name": a.tool_name,
            "reason": a.reason,
            "status": a.status,
            "decided_by": a.decided_by,
            "created_at": a.created_at.isoformat(),
        }
        for a in items
    ]


@app.post("/approvals/{approval_id}/decide")
def decide_approval(approval_id: str, payload: ApprovalDecision, db: Session = Depends(get_db)) -> dict[str, Any]:
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    req.status = payload.decision
    req.decided_by = payload.decided_by
    req.decided_at = datetime.now(timezone.utc)

    task = db.query(Task).filter(Task.id == req.task_id).first()
    if task and task.status == "WaitingApproval":
        if payload.decision == "Approved":
            task.status = "Queued"
            task.error_message = None
        else:
            task.status = "Failed"
            task.error_message = f"Approval rejected by {payload.decided_by}."
            task.completed_at = datetime.now(timezone.utc)

    db.commit()
    record_audit_event(
        db,
        event_type=f"approval.{payload.decision.lower()}",
        actor_type="user",
        actor_id=payload.decided_by,
        resource_type="approval_request",
        resource_id=req.id,
        outcome="success",
        details={"task_id": req.task_id, "decision": payload.decision},
    )
    return {"id": req.id, "status": req.status, "task_status": task.status if task else None}


@app.get("/audit-events")
def list_audit_events(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    events = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(50).all()
    return [
        {
            "id": ev.id,
            "event_type": ev.event_type,
            "actor_type": ev.actor_type,
            "actor_id": ev.actor_id,
            "resource_type": ev.resource_type,
            "resource_id": ev.resource_id,
            "outcome": ev.outcome,
            "details": ev.details,
            "created_at": ev.created_at.isoformat(),
        }
        for ev in events
    ]
