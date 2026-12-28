"""B6.6 Controlled Employee Transfer & Secondment API."""

from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, Field
from uuid import UUID
from apps.api.routers.recruitment import Criterion
from sqlalchemy.orm import Session

from core.mobility import service as mobility_service
from infrastructure.database.models import CompanyMembership, EmployeeMobilityEvent, EmployeeMobilityRequest


def require_company_role(db: Session, actor_id: str, company_id: str, allowed_roles: set[str]) -> None:
    uid = actor_id
    m = db.query(CompanyMembership).filter_by(company_id=company_id, user_id=uid).first()
    if not m or m.role not in allowed_roles:
        raise HTTPException(status_code=403, detail="Insufficient company permissions")
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/mobility", tags=["mobility"])


class MobilityCreateBody(BaseModel):
    mobility_type: str
    employee_id: str
    revision_id: str
    source_company_id: str
    source_assignment_id: str
    destination_company_id: str
    destination_unit_id: str
    binding_id: str
    destination_role: str
    destination_cost_center_id: str
    start_at: AwareDatetime
    end_at: AwareDatetime | None = None
    reserved_amount: Decimal = Decimal("0.00")
    recruitment_request_id: str | None = None


class MobilityDecisionBody(BaseModel):
    company_id: str
    decision: str
    reason: str = ""


class MobilityExtendBody(BaseModel):
    company_id: str
    new_end_at: AwareDatetime


class MobilityReturnBody(BaseModel):
    reason: str = "Scheduled return"


@router.get("/requests")
def list_mobility_requests(company_id: str, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    require_company_role(db, actor_id, company_id, {"owner", "manager", "operator"})
    rows = (
        db.query(EmployeeMobilityRequest)
        .filter(
            (EmployeeMobilityRequest.source_company_id == company_id)
            | (EmployeeMobilityRequest.destination_company_id == company_id)
        )
        .order_by(EmployeeMobilityRequest.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "mobility_type": r.mobility_type,
            "employee_id": r.employee_id,
            "revision_id": r.revision_id,
            "source_company_id": r.source_company_id,
            "destination_company_id": r.destination_company_id,
            "destination_role": r.destination_role,
            "status": r.status,
            "start_at": r.start_at.isoformat(),
            "end_at": r.end_at.isoformat() if r.end_at else None,
        }
        for r in rows
    ]


@router.post("/requests")
def create_mobility_request(body: MobilityCreateBody, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    require_company_role(db, actor_id, body.source_company_id, {"owner", "manager"})
    require_company_role(db, actor_id, body.destination_company_id, {"owner", "manager", "operator"})
    try:
        req = mobility_service.request_mobility(
            db,
            mobility_type=body.mobility_type,
            employee_id=body.employee_id,
            revision_id=body.revision_id,
            source_company_id=body.source_company_id,
            source_assignment_id=body.source_assignment_id,
            destination_company_id=body.destination_company_id,
            destination_unit_id=body.destination_unit_id,
            binding_id=body.binding_id,
            destination_role=body.destination_role,
            destination_cost_center_id=body.destination_cost_center_id,
            requested_by=actor_id,
            start_at=body.start_at,
            end_at=body.end_at,
            reserved_amount=body.reserved_amount,
            recruitment_request_id=body.recruitment_request_id,
        )
        db.commit()
        return {"id": req.id, "status": req.status}
    except (ValueError, PermissionError) as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/requests/{request_id}/source-decision")
def source_decision(request_id: str, body: MobilityDecisionBody, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    require_company_role(db, actor_id, body.company_id, {"owner", "manager"})
    try:
        req = mobility_service.approve_source_mobility(
            db,
            mobility_request_id=request_id,
            company_id=body.company_id,
            reviewer_id=actor_id,
            decision=body.decision,
            reason=body.reason,
        )
        db.commit()
        return {"id": req.id, "status": req.status}
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/requests/{request_id}/destination-decision")
def destination_decision(request_id: str, body: MobilityDecisionBody, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    require_company_role(db, actor_id, body.company_id, {"owner", "manager"})
    try:
        req = mobility_service.approve_destination_mobility(
            db,
            mobility_request_id=request_id,
            company_id=body.company_id,
            reviewer_id=actor_id,
            decision=body.decision,
            reason=body.reason,
        )
        db.commit()
        return {"id": req.id, "status": req.status}
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/requests/{request_id}/execute")
def execute_mobility(request_id: str, company_id: str, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    req = db.get(EmployeeMobilityRequest, request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Mobility request not found")
    if company_id != req.destination_company_id:
        raise HTTPException(status_code=403, detail="Only destination company may execute mobility")
    require_company_role(db, actor_id, req.destination_company_id, {"owner", "manager"})
    try:
        ag = mobility_service.execute_mobility(db, mobility_request_id=request_id, actor_id=actor_id)
        db.commit()
        return {"id": ag.id, "status": ag.status}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/requests/{request_id}/return")
def return_secondment(request_id: str, company_id: str, body: MobilityReturnBody, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    req = db.get(EmployeeMobilityRequest, request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Mobility request not found")
    if company_id not in {req.source_company_id, req.destination_company_id}:
        raise HTTPException(status_code=403, detail="Company not authorized for this mobility request")
    require_company_role(db, actor_id, company_id, {"owner", "manager"})
    try:
        req = mobility_service.return_secondment(db, mobility_request_id=request_id, actor_id=actor_id, reason=body.reason)
        db.commit()
        return {"id": req.id, "status": req.status}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/requests/{request_id}/history")
def mobility_history(request_id: str, company_id: str, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    require_company_role(db, actor_id, company_id, {"owner", "manager", "operator"})
    events = (
        db.query(EmployeeMobilityEvent)
        .filter_by(mobility_request_id=request_id, company_id=company_id)
        .order_by(EmployeeMobilityEvent.created_at.asc())
        .all()
    )
    return [
        {
            "id": e.id,
            "event_type": e.event_type,
            "from_status": e.from_status,
            "to_status": e.to_status,
            "actor_id": e.actor_id,
            "created_at": e.created_at.isoformat(),
        }
        for e in events
    ]


@router.get("/options")
def mobility_options(request: Request, company_id: str | None = None, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    uid = actor_id
    auth_cids = [m.company_id for m in db.query(CompanyMembership).filter_by(user_id=uid).all()]
    if company_id:
        require_company_role(db, actor_id, company_id, {"owner", "manager", "operator"})
        if company_id not in auth_cids:
            auth_cids.append(company_id)

    from sqlalchemy import bindparam, text
    companies = (
        db.execute(
            text("SELECT id, name FROM virtual_companies WHERE status = 'Active' AND id IN :cids ORDER BY name").bindparams(
                bindparam("cids", expanding=True)
            ),
            {"cids": auth_cids},
        ).mappings().all()
        if auth_cids
        else []
    )
    employees = (
        db.execute(
            text(
                "SELECT r.employee_id AS id, a.name, r.id AS revision_id, ca.id AS assignment_id, ca.role "
                "FROM employee_revisions r "
                "JOIN agents a ON a.id = r.agent_id "
                "JOIN company_assignments ca ON ca.agent_id = r.agent_id AND ca.version_id = r.agent_version_id AND ca.company_id = :cid AND ca.ended_at IS NULL "
                "WHERE r.state = 'TechnicallyValidated' "
                "ORDER BY a.name"
            ),
            {"cid": company_id},
        ).mappings().all()
        if company_id
        else []
    )
    bindings = db.execute(text(mobility_service.BINDINGS + " AND c.id IN :ids").bindparams(
        bindparam("ids", expanding=True)), {"ids": auth_cids}).all()
    units = {(b.company_id, b.department_id): dict(id=b.department_id, company_id=b.company_id, name=b.name)
             for b in bindings}.values()
    cost_centers = (
        db.execute(
            text("SELECT id, company_id, name, code FROM company_cost_centers WHERE company_id IN :cids ORDER BY name").bindparams(
                bindparam("cids", expanding=True)
            ),
            {"cids": auth_cids},
        ).mappings().all()
        if auth_cids
        else []
    )
    return {
        "companies": [dict(c) for c in companies],
        "employees": [dict(e) for e in employees],
        "units": [dict(u) for u in units],
        "cost_centers": [dict(cc) for cc in cost_centers],
        "bindings": [dict(id=b.id, company_id=b.company_id, department_id=b.department_id, title=b.title,
                          job_en=b.spec["title_en"], job_ar=b.spec["title_ar"]) for b in bindings],
    }


@router.post("/requests/{request_id}/extensions")
def request_extension(request_id: str, body: MobilityExtendBody, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    require_company_role(db, actor_id, body.company_id, {"owner", "manager"})
    try:
        ext = mobility_service.request_extension(
            db, mobility_request_id=request_id, company_id=body.company_id, requested_by=actor_id, new_end_at=body.new_end_at
        )
        db.commit()
        return {"id": ext.id, "status": ext.status}
    except (ValueError, PermissionError) as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/extensions/{extension_id}/source-decision")
def decide_extension_source(extension_id: str, body: MobilityDecisionBody, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    require_company_role(db, actor_id, body.company_id, {"owner", "manager"})
    try:
        ext = mobility_service.decide_extension_source(
            db, extension_id=extension_id, company_id=body.company_id, reviewer_id=actor_id, decision=body.decision
        )
        db.commit()
        return {"id": ext.id, "status": ext.status}
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/extensions/{extension_id}/destination-decision")
def decide_extension_destination(extension_id: str, body: MobilityDecisionBody, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    require_company_role(db, actor_id, body.company_id, {"owner", "manager"})
    try:
        ext = mobility_service.decide_extension_destination(
            db, extension_id=extension_id, company_id=body.company_id, reviewer_id=actor_id, decision=body.decision
        )
        db.commit()
        return {"id": ext.id, "status": ext.status}
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/requests/{request_id}/extensions")
def list_extensions(request_id: str, company_id: str, request: Request, db: Session = Depends(get_db)):
    actor_id = getattr(request.state, "operator_id", None)
    if not actor_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    req = db.get(EmployeeMobilityRequest, request_id)
    if not req or company_id not in {req.source_company_id, req.destination_company_id}:
        raise HTTPException(status_code=403, detail="Company not authorized for this mobility request")
    require_company_role(db, actor_id, company_id, {"owner", "manager", "operator"})
    from infrastructure.database.models import EmployeeMobilityExtension
    rows = (
        db.query(EmployeeMobilityExtension)
        .filter_by(mobility_request_id=request_id)
        .order_by(EmployeeMobilityExtension.created_at.desc())
        .all()
    )
    return [
        {
            "id": x.id,
            "mobility_request_id": x.mobility_request_id,
            "requested_by": x.requested_by,
            "new_end_at": x.new_end_at.isoformat(),
            "status": x.status,
            "source_decision": x.source_decision,
            "destination_decision": x.destination_decision,
        }
        for x in rows
    ]


class PositionRequirements(BaseModel):
    company_id: str
    department_id: str
    position_id: str
    unit_id: str
    blueprint: UUID
    criteria: list[Criterion] = Field(default_factory=list, max_length=32)
    programs: list[UUID] = Field(default_factory=list, max_length=12)
    specialization: UUID | None = None
    excluded: list[UUID] = Field(default_factory=list, max_length=12)


@router.post("/bindings")
def bind_position(body: PositionRequirements, request: Request, db: Session = Depends(get_db)):
    actor = request.state.operator_id
    require_company_role(db, actor, body.company_id, {"owner", "manager"})
    try:
        identity = mobility_service.bind_position(
            db, actor=actor, company=body.company_id, department=body.department_id,
            position=body.position_id, unit=body.unit_id,
            requirements=body.model_dump(mode="json", include={"blueprint", "criteria", "programs",
                                                               "specialization", "excluded"}))
        db.commit()
        return {"id": identity}
    except (ValueError, PermissionError) as exc:
        db.rollback()
        raise HTTPException(403, "Position binding denied") from exc


@router.post("/qualification")
def qualification(body: MobilityCreateBody, request: Request, db: Session = Depends(get_db)):
    from infrastructure.database.models import CompanyAssignment
    from core.workforce.models import EmployeeRevision
    actor = request.state.operator_id
    require_company_role(db, actor, body.source_company_id, {"owner", "manager"})
    require_company_role(db, actor, body.destination_company_id, {"owner", "manager", "operator"})
    rev = db.get(EmployeeRevision, body.revision_id)
    if not rev or rev.employee_id != body.employee_id or not db.query(CompanyAssignment).filter_by(
        id=body.source_assignment_id, company_id=body.source_company_id, agent_id=rev.agent_id,
        version_id=rev.agent_version_id, ended_at=None).first():
        raise HTTPException(403, "Invalid source assignment")
    return mobility_service.evaluate_qualification_gaps(
        db, employee_id=body.employee_id, revision_id=body.revision_id, destination_role=body.destination_role,
        destination_company_id=body.destination_company_id, destination_unit_id=body.destination_unit_id,
        binding_id=body.binding_id)
