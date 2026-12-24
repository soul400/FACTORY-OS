"""Virtual Company Factory: company profiles, objectives, KPIs, operational workflows, and analytics."""

from typing import Any
from sqlalchemy.orm import Session

from core.observability.audit import record_audit_event
from core.orchestration.queue import enqueue_task
from core.orchestration.service import add_task_dependency
from core.organizations.service import create_department, create_organization, get_org_chart
from infrastructure.database.models import (
    Agent,
    CompanyKPI,
    CompanyObjective,
    CompanyWorkflow,
    OrgAssignmentHistory,
    Task,
    VirtualCompany,
)


def create_virtual_company(
    db: Session,
    *,
    name: str,
    industry: str = "technology",
    mission: str = "",
    executive_agent_id: str | None = None,
    initial_departments: list[str] | None = None,
) -> VirtualCompany:
    if db.query(VirtualCompany).filter(VirtualCompany.name == name).first():
        raise ValueError(f"Virtual company '{name}' already exists.")
    if executive_agent_id and not db.query(Agent).filter(Agent.id == executive_agent_id).first():
        raise ValueError("Executive agent not found.")

    org = create_organization(db, name=f"{name} Org", description=mission)
    for dept_name in (initial_departments or ["Operations", "Engineering", "Quality"]):
        create_department(db, organization_id=org.id, name=dept_name)

    company = VirtualCompany(
        name=name,
        industry=industry,
        mission=mission,
        organization_id=org.id,
        executive_agent_id=executive_agent_id,
        status="Active",
    )
    db.add(company)
    db.commit()
    db.refresh(company)

    record_audit_event(
        db,
        event_type="company.created",
        actor_type="user",
        actor_id="operator",
        resource_type="virtual_company",
        resource_id=company.id,
        outcome="success",
        details={"name": name, "industry": industry, "organization_id": org.id},
    )
    return company


def create_objective(
    db: Session,
    *,
    company_id: str,
    title: str,
    description: str = "",
    department_id: str | None = None,
) -> CompanyObjective:
    if not db.query(VirtualCompany).filter(VirtualCompany.id == company_id, VirtualCompany.managed.is_(False)).first():
        raise ValueError("Virtual company not found.")
    obj = CompanyObjective(
        company_id=company_id,
        department_id=department_id,
        title=title,
        description=description,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def create_kpi(
    db: Session,
    *,
    company_id: str,
    name: str,
    target_value: float = 100.0,
    current_value: float = 0.0,
    unit: str = "%",
    objective_id: str | None = None,
) -> CompanyKPI:
    if not db.query(VirtualCompany).filter(VirtualCompany.id == company_id, VirtualCompany.managed.is_(False)).first():
        raise ValueError("Virtual company not found.")
    kpi = CompanyKPI(
        company_id=company_id,
        objective_id=objective_id,
        name=name,
        target_value=target_value,
        current_value=current_value,
        unit=unit,
    )
    db.add(kpi)
    db.commit()
    db.refresh(kpi)
    return kpi


def update_kpi_value(db: Session, *, kpi: CompanyKPI, current_value: float) -> CompanyKPI:
    kpi.current_value = current_value
    db.commit()
    db.refresh(kpi)
    return kpi


def create_company_workflow(
    db: Session,
    *,
    company_id: str,
    name: str,
    description: str = "",
    steps: list[dict[str, str]],
) -> CompanyWorkflow:
    if not db.query(VirtualCompany).filter(VirtualCompany.id == company_id, VirtualCompany.managed.is_(False)).first():
        raise ValueError("Virtual company not found.")
    if not steps:
        raise ValueError("Workflow must contain at least one step.")
    wf = CompanyWorkflow(
        company_id=company_id,
        name=name,
        description=description,
        steps=steps,
        status="Ready",
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return wf


def run_company_workflow(db: Session, *, workflow: CompanyWorkflow) -> list[str]:
    """Execute a structured operational workflow as sequential dependency-linked PostgreSQL tasks."""
    created_task_ids: list[str] = []
    prev_task_id: str | None = None

    for idx, step in enumerate(workflow.steps, start=1):
        task = enqueue_task(
            db,
            title=f"[{workflow.name}] Step {idx}: {step.get('title', 'Task')}",
            objective=step.get("objective", "Execute workflow step."),
            agent_id=step["agent_id"],
            input_payload={"company_id": workflow.company_id, "workflow_id": workflow.id, "step": idx},
            commit=False,
        )
        if prev_task_id:
            add_task_dependency(db, task_id=task.id, depends_on_task_id=prev_task_id, commit=False)
        created_task_ids.append(task.id)
        prev_task_id = task.id

    workflow.status = "Running"
    db.commit()

    record_audit_event(
        db,
        event_type="company.workflow_started",
        actor_type="user",
        actor_id="operator",
        resource_type="company_workflow",
        resource_id=workflow.id,
        outcome="success",
        details={"company_id": workflow.company_id, "task_ids": created_task_ids},
    )
    return created_task_ids


def get_company_analytics(db: Session, *, company_id: str) -> dict[str, Any]:
    company = db.query(VirtualCompany).filter(VirtualCompany.id == company_id, VirtualCompany.managed.is_(False)).first()
    if not company:
        raise ValueError("Virtual company not found.")

    chart = get_org_chart(db, organization_id=company.organization_id)
    objectives = db.query(CompanyObjective).filter(CompanyObjective.company_id == company_id).all()
    kpis = db.query(CompanyKPI).filter(CompanyKPI.company_id == company_id).all()
    workflows = db.query(CompanyWorkflow).filter(CompanyWorkflow.company_id == company_id).all()

    assigned_agent_ids = [
        r.agent_id
        for r in db.query(OrgAssignmentHistory)
        .filter(OrgAssignmentHistory.organization_id == company.organization_id, OrgAssignmentHistory.ended_at.is_(None))
        .all()
    ]
    tasks = db.query(Task).filter(Task.agent_id.in_(assigned_agent_ids), Task.company_id.is_(None)).all() if assigned_agent_ids else []
    completed_tasks = sum(1 for t in tasks if t.status == "Completed")

    avg_kpi_pct = 0.0
    if kpis:
        ratios = [min(100.0, (k.current_value / k.target_value) * 100.0) if k.target_value > 0 else 0.0 for k in kpis]
        avg_kpi_pct = round(sum(ratios) / len(ratios), 2)

    return {
        "company": {
            "id": company.id,
            "name": company.name,
            "industry": company.industry,
            "mission": company.mission,
            "organization_id": company.organization_id,
            "executive_agent_id": company.executive_agent_id,
            "status": company.status,
        },
        "org_summary": {
            "departments": len(chart["departments"]),
            "teams": len(chart["teams"]),
            "assigned_agents": len(chart["assignments"]),
        },
        "objectives_count": len(objectives),
        "kpis": [
            {
                "id": k.id,
                "name": k.name,
                "target_value": k.target_value,
                "current_value": k.current_value,
                "unit": k.unit,
            }
            for k in kpis
        ],
        "avg_kpi_progress_pct": avg_kpi_pct,
        "workflows_count": len(workflows),
        "tasks_total": len(tasks),
        "tasks_completed": completed_tasks,
    }
