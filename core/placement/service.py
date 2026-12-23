from datetime import datetime, timezone
from sqlalchemy.orm import Session
from infrastructure.database.models import (
    CompanyAccountingHold,
    CompanyCostCenter,
    EmployeeCapacityWindow,
    PlacementAgreement,
    PlacementAuthorization,
    PlacementHistory,
    PlacementRequest,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _record_history(
    db: Session,
    *,
    placement_request_id: str,
    company_id: str,
    actor_id: str,
    event_type: str,
    details: dict | None = None,
) -> PlacementHistory:
    entry = PlacementHistory(
        placement_request_id=placement_request_id,
        company_id=company_id,
        actor_id=actor_id,
        event_type=event_type,
        details=details or {},
    )
    db.add(entry)
    return entry


def create_cost_center(
    db: Session,
    *,
    company_id: str,
    code: str,
    name: str,
    allocated_budget: float,
    currency: str = "USD",
) -> CompanyCostCenter:
    if allocated_budget < 0:
        raise ValueError("allocated_budget must be non-negative")
    cc = CompanyCostCenter(
        company_id=company_id,
        code=code,
        name=name,
        allocated_budget=allocated_budget,
        reserved_budget=0.0,
        currency=currency,
        status="Active",
    )
    db.add(cc)
    db.flush()
    return cc


def request_placement(
    db: Session,
    *,
    company_id: str,
    unit_id: str,
    recruitment_request_id: str,
    recruitment_status: str,
    candidate_employee_id: str,
    candidate_revision_id: str,
    cost_center_id: str,
    requested_by: str,
    start_at: datetime,
    end_at: datetime,
    reserved_amount: float,
    max_concurrent_assignments: int = 1,
) -> PlacementRequest:
    if recruitment_status != "Recommend":
        raise ValueError("Placement requires an approved Recommend recruitment status")
    if end_at <= start_at:
        raise ValueError("end_at must be after start_at")
    if reserved_amount < 0:
        raise ValueError("reserved_amount must be non-negative")

    cc = (
        db.query(CompanyCostCenter)
        .filter(
            CompanyCostCenter.id == cost_center_id,
            CompanyCostCenter.company_id == company_id,
            CompanyCostCenter.status == "Active",
        )
        .with_for_update()
        .first()
    )
    if not cc:
        raise ValueError("Active company cost center not found")
    available_budget = cc.allocated_budget - cc.reserved_budget
    if reserved_amount > available_budget:
        raise ValueError("Insufficient company cost center budget")

    overlapping = (
        db.query(EmployeeCapacityWindow)
        .filter(
            EmployeeCapacityWindow.candidate_employee_id == candidate_employee_id,
            EmployeeCapacityWindow.status == "Reserved",
            EmployeeCapacityWindow.start_at < end_at,
            EmployeeCapacityWindow.end_at > start_at,
        )
        .with_for_update()
        .all()
    )
    if len(overlapping) >= max_concurrent_assignments:
        raise ValueError("Scheduling conflict or capacity limit reached")

    req = PlacementRequest(
        company_id=company_id,
        unit_id=unit_id,
        recruitment_request_id=recruitment_request_id,
        candidate_employee_id=candidate_employee_id,
        candidate_revision_id=candidate_revision_id,
        cost_center_id=cost_center_id,
        requested_by=requested_by,
        start_at=start_at,
        end_at=end_at,
        reserved_amount=reserved_amount,
        status="PendingApproval",
    )
    db.add(req)
    db.flush()

    cc.reserved_budget += reserved_amount
    hold = CompanyAccountingHold(
        company_id=company_id,
        cost_center_id=cost_center_id,
        placement_request_id=req.id,
        amount=reserved_amount,
        status="Held",
    )
    window = EmployeeCapacityWindow(
        candidate_employee_id=candidate_employee_id,
        company_id=company_id,
        placement_request_id=req.id,
        start_at=start_at,
        end_at=end_at,
        status="Reserved",
    )
    db.add(hold)
    db.add(window)
    _record_history(
        db,
        placement_request_id=req.id,
        company_id=company_id,
        actor_id=requested_by,
        event_type="placement.requested",
        details={
            "recruitment_request_id": recruitment_request_id,
            "reserved_amount": reserved_amount,
        },
    )
    db.flush()
    return req


def _release_holds(db: Session, req: PlacementRequest) -> None:
    hold = (
        db.query(CompanyAccountingHold)
        .filter(
            CompanyAccountingHold.placement_request_id == req.id,
            CompanyAccountingHold.status == "Held",
        )
        .with_for_update()
        .first()
    )
    if hold:
        cc = (
            db.query(CompanyCostCenter)
            .filter(CompanyCostCenter.id == hold.cost_center_id)
            .with_for_update()
            .first()
        )
        if cc:
            cc.reserved_budget = max(0.0, cc.reserved_budget - hold.amount)
        hold.status = "Released"
        hold.released_at = _utcnow()

    windows = (
        db.query(EmployeeCapacityWindow)
        .filter(
            EmployeeCapacityWindow.placement_request_id == req.id,
            EmployeeCapacityWindow.status == "Reserved",
        )
        .with_for_update()
        .all()
    )
    for w in windows:
        w.status = "Released"


def authorize_placement(
    db: Session,
    *,
    placement_request_id: str,
    company_id: str,
    reviewer_id: str,
    decision: str,
    reason: str = "",
) -> tuple[PlacementAuthorization, PlacementAgreement | None]:
    if decision not in {"Approved", "Rejected"}:
        raise ValueError("Decision must be Approved or Rejected")
    req = (
        db.query(PlacementRequest)
        .filter(
            PlacementRequest.id == placement_request_id,
            PlacementRequest.company_id == company_id,
        )
        .with_for_update()
        .first()
    )
    if not req:
        raise ValueError("PlacementRequest not found")
    if req.status != "PendingApproval":
        raise ValueError("PlacementRequest is not PendingApproval")
    if req.requested_by == reviewer_id:
        raise PermissionError("Independent human approval required: requester cannot self-approve")

    auth = PlacementAuthorization(
        placement_request_id=req.id,
        reviewer_id=reviewer_id,
        decision=decision,
        reason=reason,
    )
    db.add(auth)

    agreement = None
    if decision == "Approved":
        req.status = "Approved"
        agreement = PlacementAgreement(
            placement_request_id=req.id,
            company_id=req.company_id,
            candidate_employee_id=req.candidate_employee_id,
            status="Active",
            runtime_activation_authorized=False,  # Never auto-activate Draft agents
        )
        db.add(agreement)
        _record_history(
            db,
            placement_request_id=req.id,
            company_id=req.company_id,
            actor_id=reviewer_id,
            event_type="placement.approved",
            details={"reason": reason, "runtime_activation_authorized": False},
        )
    else:
        req.status = "Rejected"
        _release_holds(db, req)
        _record_history(
            db,
            placement_request_id=req.id,
            company_id=req.company_id,
            actor_id=reviewer_id,
            event_type="placement.rejected",
            details={"reason": reason},
        )
    db.flush()
    return auth, agreement


def cancel_placement(
    db: Session,
    *,
    placement_request_id: str,
    company_id: str,
    actor_id: str,
    reason: str = "",
) -> PlacementRequest:
    req = (
        db.query(PlacementRequest)
        .filter(
            PlacementRequest.id == placement_request_id,
            PlacementRequest.company_id == company_id,
        )
        .with_for_update()
        .first()
    )
    if not req or req.status != "PendingApproval":
        raise ValueError("Only PendingApproval placement requests can be cancelled")
    req.status = "Cancelled"
    _release_holds(db, req)
    _record_history(
        db,
        placement_request_id=req.id,
        company_id=req.company_id,
        actor_id=actor_id,
        event_type="placement.cancelled",
        details={"reason": reason},
    )
    db.flush()
    return req


def revoke_placement(
    db: Session,
    *,
    placement_request_id: str,
    company_id: str,
    actor_id: str,
    reason: str = "",
) -> PlacementAgreement:
    req = (
        db.query(PlacementRequest)
        .filter(
            PlacementRequest.id == placement_request_id,
            PlacementRequest.company_id == company_id,
        )
        .with_for_update()
        .first()
    )
    if not req:
        raise ValueError("PlacementRequest not found")
    agreement = (
        db.query(PlacementAgreement)
        .filter(
            PlacementAgreement.placement_request_id == req.id,
            PlacementAgreement.company_id == company_id,
        )
        .with_for_update()
        .first()
    )
    if not agreement or agreement.status != "Active":
        raise ValueError("Active PlacementAgreement not found")
    agreement.status = "Revoked"
    agreement.revoked_at = _utcnow()
    req.status = "Revoked"
    _release_holds(db, req)
    _record_history(
        db,
        placement_request_id=req.id,
        company_id=req.company_id,
        actor_id=actor_id,
        event_type="placement.revoked",
        details={"reason": reason},
    )
    db.flush()
    return agreement
