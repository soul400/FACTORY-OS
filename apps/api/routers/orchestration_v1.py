"""API v1 router for Multi-Agent Orchestration and Hybrid Executive Management."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.orchestration.service import (
    add_task_dependency,
    cancel_task,
    create_executive_plan,
    delegate_task,
    escalate_task,
    get_task_tree,
    retry_task,
    review_task,
)
from infrastructure.database.models import Task, TaskHandoff
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/orchestration", tags=["orchestration-v1"])


class DelegateRequest(BaseModel):
    from_agent_id: str
    to_agent_id: str
    title: str = Field(..., min_length=2, max_length=250)
    objective: str = Field(..., min_length=2)
    parent_task_id: str | None = None
    organization_id: str | None = None
    require_reporting_link: bool = True
    handoff_contract: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=5, ge=1, le=10)


class DependencyRequest(BaseModel):
    task_id: str
    depends_on_task_id: str


class EscalateRequest(BaseModel):
    reason: str = Field(..., min_length=2)


class ReviewRequest(BaseModel):
    review_status: str = Field(..., pattern="^(approved|changes_requested|escalated)$")


class ExecutivePlanRequest(BaseModel):
    executive_agent_id: str
    organization_id: str
    strategic_goal: str = Field(..., min_length=3)


@router.post("/delegate", status_code=201)
def delegate_endpoint(payload: DelegateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        child, handoff = delegate_task(db, **payload.model_dump())
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        msg = str(exc)
        code = 422 if ("depth" in msg.lower() or "loop" in msg.lower()) else 400
        raise HTTPException(status_code=code, detail=msg) from exc
    return {
        "task_id": child.id,
        "handoff_id": handoff.id,
        "status": child.status,
        "delegation_depth": child.delegation_depth,
    }


@router.post("/dependencies", status_code=201)
def add_dependency_endpoint(payload: DependencyRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not db.query(Task).filter(Task.id==payload.task_id,Task.company_id.is_(None)).first() or not db.query(Task).filter(Task.id==payload.depends_on_task_id,Task.company_id.is_(None)).first():
        raise HTTPException(404,"Legacy task not found")
    try:
        dep = add_task_dependency(db, task_id=payload.task_id, depends_on_task_id=payload.depends_on_task_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"id": dep.id, "task_id": dep.task_id, "depends_on_task_id": dep.depends_on_task_id}


@router.get("/tasks/{task_id}/tree")
def task_tree_endpoint(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not db.query(Task).filter(Task.id==task_id,Task.company_id.is_(None)).first():
        raise HTTPException(404,"Legacy task not found")
    try:
        return get_task_tree(db, root_task_id=task_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/tasks/{task_id}/cancel")
def cancel_task_endpoint(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    task = db.query(Task).filter(Task.id == task_id,Task.company_id.is_(None)).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    try:
        t = cancel_task(db, task=task)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": t.id, "status": t.status}


@router.post("/tasks/{task_id}/retry")
def retry_task_endpoint(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    task = db.query(Task).filter(Task.id == task_id,Task.company_id.is_(None)).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    try:
        t = retry_task(db, task=task)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"id": t.id, "status": t.status, "retry_count": t.retry_count}


@router.post("/tasks/{task_id}/escalate")
def escalate_task_endpoint(task_id: str, payload: EscalateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    task = db.query(Task).filter(Task.id == task_id,Task.company_id.is_(None)).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    t = escalate_task(db, task=task, reason=payload.reason)
    return {"id": t.id, "review_status": t.review_status}


@router.post("/tasks/{task_id}/review")
def review_task_endpoint(task_id: str, payload: ReviewRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    task = db.query(Task).filter(Task.id == task_id,Task.company_id.is_(None)).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    try:
        t = review_task(db, task=task, review_status=payload.review_status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": t.id, "review_status": t.review_status}


@router.get("/handoffs")
def list_handoffs_endpoint(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(TaskHandoff).join(Task,Task.id==TaskHandoff.task_id).filter(Task.company_id.is_(None)).order_by(TaskHandoff.created_at.desc()).limit(50).all()
    return [
        {
            "id": h.id,
            "task_id": h.task_id,
            "from_agent_id": h.from_agent_id,
            "to_agent_id": h.to_agent_id,
            "status": h.status,
            "contract_payload": h.contract_payload,
            "result_payload": h.result_payload,
            "created_at": h.created_at.isoformat(),
        }
        for h in rows
    ]


@router.post("/executive/plan", status_code=201)
def executive_plan_endpoint(payload: ExecutivePlanRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return create_executive_plan(db, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
