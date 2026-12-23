from datetime import datetime, timedelta, timezone
import pytest
from core.placement import service as placement_service
from infrastructure.database.models import Organization, VirtualCompany, CompanyAccountingHold, CompanyCostCenter, EmployeeCapacityWindow, PlacementHistory
from infrastructure.database.session import SessionLocal


def _seed_companies(db):
    org = Organization(id="org-b63-1", name="Test Org")
    db.add(org)
    db.flush()
    c1 = VirtualCompany(id="comp-b63-1", name="Alpha Corp", organization_id=org.id, status="Active")
    c2 = VirtualCompany(id="comp-b63-2", name="Beta Corp", organization_id=org.id, status="Active")
    db.add_all([c1, c2])
    db.flush()
    cc1 = placement_service.create_cost_center(db, company_id=c1.id, code="CC-A", name="Alpha Ops", allocated_budget=1000.0)
    cc2 = placement_service.create_cost_center(db, company_id=c2.id, code="CC-B", name="Beta Ops", allocated_budget=1000.0)
    return c1, c2, cc1, cc2


def test_b63_placement_approval_and_draft_preservation():
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        c1, _, cc1, _ = _seed_companies(db)
        req = placement_service.request_placement(
            db,
            company_id=c1.id,
            unit_id="unit-1",
            recruitment_request_id="rec-1",
            recruitment_status="Recommend",
            candidate_employee_id="emp-1",
            candidate_revision_id="rev-1",
            cost_center_id=cc1.id,
            requested_by="owner-1",
            start_at=now,
            end_at=now + timedelta(days=30),
            reserved_amount=400.0,
        )
        assert req.status == "PendingApproval"
        assert cc1.reserved_budget == 400.0

        with pytest.raises(PermissionError):
            placement_service.authorize_placement(
                db, placement_request_id=req.id, company_id=c1.id, reviewer_id="owner-1", decision="Approved"
            )

        auth, agreement = placement_service.authorize_placement(
            db, placement_request_id=req.id, company_id=c1.id, reviewer_id="reviewer-1", decision="Approved", reason="Verified"
        )
        assert auth.decision == "Approved"
        assert agreement is not None
        assert agreement.status == "Active"
        assert agreement.runtime_activation_authorized is False


def test_b63_requires_recommend_and_prevents_cross_company_conflict():
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        c1, c2, cc1, cc2 = _seed_companies(db)
        with pytest.raises(ValueError, match="Recommend"):
            placement_service.request_placement(
                db,
                company_id=c1.id,
                unit_id="unit-1",
                recruitment_request_id="rec-0",
                recruitment_status="UnderReview",
                candidate_employee_id="emp-1",
                candidate_revision_id="rev-1",
                cost_center_id=cc1.id,
                requested_by="owner-1",
                start_at=now,
                end_at=now + timedelta(days=10),
                reserved_amount=100.0,
            )

        placement_service.request_placement(
            db,
            company_id=c1.id,
            unit_id="unit-1",
            recruitment_request_id="rec-1",
            recruitment_status="Recommend",
            candidate_employee_id="emp-1",
            candidate_revision_id="rev-1",
            cost_center_id=cc1.id,
            requested_by="owner-1",
            start_at=now,
            end_at=now + timedelta(days=10),
            reserved_amount=100.0,
        )

        with pytest.raises(ValueError, match="Scheduling conflict"):
            placement_service.request_placement(
                db,
                company_id=c2.id,
                unit_id="unit-1",
                recruitment_request_id="rec-2",
                recruitment_status="Recommend",
                candidate_employee_id="emp-1",
                candidate_revision_id="rev-1",
                cost_center_id=cc2.id,
                requested_by="owner-2",
                start_at=now + timedelta(days=2),
                end_at=now + timedelta(days=5),
                reserved_amount=100.0,
            )


def test_b63_cancellation_and_revocation_release_holds_and_preserve_history():
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        c1, _, cc1, _ = _seed_companies(db)
        req1 = placement_service.request_placement(
            db,
            company_id=c1.id,
            unit_id="unit-1",
            recruitment_request_id="rec-1",
            recruitment_status="Recommend",
            candidate_employee_id="emp-2",
            candidate_revision_id="rev-2",
            cost_center_id=cc1.id,
            requested_by="owner-1",
            start_at=now,
            end_at=now + timedelta(days=10),
            reserved_amount=250.0,
        )
        placement_service.cancel_placement(db, placement_request_id=req1.id, company_id=c1.id, actor_id="owner-1", reason="Withdrawn")
        assert cc1.reserved_budget == 0.0

        req2 = placement_service.request_placement(
            db,
            company_id=c1.id,
            unit_id="unit-1",
            recruitment_request_id="rec-2",
            recruitment_status="Recommend",
            candidate_employee_id="emp-2",
            candidate_revision_id="rev-2",
            cost_center_id=cc1.id,
            requested_by="owner-1",
            start_at=now,
            end_at=now + timedelta(days=10),
            reserved_amount=300.0,
        )
        placement_service.authorize_placement(
            db, placement_request_id=req2.id, company_id=c1.id, reviewer_id="reviewer-1", decision="Approved"
        )
        ag = placement_service.revoke_placement(
            db, placement_request_id=req2.id, company_id=c1.id, actor_id="reviewer-1", reason="Policy change"
        )
        assert ag.status == "Revoked"
        assert cc1.reserved_budget == 0.0
        hold = db.query(CompanyAccountingHold).filter_by(placement_request_id=req2.id).one()
        assert hold.status == "Released"
        win = db.query(EmployeeCapacityWindow).filter_by(placement_request_id=req2.id).one()
        assert win.status == "Released"
        hist = db.query(PlacementHistory).filter_by(placement_request_id=req2.id).all()
        assert [h.event_type for h in hist] == ["placement.requested", "placement.approved", "placement.revoked"]
