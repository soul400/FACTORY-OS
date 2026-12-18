"""API v1 router for Virtual Company Factory."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from factories.virtual_company.service import (
    create_company_workflow,
    create_kpi,
    create_objective,
    create_virtual_company,
    get_company_analytics,
    run_company_workflow,
    update_kpi_value,
)
from infrastructure.database.models import (
    CompanyKPI,
    CompanyObjective,
    CompanyWorkflow,
    VirtualCompany,
)
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/companies", tags=["companies-v1"])


class CompanyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    industry: str = "technology"
    mission: str = ""
    executive_agent_id: str | None = None
    initial_departments: list[str] | None = None


class ObjectiveCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=250)
    description: str = ""
    department_id: str | None = None


class KPICreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    target_value: float = 100.0
    current_value: float = 0.0
    unit: str = "%"
    objective_id: str | None = None


class KPIUpdate(BaseModel):
    current_value: float


class WorkflowStepInput(BaseModel):
    title: str
    objective: str
    agent_id: str


class WorkflowCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    description: str = ""
    steps: list[WorkflowStepInput]


@router.get("")
def list_companies(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(VirtualCompany).filter(VirtualCompany.managed.is_(False)).order_by(VirtualCompany.created_at.desc()).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "industry": c.industry,
            "mission": c.mission,
            "organization_id": c.organization_id,
            "executive_agent_id": c.executive_agent_id,
            "status": c.status,
            "created_at": c.created_at.isoformat(),
        }
        for c in rows
    ]


@router.post("", status_code=201)
def create_company_endpoint(payload: CompanyCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        c = create_virtual_company(db, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": c.id, "name": c.name, "organization_id": c.organization_id, "status": c.status}


@router.post("/{company_id}/objectives", status_code=201)
def create_objective_endpoint(company_id: str, payload: ObjectiveCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        obj = create_objective(db, company_id=company_id, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": obj.id, "title": obj.title, "status": obj.status}


@router.get("/{company_id}/objectives")
def list_objectives_endpoint(company_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(CompanyObjective).filter(CompanyObjective.company_id == company_id).all()
    return [{"id": o.id, "title": o.title, "description": o.description, "status": o.status} for o in rows]


@router.post("/{company_id}/kpis", status_code=201)
def create_kpi_endpoint(company_id: str, payload: KPICreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        k = create_kpi(db, company_id=company_id, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": k.id, "name": k.name, "target_value": k.target_value, "current_value": k.current_value, "unit": k.unit}


@router.patch("/kpis/{kpi_id}")
def update_kpi_endpoint(kpi_id: str, payload: KPIUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    k = db.query(CompanyKPI).filter(CompanyKPI.id == kpi_id).first()
    if not k:
        raise HTTPException(status_code=404, detail="KPI not found.")
    updated = update_kpi_value(db, kpi=k, current_value=payload.current_value)
    return {"id": updated.id, "current_value": updated.current_value}


@router.post("/{company_id}/workflows", status_code=201)
def create_workflow_endpoint(company_id: str, payload: WorkflowCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        wf = create_company_workflow(
            db,
            company_id=company_id,
            name=payload.name,
            description=payload.description,
            steps=[s.model_dump() for s in payload.steps],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": wf.id, "name": wf.name, "status": wf.status}


@router.get("/{company_id}/workflows")
def list_workflows_endpoint(company_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(CompanyWorkflow).filter(CompanyWorkflow.company_id == company_id).all()
    return [{"id": w.id, "name": w.name, "steps": w.steps, "status": w.status} for w in rows]


@router.post("/workflows/{workflow_id}/run")
def run_workflow_endpoint(workflow_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    wf = db.query(CompanyWorkflow).filter(CompanyWorkflow.id == workflow_id).first()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    try:
        task_ids = run_company_workflow(db, workflow=wf)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"workflow_id": wf.id, "status": wf.status, "task_ids": task_ids}


@router.get("/{company_id}/analytics")
def company_analytics_endpoint(company_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return get_company_analytics(db, company_id=company_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
