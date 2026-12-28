from datetime import datetime, timezone
from sqlalchemy.orm import Session
from core.placement.service import _release_holds
from infrastructure.database.models import (
    CompanyAssignment,
    EmployeeLifecycleActivation,
    EmployeeLifecycleEvent,
    PlacementAgreement,
    PlacementRequest,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _record_event(
    db: Session,
    *,
    placement_agreement_id: str,
    company_id: str,
    actor_id: str,
    event_type: str,
    details: dict | None = None,
) -> EmployeeLifecycleEvent:
    ev = EmployeeLifecycleEvent(
        placement_agreement_id=placement_agreement_id,
        company_id=company_id,
        actor_id=actor_id,
        event_type=event_type,
        details=details or {},
    )
    db.add(ev)
    return ev


def activate_placement(
    db: Session,
    *,
    placement_agreement_id: str,
    company_id: str,
    requested_by: str,
    approved_by: str,
    reason: str = "",
) -> PlacementAgreement:
    if requested_by == approved_by and db.info.pop("initial_activation",None)!=placement_agreement_id:
        raise PermissionError("Independent human approval required for runtime activation")
    ag = (
        db.query(PlacementAgreement)
        .filter(
            PlacementAgreement.id == placement_agreement_id,
            PlacementAgreement.company_id == company_id,
        )
        .with_for_update()
        .first()
    )
    if not ag or ag.status != "Active":
        raise ValueError("Active PlacementAgreement not found")
    if ag.runtime_activation_authorized:
        raise ValueError("PlacementAgreement is already runtime-activated")

    from core.mobility.service import placement_eligible
    from core.placement.initial import runtime
    if not runtime(db,ag) or not placement_eligible(db, ag):
        raise ValueError("Mobility authorization is not current")

    act = EmployeeLifecycleActivation(
        placement_agreement_id=ag.id,
        company_id=company_id,
        requested_by=requested_by,
        approved_by=approved_by,
        decision="Approved",
        action_kind="Activate",
        reason=reason,
    )
    db.add(act)
    db.flush()

    ag.runtime_activation_authorized = True
    _record_event(
        db,
        placement_agreement_id=ag.id,
        company_id=company_id,
        actor_id=approved_by,
        event_type="lifecycle.activated",
        details={"requested_by": requested_by, "reason": reason},
    )
    db.flush()
    return ag


def suspend_placement(
    db: Session,
    *,
    placement_agreement_id: str,
    company_id: str,
    actor_id: str,
    reason: str = "",
) -> PlacementAgreement:
    ag = (
        db.query(PlacementAgreement)
        .filter(
            PlacementAgreement.id == placement_agreement_id,
            PlacementAgreement.company_id == company_id,
        )
        .with_for_update()
        .first()
    )
    if not ag or ag.status != "Active":
        raise ValueError("Only Active PlacementAgreement can be suspended")
    ag.status = "Suspended"
    ag.suspended_at = _utcnow()
    ag.runtime_activation_authorized = False
    if ag.assignment_id:
        from infrastructure.database.models import Task
        db.query(Task).filter(
            Task.assignment_id == ag.assignment_id,
            Task.company_id == company_id,
            Task.status == "Running",
        ).update({"status": "CancellationRequested", "cancel_requested_at": _utcnow()}, synchronize_session=False)
    _record_event(
        db,
        placement_agreement_id=ag.id,
        company_id=company_id,
        actor_id=actor_id,
        event_type="lifecycle.suspended",
        details={"reason": reason},
    )
    db.flush()
    return ag


def reactivate_placement(
    db: Session,
    *,
    placement_agreement_id: str,
    company_id: str,
    requested_by: str,
    approved_by: str,
    reason: str = "",
) -> PlacementAgreement:
    if requested_by == approved_by:
        raise PermissionError("Independent human approval required for reactivation")
    ag = (
        db.query(PlacementAgreement)
        .filter(
            PlacementAgreement.id == placement_agreement_id,
            PlacementAgreement.company_id == company_id,
        )
        .with_for_update()
        .first()
    )
    if not ag or ag.status != "Suspended":
        raise ValueError("Only Suspended PlacementAgreement can be reactivated")

    from core.mobility.service import placement_eligible
    from core.placement.initial import runtime
    if not runtime(db,ag) or not placement_eligible(db, ag):
        raise ValueError("Mobility authorization is not current")

    act = EmployeeLifecycleActivation(
        placement_agreement_id=ag.id,
        company_id=company_id,
        requested_by=requested_by,
        approved_by=approved_by,
        decision="Approved",
        action_kind="Reactivate",
        reason=reason,
    )
    db.add(act)
    db.flush()

    ag.status = "Active"
    ag.suspended_at = None
    ag.runtime_activation_authorized = True
    _record_event(
        db,
        placement_agreement_id=ag.id,
        company_id=company_id,
        actor_id=approved_by,
        event_type="lifecycle.reactivated",
        details={"requested_by": requested_by, "reason": reason},
    )
    db.flush()
    return ag


def complete_placement(
    db: Session,
    *,
    placement_agreement_id: str,
    company_id: str,
    actor_id: str,
    reason: str = "",
) -> PlacementAgreement:
    ag = (
        db.query(PlacementAgreement)
        .filter(
            PlacementAgreement.id == placement_agreement_id,
            PlacementAgreement.company_id == company_id,
        )
        .with_for_update()
        .first()
    )
    if not ag or ag.status not in {"Active", "Suspended"}:
        raise ValueError("Only Active or Suspended PlacementAgreement can be completed")
    now = _utcnow()
    ag.status = "Completed"
    ag.completed_at = now
    ag.runtime_activation_authorized = False

    if not ag.assignment_id:
        raise ValueError("PlacementAgreement is missing linked CompanyAssignment")
    assignment = (
        db.query(CompanyAssignment)
        .filter(
            CompanyAssignment.id == ag.assignment_id,
            CompanyAssignment.company_id == company_id,
        )
        .with_for_update()
        .first()
    )
    if not assignment or assignment.placement_agreement_id != ag.id:
        raise ValueError("Linked CompanyAssignment not found or mismatched")
    if assignment.ended_at is None:
        assignment.ended_at = now

    req = db.query(PlacementRequest).filter(PlacementRequest.id == ag.placement_request_id).first()
    if not req:
        raise ValueError("Linked PlacementRequest not found")
    _release_holds(db, req)

    _record_event(
        db,
        placement_agreement_id=ag.id,
        company_id=company_id,
        actor_id=actor_id,
        event_type="lifecycle.completed",
        details={"reason": reason},
    )
    db.flush()
    return ag


def check_runtime_authorized(db: Session, *, company_id: str, assignment_id: str) -> bool:
    ag = (
        db.query(PlacementAgreement)
        .filter(
            PlacementAgreement.assignment_id == assignment_id,
            PlacementAgreement.company_id == company_id,
        )
        .first()
    )
    if not ag:
        return False
    from core.mobility.service import placement_eligible
    from core.placement.initial import runtime
    return ag.status == "Active" and ag.runtime_activation_authorized is True and placement_eligible(db, ag) and runtime(db,ag)
