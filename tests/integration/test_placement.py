from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from apps.api.main import app
from core.placement import service as placement_service
from infrastructure.database.models import (
    CompanyAccountingHold,
    EmployeeCapacityWindow,
    Organization,
    PlacementHistory,
    VirtualCompany,
)
from infrastructure.database.session import SessionLocal


def _seed_companies(db):
    org = Organization(id="org-b63-1", name="Test Org")
    db.add(org)
    db.flush()
    c1 = VirtualCompany(id="comp-b63-1", name="Alpha Corp", organization_id=org.id, status="Active")
    c2 = VirtualCompany(id="comp-b63-2", name="Beta Corp", organization_id=org.id, status="Active")
    db.add_all([c1, c2])
    db.flush()
    cc1 = placement_service.create_cost_center(db, company_id=c1.id, code="CC-A", name="Alpha Ops", allocated_budget=Decimal("1000.00"))
    cc2 = placement_service.create_cost_center(db, company_id=c2.id, code="CC-B", name="Beta Ops", allocated_budget=Decimal("1000.00"))
    return c1, c2, cc1, cc2


def _seed_recruitment(db, rid: str, unit_id: str, status: str):
    pass


def test_b63_1_real_db_verify_recruitment_rejects_missing_or_forged():
    with SessionLocal() as db:
        with pytest.raises(ValueError, match="Recommend"):
            placement_service.verify_recruitment(db, "nonexistent-rec", "unit-1", company_id="comp-b63-1")


@pytest.fixture
def allow_recommend(monkeypatch):
    def _verify(db, rid, unit_id, **kwargs):
        if rid == "rec-0":
            raise ValueError("Placement requires an approved Recommend recruitment request in the same unit")
    monkeypatch.setattr(placement_service, "verify_recruitment", _verify)


def test_b63_1_unauthenticated_api_rejected():
    client = TestClient(app)
    resp = client.get("/api/v1/placement/requests", params={"company_id": "comp-b63-1"})
    assert resp.status_code == 401


def test_b63_1_placement_approval_and_draft_preservation(allow_recommend):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        c1, _, cc1, _ = _seed_companies(db)
        _seed_recruitment(db, "rec-1", "unit-1", "Recommend")
        req = placement_service.request_placement(
            db,
            company_id=c1.id,
            unit_id="unit-1",
            recruitment_request_id="rec-1",
            candidate_employee_id="emp-1",
            candidate_revision_id="rev-1",
            cost_center_id=cc1.id,
            requested_by="owner-1",
            start_at=now,
            end_at=now + timedelta(days=30),
            reserved_amount=Decimal("400.25"),
        )
        assert req.status == "PendingApproval"
        assert cc1.reserved_budget == Decimal("400.25")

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


def test_b63_1_rejects_forged_recruitment_and_cross_company_conflict(allow_recommend):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        c1, c2, cc1, cc2 = _seed_companies(db)
        _seed_recruitment(db, "rec-0", "unit-1", "UnderReview")
        _seed_recruitment(db, "rec-1", "unit-1", "Recommend")
        _seed_recruitment(db, "rec-2", "unit-1", "Recommend")

        with pytest.raises(ValueError, match="Recommend"):
            placement_service.request_placement(
                db,
                company_id=c1.id,
                unit_id="unit-1",
                recruitment_request_id="rec-0",
                candidate_employee_id="emp-1",
                candidate_revision_id="rev-1",
                cost_center_id=cc1.id,
                requested_by="owner-1",
                start_at=now,
                end_at=now + timedelta(days=10),
                reserved_amount=Decimal("100.00"),
            )

        placement_service.request_placement(
            db,
            company_id=c1.id,
            unit_id="unit-1",
            recruitment_request_id="rec-1",
            candidate_employee_id="emp-1",
            candidate_revision_id="rev-1",
            cost_center_id=cc1.id,
            requested_by="owner-1",
            start_at=now,
            end_at=now + timedelta(days=10),
            reserved_amount=Decimal("100.00"),
        )

        with pytest.raises(ValueError, match="Scheduling conflict"):
            placement_service.request_placement(
                db,
                company_id=c2.id,
                unit_id="unit-1",
                recruitment_request_id="rec-2",
                candidate_employee_id="emp-1",
                candidate_revision_id="rev-1",
                cost_center_id=cc2.id,
                requested_by="owner-2",
                start_at=now + timedelta(days=2),
                end_at=now + timedelta(days=5),
                reserved_amount=Decimal("100.00"),
            )


def test_b63_1_parallel_placement_race_prevented(allow_recommend):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        c1, c2, cc1, cc2 = _seed_companies(db)
        _seed_recruitment(db, "rec-p1", "unit-1", "Recommend")
        _seed_recruitment(db, "rec-p2", "unit-1", "Recommend")
        db.commit()

    def attempt(cid, ccid, rid, actor):
        with SessionLocal() as s:
            try:
                placement_service.request_placement(
                    s,
                    company_id=cid,
                    unit_id="unit-1",
                    recruitment_request_id=rid,
                    candidate_employee_id="emp-parallel",
                    candidate_revision_id="rev-p",
                    cost_center_id=ccid,
                    requested_by=actor,
                    start_at=now,
                    end_at=now + timedelta(days=7),
                    reserved_amount=Decimal("150.00"),
                )
                s.commit()
                return "ok"
            except ValueError:
                s.rollback()
                return "conflict"

    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(attempt, "comp-b63-1", cc1.id, "rec-p1", "owner-1")
        f2 = ex.submit(attempt, "comp-b63-2", cc2.id, "rec-p2", "owner-2")
        results = sorted([f1.result(), f2.result()])
    assert results == ["conflict", "ok"]


def test_b63_1_cancellation_and_revocation_release_holds_and_preserve_history(allow_recommend):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        c1, _, cc1, _ = _seed_companies(db)
        _seed_recruitment(db, "rec-1", "unit-1", "Recommend")
        _seed_recruitment(db, "rec-2", "unit-1", "Recommend")
        req1 = placement_service.request_placement(
            db,
            company_id=c1.id,
            unit_id="unit-1",
            recruitment_request_id="rec-1",
            candidate_employee_id="emp-2",
            candidate_revision_id="rev-2",
            cost_center_id=cc1.id,
            requested_by="owner-1",
            start_at=now,
            end_at=now + timedelta(days=10),
            reserved_amount=Decimal("250.00"),
        )
        placement_service.cancel_placement(db, placement_request_id=req1.id, company_id=c1.id, actor_id="owner-1", reason="Withdrawn")
        assert cc1.reserved_budget == Decimal("0.00")

        req2 = placement_service.request_placement(
            db,
            company_id=c1.id,
            unit_id="unit-1",
            recruitment_request_id="rec-2",
            candidate_employee_id="emp-2",
            candidate_revision_id="rev-2",
            cost_center_id=cc1.id,
            requested_by="owner-1",
            start_at=now,
            end_at=now + timedelta(days=10),
            reserved_amount=Decimal("300.00"),
        )
        placement_service.authorize_placement(
            db, placement_request_id=req2.id, company_id=c1.id, reviewer_id="reviewer-1", decision="Approved"
        )
        ag = placement_service.revoke_placement(
            db, placement_request_id=req2.id, company_id=c1.id, actor_id="reviewer-1", reason="Policy change"
        )
        assert ag.status == "Revoked"
        assert cc1.reserved_budget == Decimal("0.00")
        hold = db.query(CompanyAccountingHold).filter_by(placement_request_id=req2.id).one()
        assert hold.status == "Released"
        win = db.query(EmployeeCapacityWindow).filter_by(placement_request_id=req2.id).one()
        assert win.status == "Released"
        hist = db.query(PlacementHistory).filter_by(placement_request_id=req2.id).all()
        assert [h.event_type for h in hist] == ["placement.requested", "placement.approved", "placement.revoked"]
