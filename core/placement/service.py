from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session
from infrastructure.database.models import (
    CompanyAccountingHold,
    CompanyAssignment,
    CompanyCostCenter,
    EmployeeCapacityWindow,
    PlacementAgreement,
    PlacementAuthorization,
    PlacementHistory,
    PlacementRequest,
)
from core.workforce.models import EmployeeRevision


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_decimal(val: Decimal | float | int | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))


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
    allocated_budget: Decimal | float | int | str,
    currency: str = "USD",
) -> CompanyCostCenter:
    budget = _to_decimal(allocated_budget)
    if budget < Decimal("0.00"):
        raise ValueError("allocated_budget must be non-negative")
    cc = CompanyCostCenter(
        company_id=company_id,
        code=code,
        name=name,
        allocated_budget=budget,
        reserved_budget=Decimal("0.00"),
        currency=currency,
        status="Active",
    )
    db.add(cc)
    db.flush()
    return cc


def verify_recruitment(
    db: Session,
    recruitment_request_id: str,
    unit_id: str,
    company_id: str,
    candidate_employee_id: str | None = None,
    candidate_revision_id: str | None = None,
) -> None:
    rec_row = db.execute(
        text(
            "SELECT r.unit_id, r.company_id, r.expires, a.kind, a.run, "
            "EXISTS(SELECT 1 FROM talent_requests nxt WHERE nxt.previous = r.id) AS superseded "
            "FROM talent_requests r "
            "JOIN talent_actions a ON a.request_id = r.id "
            "WHERE r.id = :rid ORDER BY a.seq DESC LIMIT 1"
        ),
        {"rid": recruitment_request_id},
    ).first()
    if not rec_row or rec_row[0] != unit_id or rec_row[3] != "Recommend":
        raise ValueError("Placement requires an approved Recommend recruitment request in the same unit")
    if not company_id or rec_row[1] != company_id:
        raise ValueError("Recruitment request does not belong to target company")
    if rec_row[2] <= _utcnow():
        raise ValueError("Recruitment request has expired")
    if rec_row[5]:
        raise ValueError("Recruitment request has been superseded")
    if candidate_employee_id:
        if not rec_row[4]:
            raise ValueError("Recommended recruitment request is missing a matching run")
        matched = db.execute(
            text(
                "SELECT m.profile FROM talent_matches m "
                "JOIN talent_profiles tp ON tp.id = m.profile "
                "WHERE m.run = :run AND m.employee = :emp AND (m.result->>'eligible')::boolean = true "
                "AND (CAST(:rev_id AS varchar) IS NULL OR tp.revision_id = CAST(:rev_id AS varchar))"
            ),
            {"run": rec_row[4], "emp": candidate_employee_id, "rev_id": candidate_revision_id},
        ).first()
        if not matched:
            raise ValueError("Candidate employee or revision is not eligible in the recommended run")
        from fastapi import HTTPException
        from apps.api.routers import recruitment
        try:
            opening = recruitment.head(db, unit_id, company_id, recruitment_request_id)
            catalog = recruitment.Catalog(db, unit_id)
            if (matched.profile not in opening.shortlist or
                    recruitment.freeze(db, unit_id, opening.spec["input"], catalog) != opening.spec):
                raise ValueError("Recommendation no longer applies")
            recruitment.recheck(db, opening, matched.profile, catalog)
        except HTTPException as exc:
            raise ValueError("Recruitment recommendation is no longer current") from exc


def request_placement(
    db: Session,
    *,
    company_id: str,
    unit_id: str,
    recruitment_request_id: str,
    candidate_employee_id: str,
    candidate_revision_id: str,
    cost_center_id: str,
    requested_by: str,
    start_at: datetime,
    end_at: datetime,
    reserved_amount: Decimal | float | int | str,
    max_concurrent_assignments: int = 1,
    initial_factory_id: str | None = None,
) -> PlacementRequest:
    if end_at <= start_at:
        raise ValueError("end_at must be after start_at")
    if max_concurrent_assignments < 1:
        raise ValueError("max_concurrent_assignments must be >= 1")
    amount = _to_decimal(reserved_amount)
    if amount < Decimal("0.00"):
        raise ValueError("reserved_amount must be non-negative")

    # Verify actual B6.2 recruitment decision from DB (never trust client-supplied status)
    if initial_factory_id is None:
        if db.scalar(text("""select exists(select from workforce_records where kind='SoloOwnerGovernance' and body->>'subject'=:id and body->>'scope'='recruitment')"""),dict(id=recruitment_request_id)):
            raise PermissionError("Solo recommendation requires initial placement")
        verify_recruitment(db,recruitment_request_id,unit_id,company_id=company_id,
            candidate_employee_id=candidate_employee_id,candidate_revision_id=candidate_revision_id)
    elif recruitment_request_id or not db.scalar(text("""select exists(select from initial_factory_placements i
        join owner_mandates m on m.id=i.mandate where i.id=:i and i.actor=:a and solo_ok(i.actor,m.unit_id,'placement')
        and i.mandate::text=current_setting('factory.mandate',true))"""),dict(i=initial_factory_id,a=requested_by)):
        raise PermissionError("Initial placement decision required")

    # Transaction-scoped employee advisory lock to prevent concurrent capacity races
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:emp_id))"),
        {"emp_id": candidate_employee_id},
    )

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
    available_budget = _to_decimal(cc.allocated_budget) - _to_decimal(cc.reserved_budget)
    if amount > available_budget:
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
        initial_factory_id=initial_factory_id,
        candidate_employee_id=candidate_employee_id,
        candidate_revision_id=candidate_revision_id,
        cost_center_id=cost_center_id,
        requested_by=requested_by,
        start_at=start_at,
        end_at=end_at,
        reserved_amount=amount,
        status="PendingApproval",
    )
    db.add(req)
    db.flush()

    cc.reserved_budget = _to_decimal(cc.reserved_budget) + amount
    hold = CompanyAccountingHold(
        company_id=company_id,
        cost_center_id=cost_center_id,
        placement_request_id=req.id,
        amount=amount,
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
            "reserved_amount": str(amount),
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
            new_reserved = _to_decimal(cc.reserved_budget) - _to_decimal(hold.amount)
            cc.reserved_budget = max(Decimal("0.00"), new_reserved)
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
    if req.initial_factory_id:
        if reviewer_id!=req.requested_by or not db.scalar(text("""select exists(select from initial_factory_placements i
            join owner_mandates m on m.id=i.mandate where i.id=:i and i.actor=:a and solo_ok(i.actor,m.unit_id,'placement')
            and i.mandate::text=current_setting('factory.mandate',true))"""),dict(i=req.initial_factory_id,a=reviewer_id)):
            raise PermissionError("Initial decision mismatch")
    elif req.requested_by == reviewer_id:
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
        rev = (
            db.query(EmployeeRevision)
            .filter(EmployeeRevision.id == req.candidate_revision_id)
            .first()
        )
        if not rev or rev.employee_id != req.candidate_employee_id:
            raise ValueError("Candidate EmployeeRevision not found or mismatched")
        if rev.state != "TechnicallyValidated":
            raise ValueError("EmployeeRevision must be TechnicallyValidated")
        existing_active = (
            db.query(CompanyAssignment)
            .filter(
                CompanyAssignment.company_id == req.company_id,
                CompanyAssignment.agent_id == rev.agent_id,
                CompanyAssignment.ended_at.is_(None),
            )
            .with_for_update()
            .first()
        )
        if existing_active:
            raise ValueError("Active CompanyAssignment already exists for this agent in this company")

        req.status = "Approved"
        agreement = PlacementAgreement(
            placement_request_id=req.id,
            company_id=req.company_id,
            candidate_employee_id=req.candidate_employee_id,
            status="Active",
            runtime_activation_authorized=False,  # Never auto-activate Draft agents
        )
        db.add(agreement)
        db.flush()

        assignment = CompanyAssignment(
            company_id=req.company_id,
            agent_id=rev.agent_id,
            version_id=rev.agent_version_id,
            role="DigitalEmployee",
            permission_classes=["Read", "Analyze"],
            technical_validation=False,
            placement_agreement_id=agreement.id,
            started_at=_utcnow(),
            ended_at=None,
        )
        db.add(assignment)
        db.flush()

        agreement.assignment_id = assignment.id
        _record_history(
            db,
            placement_request_id=req.id,
            company_id=req.company_id,
            actor_id=reviewer_id,
            event_type="placement.approved",
            details={
                "reason": reason,
                "assignment_id": assignment.id,
                "technical_validation": False,
                "runtime_activation_authorized": False,
            },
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
    now = _utcnow()
    agreement.status = "Revoked"
    agreement.revoked_at = now
    if agreement.assignment_id:
        assignment = (
            db.query(CompanyAssignment)
            .filter(
                CompanyAssignment.id == agreement.assignment_id,
                CompanyAssignment.company_id == company_id,
            )
            .with_for_update()
            .first()
        )
        if not assignment or assignment.placement_agreement_id != agreement.id:
            raise ValueError("Linked CompanyAssignment not found or mismatched")
        if assignment.ended_at is None:
            assignment.ended_at = now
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
