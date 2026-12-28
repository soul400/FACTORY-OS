"""B6.6 Controlled Employee Transfer & Secondment service."""

from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session

from infrastructure.database.models import (
    CompanyAccountingHold,
    CompanyAssignment,
    CompanyCostCenter,
    EmployeeCapacityWindow,
    EmployeeMobilityAgreement,
    EmployeeMobilityApproval,
    EmployeeMobilityEvent,
    EmployeeMobilityRequest,
    PlacementAgreement,
    PlacementAuthorization,
    PlacementRequest,
    Task,
)
from core.workforce.models import EmployeeRevision

OPEN_MOBILITY_STATUSES = {
    "Draft",
    "PendingSourceApproval",
    "PendingDestinationApproval",
    "PendingQualification",
    "Approved",
    "Scheduled",
    "InProgress",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _lock_employee(db: Session, employee_id: str) -> None:
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"mobility:{employee_id}"})


def _log_event(
    db: Session,
    *,
    mobility_request_id: str,
    company_id: str,
    actor_id: str,
    event_type: str,
    from_status: str | None = None,
    to_status: str | None = None,
    details: dict | None = None,
) -> EmployeeMobilityEvent:
    ev = EmployeeMobilityEvent(
        mobility_request_id=mobility_request_id,
        company_id=company_id,
        actor_id=actor_id,
        event_type=event_type,
        from_status=from_status,
        to_status=to_status,
        details=details or {},
    )
    db.add(ev)
    return ev


def evaluate_qualification_gaps(
    db: Session,
    *,
    employee_id: str,
    revision_id: str,
    destination_company_id: str,
    destination_role: str,
) -> dict:
    from core.academy.models import AcademyCertificate, AcademyCertificateEvent, AcademyEnrollment
    rev = db.get(EmployeeRevision, revision_id)
    gaps: list[str] = []
    if not rev or rev.employee_id != employee_id:
        gaps.append("employee_revision_mismatch")
    elif rev.state != "TechnicallyValidated":
        gaps.append(f"revision_state_{rev.state}")

    now = _utcnow()
    certs = (
        db.query(AcademyCertificate)
        .join(AcademyEnrollment, AcademyEnrollment.id == AcademyCertificate.enrollment_id)
        .filter(AcademyEnrollment.employee_revision_id == revision_id)
        .all()
    )
    if not certs:
        gaps.append("missing_required_certificate")
    else:
        events = (
            db.query(AcademyCertificateEvent)
            .filter(AcademyCertificateEvent.certificate_id.in_([c.id for c in certs]))
            .all()
        )
        revoked_ids = {e.certificate_id for e in events if e.action == "Revoked"}
        suspended_ids = {e.certificate_id for e in events if e.action == "Suspended"}
        valid_certs = [
            c for c in certs
            if c.id not in revoked_ids
            and c.id not in suspended_ids
            and (getattr(c, "valid_until", None) is None or c.valid_until > now)
        ]
        if not valid_certs:
            if revoked_ids:
                gaps.append("certificate_revoked")
            elif suspended_ids:
                gaps.append("certificate_suspended")
            elif any(getattr(c, "valid_until", None) is not None and c.valid_until <= now for c in certs):
                gaps.append("certificate_expired")
            else:
                gaps.append("no_active_unexpired_certificate")
    if not destination_role or not destination_role.strip():
        gaps.append("missing_destination_role")
    elif rev:
        from core.governance.matching import evaluate as evaluate_matching
        from core.governance.service import Catalog
        from core.workforce.models import JobRevision
        job_rev = (
            db.query(JobRevision)
            .order_by(JobRevision.created_at.desc())
            .first()
        )
        tp_row = db.execute(
            text("SELECT specialties FROM talent_profiles WHERE revision_id = :rid LIMIT 1"),
            {"rid": rev.id},
        ).first()
        if job_rev is not None and tp_row is not None and getattr(job_rev, "criteria", None):
            res = evaluate_matching(Catalog(db), job_rev.criteria, tp_row[0] or [])
            if not res.get("eligible", False):
                for g in res.get("gaps", []):
                    gaps.append(str(g))

    return {
        "eligible": len(gaps) == 0,
        "employee_id": employee_id,
        "revision_id": revision_id,
        "destination_company_id": destination_company_id,
        "destination_role": destination_role,
        "gaps": gaps,
        "recommended_programs": ["academy.core.requalification"] if gaps else [],
    }


def _drain_assignment_tasks(db: Session, assignment_id: str, company_id: str) -> None:
    now = _utcnow()
    db.query(Task).filter(
        Task.assignment_id == assignment_id,
        Task.company_id == company_id,
        Task.status.in_(["Queued", "WaitingApproval"]),
    ).update(
        {
            Task.status: "Cancelled",
            Task.failure_category: "cancelled",
            Task.completed_at: now,
        },
        synchronize_session=False,
    )
    db.query(Task).filter(
        Task.assignment_id == assignment_id,
        Task.company_id == company_id,
        Task.status == "Running",
    ).update(
        {Task.status: "CancellationRequested"},
        synchronize_session=False,
    )


def request_mobility(
    db: Session,
    *,
    mobility_type: str,
    employee_id: str,
    revision_id: str,
    source_company_id: str,
    source_assignment_id: str,
    destination_company_id: str,
    destination_unit_id: str,
    destination_role: str,
    destination_cost_center_id: str,
    requested_by: str,
    start_at: datetime,
    end_at: datetime | None = None,
    reserved_amount: Decimal = Decimal("0.00"),
    recruitment_request_id: str | None = None,
) -> EmployeeMobilityRequest:
    if mobility_type not in {"PermanentTransfer", "TemporarySecondment"}:
        raise ValueError("Invalid mobility_type")
    if source_company_id == destination_company_id:
        raise ValueError("Source and destination companies must differ")
    if mobility_type == "TemporarySecondment" and (end_at is None or end_at <= start_at):
        raise ValueError("TemporarySecondment requires end_at > start_at")
    if reserved_amount < Decimal("0.00"):
        raise ValueError("reserved_amount must be non-negative")

    _lock_employee(db, employee_id)

    existing_open = (
        db.query(EmployeeMobilityRequest)
        .filter(
            EmployeeMobilityRequest.employee_id == employee_id,
            EmployeeMobilityRequest.status.in_(OPEN_MOBILITY_STATUSES),
        )
        .first()
    )
    if existing_open:
        raise ValueError("Employee already has an open mobility request")

    src_assign = db.get(CompanyAssignment, source_assignment_id)
    if not src_assign or src_assign.company_id != source_company_id or src_assign.ended_at is not None:
        raise ValueError("Active source assignment not found")
    rev_check = db.get(EmployeeRevision, revision_id)
    if not rev_check or src_assign.agent_id != rev_check.agent_id or src_assign.version_id != rev_check.agent_version_id:
        raise ValueError("Source assignment does not match employee revision")

    qual = evaluate_qualification_gaps(
        db,
        employee_id=employee_id,
        revision_id=revision_id,
        destination_company_id=destination_company_id,
        destination_role=destination_role,
    )
    if not qual["eligible"]:
        raise ValueError(f"Destination qualification gaps: {','.join(qual['gaps'])}")

    src_ag = (
        db.query(PlacementAgreement)
        .filter(
            PlacementAgreement.assignment_id == source_assignment_id,
            PlacementAgreement.company_id == source_company_id,
        )
        .first()
    )

    req = EmployeeMobilityRequest(
        mobility_type=mobility_type,
        employee_id=employee_id,
        revision_id=revision_id,
        source_company_id=source_company_id,
        source_assignment_id=source_assignment_id,
        source_agreement_id=src_ag.id if src_ag else None,
        destination_company_id=destination_company_id,
        destination_unit_id=destination_unit_id,
        destination_role=destination_role,
        destination_cost_center_id=destination_cost_center_id,
        recruitment_request_id=recruitment_request_id,
        reserved_amount=reserved_amount,
        start_at=start_at,
        end_at=end_at,
        status="PendingSourceApproval",
        requested_by=requested_by,
    )
    db.add(req)
    db.flush()
    _log_event(
        db,
        mobility_request_id=req.id,
        company_id=source_company_id,
        actor_id=requested_by,
        event_type="mobility.requested",
        from_status=None,
        to_status=req.status,
        details={"mobility_type": mobility_type, "destination_company_id": destination_company_id},
    )
    db.flush()
    return req


def approve_source_mobility(
    db: Session,
    *,
    mobility_request_id: str,
    company_id: str,
    reviewer_id: str,
    decision: str,
    reason: str = "",
) -> EmployeeMobilityRequest:
    req = db.get(EmployeeMobilityRequest, mobility_request_id)
    if not req or req.source_company_id != company_id:
        raise PermissionError("Source company mismatch")
    if req.status != "PendingSourceApproval":
        raise ValueError(f"Cannot decide source approval from status {req.status}")
    if reviewer_id == req.requested_by:
        raise PermissionError("Self-approval is prohibited")
    if decision not in {"Approved", "Rejected"}:
        raise ValueError("Invalid decision")

    _lock_employee(db, req.employee_id)
    qual = evaluate_qualification_gaps(
        db,
        employee_id=req.employee_id,
        revision_id=req.revision_id,
        destination_company_id=req.destination_company_id,
        destination_role=req.destination_role,
    )
    if decision == "Approved" and not qual["eligible"]:
        raise ValueError(f"Destination qualification gaps: {','.join(qual['gaps'])}")
    db.add(
        EmployeeMobilityApproval(
            mobility_request_id=req.id,
            company_id=company_id,
            side="Source",
            decision=decision,
            reviewer_id=reviewer_id,
            reason=reason,
        )
    )
    old_status = req.status
    req.status = "PendingDestinationApproval" if decision == "Approved" else "Rejected"
    req.updated_at = _utcnow()
    _log_event(
        db,
        mobility_request_id=req.id,
        company_id=company_id,
        actor_id=reviewer_id,
        event_type=f"mobility.source_{decision.lower()}",
        from_status=old_status,
        to_status=req.status,
        details={"reason": reason},
    )
    db.flush()
    return req


def approve_destination_mobility(
    db: Session,
    *,
    mobility_request_id: str,
    company_id: str,
    reviewer_id: str,
    decision: str,
    reason: str = "",
) -> EmployeeMobilityRequest:
    req = db.get(EmployeeMobilityRequest, mobility_request_id)
    if not req or req.destination_company_id != company_id:
        raise PermissionError("Destination company mismatch")
    if req.status != "PendingDestinationApproval":
        raise ValueError(f"Cannot decide destination approval from status {req.status}")
    if reviewer_id == req.requested_by:
        raise PermissionError("Self-approval is prohibited")
    if decision not in {"Approved", "Rejected"}:
        raise ValueError("Invalid decision")

    _lock_employee(db, req.employee_id)
    qual = evaluate_qualification_gaps(
        db,
        employee_id=req.employee_id,
        revision_id=req.revision_id,
        destination_company_id=req.destination_company_id,
        destination_role=req.destination_role,
    )
    if decision == "Approved" and not qual["eligible"]:
        raise ValueError(f"Destination qualification gaps: {','.join(qual['gaps'])}")

    if decision == "Approved" and req.reserved_amount > Decimal("0.00"):
        cc = db.get(CompanyCostCenter, req.destination_cost_center_id)
        if not cc or cc.company_id != req.destination_company_id:
            raise ValueError("Destination cost center not found")
        if (cc.allocated_budget - cc.reserved_budget) < req.reserved_amount:
            raise ValueError("Insufficient destination cost center budget")

    db.add(
        EmployeeMobilityApproval(
            mobility_request_id=req.id,
            company_id=company_id,
            side="Destination",
            decision=decision,
            reviewer_id=reviewer_id,
            reason=reason,
        )
    )
    old_status = req.status
    req.status = "Approved" if decision == "Approved" else "Rejected"
    req.updated_at = _utcnow()
    _log_event(
        db,
        mobility_request_id=req.id,
        company_id=company_id,
        actor_id=reviewer_id,
        event_type=f"mobility.destination_{decision.lower()}",
        from_status=old_status,
        to_status=req.status,
        details={"reason": reason},
    )
    db.flush()
    return req


def _release_holds_and_reconcile_budget(db: Session, placement_request_id: str, now: datetime) -> None:
    holds = (
        db.query(CompanyAccountingHold)
        .filter(
            CompanyAccountingHold.placement_request_id == placement_request_id,
            CompanyAccountingHold.status == "Held",
        )
        .with_for_update()
        .all()
    )
    for hold in holds:
        hold.status = "Released"
        hold.released_at = now
        cc = (
            db.query(CompanyCostCenter)
            .filter(CompanyCostCenter.id == hold.cost_center_id)
            .with_for_update()
            .first()
        )
        if cc:
            cc.reserved_budget = max(Decimal("0.00"), cc.reserved_budget - hold.amount)


def execute_mobility(db: Session, *, mobility_request_id: str, actor_id: str) -> EmployeeMobilityAgreement:
    req = db.get(EmployeeMobilityRequest, mobility_request_id)
    if not req:
        raise ValueError("Mobility request not found")
    if req.status not in {"Approved", "Scheduled"}:
        raise ValueError(f"Cannot execute mobility from status {req.status}")

    _lock_employee(db, req.employee_id)
    now = _utcnow()
    qual = evaluate_qualification_gaps(
        db,
        employee_id=req.employee_id,
        revision_id=req.revision_id,
        destination_company_id=req.destination_company_id,
        destination_role=req.destination_role,
    )
    if not qual["eligible"]:
        raise ValueError(f"Destination qualification gaps: {','.join(qual['gaps'])}")
    rev = db.get(EmployeeRevision, req.revision_id)
    if not rev or rev.state != "TechnicallyValidated":
        raise ValueError("Employee revision is not TechnicallyValidated")

    # 1. Drain source tasks and suspend/close source placement & assignment
    _drain_assignment_tasks(db, req.source_assignment_id, req.source_company_id)
    src_assign = db.get(CompanyAssignment, req.source_assignment_id)
    src_ag = db.get(PlacementAgreement, req.source_agreement_id) if req.source_agreement_id else None

    if req.mobility_type == "PermanentTransfer":
        if src_assign and src_assign.ended_at is None:
            src_assign.ended_at = now
        if src_ag:
            src_ag.status = "Completed"
            src_ag.runtime_activation_authorized = False
            src_ag.updated_at = now
            _release_holds_and_reconcile_budget(db, src_ag.placement_request_id, now)
            db.query(EmployeeCapacityWindow).filter(
                EmployeeCapacityWindow.placement_request_id == src_ag.placement_request_id,
                EmployeeCapacityWindow.status == "Reserved",
            ).update({EmployeeCapacityWindow.status: "Released"}, synchronize_session=False)
    else:
        # TemporarySecondment: suspend source runtime authorization
        if src_ag:
            src_ag.status = "Suspended"
            src_ag.runtime_activation_authorized = False
            src_ag.updated_at = now

    # 2. Create destination placement + assignment (Draft/unactivated runtime)
    dest_cc = (
        db.query(CompanyCostCenter)
        .filter(CompanyCostCenter.id == req.destination_cost_center_id)
        .with_for_update()
        .first()
    )
    if not dest_cc or dest_cc.company_id != req.destination_company_id:
        raise ValueError("Destination cost center not found or company mismatch")
    if req.reserved_amount > Decimal("0.00"):
        if (dest_cc.allocated_budget - dest_cc.reserved_budget) < req.reserved_amount:
            raise ValueError("Insufficient destination budget")
        dest_cc.reserved_budget += req.reserved_amount

    rec_req_id = req.recruitment_request_id
    if not rec_req_id:
        raise ValueError("Destination recruitment evidence is required")
    if src_ag:
        src_pr = db.get(PlacementRequest, src_ag.placement_request_id)
        if src_pr and src_pr.recruitment_request_id == rec_req_id and src_pr.company_id != req.destination_company_id:
            pass

    dest_req = PlacementRequest(
        company_id=req.destination_company_id,
        unit_id=req.destination_unit_id,
        recruitment_request_id=rec_req_id,
        candidate_employee_id=req.employee_id,
        candidate_revision_id=req.revision_id,
        cost_center_id=req.destination_cost_center_id,
        requested_by=req.requested_by,
        start_at=req.start_at,
        end_at=req.end_at or (req.start_at.replace(year=req.start_at.year + 10)),
        reserved_amount=req.reserved_amount,
        status="Approved",
    )
    db.add(dest_req)
    db.flush()

    if req.reserved_amount > Decimal("0.00"):
        db.add(
            CompanyAccountingHold(
                company_id=req.destination_company_id,
                cost_center_id=req.destination_cost_center_id,
                placement_request_id=dest_req.id,
                amount=req.reserved_amount,
                status="Held",
            )
        )
    db.add(
        EmployeeCapacityWindow(
            candidate_employee_id=req.employee_id,
            company_id=req.destination_company_id,
            placement_request_id=dest_req.id,
            start_at=dest_req.start_at,
            end_at=dest_req.end_at,
            status="Reserved",
        )
    )

    dest_approval = (
        db.query(EmployeeMobilityApproval)
        .filter_by(mobility_request_id=req.id, side="Destination", decision="Approved")
        .first()
    )
    if not dest_approval:
        raise ValueError("Independent destination approval is required")
    db.add(
        PlacementAuthorization(
            placement_request_id=dest_req.id,
            reviewer_id=dest_approval.reviewer_id,
            decision="Approved",
            reason=f"B6.6 {req.mobility_type}",
        )
    )
    db.flush()

    dest_ag = PlacementAgreement(
        placement_request_id=dest_req.id,
        company_id=req.destination_company_id,
        candidate_employee_id=req.employee_id,
        assignment_id=None,
        status="Active",
        runtime_activation_authorized=False,
    )
    db.add(dest_ag)
    db.flush()

    dest_assign = CompanyAssignment(
        company_id=req.destination_company_id,
        agent_id=rev.agent_id,
        version_id=rev.agent_version_id,
        role=req.destination_role,
        technical_validation=False,
        placement_agreement_id=dest_ag.id,
        permission_classes=["Read", "Analyze"],
    )
    db.add(dest_assign)
    db.flush()

    dest_ag.assignment_id = dest_assign.id

    old_status = req.status
    req.destination_assignment_id = dest_assign.id
    req.destination_agreement_id = dest_ag.id
    req.status = "Completed" if req.mobility_type == "PermanentTransfer" else "InProgress"
    req.updated_at = now

    mob_ag = EmployeeMobilityAgreement(
        mobility_request_id=req.id,
        mobility_type=req.mobility_type,
        employee_id=req.employee_id,
        revision_id=req.revision_id,
        source_company_id=req.source_company_id,
        destination_company_id=req.destination_company_id,
        start_at=req.start_at,
        end_at=req.end_at,
        status="Completed" if req.mobility_type == "PermanentTransfer" else "Active",
    )
    db.add(mob_ag)
    _log_event(
        db,
        mobility_request_id=req.id,
        company_id=req.destination_company_id,
        actor_id=actor_id,
        event_type="mobility.executed",
        from_status=old_status,
        to_status=req.status,
        details={"destination_assignment_id": dest_assign.id, "destination_agreement_id": dest_ag.id},
    )
    db.flush()
    return mob_ag


def _apply_approved_extension(
    db: Session,
    *,
    mobility_request_id: str,
    company_id: str,
    actor_id: str,
    new_end_at: datetime,
) -> EmployeeMobilityRequest:
    req = db.get(EmployeeMobilityRequest, mobility_request_id)
    if not req or req.mobility_type != "TemporarySecondment":
        raise ValueError("TemporarySecondment request not found")
    if req.status != "InProgress":
        raise ValueError(f"Cannot extend secondment in status {req.status}")
    if req.destination_company_id != company_id and req.source_company_id != company_id:
        raise PermissionError("Company not authorized to extend secondment")
    if req.end_at and new_end_at <= req.end_at:
        raise ValueError("new_end_at must be after current end_at")

    _lock_employee(db, req.employee_id)
    qual = evaluate_qualification_gaps(
        db,
        employee_id=req.employee_id,
        revision_id=req.revision_id,
        destination_company_id=req.destination_company_id,
        destination_role=req.destination_role,
    )
    if not qual["eligible"]:
        raise ValueError(f"Destination qualification gaps: {','.join(qual['gaps'])}")
    req.end_at = new_end_at
    req.updated_at = _utcnow()
    mob_ag = db.query(EmployeeMobilityAgreement).filter_by(mobility_request_id=req.id).first()
    if mob_ag:
        mob_ag.end_at = new_end_at
        mob_ag.status = "Extended"
        mob_ag.updated_at = _utcnow()
    if req.destination_agreement_id:
        dest_ag = db.get(PlacementAgreement, req.destination_agreement_id)
        if dest_ag:
            pr = db.get(PlacementRequest, dest_ag.placement_request_id)
            if pr:
                pr.end_at = new_end_at
            db.query(EmployeeCapacityWindow).filter(
                EmployeeCapacityWindow.placement_request_id == dest_ag.placement_request_id,
                EmployeeCapacityWindow.status == "Reserved",
            ).update({EmployeeCapacityWindow.end_at: new_end_at}, synchronize_session=False)
    _log_event(
        db,
        mobility_request_id=req.id,
        company_id=company_id,
        actor_id=actor_id,
        event_type="mobility.extended",
        from_status="InProgress",
        to_status="InProgress",
        details={"new_end_at": new_end_at.isoformat()},
    )
    db.flush()
    return req


def return_secondment(
    db: Session,
    *,
    mobility_request_id: str,
    actor_id: str,
    reason: str = "Scheduled return",
) -> EmployeeMobilityRequest:
    req = db.get(EmployeeMobilityRequest, mobility_request_id)
    if not req or req.mobility_type != "TemporarySecondment":
        raise ValueError("TemporarySecondment request not found")
    if req.status != "InProgress":
        raise ValueError(f"Cannot return secondment from status {req.status}")

    _lock_employee(db, req.employee_id)
    now = _utcnow()
    qual = evaluate_qualification_gaps(
        db,
        employee_id=req.employee_id,
        revision_id=req.revision_id,
        destination_company_id=req.destination_company_id,
        destination_role=req.destination_role,
    )
    if not qual["eligible"]:
        raise ValueError(f"Destination qualification gaps: {','.join(qual['gaps'])}")

    if req.destination_assignment_id:
        _drain_assignment_tasks(db, req.destination_assignment_id, req.destination_company_id)
        dest_assign = db.get(CompanyAssignment, req.destination_assignment_id)
        if dest_assign and dest_assign.ended_at is None:
            dest_assign.ended_at = now
    if req.destination_agreement_id:
        dest_ag = db.get(PlacementAgreement, req.destination_agreement_id)
        if dest_ag:
            dest_ag.status = "Completed"
            dest_ag.runtime_activation_authorized = False
            dest_ag.updated_at = now
            _release_holds_and_reconcile_budget(db, dest_ag.placement_request_id, now)
            db.query(EmployeeCapacityWindow).filter(
                EmployeeCapacityWindow.placement_request_id == dest_ag.placement_request_id,
                EmployeeCapacityWindow.status == "Reserved",
            ).update({EmployeeCapacityWindow.status: "Released"}, synchronize_session=False)

    mob_ag = db.query(EmployeeMobilityAgreement).filter_by(mobility_request_id=req.id).first()
    if mob_ag:
        mob_ag.status = "Returned"
        mob_ag.updated_at = now

    req.status = "Returned"
    req.return_reason = reason
    req.updated_at = now
    _log_event(
        db,
        mobility_request_id=req.id,
        company_id=req.source_company_id,
        actor_id=actor_id,
        event_type="mobility.returned",
        from_status="InProgress",
        to_status="Returned",
        details={"reason": reason},
    )
    db.flush()
    return req


def process_expired_secondments(db: Session, *, actor_id: str = "system.scheduler") -> list[str]:
    now = _utcnow()
    expired = (
        db.query(EmployeeMobilityRequest)
        .filter(
            EmployeeMobilityRequest.mobility_type == "TemporarySecondment",
            EmployeeMobilityRequest.status == "InProgress",
            EmployeeMobilityRequest.end_at <= now,
        )
        .all()
    )
    returned_ids: list[str] = []
    for req in expired:
        return_secondment(db, mobility_request_id=req.id, actor_id=actor_id, reason="Automatic expiration")
        returned_ids.append(req.id)
    return returned_ids


def request_extension(
    db: Session,
    *,
    mobility_request_id: str,
    company_id: str,
    requested_by: str,
    new_end_at: datetime,
):
    from infrastructure.database.models import EmployeeMobilityExtension
    req = db.get(EmployeeMobilityRequest, mobility_request_id)
    if not req or req.mobility_type != "TemporarySecondment":
        raise ValueError("TemporarySecondment request not found")
    if req.status != "InProgress":
        raise ValueError(f"Cannot request extension in status {req.status}")
    if company_id not in {req.source_company_id, req.destination_company_id}:
        raise PermissionError("Company not authorized to request extension")
    if req.end_at and new_end_at <= req.end_at:
        raise ValueError("new_end_at must be after current end_at")

    _lock_employee(db, req.employee_id)
    qual = evaluate_qualification_gaps(
        db,
        employee_id=req.employee_id,
        revision_id=req.revision_id,
        destination_company_id=req.destination_company_id,
        destination_role=req.destination_role,
    )
    if not qual["eligible"]:
        raise ValueError(f"Destination qualification gaps: {','.join(qual['gaps'])}")
    dup_ext = (
        db.query(EmployeeMobilityExtension)
        .filter(
            EmployeeMobilityExtension.mobility_request_id == req.id,
            EmployeeMobilityExtension.status.in_(["PendingSourceApproval", "PendingDestinationApproval"]),
        )
        .first()
    )
    if dup_ext:
        raise ValueError("A pending extension request already exists")

    ext = EmployeeMobilityExtension(
        mobility_request_id=req.id,
        requested_by=requested_by,
        new_end_at=new_end_at,
        status="PendingSourceApproval",
    )
    db.add(ext)
    db.flush()
    _log_event(
        db,
        mobility_request_id=req.id,
        company_id=company_id,
        actor_id=requested_by,
        event_type="mobility.extension_requested",
        from_status=req.status,
        to_status=req.status,
        details={"extension_id": ext.id, "new_end_at": new_end_at.isoformat()},
    )
    db.flush()
    return ext


def decide_extension_source(
    db: Session,
    *,
    extension_id: str,
    company_id: str,
    reviewer_id: str,
    decision: str,
):
    from infrastructure.database.models import EmployeeMobilityExtension
    ext = db.get(EmployeeMobilityExtension, extension_id)
    if not ext or ext.status != "PendingSourceApproval":
        raise ValueError("Extension not pending source approval")
    req = db.get(EmployeeMobilityRequest, ext.mobility_request_id)
    if not req or req.source_company_id != company_id:
        raise PermissionError("Source company mismatch")
    if reviewer_id == ext.requested_by:
        raise PermissionError("Self-approval is prohibited")
    if decision not in {"Approved", "Rejected"}:
        raise ValueError("Invalid decision")

    ext.source_decision = decision
    ext.source_reviewer_id = reviewer_id
    ext.status = "PendingDestinationApproval" if decision == "Approved" else "Rejected"
    _log_event(
        db,
        mobility_request_id=req.id,
        company_id=company_id,
        actor_id=reviewer_id,
        event_type=f"mobility.extension_source_{decision.lower()}",
        from_status=req.status,
        to_status=req.status,
        details={"extension_id": ext.id},
    )
    db.flush()
    return ext


def decide_extension_destination(
    db: Session,
    *,
    extension_id: str,
    company_id: str,
    reviewer_id: str,
    decision: str,
):
    from infrastructure.database.models import EmployeeMobilityExtension
    ext = db.get(EmployeeMobilityExtension, extension_id)
    if not ext or ext.status != "PendingDestinationApproval":
        raise ValueError("Extension not pending destination approval")
    req = db.get(EmployeeMobilityRequest, ext.mobility_request_id)
    if not req or req.destination_company_id != company_id:
        raise PermissionError("Destination company mismatch")
    if reviewer_id == ext.requested_by:
        raise PermissionError("Self-approval is prohibited")
    if decision not in {"Approved", "Rejected"}:
        raise ValueError("Invalid decision")

    ext.destination_decision = decision
    ext.destination_reviewer_id = reviewer_id
    if decision == "Rejected":
        ext.status = "Rejected"
    else:
        qual = evaluate_qualification_gaps(
            db,
            employee_id=req.employee_id,
            revision_id=req.revision_id,
            destination_company_id=req.destination_company_id,
            destination_role=req.destination_role,
        )
        if not qual["eligible"]:
            raise ValueError(f"Extension qualification gaps: {','.join(qual['gaps'])}")
        _lock_employee(db, req.employee_id)
        if req.destination_agreement_id and req.end_at:
            dest_ag = db.get(PlacementAgreement, req.destination_agreement_id)
            src_ag = db.get(PlacementAgreement, req.source_agreement_id) if req.source_agreement_id else None
            excluded_pr_ids = [x.placement_request_id for x in (dest_ag, src_ag) if x is not None]
            if dest_ag:
                overlap = (
                    db.query(EmployeeCapacityWindow)
                    .filter(
                        EmployeeCapacityWindow.candidate_employee_id == req.employee_id,
                        EmployeeCapacityWindow.status == "Reserved",
                        ~EmployeeCapacityWindow.placement_request_id.in_(excluded_pr_ids),
                        EmployeeCapacityWindow.start_at < ext.new_end_at,
                        EmployeeCapacityWindow.end_at > req.end_at,
                    )
                    .first()
                )
                if overlap:
                    raise ValueError("Overlapping capacity reservation prevents extension")
        ext.status = "Approved"
        _apply_approved_extension(
            db,
            mobility_request_id=req.id,
            company_id=company_id,
            actor_id=reviewer_id,
            new_end_at=ext.new_end_at,
        )
    _log_event(
        db,
        mobility_request_id=req.id,
        company_id=company_id,
        actor_id=reviewer_id,
        event_type=f"mobility.extension_destination_{decision.lower()}",
        from_status=req.status,
        to_status=req.status,
        details={"extension_id": ext.id},
    )
    db.flush()
    return ext
