from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from core.placement import lifecycle, service as placement_service
from infrastructure.database.models import (
    CompanyAccountingHold,
    CompanyAssignment,
    EmployeeCapacityWindow,
    EmployeeLifecycleEvent,
)
from infrastructure.database.session import SessionLocal


from test_governance_registry import isolated_clients  # noqa: F401


def test_b65_controlled_lifecycle_activation_suspension_reactivation_completion(isolated_clients):
    from test_workforce_foundry import client as b3_client
    from test_recruitment import act, prepared, complete, client as rec_client
    from core.auth.service import bootstrap

    with SessionLocal() as db:
        bootstrap(db, "b65-owner", "GovPass123!")
        db.commit()
    assert rec_client.post("/api/v1/auth/login", json={"username": "b65-owner", "password": "GovPass123!"}).status_code == 200
    assert b3_client.post("/api/v1/auth/login", json={"username": "b65-owner", "password": "GovPass123!"}).status_code == 200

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

        db.execute(text("UPDATE company_assignments SET ended_at = now() WHERE company_id = :cid AND ended_at IS NULL"), {"cid": comp_id})
        cc = placement_service.create_cost_center(db, company_id=comp_id, code="CC-B65", name="B65 Ops", allocated_budget=Decimal("1000.00"))
        req = placement_service.request_placement(
            db, company_id=comp_id, unit_id=unit_id, recruitment_request_id=rec_id,
            candidate_employee_id=emp_id, candidate_revision_id=rev_id, cost_center_id=cc.id,
            requested_by="b65-req", start_at=now, end_at=now + timedelta(days=10), reserved_amount=Decimal("200.00"),
        )
        _, ag = placement_service.authorize_placement(
            db, placement_request_id=req.id, company_id=comp_id, reviewer_id="b65-rev", decision="Approved"
        )
        db.commit()
        ag_id = ag.id
        assign_id = ag.assignment_id

        # 1. Direct SQL bypass of runtime_activation_authorized rejected
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE placement_agreements SET runtime_activation_authorized = true WHERE id = :aid"), {"aid": ag_id})
        db.rollback()

        # 2. Self-approval for activation rejected
        with pytest.raises(PermissionError):
            lifecycle.activate_placement(db, placement_agreement_id=ag_id, company_id=comp_id, requested_by="u1", approved_by="u1")

        # 3. Independent activation succeeds
        ag = lifecycle.activate_placement(db, placement_agreement_id=ag_id, company_id=comp_id, requested_by="u1", approved_by="u2", reason="Go live")
        assert ag.runtime_activation_authorized is True
        assert lifecycle.check_runtime_authorized(db, company_id=comp_id, assignment_id=assign_id) is True

        # 4. Suspension revokes runtime authorization
        ag = lifecycle.suspend_placement(db, placement_agreement_id=ag_id, company_id=comp_id, actor_id="u2", reason="Pause")
        assert ag.status == "Suspended"
        assert ag.runtime_activation_authorized is False
        assert lifecycle.check_runtime_authorized(db, company_id=comp_id, assignment_id=assign_id) is False

        # 5. Independent reactivation restores runtime authorization
        ag = lifecycle.reactivate_placement(db, placement_agreement_id=ag_id, company_id=comp_id, requested_by="u1", approved_by="u3", reason="Resume")
        assert ag.status == "Active"
        assert ag.runtime_activation_authorized is True

        # 6. Completion ends assignment, releases holds/capacity, and records immutable events
        ag = lifecycle.complete_placement(db, placement_agreement_id=ag_id, company_id=comp_id, actor_id="u2", reason="Finished")
        assert ag.status == "Completed"
        assert ag.runtime_activation_authorized is False
        assert db.get(CompanyAssignment, assign_id).ended_at is not None
        assert db.query(CompanyAccountingHold).filter_by(placement_request_id=req.id).one().status == "Released"
        assert db.query(EmployeeCapacityWindow).filter_by(placement_request_id=req.id).one().status == "Released"
        events = db.query(EmployeeLifecycleEvent).filter_by(placement_agreement_id=ag_id).order_by(EmployeeLifecycleEvent.created_at.asc()).all()
        assert [e.event_type for e in events] == ["lifecycle.activated", "lifecycle.suspended", "lifecycle.reactivated", "lifecycle.completed"]


def test_b65_runtime_execute_task_fail_closed_for_manufactured_employee():
    from types import SimpleNamespace
    from core.agents.runtime import RuntimeDenied, execute_task
    from infrastructure.database.models import Agent, AgentVersion, Organization, Task, VirtualCompany

    with SessionLocal() as db:
        org = Organization(id="org-rt-1", name="RT Org")
        db.add(org)
        db.flush()
        comp = VirtualCompany(id="comp-rt-1", name="RT Corp", organization_id=org.id, status="Active")
        db.add(comp)
        mfg_agent = Agent(id="mfg-rt-1", name="Mfg RT", role="Analyst", lifecycle_status="Draft", status="Draft", manufactured=True)
        db.add(mfg_agent)
        db.flush()
        ver = AgentVersion(id="ver-rt-1", agent_id=mfg_agent.id, version=1, spec_snapshot={"name": "Mfg RT"})
        db.add(ver)
        db.flush()

        now = datetime.now(timezone.utc)
        # 1. foundry_task_guard() blocks operational Task INSERT for manufactured employee at DB level
        t_no_ctx = Task(
            id="t-rt-1", agent_id=mfg_agent.id, title="Op", objective="Op",
            status="Running", lease_token="tok-1", lease_generation=1, lease_expires_at=now + timedelta(hours=1),
        )
        db.add(t_no_ctx)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


def test_b65_suspension_revokes_runtime_authorization_check():
    from infrastructure.database.models import Organization, PlacementAgreement, PlacementRequest, VirtualCompany

    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        org = Organization(id="org-susp-1", name="Susp Org")
        db.add(org)
        db.flush()
        comp = VirtualCompany(id="comp-susp-1", name="Susp Corp", organization_id=org.id, status="Active")
        db.add(comp)
        db.flush()
        from core.placement import service as ps
        cc = ps.create_cost_center(db, company_id=comp.id, code="CC-S", name="Susp CC", allocated_budget=Decimal("100.00"))
        req = PlacementRequest(
            company_id=comp.id, unit_id="u-s", recruitment_request_id="rec-s",
            candidate_employee_id="emp-s", candidate_revision_id="rev-s", cost_center_id=cc.id,
            requested_by="req-s", start_at=now, end_at=now + timedelta(days=5),
            reserved_amount=Decimal("50.00"), status="Approved",
        )
        db.add(req)
        db.flush()
        ag = PlacementAgreement(
            placement_request_id=req.id, company_id=comp.id, candidate_employee_id="emp-s",
            assignment_id="assign-s", status="Active", runtime_activation_authorized=False,
        )
        db.add(ag)
        db.commit()

        ag = lifecycle.activate_placement(db, placement_agreement_id=ag.id, company_id=comp.id, requested_by="req-s", approved_by="app-s")
        assert lifecycle.check_runtime_authorized(db, company_id=comp.id, assignment_id="assign-s") is True

        ag = lifecycle.suspend_placement(db, placement_agreement_id=ag.id, company_id=comp.id, actor_id="app-s", reason="Suspended")
        assert ag.runtime_activation_authorized is False
        assert lifecycle.check_runtime_authorized(db, company_id=comp.id, assignment_id="assign-s") is False
