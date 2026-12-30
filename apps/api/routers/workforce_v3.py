"""Factory-scoped workforce design, passports and governed technical checks."""

from fastapi import APIRouter, Depends, Request, Query, HTTPException
from sqlalchemy import select
from core.workforce import service as s
from core.workforce.models import *
from core.workforce.schemas import *
from core.factory import service as factory
from infrastructure.database.models import (
    Agent,
    AgentVersion,
    Task,
    ModelUsage,
    AgentExecution,
    User,
)
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v2/factory/foundry", tags=["digital-workforce-foundry"])


def actor(request):
    return request.state.operator_id


def data(value):
    return {c.name: getattr(value, c.name) for c in value.__table__.columns}


def save(db):
    db.commit()


def scoped_list(db, request, cls, unit_id, after, limit):
    s.authorize(db, actor(request), "foundry.read", unit_id)
    allowed = []
    for unit in (
        db.query(s.FactoryUnit).filter_by(company_id=factory.factory(db).id).all()
    ):
        if unit.kind not in {"factory", "department", "team"}:
            continue
        if unit_id in factory.ancestors(db, unit.id, allow_archived=True) and s.visible(
            db, actor(request), unit.id
        ):
            allowed.append(unit.id)
    rows = (
        db.query(cls)
        .filter(
            cls.company_id == factory.factory(db).id,
            cls.unit_id.in_(allowed),
            cls.id > after,
        )
        .order_by(cls.id)
        .limit(limit + 1)
        .all()
    )
    return rows[:limit], rows[limit - 1].id if len(rows) > limit else None


@router.get("/context")
def context(request: Request, unit_id: str, db=Depends(get_db)):
    unit = s.authorize(db, actor(request), "foundry.read", unit_id)
    caps = []
    for cap in ["foundry.design", "foundry.review", "foundry.validate"]:
        try:
            s.authorize(db, actor(request), cap, unit_id)
            caps.append(cap)
        except s.ScopeDenied:
            pass
    try:
        policy = s.active_policy(db)
    except s.ScopeDenied:
        policy = None
    return {
        "actor_id": actor(request),
        "owner": db.get(User, actor(request)).role == "owner",
        "unit_id": unit.id,
        "kind": unit.kind,
        "capabilities": caps,
        "model_policy": policy,
        "professional_qualification": "NotQualified",
        "b4_required": True,
        "ancestors": factory.ancestors(db, unit.id, allow_archived=True),
    }


@router.get("/blueprint-choices")
def blueprint_choices(request: Request, unit_id: str, db=Depends(get_db)):
    s.authorize(db, actor(request), "foundry.read", unit_id)
    ids = factory.ancestors(db, unit_id)
    values = (
        db.query(BlueprintRevision)
        .filter(
            BlueprintRevision.company_id == factory.factory(db).id,
            BlueprintRevision.unit_id.in_(ids),
            BlueprintRevision.state == "Approved",
        )
        .order_by(BlueprintRevision.created_at.desc())
        .all()
    )
    return [
        data(v)
        for v in values
        if s.visible(db, actor(request), v.unit_id)
        and not db.get(JobBlueprint, v.blueprint_id).archived
    ]


@router.get("/reference-choices")
def reference_choices(request: Request, unit_id: str, db=Depends(get_db)):
    s.authorize(db, actor(request), "foundry.design", unit_id)
    result = []
    for ref in (
        db.query(s.FactoryReference)
        .filter(
            s.FactoryReference.company_id == factory.factory(db).id,
            s.FactoryReference.unit_id.in_(factory.ancestors(db, unit_id)),
            s.FactoryReference.assignment_id.is_(None),
            s.FactoryReference.state == "Approved",
        )
        .all()
    ):
        try:
            factory.authorize(
                db,
                actor(request),
                "skills.read" if ref.kind == "skill" else "knowledge.read",
                ref.unit_id,
            )
        except s.ScopeDenied:
            continue
        result.append(
            {
                "id": ref.id,
                "kind": ref.kind,
                "digest": ref.digest,
                "unit_id": ref.unit_id,
            }
        )
    return result


@router.get("/families")
def families(
    request: Request,
    unit_id: str,
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    rows, next_id = scoped_list(db, request, JobFamily, unit_id, after, limit)
    return {"items": [data(x) for x in rows], "next": next_id}


@router.post("/families", status_code=201)
def create_family(payload: FamilyInput, request: Request, db=Depends(get_db)):
    value = s.create_family(db, actor(request), payload)
    save(db)
    return data(value)


@router.patch("/families/{identity}")
def edit_family(identity: str, payload: Metadata, request: Request, db=Depends(get_db)):
    value = s.row(db, JobFamily, identity, actor(request), "foundry.design", lock=True)
    value.name_ar = payload.name_ar
    value.name_en = payload.name_en
    s.event(db, value, actor(request), "family_metadata_changed", payload.reason)
    save(db)
    return data(value)


@router.get("/jobs")
def jobs(
    request: Request,
    unit_id: str,
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    rows, next_id = scoped_list(db, request, ProfessionalJob, unit_id, after, limit)
    return {
        "items": [
            data(x)
            | {
                "revisions": [
                    data(v)
                    for v in db.query(JobRevision)
                    .filter_by(job_id=x.id)
                    .order_by(JobRevision.version.desc())
                    .all()
                ]
            }
            for x in rows
        ],
        "next": next_id,
    }


@router.post("/jobs", status_code=201)
def create_job(payload: JobInput, request: Request, db=Depends(get_db)):
    value, version = s.create_job(db, actor(request), payload)
    save(db)
    return {"job": data(value), "revision": data(version)}


@router.post("/jobs/{identity}/revisions", status_code=201)
def job_version(
    identity: str, payload: JobVersionInput, request: Request, db=Depends(get_db)
):
    value = s.row(
        db, ProfessionalJob, identity, actor(request), "foundry.design", lock=True
    )
    version = s.job_version(
        db, actor(request), value, payload.specification, payload.reason
    )
    save(db)
    return data(version)


@router.get("/blueprints")
def blueprints(
    request: Request,
    unit_id: str,
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    rows, next_id = scoped_list(db, request, JobBlueprint, unit_id, after, limit)
    return {
        "items": [
            data(x)
            | {
                "revisions": [
                    data(v)
                    for v in db.query(BlueprintRevision)
                    .filter_by(blueprint_id=x.id)
                    .order_by(BlueprintRevision.version.desc())
                    .all()
                ]
            }
            for x in rows
        ],
        "next": next_id,
    }


@router.post("/blueprints", status_code=201)
def create_blueprint(payload: BlueprintInput, request: Request, db=Depends(get_db)):
    value, version = s.create_blueprint(db, actor(request), payload)
    save(db)
    return {"blueprint": data(value), "revision": data(version)}


@router.post("/blueprints/{identity}/revisions", status_code=201)
def blueprint_version(
    identity: str, payload: BlueprintVersionInput, request: Request, db=Depends(get_db)
):
    value = s.row(
        db, JobBlueprint, identity, actor(request), "foundry.design", lock=True
    )
    version = s.blueprint_version(
        db,
        actor(request),
        value,
        payload.job_revision_id,
        payload.specification,
        payload.reason,
    )
    save(db)
    return data(version)


@router.post("/blueprint-revisions/{identity}/review")
def review_blueprint(
    identity: str, payload: Review, request: Request, db=Depends(get_db)
):
    # The transition selects the operation-specific capability inside the service.
    value = s.row(db, BlueprintRevision, identity, actor(request), lock=True)
    s.review_blueprint(db, actor(request), value, payload)
    save(db)
    return data(value)


@router.post("/{kind}/{identity}/archive")
def archive(
    kind: str, identity: str, payload: Reason, request: Request, db=Depends(get_db)
):
    cls = {
        "families": JobFamily,
        "jobs": ProfessionalJob,
        "blueprints": JobBlueprint,
    }.get(kind)
    if not cls:
        raise HTTPException(404, "Unknown catalog type")
    value = s.row(db, cls, identity, actor(request), "foundry.design", lock=True)
    value.archived = True
    s.event(db, value, actor(request), "catalog_archived", payload.reason)
    save(db)
    return data(value)


@router.post("/preview")
def preview(payload: EmployeeInput, request: Request, db=Depends(get_db)):
    config = s.preview(
        db,
        actor(request),
        payload.unit_id,
        payload.blueprint_revision_id,
        payload.configuration,
    )
    s.position(db, payload.unit_id, payload.position_id)
    return {
        "valid": True,
        "configuration": config,
        "digest": s.digest(config),
        "professional_qualification": "NotQualified",
        "b4_required": True,
    }


@router.get("/employees")
def employees(
    request: Request,
    unit_id: str,
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    rows, next_id = scoped_list(
        db, request, ManufacturedEmployee, unit_id, after, limit
    )
    return {
        "items": [
            data(x)
            | {
                "revisions": [
                    data(v)
                    | {
                        "agent_version": db.get(
                            AgentVersion, v.agent_version_id
                        ).version
                    }
                    for v in db.query(EmployeeRevision)
                    .filter_by(employee_id=x.id)
                    .order_by(EmployeeRevision.created_at.desc())
                    .all()
                ],
                "professional_qualification": "NotQualified",
                "b4_required": True,
            }
            for x in rows
        ],
        "next": next_id,
    }


@router.post("/employees", status_code=201)
def create_employee(payload: EmployeeInput, request: Request, db=Depends(get_db)):
    value, version = s.create_employee(db, actor(request), payload)
    save(db)
    return {
        "employee": data(value),
        "revision": data(version),
        "professional_qualification": "NotQualified",
        "b4_required": True,
    }


@router.post("/employees/{identity}/revisions", status_code=201)
def employee_version(
    identity: str, payload: EmployeeVersionInput, request: Request, db=Depends(get_db)
):
    value = s.row(
        db, ManufacturedEmployee, identity, actor(request), "foundry.design", lock=True
    )
    revision = s.employee_version(
        db,
        actor(request),
        value,
        payload.blueprint_revision_id,
        payload.configuration,
        payload.reason,
    )
    save(db)
    return data(revision)


class RestoreInput(Reason):
    source_revision_id: str


@router.post("/employees/{identity}/restore", status_code=201)
def restore(identity: str, payload: RestoreInput, request: Request, db=Depends(get_db)):
    value = s.row(
        db, ManufacturedEmployee, identity, actor(request), "foundry.design", lock=True
    )
    source = s.row(db, EmployeeRevision, payload.source_revision_id, actor(request))
    s.require(
        source.employee_id == value.id, "Restore source belongs to another employee"
    )
    cfg = source.configuration
    agent = cfg["agent"]
    config = EmployeeConfiguration(
        name=agent["name"],
        mission=agent["mission"],
        personality=agent["personality"],
        communication_style=agent["communication_style"],
        goals=agent["goals"],
        professional_instructions=cfg["professional_instructions"],
        model_name=agent["model_name"],
        runtime_id=cfg.get("runtime",{}).get("id"),
        allowed_tools=agent["allowed_tools"],
        permission_classes=agent["permission_classes"],
        limits=Limits(**cfg["limits"]),
    )
    revision = s.employee_version(
        db,
        actor(request),
        value,
        source.blueprint_revision_id,
        config,
        payload.reason,
        restored_from=source.id,
    )
    save(db)
    return data(revision)


@router.get("/employees/{identity}/compare")
def compare(identity: str, request: Request, left: str, right: str, db=Depends(get_db)):
    value = s.row(db, ManufacturedEmployee, identity, actor(request))
    a = s.row(db, EmployeeRevision, left, actor(request))
    b = s.row(db, EmployeeRevision, right, actor(request))
    s.require(
        a.employee_id == value.id and b.employee_id == value.id,
        "Version belongs to another employee",
    )
    return {
        "left": a.id,
        "right": b.id,
        "differences": [
            {
                "field": key,
                "left": a.configuration.get(key),
                "right": b.configuration.get(key),
            }
            for key in sorted(set(a.configuration) | set(b.configuration))
            if a.configuration.get(key) != b.configuration.get(key)
        ],
        "professional_qualification": "NotQualified",
    }


@router.post("/employee-revisions/{identity}/lifecycle")
def lifecycle(
    identity: str, payload: LifecycleInput, request: Request, db=Depends(get_db)
):
    value = s.row(
        db, EmployeeRevision, identity, actor(request), "foundry.design", lock=True
    )
    s.transition(db, actor(request), value, payload)
    save(db)
    return data(value)


@router.get("/employee-revisions/{identity}/passport")
def passport(identity: str, request: Request, db=Depends(get_db)):
    value = s.row(db, EmployeeRevision, identity, actor(request))
    return s.passport(db, actor(request), value)


@router.post("/employee-revisions/{identity}/validations", status_code=201)
def validation(
    identity: str, payload: ValidationInput, request: Request, db=Depends(get_db)
):
    value = s.row(
        db, EmployeeRevision, identity, actor(request), "foundry.validate", lock=True
    )
    run = s.start_validation(db, actor(request), value, payload)
    save(db)
    return data(run)


@router.get("/validations")
def validations(
    request: Request,
    unit_id: str,
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    rows, next_id = scoped_list(db, request, TechnicalValidation, unit_id, after, limit)
    return {
        "items": [
            data(r)
            | {
                "task_status": db.get(Task, r.task_id).status,
                "lease_generation": db.get(Task, r.task_id).lease_generation,
            }
            for r in rows
        ],
        "next": next_id,
    }


@router.get("/validations/{identity}")
def validation_details(identity: str, request: Request, db=Depends(get_db)):
    value = s.row(db, TechnicalValidation, identity, actor(request))
    task = db.get(Task, value.task_id)
    revision = db.get(EmployeeRevision, value.employee_revision_id)
    bp = db.get(BlueprintRevision, revision.blueprint_revision_id)
    can_read = True
    try:
        refs = s.reference_pins(db, bp, check_live=False)
    except s.ScopeDenied:
        refs = []
        can_read = False
    for ref in refs:
        try:
            factory.authorize(
                db,
                actor(request),
                "skills.read" if ref.kind == "skill" else "knowledge.read",
                ref.unit_id,
            )
        except s.ScopeDenied:
            can_read = False
    usage = (
        db.query(ModelUsage)
        .join(AgentExecution, ModelUsage.execution_id == AgentExecution.id)
        .filter(AgentExecution.task_id == task.id)
        .all()
    )
    return data(value) | {
        "task_status": task.status,
        "lease_generation": task.lease_generation,
        "output": task.output_payload if can_read else None,
        "output_redacted": not can_read,
        "usage": [
            {
                "prompt_tokens": u.prompt_tokens,
                "completion_tokens": u.completion_tokens,
                "usage_source": u.usage_source,
                "estimated_tokens": u.estimated_tokens,
            }
            for u in usage
        ],
        "professional_qualification": "NotQualified",
        "b4_required": True,
    }


@router.post("/validations/{identity}/cancel")
def cancel(identity: str, payload: Reason, request: Request, db=Depends(get_db)):
    value = s.row(db, TechnicalValidation, identity, actor(request), "foundry.validate")
    from core.orchestration.service import cancel_task

    task = db.get(Task, value.task_id)
    cancel_task(db, task=task, actor_id=actor(request))
    s.event(db, value, actor(request), "validation_cancel_requested", payload.reason)
    save(db)
    return data(value)
