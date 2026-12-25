from datetime import datetime
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session
from core.placement import service as placement_service
from infrastructure.database.models import (
    EmployeeCapacityWindow,
    PlacementHistory,
    PlacementRequest,
)
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/placement", tags=["placement"])

READ_ROLES = {"manager", "operator"}
WRITE_ROLES = {"manager"}
APPROVE_ROLES = {"manager"}


def _require_actor(request: Request) -> str:
    actor = getattr(request.state, "operator_id", None)
    if not actor:
        raise HTTPException(status_code=401, detail="Authentication required")
    return actor


def _require_company_role(db: Session, actor: str, company_id: str, allowed_roles: set[str]) -> str:
    row = db.execute(
        text(
            "SELECT role FROM company_memberships WHERE user_id = :uid AND company_id = :cid"
        ),
        {"uid": actor, "cid": company_id},
    ).first()
    if not row or row[0] not in allowed_roles:
        raise HTTPException(status_code=403, detail="Insufficient company role or membership")
    return row[0]


class CostCenterIn(BaseModel):
    company_id: str
    code: str
    name: str
    allocated_budget: Decimal
    currency: str = "USD"


class PlacementRequestIn(BaseModel):
    company_id: str
    unit_id: str
    recruitment_request_id: str
    candidate_employee_id: str
    candidate_revision_id: str
    cost_center_id: str
    start_at: datetime
    end_at: datetime
    reserved_amount: Decimal


class PlacementDecisionIn(BaseModel):
    company_id: str
    decision: str
    reason: str = ""


class PlacementActionIn(BaseModel):
    company_id: str
    reason: str = ""


@router.post("/cost-centers")
def create_cost_center(payload: CostCenterIn, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, payload.company_id, WRITE_ROLES)
    try:
        cc = placement_service.create_cost_center(db, **payload.model_dump())
        db.commit()
        return {"id": cc.id, "company_id": cc.company_id, "allocated_budget": str(cc.allocated_budget)}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/requests")
def create_placement_request(payload: PlacementRequestIn, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, payload.company_id, WRITE_ROLES)
    try:
        req = placement_service.request_placement(db, requested_by=actor, **payload.model_dump())
        db.commit()
        return {"id": req.id, "status": req.status, "company_id": req.company_id}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/requests/{request_id}/authorize")
def authorize_placement(request_id: str, payload: PlacementDecisionIn, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, payload.company_id, APPROVE_ROLES)
    try:
        auth, agreement = placement_service.authorize_placement(
            db, placement_request_id=request_id, reviewer_id=actor, **payload.model_dump()
        )
        db.commit()
        return {
            "authorization_id": auth.id,
            "decision": auth.decision,
            "agreement_id": agreement.id if agreement else None,
            "runtime_activation_authorized": agreement.runtime_activation_authorized if agreement else False,
        }
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/requests/{request_id}/cancel")
def cancel_placement(request_id: str, payload: PlacementActionIn, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, payload.company_id, WRITE_ROLES)
    try:
        req = placement_service.cancel_placement(
            db, placement_request_id=request_id, actor_id=actor, **payload.model_dump()
        )
        db.commit()
        return {"id": req.id, "status": req.status}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/requests/{request_id}/revoke")
def revoke_placement(request_id: str, payload: PlacementActionIn, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, payload.company_id, APPROVE_ROLES)
    try:
        ag = placement_service.revoke_placement(
            db, placement_request_id=request_id, actor_id=actor, **payload.model_dump()
        )
        db.commit()
        return {"agreement_id": ag.id, "status": ag.status}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/requests")
def list_placements(company_id: str, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, company_id, READ_ROLES)
    rows = db.query(PlacementRequest).filter(PlacementRequest.company_id == company_id).all()
    return [
        {
            "id": r.id,
            "candidate_employee_id": r.candidate_employee_id,
            "status": r.status,
            "reserved_amount": str(r.reserved_amount),
            "start_at": r.start_at.isoformat(),
            "end_at": r.end_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/availability/{employee_id}")
def get_availability(employee_id: str, company_id: str, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, company_id, READ_ROLES)
    windows = (
        db.query(EmployeeCapacityWindow)
        .filter(
            EmployeeCapacityWindow.candidate_employee_id == employee_id,
            EmployeeCapacityWindow.status == "Reserved",
        )
        .all()
    )
    # Anonymized busy windows: never expose other companies' company_id
    return [
        {
            "status": "Busy",
            "start_at": w.start_at.isoformat(),
            "end_at": w.end_at.isoformat(),
        }
        for w in windows
    ]


@router.get("/history/{request_id}")
def get_history(request_id: str, company_id: str, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, company_id, READ_ROLES)
    rows = (
        db.query(PlacementHistory)
        .filter(
            PlacementHistory.placement_request_id == request_id,
            PlacementHistory.company_id == company_id,
        )
        .order_by(PlacementHistory.created_at.asc())
        .all()
    )
    return [
        {
            "id": h.id,
            "event_type": h.event_type,
            "actor_id": h.actor_id,
            "details": h.details,
            "created_at": h.created_at.isoformat(),
        }
        for h in rows
    ]


class LifecycleApprovalIn(BaseModel):
    company_id: str
    reason: str = ""


@router.post("/agreements/{agreement_id}/activate")
def activate_agreement(agreement_id: str, payload: LifecycleApprovalIn, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, payload.company_id, APPROVE_ROLES)
    try:
        from core.placement import lifecycle
        from infrastructure.database.models import PlacementAgreement, PlacementRequest
        ag_row = db.query(PlacementAgreement).filter_by(id=agreement_id, company_id=payload.company_id).first()
        req_row = db.query(PlacementRequest).filter_by(id=ag_row.placement_request_id).first() if ag_row else None
        if not req_row:
            raise ValueError("PlacementAgreement or PlacementRequest not found")
        ag = lifecycle.activate_placement(
            db,
            placement_agreement_id=agreement_id,
            company_id=payload.company_id,
            requested_by=req_row.requested_by,
            approved_by=actor,
            reason=payload.reason,
        )
        db.commit()
        return {"id": ag.id, "status": ag.status, "runtime_activation_authorized": ag.runtime_activation_authorized}
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/agreements/{agreement_id}/suspend")
def suspend_agreement(agreement_id: str, payload: PlacementActionIn, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, payload.company_id, WRITE_ROLES)
    try:
        from core.placement import lifecycle
        ag = lifecycle.suspend_placement(db, placement_agreement_id=agreement_id, company_id=payload.company_id, actor_id=actor, reason=payload.reason)
        db.commit()
        return {"id": ag.id, "status": ag.status, "runtime_activation_authorized": ag.runtime_activation_authorized}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/agreements/{agreement_id}/reactivate")
def reactivate_agreement(agreement_id: str, payload: LifecycleApprovalIn, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, payload.company_id, APPROVE_ROLES)
    try:
        from core.placement import lifecycle
        from infrastructure.database.models import PlacementAgreement, PlacementRequest
        ag_row = db.query(PlacementAgreement).filter_by(id=agreement_id, company_id=payload.company_id).first()
        req_row = db.query(PlacementRequest).filter_by(id=ag_row.placement_request_id).first() if ag_row else None
        if not req_row:
            raise ValueError("PlacementAgreement or PlacementRequest not found")
        ag = lifecycle.reactivate_placement(
            db,
            placement_agreement_id=agreement_id,
            company_id=payload.company_id,
            requested_by=req_row.requested_by,
            approved_by=actor,
            reason=payload.reason,
        )
        db.commit()
        return {"id": ag.id, "status": ag.status, "runtime_activation_authorized": ag.runtime_activation_authorized}
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/agreements/{agreement_id}/complete")
def complete_agreement(agreement_id: str, payload: PlacementActionIn, request: Request, db: Session = Depends(get_db)):
    actor = _require_actor(request)
    _require_company_role(db, actor, payload.company_id, WRITE_ROLES)
    try:
        from core.placement import lifecycle
        ag = lifecycle.complete_placement(db, placement_agreement_id=agreement_id, company_id=payload.company_id, actor_id=actor, reason=payload.reason)
        db.commit()
        return {"id": ag.id, "status": ag.status, "runtime_activation_authorized": ag.runtime_activation_authorized}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
