"""FACTORY OS — FastAPI Application (Phase 1)."""

from datetime import datetime, timezone, timedelta
from typing import Any
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from core.auth.service import OPERATOR_ROLES, authenticate
from core.observability.audit import operator_identity
from apps.api.routers.auth_v1 import router as auth_router, get_request_token
from apps.api.routers.managed_companies_v2 import router as managed_companies_router
from infrastructure.database.session import SessionLocal
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from core.config import get_settings
from core.models.gateway import ModelGateway, ModelGatewayError
from core.observability.audit import record_audit_event
from core.orchestration.queue import enqueue_task
from core.orchestration.service import can_retry_task
from core.orchestration.lifecycle import lock_task, reconcile_parent
from core.permissions.engine import action_digest, TOOL_PERMISSIONS
from infrastructure.database.models import (
    Agent,
    AgentExecution,
    AgentVersion,
    ApprovalRequest,
    AuditEvent,
    ModelHealthCheck,
    Task,
    WorkerHeartbeat,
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
from apps.api.routers.factory_v2 import router as factory_router
from core.companies.service import ScopeDenied
from sqlalchemy.exc import IntegrityError
app.include_router(factory_router)
from apps.api.routers.workforce_v3 import router as workforce_router
app.include_router(workforce_router)
from apps.api.routers.workforce_builder import router as builder_router
from apps.api.routers.academy_v4 import router as academy_router
from apps.api.routers.coordination import router as coordination_router
from apps.api.routers.governance import router as governance_router
app.include_router(governance_router)
from apps.api.routers.talent import router as talent_router
app.include_router(talent_router)
from apps.api.routers.recruitment import router as recruitment_router
app.include_router(recruitment_router)
from apps.api.routers.placement_v1 import router as placement_router
from apps.api.routers.mobility_v1 import router as mobility_router
app.include_router(mobility_router)
app.include_router(placement_router)
app.include_router(coordination_router)
app.include_router(academy_router)
app.include_router(builder_router)

@app.exception_handler(ScopeDenied)
async def factory_scope_denied(request: Request, exc: ScopeDenied):
    return JSONResponse(status_code=403, content={'detail':'Factory operation not permitted'})

@app.exception_handler(IntegrityError)
async def relational_conflict(request: Request, exc: IntegrityError):
    return JSONResponse(status_code=409, content={'detail':'Relational state conflict'})

@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Do not echo potentially sensitive input/passwords in validation errors.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(e.get("loc", ())), "type": e.get("type", "validation_error")}
        for e in exc.errors()
    ]})

app.include_router(auth_router)
app.include_router(managed_companies_router)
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

@app.middleware("http")
async def require_operator(request: Request, call_next):
    # Same-origin/explicit trusted local web origin for cookie-authenticated writes.
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin not in settings.trusted_web_origins:
        return JSONResponse({"detail": "Origin denied"}, status_code=403)
    public = {"/health", "/live", "/api/v1/auth/status", "/api/v1/auth/bootstrap", "/api/v1/auth/login"}
    if request.method == "OPTIONS" or request.url.path in public:
        return await call_next(request)
    with SessionLocal() as db:
        user = authenticate(db, get_request_token(request))
        if not user or user.role not in OPERATOR_ROLES:
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
        request.state.operator_id = user.id
        request.state.operator_role = user.role
        # Existing endpoints have group-wide visibility; only the group owner may use them.
        path = request.url.path
        scoped = path == "/api/v2/companies" or path.startswith("/api/v2/companies/") or path.startswith('/api/v2/factory/') or path.startswith('/api/v1/mobility/')
        if user.role != "owner" and not scoped and path not in {"/api/v1/auth/me", "/api/v1/auth/logout"}:
            return JSONResponse({"detail": "Explicit company context required"}, status_code=403)
    identity = operator_identity.set(request.state.operator_id)
    try:
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        return response
    finally:
        operator_identity.reset(identity)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.trusted_web_origins,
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
    action_digest: str = Field(min_length=64, max_length=64)
    decided_by: str | None = None  # deprecated; identity always comes from session


@app.get("/live")
def live():
    return {"status": "alive"}


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db_ok = False
    worker_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        worker_ok = db.query(WorkerHeartbeat).filter(
            WorkerHeartbeat.seen_at > datetime.now(timezone.utc) - timedelta(seconds=30)
        ).first() is not None
    except Exception:
        db.rollback()
        db_ok = False
    ollama_health = ModelGateway().check_health()
    ready = db_ok and worker_ok and ollama_health["is_healthy"]
    return JSONResponse({
        "status": "healthy" if ready else "degraded",
        "database": {"connected": db_ok},
        "worker": {"connected": worker_ok},
        "ollama": {"is_healthy": ollama_health["is_healthy"], "models": ollama_health["models"],
                   "latency_ms": ollama_health["latency_ms"]},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }, status_code=200 if ready else 503)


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
    tasks = db.query(Task).filter(Task.company_id.is_(None)).order_by(Task.created_at.desc()).limit(50).all()
    return [
        {
            "id": t.id,
            "title": t.title,
            "objective": t.objective,
            "agent_id": t.agent_id,
            "status": t.status,
            "can_retry": can_retry_task(t),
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
    if agent.lifecycle_status != "Active":
        raise HTTPException(status_code=409, detail="Agent must be Active")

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
    task = db.query(Task).filter(Task.id == task_id, Task.company_id.is_(None)).first()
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
        "failure_category": task.failure_category,
        "retry_count": task.retry_count,
        "next_retry_at": task.next_retry_at.isoformat() if task.next_retry_at else None,
        "cumulative_prompt_tokens": task.cumulative_prompt_tokens,
        "cumulative_completion_tokens": task.cumulative_completion_tokens,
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
    items = db.query(ApprovalRequest).join(Task, Task.id==ApprovalRequest.task_id).filter(Task.company_id.is_(None)).order_by(ApprovalRequest.created_at.desc()).limit(50).all()
    return [
        {
            "id": a.id,
            "task_id": a.task_id,
            "agent_id": a.agent_id,
            "permission_class": a.permission_class,
            "tool_name": a.tool_name,
            "reason": a.reason,
            "action_digest": a.action_digest,
            "action": {"objective": db.get(Task, a.task_id).objective,
                       "input": db.get(Task, a.task_id).input_payload} if db.get(Task, a.task_id) else None,
            "status": a.status,
            "decided_by": a.decided_by,
            "created_at": a.created_at.isoformat(),
        }
        for a in items
    ]


@app.post("/approvals/{approval_id}/decide")
def decide_approval(approval_id: str, payload: ApprovalDecision, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    req = db.get(ApprovalRequest, approval_id)
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    task = lock_task(db, req.task_id)
    db.refresh(req, with_for_update=True)
    if task and task.company_id is not None:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if not task or task.status != "WaitingApproval" or req.status != "Pending":
        raise HTTPException(status_code=409, detail="Approval is no longer pending")
    agent = db.get(Agent, task.agent_id)
    actual = TOOL_PERMISSIONS.get(req.tool_name)
    if (not agent or not actual or req.agent_id != agent.id or
        task.requested_tool != req.tool_name or req.permission_class != actual
        or payload.action_digest != req.action_digest
        or req.action_digest != action_digest(task, agent, req.tool_name, actual)):
        raise HTTPException(status_code=409, detail="Approval no longer matches the requested action")
    req.status = payload.decision
    req.decided_by = request.state.operator_id
    req.decided_at = datetime.now(timezone.utc)
    if payload.decision == "Approved":
        task.status = "Queued"
        task.error_message = None
    else:
        task.status = "Failed"
        task.failure_category = "permission_denied"
        task.error_message = "Approval rejected"
        task.completed_at = datetime.now(timezone.utc)
    record_audit_event(db, event_type=f"approval.{payload.decision.lower()}", actor_type="user",
                       actor_id=request.state.operator_id, resource_type="approval_request",
                       resource_id=req.id, details={"task_id": task.id}, commit=False)
    db.commit()
    if task.status == "Failed":
        reconcile_parent(db, task.parent_task_id)
    return {"id": req.id, "status": req.status, "task_status": task.status}


@app.get("/audit-events")
def list_audit_events(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    events = db.query(AuditEvent).filter(AuditEvent.company_id.is_(None)).order_by(AuditEvent.created_at.desc()).limit(50).all()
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
