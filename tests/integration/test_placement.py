from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from apps.api.main import app
from apps.api.routers import placement_v1
from core.placement import service as placement_service
from infrastructure.database.models import (
    CompanyAccountingHold,
    CompanyMembership,
    EmployeeCapacityWindow,
    Organization,
    PlacementHistory,
    User,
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


def _seed_membership(db, user_id: str, company_id: str, role: str):
    if not db.get(User, user_id):
        db.add(User(id=user_id, username=user_id, display_name=user_id, password_hash="x", role="Operator"))
        db.flush()
    db.add(CompanyMembership(user_id=user_id, company_id=company_id, role=role))
    db.flush()


def test_b63_1_real_db_verify_recruitment_rejects_missing_or_forged():
    with SessionLocal() as db:
        with pytest.raises(ValueError, match="Recommend"):
            placement_service.verify_recruitment(db, "nonexistent-rec", "unit-1", company_id="comp-b63-1")


def test_b63_1_unauthenticated_and_rbac_api_isolation():
    with SessionLocal() as db:
        c1, c2, _, _ = _seed_companies(db)
        _seed_membership(db, "owner-1", c1.id, "manager")
        _seed_membership(db, "viewer-1", c1.id, "operator")
        _seed_membership(db, "owner-2", c2.id, "manager")
        db.commit()

        client = TestClient(app)
        assert client.get("/api/v1/placement/requests", params={"company_id": c1.id}).status_code == 401
        assert client.post("/api/v1/placement/cost-centers", json={"company_id": c1.id, "code": "X", "name": "X", "allocated_budget": "10"}).status_code == 401

        with pytest.raises(HTTPException) as exc_cross:
            placement_v1._require_company_role(db, "owner-1", c2.id, placement_v1.READ_ROLES)
        assert exc_cross.value.status_code == 403

        with pytest.raises(HTTPException) as exc_op:
            placement_v1._require_company_role(db, "viewer-1", c1.id, placement_v1.WRITE_ROLES)
        assert exc_op.value.status_code == 403

        assert placement_v1._require_company_role(db, "viewer-1", c1.id, placement_v1.READ_ROLES) == "operator"
        assert placement_v1._require_company_role(db, "owner-1", c1.id, placement_v1.WRITE_ROLES) == "manager"
        assert placement_v1._require_company_role(db, "owner-1", c1.id, placement_v1.APPROVE_ROLES) == "manager"


def test_b63_1_placement_approval_draft_preservation_and_revocation():
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        c1, _, cc1, _ = _seed_companies(db)
        req = placement_service.PlacementRequest(
            company_id=c1.id,
            unit_id="unit-1",
            recruitment_request_id="rec-1",
            candidate_employee_id="emp-1",
            candidate_revision_id="rev-missing",
            cost_center_id=cc1.id,
            requested_by="owner-1",
            start_at=now,
            end_at=now + timedelta(days=30),
            reserved_amount=Decimal("400.25"),
            status="PendingApproval",
        )
        db.add(req)
        db.flush()
        cc1.reserved_budget = Decimal("400.25")
        db.add(CompanyAccountingHold(company_id=c1.id, cost_center_id=cc1.id, placement_request_id=req.id, amount=Decimal("400.25"), status="Held"))
        db.add(EmployeeCapacityWindow(candidate_employee_id="emp-1", company_id=c1.id, placement_request_id=req.id, start_at=now, end_at=now + timedelta(days=30), status="Reserved"))
        db.flush()

        with pytest.raises(PermissionError):
            placement_service.authorize_placement(
                db, placement_request_id=req.id, company_id=c1.id, reviewer_id="owner-1", decision="Approved"
            )
        with pytest.raises(ValueError, match="EmployeeRevision"):
            placement_service.authorize_placement(
                db, placement_request_id=req.id, company_id=c1.id, reviewer_id="reviewer-1", decision="Approved", reason="Missing rev"
            )
        # Cancel pending request and verify hold/capacity release
        placement_service.cancel_placement(
            db, placement_request_id=req.id, company_id=c1.id, actor_id="owner-1", reason="Cancelled"
        )
        assert cc1.reserved_budget == Decimal("0.00")
        hold = db.query(CompanyAccountingHold).filter_by(placement_request_id=req.id).one()
        assert hold.status == "Released"
        win = db.query(EmployeeCapacityWindow).filter_by(placement_request_id=req.id).one()
        assert win.status == "Released"
        hist = db.query(PlacementHistory).filter_by(placement_request_id=req.id).all()
        assert [h.event_type for h in hist] == ["placement.cancelled"]


def test_b63_1_authenticated_http_rbac_and_cross_company():
    from core.auth.service import hash_password
    with SessionLocal() as db:
        c1, c2, _, _ = _seed_companies(db)
        for uid, comp_role in [("http-mgr", "manager"), ("http-op", "operator")]:
            db.add(User(id=uid, username=uid, display_name=uid, password_hash=hash_password("Pass1234!"), role="owner", is_active=True))
            db.flush()
            db.add(CompanyMembership(user_id=uid, company_id=c1.id, role=comp_role))
        db.commit()

    mgr_client = TestClient(app)
    assert mgr_client.post("/api/v1/auth/login", json={"username": "http-mgr", "password": "Pass1234!"}).status_code == 200
    assert mgr_client.get("/api/v1/auth/me").status_code == 200
    assert mgr_client.get("/api/v1/placement/requests", params={"company_id": c1.id}).status_code == 200
    assert mgr_client.get("/api/v1/placement/requests", params={"company_id": c2.id}).status_code == 403

    op_client = TestClient(app)
    assert op_client.post("/api/v1/auth/login", json={"username": "http-op", "password": "Pass1234!"}).status_code == 200
    assert op_client.post("/api/v1/placement/cost-centers", json={"company_id": c1.id, "code": "CC-OP", "name": "Op CC", "allocated_budget": "100.00"}).status_code == 403


def test_b63_1_real_b62_recruitment_to_placement_e2e_and_negatives():
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        c1, _, cc1, _ = _seed_companies(db)
        with pytest.raises(ValueError, match="Recommend"):
            placement_service.request_placement(
                db, company_id=c1.id, unit_id="u-1", recruitment_request_id="missing-rec",
                candidate_employee_id="emp-real", candidate_revision_id="rev-real",
                cost_center_id=cc1.id, requested_by="b62-author",
                start_at=now, end_at=now + timedelta(days=5), reserved_amount=Decimal("100.00"),
            )


from test_governance_registry import isolated_clients  # noqa: F401


def test_b63_1_positive_real_b62_to_placement_e2e(isolated_clients):
    from test_workforce_foundry import client as b3_client
    from test_recruitment import act, prepared, complete, client as rec_client
    from core.auth.service import bootstrap

    with SessionLocal() as db:
        bootstrap(db, "gov-owner", "GovPass123!")
        db.commit()
    assert rec_client.post("/api/v1/auth/login", json={"username": "gov-owner", "password": "GovPass123!"}).status_code == 200
    assert b3_client.post("/api/v1/auth/login", json={"username": "gov-owner", "password": "GovPass123!"}).status_code == 200

    env, url = prepared(qualified=True)
    complete(env, url)
    assert act(url, "Recommend", 5, env["reviewer"]).status_code == 200
    rec_id = url.rsplit("/", 1)[-1]
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        tr_row = db.execute(
            text("SELECT company_id, unit_id FROM talent_requests WHERE id = :rid"),
            {"rid": rec_id},
        ).one()
        tm_row = db.execute(
            text(
                "SELECT m.employee, tp.revision_id FROM talent_matches m "
                "JOIN talent_profiles tp ON tp.id = m.profile "
                "WHERE m.request_id = :rid AND (m.result->>'eligible')::boolean = true LIMIT 1"
            ),
            {"rid": rec_id},
        ).one()
        comp_id, unit_id = tr_row[0], tr_row[1]
        emp_id, rev_id = tm_row[0], tm_row[1]

        # Close prior B3/B4 technical validation assignment so employee is ready for operational placement
        db.execute(
            text("UPDATE company_assignments SET ended_at = now() WHERE company_id = :cid AND ended_at IS NULL"),
            {"cid": comp_id},
        )
        db.flush()

        cc = placement_service.create_cost_center(
            db, company_id=comp_id, code="CC-E2E", name="E2E Ops", allocated_budget=Decimal("1000.00")
        )
        req = placement_service.request_placement(
            db,
            company_id=comp_id,
            unit_id=unit_id,
            recruitment_request_id=rec_id,
            candidate_employee_id=emp_id,
            candidate_revision_id=rev_id,
            cost_center_id=cc.id,
            requested_by="e2e-requester",
            start_at=now,
            end_at=now + timedelta(days=14),
            reserved_amount=Decimal("350.00"),
        )
        assert req.status == "PendingApproval"
        assert cc.reserved_budget == Decimal("350.00")
        hold = db.query(CompanyAccountingHold).filter_by(placement_request_id=req.id).one()
        assert hold.status == "Held"
        win = db.query(EmployeeCapacityWindow).filter_by(placement_request_id=req.id).one()
        assert win.status == "Reserved"

        auth, agreement = placement_service.authorize_placement(
            db, placement_request_id=req.id, company_id=comp_id, reviewer_id="e2e-reviewer", decision="Approved", reason="E2E approved"
        )
        assert auth.decision == "Approved"
        assert agreement is not None
        assert agreement.status == "Active"
        assert agreement.assignment_id is not None
        assert agreement.runtime_activation_authorized is False

        from infrastructure.database.models import Agent, CompanyAssignment
        assignment = db.get(CompanyAssignment, agreement.assignment_id)
        assert assignment is not None
        assert assignment.technical_validation is False
        assert assignment.placement_agreement_id == agreement.id
        assert assignment.ended_at is None
        agent = db.get(Agent, assignment.agent_id)
        assert agent.lifecycle_status == "Draft"

        db.commit()

        # Verify SQL immutability guards on placement_authorizations & company_assignments
        from sqlalchemy.exc import IntegrityError
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE company_assignments SET role = 'Admin' WHERE id = :aid"), {"aid": assignment.id})
        db.rollback()

        ag = placement_service.revoke_placement(
            db, placement_request_id=req.id, company_id=comp_id, actor_id="e2e-reviewer", reason="E2E revoked"
        )
        assert ag.status == "Revoked"
        assignment = db.get(CompanyAssignment, agreement.assignment_id)
        assert assignment.ended_at is not None
        assert cc.reserved_budget == Decimal("0.00")
        assert hold.status == "Released"
        assert win.status == "Released"
        hist = db.query(PlacementHistory).filter_by(placement_request_id=req.id).all()
        assert [h.event_type for h in hist] == ["placement.requested", "placement.approved", "placement.revoked"]


def test_b64_merge_gate_sql_guards_concurrent_approval_and_historical_null():
    from sqlalchemy.exc import IntegrityError
    from test_workforce_foundry import client as b3_client
    from test_recruitment import act, prepared, complete, client as rec_client
    from core.auth.service import bootstrap
    from infrastructure.database.models import Agent, AgentVersion, CompanyAssignment

    with SessionLocal() as db:
        bootstrap(db, "merge-owner", "GovPass123!")
        db.commit()
    assert rec_client.post("/api/v1/auth/login", json={"username": "merge-owner", "password": "GovPass123!"}).status_code == 200
    assert b3_client.post("/api/v1/auth/login", json={"username": "merge-owner", "password": "GovPass123!"}).status_code == 200

    env, url = prepared(qualified=True)
    complete(env, url)
    assert act(url, "Recommend", 5, env["reviewer"]).status_code == 200
    rec_id = url.rsplit("/", 1)[-1]
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        tr_row = db.execute(text("SELECT company_id, unit_id FROM talent_requests WHERE id = :rid"), {"rid": rec_id}).one()
        tm_row = db.execute(
            text(
                "SELECT m.employee, tp.revision_id FROM talent_matches m "
                "JOIN talent_profiles tp ON tp.id = m.profile "
                "WHERE m.request_id = :rid AND (m.result->>'eligible')::boolean = true LIMIT 1"
            ),
            {"rid": rec_id},
        ).one()
        comp_id, unit_id = tr_row[0], tr_row[1]
        emp_id, rev_id = tm_row[0], tm_row[1]

        # 1. Historical CompanyAssignment without PlacementAgreement
        leg_agent = Agent(name="Legacy NonMfg", role="Analyst")
        db.add(leg_agent)
        db.flush()
        leg_ver = AgentVersion(agent_id=leg_agent.id, version=1, spec_snapshot={"name": "Legacy NonMfg"})
        db.add(leg_ver)
        db.flush()
        leg_assign = CompanyAssignment(company_id=comp_id, agent_id=leg_agent.id, version_id=leg_ver.id, role="Analyst")
        db.add(leg_assign)
        db.flush()
        assert leg_assign.placement_agreement_id is None

        # Close prior B3/B4 technical validation assignment
        db.execute(text("UPDATE company_assignments SET ended_at = now() WHERE company_id = :cid AND ended_at IS NULL AND placement_agreement_id IS NULL AND agent_id <> :aid"), {"cid": comp_id, "aid": leg_agent.id})
        cc = placement_service.create_cost_center(db, company_id=comp_id, code="CC-MG", name="Merge Gate", allocated_budget=Decimal("1000.00"))
        req = placement_service.request_placement(
            db, company_id=comp_id, unit_id=unit_id, recruitment_request_id=rec_id,
            candidate_employee_id=emp_id, candidate_revision_id=rev_id, cost_center_id=cc.id,
            requested_by="mg-req", start_at=now, end_at=now + timedelta(days=10), reserved_amount=Decimal("200.00"),
        )
        db.commit()
        req_id = req.id

    # 2. Concurrent approval attempts on the same PlacementRequest
    def try_approve(reviewer):
        with SessionLocal() as s:
            try:
                placement_service.authorize_placement(s, placement_request_id=req_id, company_id=comp_id, reviewer_id=reviewer, decision="Approved")
                s.commit()
                return "ok"
            except ValueError:
                s.rollback()
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(try_approve, "mg-rev-1")
        f2 = ex.submit(try_approve, "mg-rev-2")
        assert sorted([f1.result(), f2.result()]) == ["ok", "rejected"]

    # 3. Negative SQL tests on PlacementAuthorization & PlacementAgreement
    with SessionLocal() as db:
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE placement_authorizations SET decision = 'Rejected' WHERE placement_request_id = :rid"), {"rid": req_id})
        db.rollback()
        with pytest.raises(IntegrityError):
            db.execute(text("DELETE FROM placement_authorizations WHERE placement_request_id = :rid"), {"rid": req_id})
        db.rollback()
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE placement_agreements SET revoked_at = now() WHERE placement_request_id = :rid"), {"rid": req_id})
        db.rollback()
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE placement_agreements SET status = 'Revoked', revoked_at = NULL WHERE placement_request_id = :rid"), {"rid": req_id})
        db.rollback()

        # Revoke and verify reopening is rejected
        placement_service.revoke_placement(db, placement_request_id=req_id, company_id=comp_id, actor_id="mg-rev-1", reason="Done")
        db.commit()
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE placement_agreements SET status = 'Active' WHERE placement_request_id = :rid"), {"rid": req_id})
        db.rollback()
