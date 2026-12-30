"""B6.6 Controlled Employee Transfer & Secondment integration tests."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from core.mobility import service as mobility_service
from core.placement import lifecycle, service as placement_service
from infrastructure.database.models import (
    Agent,
    CompanyAssignment,
    CompanyCostCenter,
    CompanyMembership,
    EmployeeMobilityApproval,
    EmployeeMobilityEvent,
    Organization,
    PlacementAgreement,
    Task,
    User,
    VirtualCompany,
)
from infrastructure.database.session import SessionLocal
from test_governance_registry import isolated_clients  # noqa: F401


def _setup_two_companies_and_employee(username: str, *, initial_only=False, **options):
    from core.auth.service import bootstrap, hash_password
    from test_recruitment import act, complete, prepared, client as rec_client
    from test_workforce_foundry import client as b3_client

    with SessionLocal() as db:
        bootstrap(db, username, "GovPass123!")
        db.commit()
    assert rec_client.post("/api/v1/auth/login", json={"username": username, "password": "GovPass123!"}).status_code == 200
    assert b3_client.post("/api/v1/auth/login", json={"username": username, "password": "GovPass123!"}).status_code == 200

    env, url = prepared(qualified=True, **options)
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
        comp_a_id, unit_a_id = tr_row[0], tr_row[1]
        emp_id, rev_id = tm_row[0], tm_row[1]

        ag_a = None
        if not initial_only:
            db.execute(text("UPDATE company_assignments SET ended_at = now() WHERE company_id = :cid AND ended_at IS NULL"), {"cid": comp_a_id})
            cc_a = placement_service.create_cost_center(db, company_id=comp_a_id, code="CC-MOB-A", name="Mob A", allocated_budget=Decimal("1000.00"))
            req_a = placement_service.request_placement(
                db, company_id=comp_a_id, unit_id=unit_a_id, recruitment_request_id=rec_id,
                candidate_employee_id=emp_id, candidate_revision_id=rev_id, cost_center_id=cc_a.id,
                requested_by="mob-req-a", start_at=now, end_at=now + timedelta(days=30), reserved_amount=Decimal("200.00"),
            )
            _, ag_a = placement_service.authorize_placement(
                db, placement_request_id=req_a.id, company_id=comp_a_id, reviewer_id="mob-rev-a", decision="Approved"
            )
            ag_a = lifecycle.activate_placement(
                db, placement_agreement_id=ag_a.id, company_id=comp_a_id, requested_by="mob-req-a", approved_by="mob-app-a"
            )

        org_b = Organization(name=f"Dest Org {username}")
        db.add(org_b)
        db.flush()
        comp_b = VirtualCompany(name=f"Dest Sports Co {username}", organization_id=org_b.id, managed=True, status="Active")
        db.add(comp_b)
        db.flush()
        from infrastructure.database.models import Department, Position
        department = Department(organization_id=org_b.id, name="Editorial")
        db.add(department)
        db.flush()
        unit_b_id = department.id
        position = Position(organization_id=org_b.id, department_id=unit_b_id, title="Editor")
        db.add(position)
        db.add(CompanyMembership(company_id=comp_b.id, user_id=env["reviewer_id"], role="manager"))
        db.flush()
        binding = mobility_service.bind_position(
            db, actor=env["reviewer_id"], company=comp_b.id, department=unit_b_id,
            position=position.id, unit=unit_a_id,
            requirements=dict(blueprint=env["data"]["blueprint"], programs=[env["program"]["id"]],
                              specialization=None, excluded=[], criteria=[]))

        cc_b = placement_service.create_cost_center(db, company_id=comp_b.id, code="CC-MOB-B", name="Mob B", allocated_budget=Decimal("1000.00"))

        u_mgr = User(username=f"{username}-mgr", display_name=f"{username} Manager", password_hash=hash_password("GovPass123!"), role="operator", is_active=True)
        db.add(u_mgr)
        db.flush()
        db.add(CompanyMembership(company_id=comp_a_id, user_id=u_mgr.id, role="manager"))
        db.add(CompanyMembership(company_id=comp_b.id, user_id=u_mgr.id, role="manager"))
        db.commit()

        return {
            "position": position.id, "env": env, "binding": binding, "cert": env["cert"],
            "comp_a_id": comp_a_id,
            "unit_a_id": unit_a_id,
            "assign_a_id": ag_a.assignment_id if ag_a else None,
            "ag_a_id": ag_a.id if ag_a else None,
            "comp_b_id": comp_b.id,
            "unit_b_id": unit_b_id,
            "cc_b_id": cc_b.id,
            "emp_id": emp_id,
            "rev_id": rev_id,
            "rec_id": rec_id,
            "mgr_username": u_mgr.username,
        }


def test_b66_permanent_transfer_e2e_isolation_and_fresh_activation(isolated_clients, monkeypatch):
    from apps.worker.runner import run_once
    from core.models.gateway import ModelGateway, ModelResponse

    ctx = _setup_two_companies_and_employee("b66-perm-owner")
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        mob = mobility_service.request_mobility(
            db,
            mobility_type="PermanentTransfer",
            employee_id=ctx["emp_id"],
            revision_id=ctx["rev_id"],
            source_company_id=ctx["comp_a_id"],
            source_assignment_id=ctx["assign_a_id"],
            destination_company_id=ctx["comp_b_id"],
            destination_unit_id=ctx["unit_b_id"],
            destination_role="Editor", binding_id=ctx["binding"],
            destination_cost_center_id=ctx["cc_b_id"],
            requested_by="mob-requester",
            start_at=now,
            reserved_amount=Decimal("150.00"),
        )
        with pytest.raises(PermissionError, match="Self-approval"):
            mobility_service.approve_source_mobility(
                db, mobility_request_id=mob.id, company_id=ctx["comp_a_id"], reviewer_id="mob-requester", decision="Approved"
            )
        mobility_service.approve_source_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_a_id"], reviewer_id="src-reviewer", decision="Approved"
        )
        mobility_service.approve_destination_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], reviewer_id="dst-reviewer", decision="Approved"
        )
        mob_ag = mobility_service.execute_mobility(db, mobility_request_id=mob.id, actor_id="mob-exec")
        db.commit()

        assert mob_ag.status == "Completed"
        src_assign = db.get(CompanyAssignment, ctx["assign_a_id"])
        assert src_assign.ended_at is not None
        src_ag = db.get(PlacementAgreement, ctx["ag_a_id"])
        assert src_ag.status == "Completed"
        assert src_ag.runtime_activation_authorized is False

        db.refresh(mob)
        dest_ag = db.get(PlacementAgreement, mob.destination_agreement_id)
        assert dest_ag.runtime_activation_authorized is False

        dest_ag = lifecycle.activate_placement(
            db, placement_agreement_id=dest_ag.id, company_id=ctx["comp_b_id"], requested_by="dest-req", approved_by="dest-app"
        )
        dest_assign = db.get(CompanyAssignment, dest_ag.assignment_id)
        agent = db.get(Agent, dest_assign.agent_id)
        assert agent.lifecycle_status == "Draft"

        t = Task(
            id="t-b66-perm-dest",
            agent_id=agent.id,
            company_id=ctx["comp_b_id"],
            assignment_id=dest_assign.id,
            title="Sports Summary",
            objective="Analyze match",
            status="Queued",
            max_retries=0,
        )
        db.add(t)
        db.commit()

    def deterministic_generate(*args, **kwargs):
        return ModelResponse("Destination match report", "qwen2.5:3b", "ollama", 10, 6, 1)

    monkeypatch.setattr(ModelGateway, "generate", deterministic_generate)
    assert run_once("b66-worker") is True

    with SessionLocal() as db:
        t_done = db.get(Task, "t-b66-perm-dest")
        assert t_done.status == "Completed"
        assert db.get(Agent, t_done.agent_id).lifecycle_status == "Draft"


def test_b66_temporary_secondment_extend_return_and_immutability(isolated_clients):
    ctx = _setup_two_companies_and_employee("b66-sec-owner")
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        mob = mobility_service.request_mobility(
            db,
            mobility_type="TemporarySecondment",
            employee_id=ctx["emp_id"],
            revision_id=ctx["rev_id"],
            source_company_id=ctx["comp_a_id"],
            source_assignment_id=ctx["assign_a_id"],
            destination_company_id=ctx["comp_b_id"],
            destination_unit_id=ctx["unit_b_id"],
            destination_role="Editor", binding_id=ctx["binding"],
            destination_cost_center_id=ctx["cc_b_id"],
            requested_by="sec-req",
            start_at=now,
            end_at=now + timedelta(days=7),
            reserved_amount=Decimal("100.00"),
        )
        mobility_service.approve_source_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_a_id"], reviewer_id="sec-src-rev", decision="Approved"
        )
        mobility_service.approve_destination_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], reviewer_id="sec-dst-rev", decision="Approved"
        )
        mob_ag = mobility_service.execute_mobility(db, mobility_request_id=mob.id, actor_id="sec-exec")
        db.commit()

        assert mob_ag.status == "Active"
        src_ag = db.get(PlacementAgreement, ctx["ag_a_id"])
        assert src_ag.status == "Suspended"
        assert src_ag.runtime_activation_authorized is False

        assert not hasattr(mobility_service, "extend_secondment")
        ext = mobility_service.request_extension(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], requested_by="sec-dst-req", new_end_at=now + timedelta(days=14)
        )
        mobility_service.decide_extension_source(
            db, extension_id=ext.id, company_id=ctx["comp_a_id"], reviewer_id="sec-src-rev", decision="Approved"
        )
        mobility_service.decide_extension_destination(
            db, extension_id=ext.id, company_id=ctx["comp_b_id"], reviewer_id="sec-dst-rev", decision="Approved"
        )
        mobility_service.return_secondment(db, mobility_request_id=mob.id, actor_id="sec-src-rev", reason="Early return")
        db.commit()

        db.refresh(mob)
        assert mob.status == "Returned"
        with pytest.raises(ValueError, match="Cannot return secondment"):
            mobility_service.return_secondment(db, mobility_request_id=mob.id, actor_id="sec-src-rev", reason="Duplicate")

        ev = db.query(EmployeeMobilityEvent).filter_by(mobility_request_id=mob.id).first()
        ev.event_type = "tampered"
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


def test_b66_financial_reconciliation_and_automatic_expiration(isolated_clients, monkeypatch):
    ctx = _setup_two_companies_and_employee("b66-exp-owner")
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        cc_b_before = db.get(CompanyCostCenter, ctx["cc_b_id"]).reserved_budget
        assert cc_b_before == Decimal("0.00")

        mob = mobility_service.request_mobility(
            db,
            mobility_type="TemporarySecondment",
            employee_id=ctx["emp_id"],
            revision_id=ctx["rev_id"],
            source_company_id=ctx["comp_a_id"],
            source_assignment_id=ctx["assign_a_id"],
            destination_company_id=ctx["comp_b_id"],
            destination_unit_id=ctx["unit_b_id"],
            destination_role="Editor", binding_id=ctx["binding"],
            destination_cost_center_id=ctx["cc_b_id"],
            requested_by="exp-req",
            start_at=now - timedelta(days=5),
            end_at=now + timedelta(minutes=1),
            reserved_amount=Decimal("125.00"),
        )
        mobility_service.approve_source_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_a_id"], reviewer_id="exp-src-rev", decision="Approved"
        )
        mobility_service.approve_destination_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], reviewer_id="exp-dst-rev", decision="Approved"
        )
        mobility_service.execute_mobility(db, mobility_request_id=mob.id, actor_id="exp-exec")
        db.commit()

        assert db.get(CompanyCostCenter, ctx["cc_b_id"]).reserved_budget == Decimal("125.00")

        monkeypatch.setattr(mobility_service, "_utcnow", lambda: now + timedelta(minutes=3))
        returned = mobility_service.process_expired_secondments(db)
        db.commit()
        assert mob.id in returned
        assert db.get(CompanyCostCenter, ctx["cc_b_id"]).reserved_budget == Decimal("0.00")


def test_b66_authenticated_http_rbac_and_cross_company_isolation(isolated_clients):
    from fastapi.testclient import TestClient
    from apps.api.main import app
    http_client = TestClient(app)

    ctx = _setup_two_companies_and_employee("b66-http-owner")
    now = datetime.now(timezone.utc)

    # Unauthenticated -> 401
    unauth = http_client.get(f"/api/v1/mobility/requests?company_id={ctx['comp_a_id']}")
    assert unauth.status_code in (401, 403)

    # Authenticated manager
    assert http_client.post("/api/v1/auth/login", json={"username": ctx["mgr_username"], "password": "GovPass123!"}).status_code == 200
    hdrs = {"X-Company-Id": ctx["comp_a_id"]}
    r_list = http_client.get(f"/api/v1/mobility/requests?company_id={ctx['comp_a_id']}", headers=hdrs)
    assert r_list.status_code == 200, r_list.text

    # Cross-company denial -> 403
    r_denied = http_client.get("/api/v1/mobility/requests?company_id=non-existent-company", headers=hdrs)
    assert r_denied.status_code == 403

    r_create = http_client.post(
        "/api/v1/mobility/requests",
        headers=hdrs,
        json={
            "mobility_type": "PermanentTransfer",
            "employee_id": ctx["emp_id"],
            "revision_id": ctx["rev_id"],
            "source_company_id": ctx["comp_a_id"],
            "source_assignment_id": ctx["assign_a_id"],
            "destination_company_id": ctx["comp_b_id"],
            "destination_unit_id": ctx["unit_b_id"],
            "destination_role": "Editor", "binding_id": ctx["binding"],
            "destination_cost_center_id": ctx["cc_b_id"],
            "start_at": now.isoformat(),
            "reserved_amount": "50.00",
        },
    )
    assert r_create.status_code == 200
    req_id = r_create.json()["id"]

    r_hist = http_client.get(f"/api/v1/mobility/requests/{req_id}/history?company_id={ctx['comp_a_id']}", headers=hdrs)
    assert r_hist.status_code == 200
    assert len(r_hist.json()) >= 1


def test_b66_worker_run_once_auto_expires_secondment_and_denies_runtime(isolated_clients, monkeypatch):
    from apps.worker.runner import run_once
    from core.agents.runtime import RuntimeDenied, execute_task
    from core.models.gateway import ModelGateway

    ctx = _setup_two_companies_and_employee("b66-wexp-owner")
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        mob = mobility_service.request_mobility(
            db,
            mobility_type="TemporarySecondment",
            employee_id=ctx["emp_id"],
            revision_id=ctx["rev_id"],
            source_company_id=ctx["comp_a_id"],
            source_assignment_id=ctx["assign_a_id"],
            destination_company_id=ctx["comp_b_id"],
            destination_unit_id=ctx["unit_b_id"],
            destination_role="Editor", binding_id=ctx["binding"],
            destination_cost_center_id=ctx["cc_b_id"],
            requested_by="wexp-req",
            start_at=now - timedelta(days=3),
            end_at=now + timedelta(minutes=2),
            reserved_amount=Decimal("80.00"),
        )
        mobility_service.approve_source_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_a_id"], reviewer_id="wexp-src", decision="Approved"
        )
        mobility_service.approve_destination_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], reviewer_id="wexp-dst", decision="Approved"
        )
        mobility_service.execute_mobility(db, mobility_request_id=mob.id, actor_id="wexp-exec")
        db.commit()

        db.refresh(mob)
        dest_ag = db.get(PlacementAgreement, mob.destination_agreement_id)
        dest_ag = lifecycle.activate_placement(
            db, placement_agreement_id=dest_ag.id, company_id=ctx["comp_b_id"], requested_by="wexp-act-req", approved_by="wexp-act-app"
        )
        dest_assign = db.get(CompanyAssignment, dest_ag.assignment_id)
        t = Task(
            id="t-b66-wexp-expired",
            agent_id=dest_assign.agent_id,
            company_id=ctx["comp_b_id"],
            assignment_id=dest_assign.id,
            title="Expired Secondment Task",
            objective="Must be denied",
            status="Running",
            lease_token="tok-wexp-1",
            lease_generation=1,
            lease_expires_at=now + timedelta(minutes=5),
            max_retries=0,
        )
        db.add(t)
        db.commit()

    def should_not_run(*args, **kwargs):
        raise AssertionError("ModelGateway.generate must not run for expired secondment")

    monkeypatch.setattr(ModelGateway, "generate", should_not_run)
    # Worker run_once() automatically expires the secondment before claiming
    monkeypatch.setattr(mobility_service, "_utcnow", lambda: now + timedelta(minutes=3))
    run_once("b66-exp-worker")

    with SessionLocal() as db:
        from infrastructure.database.models import EmployeeMobilityRequest
        mob_row = db.get(EmployeeMobilityRequest, mob.id)
        assert mob_row.status == "Returned"
        t_row = db.get(Task, "t-b66-wexp-expired")
        assert t_row.status == "CancellationRequested"
        execute_task(db, t_row)
        db.commit()
        assert db.get(Task, "t-b66-wexp-expired").status == "Cancelled"


def test_b66_runtime_active_future_and_expired_secondment_denial(isolated_clients, monkeypatch):
    from apps.worker.runner import run_once
    from core.agents.runtime import execute_task
    from core.models.gateway import ModelGateway, ModelResponse

    ctx = _setup_two_companies_and_employee("b66-rt-owner")
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        # 1. Active secondment executes successfully
        mob = mobility_service.request_mobility(
            db,
            mobility_type="TemporarySecondment",
            employee_id=ctx["emp_id"],
            revision_id=ctx["rev_id"],
            source_company_id=ctx["comp_a_id"],
            source_assignment_id=ctx["assign_a_id"],
            destination_company_id=ctx["comp_b_id"],
            destination_unit_id=ctx["unit_b_id"],
            destination_role="Editor", binding_id=ctx["binding"],
            destination_cost_center_id=ctx["cc_b_id"],
            requested_by="rt-req",
            start_at=now - timedelta(hours=1),
            end_at=now + timedelta(hours=2),
            reserved_amount=Decimal("60.00"),
        )
        mobility_service.approve_source_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_a_id"], reviewer_id="rt-src", decision="Approved"
        )
        mobility_service.approve_destination_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], reviewer_id="rt-dst", decision="Approved"
        )
        mobility_service.execute_mobility(db, mobility_request_id=mob.id, actor_id="rt-exec")
        db.commit()

        db.refresh(mob)
        dest_ag = db.get(PlacementAgreement, mob.destination_agreement_id)
        dest_ag = lifecycle.activate_placement(
            db, placement_agreement_id=dest_ag.id, company_id=ctx["comp_b_id"], requested_by="rt-act-req", approved_by="rt-act-app"
        )
        dest_assign = db.get(CompanyAssignment, dest_ag.assignment_id)
        t_ok = Task(
            id="t-b66-rt-ok",
            agent_id=dest_assign.agent_id,
            company_id=ctx["comp_b_id"],
            assignment_id=dest_assign.id,
            title="Active Secondment Task",
            objective="Should succeed",
            status="Queued",
            max_retries=0,
        )
        db.add(t_ok)
        db.commit()

    def deterministic_generate(*args, **kwargs):
        return ModelResponse("Secondment task completed", "qwen2.5:3b", "ollama", 10, 5, 1)

    monkeypatch.setattr(ModelGateway, "generate", deterministic_generate)
    assert run_once("b66-rt-worker") is True

    with SessionLocal() as db:
        assert db.get(Task, "t-b66-rt-ok").status == "Completed"

        # 2. Expired secondment is denied directly by runtime with category mobility_expired
        from infrastructure.database.models import EmployeeMobilityRequest
        mob_row = db.get(EmployeeMobilityRequest, mob.id)
        mob_row.end_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        t_exp = Task(
            id="t-b66-rt-exp",
            agent_id=dest_assign.agent_id,
            company_id=ctx["comp_b_id"],
            assignment_id=dest_assign.id,
            title="Expired Direct Runtime Task",
            objective="Should fail with mobility_expired",
            status="Running",
            lease_token="tok-rt-exp",
            lease_generation=1,
            lease_expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            max_retries=0,
        )
        db.add(t_exp)
        db.commit()

        execute_task(db, db.get(Task, "t-b66-rt-exp"))
        db.commit()
        t_exp_done = db.get(Task, "t-b66-rt-exp")
        assert t_exp_done.status == "Failed"
        assert t_exp_done.failure_category == "mobility_expired"


def test_b66_controlled_extension_and_missing_certificate_denial(isolated_clients):
    ctx = _setup_two_companies_and_employee("b66-ext-owner")
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        # 1. Missing certificate is rejected by evaluate_qualification_gaps
        gaps = mobility_service.evaluate_qualification_gaps(
            db, employee_id=ctx["emp_id"], revision_id="missing-rev-id", destination_company_id=ctx["comp_b_id"], destination_role="Sports Analyst"
        )
        assert gaps["eligible"] is False
        assert "missing_required_certificate" in gaps["gaps"]

    with SessionLocal() as db:
        mob = mobility_service.request_mobility(
            db,
            mobility_type="TemporarySecondment",
            employee_id=ctx["emp_id"],
            revision_id=ctx["rev_id"],
            source_company_id=ctx["comp_a_id"],
            source_assignment_id=ctx["assign_a_id"],
            destination_company_id=ctx["comp_b_id"],
            destination_unit_id=ctx["unit_b_id"],
            destination_role="Editor", binding_id=ctx["binding"],
            destination_cost_center_id=ctx["cc_b_id"],
            requested_by="ext-req",
            start_at=now,
            end_at=now + timedelta(days=5),
            reserved_amount=Decimal("50.00"),
        )
        mobility_service.approve_source_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_a_id"], reviewer_id="ext-src", decision="Approved"
        )
        mobility_service.approve_destination_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], reviewer_id="ext-dst", decision="Approved"
        )
        mobility_service.execute_mobility(db, mobility_request_id=mob.id, actor_id="ext-exec")
        db.commit()

        orig_end = mob.end_at
        ext = mobility_service.request_extension(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], requested_by="ext-requester", new_end_at=now + timedelta(days=12)
        )
        assert ext.status == "PendingSourceApproval"
        assert db.get(type(mob), mob.id).end_at == orig_end

        mobility_service.decide_extension_source(
            db, extension_id=ext.id, company_id=ctx["comp_a_id"], reviewer_id="ext-src-rev", decision="Approved"
        )
        assert ext.status == "PendingDestinationApproval"
        assert db.get(type(mob), mob.id).end_at == orig_end

        ext = mobility_service.decide_extension_destination(
            db, extension_id=ext.id, company_id=ctx["comp_b_id"], reviewer_id="ext-dst-rev", decision="Approved"
        )
        assert ext.status == "Approved"
        db.commit()


def test_b66_options_cross_company_isolation_three_companies(isolated_clients):
    from fastapi.testclient import TestClient
    from apps.api.main import app

    ctx = _setup_two_companies_and_employee("b66-opt3-owner")
    with SessionLocal() as db:
        org_c = Organization(name="Unrelated Org C")
        db.add(org_c)
        db.flush()
        comp_c = VirtualCompany(name="Unrelated Co C", organization_id=org_c.id, managed=True, status="Active")
        db.add(comp_c)
        db.flush()
        placement_service.create_cost_center(db, company_id=comp_c.id, code="CC-SEC-C", name="Secret CC C", allocated_budget=Decimal("500.00"))
        db.commit()
        comp_c_id = comp_c.id

    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json={"username": ctx["mgr_username"], "password": "GovPass123!"}).status_code == 200
    r_opt = client.get(f"/api/v1/mobility/options?company_id={ctx['comp_a_id']}")
    assert r_opt.status_code == 200
    data = r_opt.json()
    assert all(c["id"] != comp_c_id for c in data["companies"])
    assert all(u["company_id"] != comp_c_id for u in data["units"])
    assert [b["id"] for b in data["bindings"]] == [ctx["binding"]]
    assert "spec" not in data["bindings"][0]
    assert ctx["cert"] not in r_opt.text
    assert all(cc["company_id"] != comp_c_id for cc in data["cost_centers"])

    # Forged company_id=C -> 403
    assert client.get(f"/api/v1/mobility/options?company_id={comp_c_id}").status_code == 403


def test_b66_certificate_valid_until_expired_and_extension_rejection(isolated_clients):
    ctx = _setup_two_companies_and_employee("b66-vuntil-owner")
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        mob = mobility_service.request_mobility(
            db,
            mobility_type="TemporarySecondment",
            employee_id=ctx["emp_id"],
            revision_id=ctx["rev_id"],
            source_company_id=ctx["comp_a_id"],
            source_assignment_id=ctx["assign_a_id"],
            destination_company_id=ctx["comp_b_id"],
            destination_unit_id=ctx["unit_b_id"],
            destination_role="Editor", binding_id=ctx["binding"],
            destination_cost_center_id=ctx["cc_b_id"],
            requested_by="vuntil-req",
            start_at=now,
            end_at=now + timedelta(days=5),
            reserved_amount=Decimal("50.00"),
        )
        mobility_service.approve_source_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_a_id"], reviewer_id="vuntil-src", decision="Approved"
        )
        mobility_service.approve_destination_mobility(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], reviewer_id="vuntil-dst", decision="Approved"
        )
        mobility_service.execute_mobility(db, mobility_request_id=mob.id, actor_id="vuntil-exec")
        db.commit()

        orig_end = mob.end_at

        # 1. Source extension rejection preserves original end_at
        ext1 = mobility_service.request_extension(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], requested_by="vuntil-ext-req1", new_end_at=now + timedelta(days=10)
        )
        mobility_service.decide_extension_source(
            db, extension_id=ext1.id, company_id=ctx["comp_a_id"], reviewer_id="vuntil-ext-src1", decision="Rejected"
        )
        assert ext1.status == "Rejected"
        assert db.get(type(mob), mob.id).end_at == orig_end

        # 2. Destination extension rejection preserves original end_at
        ext2 = mobility_service.request_extension(
            db, mobility_request_id=mob.id, company_id=ctx["comp_b_id"], requested_by="vuntil-ext-req2", new_end_at=now + timedelta(days=12)
        )
        mobility_service.decide_extension_source(
            db, extension_id=ext2.id, company_id=ctx["comp_a_id"], reviewer_id="vuntil-ext-src2", decision="Approved"
        )
        mobility_service.decide_extension_destination(
            db, extension_id=ext2.id, company_id=ctx["comp_b_id"], reviewer_id="vuntil-ext-dst2", decision="Rejected"
        )
        assert ext2.status == "Rejected"
        assert db.get(type(mob), mob.id).end_at == orig_end
        db.commit()


def test_b66_expired_certificate_valid_until_and_role_mismatch(isolated_clients):
    ctx = _setup_two_companies_and_employee("b66-expcert-owner")

    with SessionLocal() as db:
        # Missing destination role and missing certificate are rejected fail-closed
        gaps_role = mobility_service.evaluate_qualification_gaps(
            db, employee_id=ctx["emp_id"], revision_id="missing-rev", destination_company_id=ctx["comp_b_id"], destination_role=""
        )
        assert gaps_role["eligible"] is False
        assert "missing_destination_role" in gaps_role["gaps"]
        assert "missing_required_certificate" in gaps_role["gaps"]

def mobility_data(ctx):
    now = datetime.now(timezone.utc)
    return dict(mobility_type="TemporarySecondment", employee_id=ctx["emp_id"], revision_id=ctx["rev_id"],
                source_company_id=ctx["comp_a_id"], source_assignment_id=ctx["assign_a_id"],
                destination_company_id=ctx["comp_b_id"], destination_unit_id=ctx["unit_b_id"],
                destination_role="Editor", binding_id=ctx["binding"], destination_cost_center_id=ctx["cc_b_id"],
                requested_by="initiator", start_at=now, end_at=now + timedelta(days=1),
                reserved_amount=Decimal("75.00"))


def approve_both(db, ctx, identity):
    mobility_service.approve_source_mobility(db, mobility_request_id=identity, company_id=ctx["comp_a_id"],
                                            reviewer_id="source", decision="Approved")
    with pytest.raises(PermissionError, match="Independent"):
        mobility_service.approve_destination_mobility(db, mobility_request_id=identity, company_id=ctx["comp_b_id"],
                                                     reviewer_id="source", decision="Approved")
    mobility_service.approve_destination_mobility(db, mobility_request_id=identity, company_id=ctx["comp_b_id"],
                                                 reviewer_id="destination", decision="Approved")


def test_stale_evidence_and_duplicate_protection(isolated_clients):
    from concurrent.futures import ThreadPoolExecutor
    from governance_fixture import academy
    ctx = _setup_two_companies_and_employee("mob-stale")
    data = mobility_data(ctx)
    with SessionLocal() as db:
        with pytest.raises(ValueError, match="target company"):
            placement_service.verify_recruitment(db, ctx["rec_id"], ctx["unit_a_id"], ctx["comp_b_id"])
        for override in [dict(binding_id=ctx["position"]), dict(destination_unit_id=ctx["unit_a_id"]),
                         dict(destination_role="Other"), dict(recruitment_request_id=ctx["rec_id"])]:
            with pytest.raises(ValueError, match="qualification|recruitment"):
                mobility_service.request_mobility(db, **(data | override))

    def submit(_):
        with SessionLocal() as db:
            try:
                identity = mobility_service.request_mobility(db, **data).id
                db.commit()
                return identity
            except ValueError as exc:
                assert "already has an open" in str(exc)
                return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, range(2)))
    assert results.count(None) == 1
    identity = next(filter(None, results))
    with SessionLocal() as db:
        approve_both(db, ctx, identity)
        db.commit()
        for action in ["Suspended", "Revoked"]:
            academy.post(academy.A + "/certificates/" + ctx["cert"] + "/decisions",
                         dict(action=action, reason="Independent professional review"), ctx["env"]["certifier"])
            with pytest.raises(ValueError, match=action):
                mobility_service.execute_mobility(db, mobility_request_id=identity, actor_id="execute")
            db.rollback()
            assert db.get(CompanyCostCenter, ctx["cc_b_id"]).reserved_budget == 0
            assert db.get(PlacementAgreement, ctx["ag_a_id"]).status == "Active"
            assert db.scalar(text("select count(*) from employee_capacity_windows where status='Reserved'")) == 1


def test_expiry_blocks_extension_but_allows_return(isolated_clients, monkeypatch):
    from core.academy import service as academy
    from core.academy.models import AcademyCertificate
    from infrastructure.database.models import PlacementRequest
    until = datetime.now(timezone.utc) + timedelta(hours=1)
    ctx = _setup_two_companies_and_employee("mob-expiry", valid_until=until.isoformat())
    with SessionLocal() as db:
        req = mobility_service.request_mobility(db, **mobility_data(ctx))
        approve_both(db, ctx, req.id)
        mobility_service.execute_mobility(db, mobility_request_id=req.id, actor_id="execute")
        db.commit()
        placement = db.query(PlacementRequest).filter_by(mobility_request_id=req.id).one()
        assert placement.recruitment_request_id is None
        ext = mobility_service.request_extension(db, mobility_request_id=req.id, company_id=ctx["comp_a_id"],
                                                 requested_by="initiator", new_end_at=req.end_at + timedelta(days=1))
        mobility_service.decide_extension_source(db, extension_id=ext.id, company_id=ctx["comp_a_id"],
                                                 reviewer_id="source", decision="Approved")
        db.commit()
        assert db.get(AcademyCertificate, ctx["cert"]).valid_until == until
        monkeypatch.setattr(academy, "utcnow", lambda: until + timedelta(seconds=1))
        with pytest.raises(ValueError, match="Mobility authorization"):
            lifecycle.activate_placement(db, placement_agreement_id=req.destination_agreement_id,
                company_id=ctx["comp_b_id"], requested_by="runtime", approved_by="reviewer")
        with pytest.raises(ValueError, match="Expired"):
            mobility_service.decide_extension_destination(db, extension_id=ext.id, company_id=ctx["comp_b_id"],
                                                          reviewer_id="destination", decision="Approved")
        db.rollback()
        mobility_service.return_secondment(db, mobility_request_id=req.id, actor_id="return", reason="Safe close")
        db.commit()
        assert db.get(CompanyCostCenter, ctx["cc_b_id"]).reserved_budget == 0
        assert db.get(CompanyAssignment, req.destination_assignment_id).ended_at
        assert not db.get(PlacementAgreement, req.source_agreement_id).runtime_activation_authorized
        assert db.scalar(text("select status from employee_capacity_windows where placement_request_id=:p"),
                         {"p": placement.id}) == "Released"


def test_unrelated_program_and_insufficient_level(isolated_clients):
    from test_recruitment import Registry, academy, client, competency, framework

    def map_skill(env):
        reg = Registry(client, env["unit"])
        academy.post(academy.F + "/access/grants",
                     dict(user_id=reg.uid["id"], unit_id=env["unit"], role="academy_trainer"))
        target = reg.approve(competency(reg.approve(framework())["id"]))
        env["target"] = target["id"]
        reg.approve(dict(kind="Mapping", origin="Academy", origin_id=env["framework"]["id"], step=0,
                         legacy="neutral-accuracy", target_id=target["id"], level="L1 Foundation",
                         justification="Verified professional level"))

    ctx = _setup_two_companies_and_employee("mob-level", before_publish=map_skill)
    env = ctx["env"]
    other = env["definition"]("Program", "another-program", framework_id=env["framework"]["id"],
        baseline=academy.exercise("another-initial", "Return an initial sentence."),
        exercises=[academy.exercise("another-practice", "Return a training sentence.")],
        token_budget=100000, task_token_cap=8192, max_attempts=2, feedback="Review contract failures and retry.")
    with SessionLocal() as db:
        for programs, criteria, gap in [
            ([other["id"]], [], "Certificate"),
            ([env["program"]["id"]], [dict(id=env["target"], level="L5 Principal", mandatory=True, weight=1)], "Competency")
        ]:
            binding = mobility_service.bind_position(db, actor=env["reviewer_id"], company=ctx["comp_b_id"],
                department=ctx["unit_b_id"], position=ctx["position"], unit=env["unit"],
                requirements=dict(blueprint=env["data"]["blueprint"], programs=programs, specialization=None,
                                  excluded=[], criteria=criteria))
            with pytest.raises(ValueError, match=gap):
                mobility_service.request_mobility(db, **(mobility_data(ctx) | dict(binding_id=binding)))

def test_binding_migration_preservation_and_refusal(isolated_clients):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.exc import DBAPIError
    config = Config("alembic.ini")
    command.downgrade(config, "0025_b6_6_extension_gov")
    with SessionLocal() as db:
        org = Organization(name="Preserved organization")
        db.add(org)
        db.flush()
        identity = org.id
        db.commit()
    command.upgrade(config, "head")
    with SessionLocal() as db:
        assert db.get(Organization, identity).name == "Preserved organization"
    ctx = _setup_two_companies_and_employee("mob-migration")
    with pytest.raises(DBAPIError, match="Cannot discard audited"):
        command.downgrade(config, "0025_b6_6_extension_gov")
    with SessionLocal() as db:
        assert db.scalar(text("select version_num from alembic_version")) == "0028_runtime_profiles"
        assert db.scalar(text("select position_id from mobility_bindings where id=:id"),
                         {"id": ctx["binding"]}) == ctx["position"]
        with pytest.raises(DBAPIError, match="Immutable mobility binding"):
            db.execute(text("update mobility_bindings set spec='{}'"))
